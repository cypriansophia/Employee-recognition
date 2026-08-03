"""
Pydantic schemas define the "shape" of data coming into and out of our
API. They're different from the SQLAlchemy models in models.py:
- models.py describes database TABLES.
- schemas.py describes the JSON that the API accepts/returns.
"""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, ConfigDict


class SupervisorCreate(BaseModel):
    """What we expect in the request body when a supervisor registers."""
    department_name: str
    email: EmailStr
    password: str


class SupervisorOut(BaseModel):
    """What we send back after showing/creating a supervisor (never the password!)."""
    id: int
    department_name: str
    email: EmailStr

    # Lets this schema read data straight off a SQLAlchemy model object.
    model_config = ConfigDict(from_attributes=True)


class SupervisorLogin(BaseModel):
    """What we expect in the request body when a supervisor logs in."""
    email: EmailStr
    password: str


class Token(BaseModel):
    """What we return after a successful login."""
    access_token: str
    token_type: str = "bearer"


class TemplateOut(BaseModel):
    """What we send back after selecting/fetching a flyer template."""
    id: int
    template_type: str
    design_key: str
    image_filename: str
    image_width: int
    image_height: int
    photo_shape: str

    photo_x: int
    photo_y: int
    photo_width: int
    photo_height: int

    name_x: int
    name_y: int
    name_width: int
    name_height: int

    years_x: Optional[int] = None
    years_y: Optional[int] = None
    years_width: Optional[int] = None
    years_height: Optional[int] = None

    date_x: Optional[int] = None
    date_y: Optional[int] = None
    date_width: Optional[int] = None
    date_height: Optional[int] = None

    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EmployeeOut(BaseModel):
    """What we send back after creating/fetching/updating an employee."""
    id: int
    full_name: str
    photo_filename: str
    date_of_birth: date
    start_date: date
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GeneratedFlyerOut(BaseModel):
    """What we send back after generating/fetching a flyer."""
    id: int
    employee_id: int
    flyer_type: str
    years: Optional[int] = None
    image_filename: str
    generated_at: datetime

    model_config = ConfigDict(from_attributes=True)
