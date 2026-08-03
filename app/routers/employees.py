"""
JSON API routes for employee CRUD (add/edit/delete/list), scoped to
the logged-in supervisor's department - a supervisor only ever sees
or modifies their own employees.

The core logic lives in create_employee/update_employee/delete_employee
so both this JSON API and the HTML forms in routers/pages.py share it.
"""
import os
import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from PIL import Image
from sqlalchemy.orm import Session

from app.auth import get_current_supervisor
from app.database import get_db
from app.models import Employee, GeneratedFlyer, Supervisor
from app.schemas import EmployeeOut, GeneratedFlyerOut
from app.services.flyer_generator import GENERATED_DIR, PHOTO_DIR
from app.services.scheduler import generate_and_email_flyer
from app.services.template_designs import TemplateType

router = APIRouter(prefix="/api/employees", tags=["employees"])

ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}


def _save_photo(file: UploadFile) -> str:
    """Validate an uploaded photo is really an image and save it to disk, returning its filename."""
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Photo must be a PNG, JPEG, or WEBP image",
        )
    try:
        image = Image.open(file.file)
        image.verify()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image",
        )
    file.file.seek(0)

    os.makedirs(PHOTO_DIR, exist_ok=True)
    ext = os.path.splitext(file.filename or "")[1] or ".png"
    filename = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(PHOTO_DIR, filename), "wb") as out:
        out.write(file.file.read())
    return filename


def get_owned_employee(db: Session, supervisor: Supervisor, employee_id: int) -> Employee:
    """Fetch an employee, but only if it belongs to this supervisor - 404 otherwise."""
    employee = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.supervisor_id == supervisor.id)
        .first()
    )
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return employee


def create_employee(
    db: Session,
    supervisor: Supervisor,
    full_name: str,
    date_of_birth: date,
    start_date: date,
    photo: UploadFile,
) -> Employee:
    employee = Employee(
        supervisor_id=supervisor.id,
        full_name=full_name,
        photo_filename=_save_photo(photo),
        date_of_birth=date_of_birth,
        start_date=start_date,
    )
    db.add(employee)
    db.commit()
    db.refresh(employee)
    return employee


def update_employee(
    db: Session,
    supervisor: Supervisor,
    employee_id: int,
    full_name: str,
    date_of_birth: date,
    start_date: date,
    photo: Optional[UploadFile] = None,
) -> Employee:
    employee = get_owned_employee(db, supervisor, employee_id)

    if photo is not None and photo.filename:
        new_filename = _save_photo(photo)
        old_path = os.path.join(PHOTO_DIR, employee.photo_filename)
        if os.path.exists(old_path):
            os.remove(old_path)
        employee.photo_filename = new_filename

    employee.full_name = full_name
    employee.date_of_birth = date_of_birth
    employee.start_date = start_date
    db.commit()
    db.refresh(employee)
    return employee


def delete_employee(db: Session, supervisor: Supervisor, employee_id: int) -> None:
    employee = get_owned_employee(db, supervisor, employee_id)
    photo_path = os.path.join(PHOTO_DIR, employee.photo_filename)
    if os.path.exists(photo_path):
        os.remove(photo_path)
    db.delete(employee)
    db.commit()


def get_owned_flyer(db: Session, supervisor: Supervisor, flyer_id: int) -> GeneratedFlyer:
    """Fetch a generated flyer, but only if it belongs to this supervisor - 404 otherwise."""
    flyer = (
        db.query(GeneratedFlyer)
        .filter(GeneratedFlyer.id == flyer_id, GeneratedFlyer.supervisor_id == supervisor.id)
        .first()
    )
    if not flyer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flyer not found")
    return flyer


def delete_generated_flyer(db: Session, supervisor: Supervisor, flyer_id: int) -> None:
    flyer = get_owned_flyer(db, supervisor, flyer_id)
    image_path = os.path.join(GENERATED_DIR, flyer.image_filename)
    if os.path.exists(image_path):
        os.remove(image_path)
    db.delete(flyer)
    db.commit()


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def api_create_employee(
    full_name: str = Form(...),
    date_of_birth: date = Form(...),
    start_date: date = Form(...),
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    return create_employee(db, supervisor, full_name, date_of_birth, start_date, photo)


@router.get("", response_model=list[EmployeeOut])
def api_list_employees(
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    return (
        db.query(Employee)
        .filter(Employee.supervisor_id == supervisor.id)
        .order_by(Employee.full_name)
        .all()
    )


@router.get("/flyers", response_model=list[GeneratedFlyerOut])
def api_list_flyers(
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    """List every flyer generated so far for this department, newest first."""
    return (
        db.query(GeneratedFlyer)
        .filter(GeneratedFlyer.supervisor_id == supervisor.id)
        .order_by(GeneratedFlyer.generated_at.desc())
        .all()
    )


@router.delete("/flyers/{flyer_id}", status_code=status.HTTP_204_NO_CONTENT)
def api_delete_flyer(
    flyer_id: int,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    """Delete a previously generated flyer (removes both the DB record and the image file)."""
    delete_generated_flyer(db, supervisor, flyer_id)


@router.get("/{employee_id}", response_model=EmployeeOut)
def api_get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    return get_owned_employee(db, supervisor, employee_id)


@router.put("/{employee_id}", response_model=EmployeeOut)
def api_update_employee(
    employee_id: int,
    full_name: str = Form(...),
    date_of_birth: date = Form(...),
    start_date: date = Form(...),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    return update_employee(db, supervisor, employee_id, full_name, date_of_birth, start_date, photo)


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def api_delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    delete_employee(db, supervisor, employee_id)


@router.post("/{employee_id}/generate/{flyer_type}", response_model=GeneratedFlyerOut, status_code=status.HTTP_201_CREATED)
def api_generate_flyer(
    employee_id: int,
    flyer_type: TemplateType,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    """Manually generate a birthday/anniversary flyer for one employee right now, and email it to the supervisor."""
    employee = get_owned_employee(db, supervisor, employee_id)
    try:
        return generate_and_email_flyer(db, supervisor, employee, flyer_type)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
