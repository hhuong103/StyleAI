from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import result
from app.core.schemas import Envelope
from app.db.models import User
from app.db.session import get_db
from app.modules.auth.security import current_user
from app.modules.vell import conversation_service as service
from app.modules.vell.conversation_repository import ConversationRepository
from app.modules.vell.conversation_schemas import (
    ContextAction,
    ConversationInput,
    ConversationPatch,
)

router = APIRouter(prefix="/conversations", tags=["VELL Conversation Memory"])
DB = Depends(get_db, scope="function")
AUTH = Depends(current_user)
ERRORS = {
    401: {"description": "Login required"},
    403: {"description": "Origin/CSRF invalid"},
    404: {"description": "Conversation or owned reference not found"},
    409: {"description": "Stale version, preserved garment or selection conflict"},
    422: {"description": "Invalid reference, slot, color or preferences"},
}


@router.post("", status_code=201, response_model=Envelope[dict], responses=ERRORS)
def create(body: ConversationInput, request: Request, user: User = AUTH, db: Session = DB):
    return result(request, service.snapshot(db, service.create(db, user.id, body)))


@router.get("/{session_id}", response_model=Envelope[dict], responses=ERRORS)
def get(session_id: UUID, request: Request, user: User = AUTH, db: Session = DB):
    return result(
        request, service.snapshot(db, ConversationRepository(db).owned(session_id, user.id))
    )


@router.patch("/{session_id}", response_model=Envelope[dict], responses=ERRORS)
def patch(
    session_id: UUID, body: ConversationPatch, request: Request, user: User = AUTH, db: Session = DB
):
    row = ConversationRepository(db).owned(session_id, user.id, lock=True)
    return result(request, service.patch(db, row, body))


@router.post("/{session_id}/actions", response_model=Envelope[dict], responses=ERRORS)
def action(
    session_id: UUID, body: ContextAction, request: Request, user: User = AUTH, db: Session = DB
):
    row = ConversationRepository(db).owned(session_id, user.id, lock=True)
    return result(request, service.act(db, row, body))
