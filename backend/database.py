from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import DateTime, JSON, MetaData, String, Table, Column, create_engine, select, text, update, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.settings import Settings

metadata = MetaData()
scenes = Table(
    "scenes", metadata,
    Column("id", PGUUID(as_uuid=True), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("saved_at", DateTime(timezone=True)),
    Column("status", String(12), nullable=False),
    Column("payload", JSON().with_variant(JSONB, "postgresql"), nullable=False),
    Column("media_filename", String(64), nullable=False),
)


def make_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
        pool_pre_ping=True,
        pool_timeout=2,
        hide_parameters=True,
    )


def database_is_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            return connection.scalar(text("SELECT 1")) == 1
    except SQLAlchemyError:
        return False


def create_draft(engine: Engine, scene: dict, media_filename: str) -> None:
    with engine.begin() as connection:
        connection.execute(scenes.insert().values(
            id=UUID(scene["id"]), created_at=datetime.fromisoformat(scene["created_at"]),
            saved_at=None, status="draft", payload=scene, media_filename=media_filename,
        ))


def prune_drafts(engine: Engine, ttl_hours: int) -> list[str]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
    with engine.begin() as connection:
        expired = connection.execute(select(scenes.c.id, scenes.c.media_filename).where(
            scenes.c.status == "draft", scenes.c.created_at < cutoff
        ).with_for_update()).all()
        if expired:
            connection.execute(scenes.delete().where(scenes.c.id.in_([row.id for row in expired])))
    # Delete files only after the transaction commits; saved rows cannot be selected here.
    return [row.media_filename for row in expired]


def get_scene(engine: Engine, scene_id: UUID) -> dict | None:
    with engine.connect() as connection:
        row = connection.execute(select(scenes.c.payload).where(scenes.c.id == scene_id)).first()
        return row.payload if row else None


def save_scene(engine: Engine, scene_id: UUID) -> tuple[dict | None, str | None]:
    with engine.begin() as connection:
        row = connection.execute(select(scenes).where(scenes.c.id == scene_id).with_for_update()).first()
        if row is None:
            return None, None
        if row.status == "draft":
            now = datetime.now(timezone.utc)
            payload = dict(row.payload)
            payload.update(status="saved", saved_at=now.isoformat())
            connection.execute(update(scenes).where(scenes.c.id == scene_id).values(
                status="saved", saved_at=now, payload=payload,
            ))
            return payload, "saved"
        return row.payload, "saved"


def list_scenes(engine: Engine, limit: int, offset: int) -> tuple[list[dict], int]:
    with engine.connect() as connection:
        total = connection.scalar(select(func.count()).select_from(scenes).where(scenes.c.status == "saved")) or 0
        rows = connection.execute(select(scenes.c.payload).where(scenes.c.status == "saved").order_by(
            scenes.c.saved_at.desc(), scenes.c.id.asc()
        ).limit(limit).offset(offset)).all()
        return [row.payload for row in rows], total


def export_scenes(engine: Engine, ids: list[UUID] | None) -> tuple[list[dict] | None, str | None]:
    with engine.connect() as connection:
        if ids is None:
            rows = connection.execute(select(scenes.c.payload).where(scenes.c.status == "saved").order_by(
                scenes.c.saved_at.desc(), scenes.c.id.asc()
            )).all()
            return [row.payload for row in rows], None
        unique_ids = list(dict.fromkeys(ids))
        rows = connection.execute(select(scenes.c.id, scenes.c.status, scenes.c.payload, scenes.c.saved_at).where(
            scenes.c.id.in_(unique_ids)
        )).all()
        by_id = {row.id: row for row in rows}
        for scene_id in unique_ids:
            row = by_id.get(scene_id)
            if row is None:
                return None, "scene_not_found"
            if row.status != "saved":
                return None, "scene_not_saved"
        # Stable sorts yield saved_at descending then UUID ascending, matching history.
        ordered = sorted((by_id[item] for item in unique_ids), key=lambda row: str(row.id))
        ordered.sort(key=lambda row: row.saved_at, reverse=True)
        return [row.payload for row in ordered], None
