from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import engine
from app.modules.vell.conversation_repository import ConversationRepository
from app.modules.vell.domain_models import ConversationMemory, ModelPreset, StudioSession


def test_postgres_conversation_writers_observe_locked_version(database):
    with Session(engine) as db:
        user = User(email=f"memory-{uuid4()}@example.com", password_hash="test-only")
        model = ModelPreset(
            name="Postgres test-only model",
            presentation="FEMALE",
            asset_key="test-only/no-image.png",
            asset_hash="0" * 64,
            license_note="Test-only metadata; never used for image generation.",
        )
        db.add_all([user, model])
        db.flush()
        studio = StudioSession(user_id=user.id, model_id=model.id)
        db.add(studio)
        db.flush()
        row = ConversationMemory(user_id=user.id, studio_session_id=studio.id)
        db.add(row)
        db.commit()
        keys = (row.id, studio.id, model.id, user.id)
    barrier = Barrier(2)

    def write():
        barrier.wait(timeout=10)
        with Session(engine) as db:
            memory = ConversationRepository(db).owned(keys[0], keys[3], lock=True)
            if memory.version != 1:
                return "conflict"
            memory.fashion_preferences = {"style": "test-only"}
            memory.version += 1
            db.commit()
            return "updated"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(lambda _: write(), range(2))) == ["conflict", "updated"]
        with Session(engine) as db:
            assert db.get(ConversationMemory, keys[0]).version == 2
    finally:
        with Session(engine) as db:
            for cls, key in zip((ConversationMemory, StudioSession, ModelPreset, User), keys):
                db.execute(delete(cls).where(cls.id == key))
            db.commit()
