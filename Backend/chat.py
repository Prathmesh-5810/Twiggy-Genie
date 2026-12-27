import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from openai import AsyncOpenAI
from sqlalchemy.orm import Session

from config import OPENAI_API_KEY
from database import get_db
from deps import bearer_scheme, get_current_user
from schemas import ChatConfirmRequest, ChatMessageRequest
from services import cart_response, _get_cart
import chat_service

router = APIRouter(tags=["chat"])


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


def get_openai_client() -> Optional[AsyncOpenAI]:
    if not OPENAI_API_KEY:
        return None
    return AsyncOpenAI(api_key=OPENAI_API_KEY)


@router.post("/api/chat")
async def chat(
    body: ChatMessageRequest,
    user=Depends(get_current_user),
    user_token: str = Depends(get_bearer_token),
    db=Depends(get_db),
    client: Optional[AsyncOpenAI] = Depends(get_openai_client),
):
    conversation_id = body.conversation_id or "default"

    async def event_stream():
        async for event in chat_service.stream_chat(
            user, user_token, db, client, body.message, conversation_id
        ):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/api/chat/confirm")
def confirm_order(
    body: ChatConfirmRequest,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    from models import OrderConfirmation

    conf = db.get(OrderConfirmation, body.confirmation_id)
    if conf is None or conf.user_id != user.id:
        raise HTTPException(status_code=404, detail="Confirmation not found")
    chat_service.register_confirmation(body.confirmation_id, user.id, body.high_value_confirmed)
    return {"status": "confirmed", "confirmation_id": body.confirmation_id}


@router.get("/api/chat/cart")
def chat_cart(
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    cart = _get_cart(user, db)
    return cart_response(cart, user, db).model_dump()
