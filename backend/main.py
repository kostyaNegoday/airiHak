import logging
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from anyio import CapacityLimiter, create_task_group
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from backend.database import database_is_ready, make_engine
from backend.detection import analyze_image, detect_scene, read_upload
from backend.settings import Settings
from ml.detector import Detector, ImageError

logger = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "no-store"}


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers=NO_STORE)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.detector = None
        app.state.media = None
        app.state.scan_slots = CapacityLimiter(1)
        try:
            with TemporaryDirectory(prefix="airi-drafts-") as media:
                app.state.media = Path(media)
                if settings.model_weights_path.is_file():
                    try:
                        app.state.detector = await run_in_threadpool(
                            Detector, settings.model_weights_path, settings.model_config_path, settings.model_device,
                        )
                    except Exception:
                        logger.exception("Could not initialize the local detector")
                else:
                    logger.warning("Local detector weights not found at %s", settings.model_weights_path)
                async with create_task_group() as tasks:
                    if settings.telegram_bot_token is not None and app.state.detector is not None:
                        from backend.telegram import poll_telegram

                        async def telegram_analyze(data: bytes, mime: str):
                            async with app.state.scan_slots:
                                _, _, counts, _ = await run_in_threadpool(
                                    analyze_image, app.state.detector, data, mime, settings.max_image_pixels,
                                )
                                return counts

                        tasks.start_soon(
                            poll_telegram, settings.telegram_bot_token.get_secret_value(),
                            telegram_analyze, settings.max_upload_bytes,
                        )
                    elif settings.telegram_bot_token is not None:
                        logger.warning("Telegram bot not started: detector is unavailable")
                    try:
                        yield
                    finally:
                        tasks.cancel_scope.cancel()
        finally:
            engine.dispose()

    app = FastAPI(title="Fruit Detector API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"], allow_headers=[],
    )

    @app.get("/api/health", responses={503: {"description": "Dependency not ready"}})
    def health() -> JSONResponse:
        db_ready = database_is_ready(engine)
        model_ready = app.state.detector is not None
        ready = db_ready and model_ready
        health_status = {
            "status": "ok" if ready else "degraded",
            "database": "ready" if db_ready else "not_ready",
            "model": "ready" if model_ready else "not_ready",
        }
        if ready:
            return JSONResponse(health_status, headers=NO_STORE)
        error = {
            "code": "model_not_ready" if db_ready else "storage_unavailable",
            "message": "Модель не загружена." if db_ready else "База данных недоступна.",
        }
        return JSONResponse({"error": error, "health": health_status}, 503, headers=NO_STORE)

    @app.post("/api/detections")
    async def detect(request: Request) -> JSONResponse:
        if app.state.detector is None:
            return error_response(503, "model_not_ready", "Модель не загружена.")
        try:
            async with app.state.scan_slots:
                data, content_type = await read_upload(request, settings.max_upload_bytes)
                scene = await run_in_threadpool(
                    detect_scene, app.state.detector, app.state.media, data, content_type,
                    settings.max_image_pixels, settings.draft_ttl_hours,
                )
        except ImageError as exc:
            return error_response(exc.status, exc.code, str(exc))
        except Exception:
            logger.exception("Detection failed")
            return error_response(500, "detection_failed", "Не удалось обработать фото.")
        return JSONResponse(scene, headers=NO_STORE)

    @app.get("/media/{filename}")
    def media(filename: str):
        try:
            valid = filename.endswith(".png") and f"{UUID(filename[:-4])}.png" == filename
        except ValueError:
            valid = False
        if valid and (path := app.state.media / filename).is_file():
            return FileResponse(path, media_type="image/png", headers=NO_STORE)
        return error_response(404, "image_not_found", "Фото не найдено.")

    return app
