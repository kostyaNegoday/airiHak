import logging
from contextlib import asynccontextmanager
import json
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError

from anyio import CapacityLimiter, create_task_group
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from backend.database import (create_draft, database_is_ready, export_scenes, get_scene,
                              list_scenes, make_engine, prune_drafts, save_scene)
from backend.detection import analyze_telegram_image, detect_scene, read_upload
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
        app.state.media = settings.media_root
        settings.media_root.mkdir(parents=True, exist_ok=True)
        app.state.scan_slots = CapacityLimiter(1)
        try:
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
                            return await run_in_threadpool(
                                analyze_telegram_image, app.state.detector, data, mime, settings.max_image_pixels,
                            )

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

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "invalid_request", "Некорректные параметры запроса.")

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
                    settings.max_image_pixels,
                )
                expired = await run_in_threadpool(prune_drafts, engine, settings.draft_ttl_hours)
                for filename in expired:
                    (app.state.media / filename).unlink(missing_ok=True)
                await run_in_threadpool(create_draft, engine, scene, f"{scene['id']}.png")
        except ImageError as exc:
            return error_response(exc.status, exc.code, str(exc))
        except SQLAlchemyError:
            if "scene" in locals():
                (app.state.media / f"{scene['id']}.png").unlink(missing_ok=True)
            logger.exception("Could not persist detection scene")
            return error_response(503, "storage_unavailable", "Хранилище недоступно.")
        except Exception:
            if "scene" in locals():
                (app.state.media / f"{scene['id']}.png").unlink(missing_ok=True)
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

    @app.post("/api/scenes/{scene_id}/save")
    async def save(scene_id: str, request: Request) -> JSONResponse:
        try:
            parsed_id = UUID(scene_id)
        except ValueError:
            return error_response(422, "invalid_request", "Некорректный ID сцены.")
        body = await request.body()
        if body:
            try:
                if json.loads(body) != {}:
                    return error_response(422, "invalid_request", "Запрос должен быть пустым объектом.")
            except json.JSONDecodeError:
                return error_response(400, "invalid_request", "Некорректный JSON.")
        try:
            scene, _ = await run_in_threadpool(save_scene, engine, parsed_id)
        except Exception:
            logger.exception("Could not save scene")
            return error_response(503, "storage_unavailable", "Хранилище недоступно.")
        if scene is None:
            return error_response(404, "scene_not_found", "Сцена не найдена.")
        return JSONResponse(scene, headers=NO_STORE)

    @app.get("/api/scenes")
    def history(limit: int = 20, offset: int = 0) -> JSONResponse:
        if not 1 <= limit <= 100 or offset < 0:
            return error_response(422, "invalid_request", "Некорректная пагинация.")
        try:
            items, total = list_scenes(engine, limit, offset)
        except Exception:
            logger.exception("Could not read scene history")
            return error_response(503, "storage_unavailable", "Хранилище недоступно.")
        return JSONResponse({"items": items, "total": total}, headers=NO_STORE)

    @app.get("/api/scenes/{scene_id}")
    def scene_detail(scene_id: str) -> JSONResponse:
        try:
            scene = get_scene(engine, UUID(scene_id))
        except ValueError:
            scene = None
        except Exception:
            logger.exception("Could not read scene")
            return error_response(503, "storage_unavailable", "Хранилище недоступно.")
        return JSONResponse(scene, headers=NO_STORE) if scene else error_response(
            404, "scene_not_found", "Сцена не найдена."
        )

    @app.post("/api/exports")
    async def export(request: Request) -> Response:
        try:
            body = await request.json()
            if not isinstance(body, dict) or body.get("format") != "json" or ("all" in body) == ("ids" in body):
                raise ValueError
            if "all" in body:
                if body["all"] is not True or set(body) != {"all", "format"}:
                    raise ValueError
                ids = None
            else:
                if set(body) != {"ids", "format"} or not isinstance(body["ids"], list) or not body["ids"]:
                    raise ValueError
                ids = [UUID(item) for item in body["ids"]]
        except Exception:
            return error_response(422, "invalid_request", "Некорректный запрос экспорта.")
        try:
            items, error = export_scenes(engine, ids)
        except Exception:
            logger.exception("Could not export scenes")
            return error_response(503, "storage_unavailable", "Хранилище недоступно.")
        if error:
            return error_response(404 if error == "scene_not_found" else 422, error,
                                  "Сцена не найдена." if error == "scene_not_found" else "Сцена ещё не сохранена.")
        return Response(json.dumps({"schema_version": 1, "items": items}, ensure_ascii=False),
                        media_type="application/json", headers={**NO_STORE, "Content-Disposition": 'attachment; filename="scenes.json"'})

    return app
