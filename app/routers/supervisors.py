"""
JSON API routes for supervisor registration and login.

These exist so you can exercise auth directly from the /docs page
without needing the HTML forms. The HTML pages (in routers/pages.py)
call this same logic when a supervisor submits the login/register
forms in the browser.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Supervisor
from app.schemas import SupervisorCreate, SupervisorLogin, SupervisorOut, Token
from app.auth import hash_password, verify_password, create_access_token

router = APIRouter(prefix="/api/supervisors", tags=["supervisors"])


@router.post("/register", response_model=SupervisorOut, status_code=status.HTTP_201_CREATED)
def register_supervisor(payload: SupervisorCreate, db: Session = Depends(get_db)):
    """Create a new supervisor account for a department."""
    existing = (
        db.query(Supervisor)
        .filter(
            (Supervisor.email == payload.email)
            | (Supervisor.department_name == payload.department_name)
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A supervisor with that email or department name already exists",
        )

    supervisor = Supervisor(
        department_name=payload.department_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(supervisor)
    db.commit()
    db.refresh(supervisor)
    return supervisor


@router.post("/login", response_model=Token)
def login_supervisor(payload: SupervisorLogin, db: Session = Depends(get_db)):
    """Log in with email + password, get back a JWT access token."""
    supervisor = db.query(Supervisor).filter(Supervisor.email == payload.email).first()
    if not supervisor or not verify_password(payload.password, supervisor.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    access_token = create_access_token(data={"sub": str(supervisor.id)})
    return Token(access_token=access_token)
