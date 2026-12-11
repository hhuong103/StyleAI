from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.errors import AppError, result
from app.core.schemas import Envelope
from app.db.models import User
from app.db.session import get_db
from app.modules.auth.security import current_user
from app.modules.vell import voice_service
from app.modules.vell.conversation_repository import ConversationRepository
from app.modules.vell.conversation_service import snapshot
from app.modules.vell.local_transcription import transcribe as local_transcribe
from app.modules.vell.local_transcription import transcription_prompt

router = APIRouter(prefix="/voice", tags=["VELL Voice"])


class VoiceOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sdp: str = Field(min_length=20, max_length=65536)
    conversation_id: UUID | None = None

    @field_validator("sdp")
    @classmethod
    def audio_offer(cls, value):
        if (
            not value.startswith("v=0")
            or "m=audio " not in value
            or "m=video " in value
            or "\x00" in value
        ):
            raise ValueError("An audio-only SDP offer is required")
        return value


class VoiceAnswer(BaseModel):
    sdp: str
    type: Literal["answer"]


@router.get("/config", response_model=Envelope[dict])
def config(request: Request):
    return result(request, voice_service.public_config())


@router.post(
    "/sessions",
    response_model=Envelope[VoiceAnswer],
    responses={
        401: {"description": "Login required"},
        403: {"description": "Origin or CSRF invalid"},
        422: {"description": "Invalid audio-only SDP"},
        429: {"description": "Rate or provider quota limit"},
        502: {"description": "Provider returned invalid SDP"},
        503: {"description": "Voice disabled, missing key or unauthorized provider"},
        504: {"description": "Provider timeout"},
    },
)
async def create_session(
    body: VoiceOffer,
    request: Request,
    user: User = Depends(current_user),
    provider=Depends(voice_service.get_provider),
    db: Session = Depends(get_db, scope="function"),
):
    memory = (
        snapshot(db, ConversationRepository(db).owned(body.conversation_id, user.id))
        if body.conversation_id
        else None
    )
    return result(request, await voice_service.connect(str(user.id), body.sdp, provider, memory))


class RecordedTurn(BaseModel):
    data: str = Field(min_length=20, max_length=2_000_000)
    format: Literal["webm", "m4a", "wav"]
    conversation_id: UUID | None = None


class FunctionCall(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    arguments: str = Field(max_length=4000)


class ToolCall(BaseModel):
    type: Literal["function"]
    id: str = Field(min_length=1, max_length=128)
    function: FunctionCall


class UserTurn(BaseModel):
    role: Literal["user"]
    content: str = Field(min_length=1, max_length=12000)


class AssistantTurn(BaseModel):
    role: Literal["assistant"]
    content: str = Field(max_length=2000)
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=4)


class ToolTurn(BaseModel):
    role: Literal["tool"]
    content: str = Field(max_length=8000)
    tool_call_id: str = Field(min_length=1, max_length=128)


class ChatTurn(BaseModel):
    conversation_id: UUID | None = None
    messages: list[Annotated[UserTurn | AssistantTurn | ToolTurn, Field(discriminator="role")]] = (
        Field(
            min_length=1,
            max_length=24,
        )
    )


class SpeechTurn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def require_routed_voice(user: User, action: str):
    voice_service.check_config()
    if not voice_service.uses_turns():
        raise AppError(
            409,
            "VOICE_TRANSPORT_CHANGED",
            "HĂ£y táº£i láº¡i VELL Ä‘á»ƒ má»Ÿ cháº¿ Ä‘á»™ thoáº¡i hiá»‡n táº¡i.",
        )
    voice_service.limit(f"{user.id}:openrouter:{action}", per_minute=16, per_hour=100)


@router.post("/openrouter/transcribe", response_model=Envelope[dict])
@router.post("/turns/transcribe", response_model=Envelope[dict])
async def transcribe(
    body: RecordedTurn,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    require_routed_voice(user, "transcribe")
    preferences = (
        ConversationRepository(db).owned(body.conversation_id, user.id).fashion_preferences
        if body.conversation_id
        else None
    )
    prompt = transcription_prompt(preferences)
    return result(
        request,
        await run_in_threadpool(
            local_transcribe,
            body.data,
            body.format,
            prompt=prompt,
        ),
    )


@router.post("/openrouter/chat", response_model=Envelope[dict])
@router.post("/turns/chat", response_model=Envelope[dict])
async def chat(
    body: ChatTurn,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    require_routed_voice(user, "chat")
    memory = (
        snapshot(db, ConversationRepository(db).owned(body.conversation_id, user.id))
        if body.conversation_id
        else None
    )
    messages = []
    for turn in body.messages:
        row = turn.model_dump()
        if isinstance(turn, AssistantTurn) and not turn.tool_calls:
            row.pop("tool_calls")
        messages.append(row)
    return result(request, await voice_service.chat(messages, memory))


@router.post("/openrouter/speech", response_model=Envelope[dict])
@router.post("/turns/speech", response_model=Envelope[dict])
async def speech(body: SpeechTurn, request: Request, user: User = Depends(current_user)):
    require_routed_voice(user, "speech")
    return result(request, await voice_service.synthesize(body.text))
