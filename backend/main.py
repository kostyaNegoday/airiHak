from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.database import database_is_ready, make_engine
from backend.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="AIRI API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=[],
    )

    @app.get("/api/health", responses={503: {"description": "Dependency not ready"}})
    def health() -> JSONResponse:
        db_ready = database_is_ready(engine)
        # Set readiness here once the inference component can load and validate the model.
        return JSONResponse(
            status_code=503,
            headers={"Cache-Control": "no-store"},
            content={
                "error": {
                    "code": "model_not_ready" if db_ready else "storage_unavailable",
                    "message": "Модель не загружена." if db_ready else "База данных недоступна.",
                },
                "health": {
                    "status": "degraded",
                    "database": "ready" if db_ready else "not_ready",
                    "model": "not_ready",
                },
            },
        )

    return app
