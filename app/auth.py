"""
Everything related to "who is this user and are they allowed in":
- hashing/checking passwords
- creating JWT access tokens
- reading the current logged-in supervisor out of a request
"""
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status, Request
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Supervisor

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "insecure-dev-secret-change-me")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

# passlib handles the actual bcrypt hashing/salting for us.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """Turn a plain-text password into a secure hash for storing in the DB."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a login attempt's password against the stored hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
    """
    Build a signed JWT that encodes who the user is (in `data`, e.g.
    {"sub": "<supervisor id>"}) plus an expiry time. The signature means
    nobody can tamper with the contents without invalidating the token.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def _decode_token(token: str) -> int:
    """Decode a JWT and pull out the supervisor id, or raise if invalid/expired."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        supervisor_id = payload.get("sub")
        if supervisor_id is None:
            raise credentials_exception
        return int(supervisor_id)
    except JWTError:
        raise credentials_exception


def get_current_supervisor(request: Request, db: Session = Depends(get_db)) -> Supervisor:
    """
    FastAPI dependency used to protect routes. It looks for the JWT
    either in an "access_token" cookie (used by the HTML pages) or in
    an "Authorization: Bearer <token>" header (used by API clients /
    the /docs page), then loads the matching Supervisor from the DB.
    """
    token = request.cookies.get("access_token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    supervisor_id = _decode_token(token)
    supervisor = db.query(Supervisor).filter(Supervisor.id == supervisor_id).first()
    if supervisor is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    return supervisor
