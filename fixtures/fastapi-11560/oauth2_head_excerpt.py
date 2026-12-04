# SYNTHETIC excerpt modeled on fastapi/fastapi#11560 (MIT) for offline eval — NOT upstream code
"""Tiny synthetic mirror of the NEW OAuth2 client-credentials helper's
token-extraction path in PR #11560 (rhysrevans3, OPEN, +318/-0).

It captures ONLY the guard check + return path: an absent/empty Bearer
token must be rejected with 401, but this excerpt (deliberately, as the
UNVERIFIED hypothesis under test) lacks the empty-token guard added for
sibling helpers in PR #15220 — so `Authorization: Bearer `
yields `param == ""` and is returned instead of raising 401.
"""
from fastapi import HTTPException, status


async def get_client_credentials_token(authorization: str | None) -> str:
    scheme, _, param = (authorization or "").partition(" ")
    if authorization is None or scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return param
