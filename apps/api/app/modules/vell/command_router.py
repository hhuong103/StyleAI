from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import result
from app.core.idempotency import execute_once
from app.core.schemas import Envelope
from app.db.models import User
from app.db.session import get_db
from app.modules.auth.security import current_user
from app.modules.vell import command_service as service
from app.modules.vell import domain_service as domain
from app.modules.vell.command_schemas import CommandInput
from app.modules.vell.conversation_repository import ConversationRepository
from app.modules.vell.domain_models import Composition, SavedOutfit

router = APIRouter(tags=["VELL Function Calling"])
DB = Depends(get_db, scope="function")
AUTH = Depends(current_user)
ERRORS = {
    401: {"description": "Login required"},
    403: {"description": "Origin/CSRF invalid"},
    404: {"description": "Owned entity not found"},
    409: {"description": "Version, inventory, preservation or idempotency conflict"},
    422: {"description": "Command/arguments/consent invalid"},
    429: {"description": "Job quota exceeded"},
    503: {"description": "Inference provider unavailable"},
}


@router.post(
    "/conversations/{session_id}/commands", response_model=Envelope[dict], responses=ERRORS
)
def command(
    session_id: UUID,
    body: CommandInput,
    request: Request,
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    user: User = AUTH,
    db: Session = DB,
):
    def work():
        # Match bound-job lock order: User -> Conversation -> Studio.
        db.execute(select(User.id).where(User.id == user.id).with_for_update())
        row = ConversationRepository(db).owned(session_id, user.id, lock=True)
        return service.execute(db, row, body, user, idempotency_key)

    return result(request, execute_once(db, request, user.id, body.model_dump(mode="json"), work))


@router.get(
    "/conversations/{session_id}/jobs/{job_id}", response_model=Envelope[dict], responses=ERRORS
)
def job_status(
    session_id: UUID, job_id: UUID, request: Request, user: User = AUTH, db: Session = DB
):
    return result(
        request,
        service.job_status(db, ConversationRepository(db).owned(session_id, user.id), job_id),
    )


@router.get("/saved-outfits", response_model=Envelope[list[dict]])
def saved_outfits(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    user: User = AUTH,
    db: Session = DB,
):
    rows = db.scalars(
        select(SavedOutfit)
        .where(SavedOutfit.user_id == user.id)
        .order_by(SavedOutfit.created_at.desc(), SavedOutfit.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return result(
        request, [service.saved_data(row) for row in rows], page=page, page_size=page_size
    )


@router.get("/saved-outfits/{saved_id}", response_model=Envelope[dict], responses=ERRORS)
def saved_outfit(saved_id: UUID, request: Request, user: User = AUTH, db: Session = DB):
    row = domain.owned(db, SavedOutfit, saved_id, user.id)
    return result(
        request,
        {
            **service.saved_data(row),
            "model": domain.model_data(domain.model(db, row.model_id)),
            "outfit": domain.outfit_data(db, domain.owned(db, Composition, row.outfit_id, user.id))
            if row.outfit_id
            else None,
        },
    )


@router.delete("/saved-outfits/{saved_id}", status_code=204, responses=ERRORS)
def delete_saved_outfit(saved_id: UUID, user: User = AUTH, db: Session = DB):
    db.delete(domain.owned(db, SavedOutfit, saved_id, user.id))
    return Response(status_code=204)
