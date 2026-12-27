from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text

from app.database import engine
from app.auth import verify_access_token


# Bearer token authentication
security = HTTPBearer()


# Get currently authenticated user
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):

    token = credentials.credentials

    # Verify JWT token
    payload = verify_access_token(token)

    if payload is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user_id = int(payload["sub"])

    # Check user in database
    with engine.connect() as connection:

        user = connection.execute(
            text("""
                SELECT user_id, diet, city, default_budget
                FROM users
                WHERE user_id = :user_id
            """),
            {"user_id": user_id}
        ).mappings().first()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return dict(user)