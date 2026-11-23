from secrets import compare_digest

from fastapi import Header, HTTPException

from app.core.config import get_settings


def authorize(x_api_key: str = Header(default="")):
    expected = get_settings().api_key.get_secret_value()
    if expected and not compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="API credentials required")
