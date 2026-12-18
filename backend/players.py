"""Nicknames: who a player is on a day's board."""

import hashlib
import unicodedata
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field

from backend.fields import Day, PlayerId
from backend.store import Store, StoreUnavailable, get_store

router = APIRouter()

NICKNAME_LENGTH = 20


def clean_nickname(value: str) -> str:
    """Trim the ends and close up runs of whitespace, then check what is left."""
    cleaned = " ".join(value.split())
    if not 1 <= len(cleaned) <= NICKNAME_LENGTH:
        raise ValueError(f"A nickname is 1 to {NICKNAME_LENGTH} characters.")
    for character in cleaned:
        if unicodedata.category(character) == "Cc":
            raise ValueError("A nickname can't contain control characters.")
    return cleaned


def tag_of(player: str) -> str:
    """The 4 digits shown after a nickname. They never change and don't give the player id away."""
    digest = hashlib.sha256(player.encode()).hexdigest()
    return f"{int(digest[:8], 16) % 10000:04d}"


class NicknameIn(BaseModel):
    """A nickname as the player typed it."""

    nickname: Annotated[str, Field(max_length=200), AfterValidator(clean_nickname)]


class NicknameOut(BaseModel):
    """The nickname as stored, and the digits that go with it."""

    nickname: str
    tag: str


StoreDependency = Annotated[Store, Depends(get_store)]


@router.put("/api/days/{day}/players/{player}")
def set_nickname(
    day: Day, player: PlayerId, body: NicknameIn, store: StoreDependency
) -> NicknameOut:
    """Set the player's nickname on that day's board, replacing any earlier one."""
    try:
        store.set_nickname(day, player, body.nickname)
    except StoreUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return NicknameOut(nickname=body.nickname, tag=tag_of(player))
