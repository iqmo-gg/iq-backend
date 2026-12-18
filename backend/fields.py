"""The shapes of the values that addresses take, shared by every router."""

from datetime import date
from typing import Annotated

from pydantic import AfterValidator, StringConstraints


def _real_date(value: str) -> str:
    """Refuse days that look right but don't exist, such as 2026-02-30."""
    date.fromisoformat(value)
    return value


Day = Annotated[
    str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_real_date)
]
GameId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,29}$")]
PlayerId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")]
