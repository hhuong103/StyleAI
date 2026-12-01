from sqlalchemy import select

from app.core.errors import AppError
from app.modules.vell.domain_models import ConversationMemory


class ConversationRepository:
    def __init__(self, db):
        self.db = db

    def owned(self, key, user_id, lock=False):
        query = select(ConversationMemory).where(
            ConversationMemory.id == str(key), ConversationMemory.user_id == user_id
        )
        if lock:
            query = query.with_for_update()
        row = self.db.scalar(query)
        if row is None:
            raise AppError(404, "CONVERSATION_NOT_FOUND", "Không tìm thấy phiên hội thoại của bạn.")
        return row

    def add(self, row):
        self.db.add(row)
        self.db.flush()
        return row
