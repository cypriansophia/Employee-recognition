"""
Routes that render HTML pages (as opposed to routers/supervisors.py,
which returns JSON). These power the browser-facing forms for
register/login and the dashboard.

Auth here works via an httponly cookie: after a successful login or
registration, we set an "access_token" cookie containing the JWT, and
every page load reads that cookie to figure out who's logged in.
"""
from datetime import date
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee, GeneratedFlyer, Supervisor, Template
from app.auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_supervisor,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)
from app.routers.employees import (
    create_employee,
    delete_employee,
    delete_generated_flyer,
    get_owned_employee,
    update_employee,
)
from app.routers.templates import TemplateType, select_template_design
from app.services.scheduler import generate_and_email_flyer
from app.services.template_designs import ensure_preview_rendered, get_designs

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    """Root route: send logged-in users to the dashboard, everyone else to login."""
    if request.cookies.get("access_token"):
        return RedirectResponse(url="/dashboard", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html", {"error": None})


@router.post("/register", response_class=HTMLResponse)
def register_submit(
    request: Request,
    department_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """Handle the register.html form submission."""
    existing = (
        db.query(Supervisor)
        .filter(
            (Supervisor.email == email) | (Supervisor.department_name == department_name)
        )
        .first()
    )
    if existing:
        return templates.TemplateResponse(
            request,
            "register.html",
            {"error": "That email or department name is already registered."},
            status_code=400,
        )

    supervisor = Supervisor(
        department_name=department_name,
        email=email,
        hashed_password=hash_password(password),
    )
    db.add(supervisor)
    db.commit()
    db.refresh(supervisor)

    access_token = create_access_token(data={"sub": str(supervisor.id)})
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """Handle the login.html form submission."""
    supervisor = db.query(Supervisor).filter(Supervisor.email == email).first()
    if not supervisor or not verify_password(password, supervisor.hashed_password):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Incorrect email or password."},
            status_code=401,
        )

    access_token = create_access_token(data={"sub": str(supervisor.id)})
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return response


@router.get("/logout")
def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("access_token")
    return response


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    """The main landing page after login. Redirects to /login if not authenticated."""
    try:
        supervisor = get_current_supervisor(request, db)
    except HTTPException:
        return RedirectResponse(url="/login", status_code=303)

    dept_templates = db.query(Template).filter(Template.supervisor_id == supervisor.id).all()
    templates_by_type = {t.template_type: t for t in dept_templates}
    employee_count = db.query(Employee).filter(Employee.supervisor_id == supervisor.id).count()
    flyer_count = db.query(GeneratedFlyer).filter(GeneratedFlyer.supervisor_id == supervisor.id).count()

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "supervisor": supervisor,
            "templates_by_type": templates_by_type,
            "employee_count": employee_count,
            "flyer_count": flyer_count,
        },
    )


def _current_supervisor_or_redirect(request: Request, db: Session):
    """
    Small helper for pages that need a logged-in supervisor: returns
    the Supervisor, or a RedirectResponse to /login if not authenticated.
    Callers should check `isinstance(result, RedirectResponse)`.
    """
    try:
        return get_current_supervisor(request, db)
    except HTTPException:
        return RedirectResponse(url="/login", status_code=303)


@router.get("/templates/{template_type}/gallery", response_class=HTMLResponse)
def template_gallery_page(request: Request, template_type: TemplateType, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    current = (
        db.query(Template)
        .filter(Template.supervisor_id == supervisor.id, Template.template_type == template_type)
        .first()
    )
    designs = [
        {
            "key": design.key,
            "label": design.label,
            "preview_image_url": f"/uploads/flyer_templates/{ensure_preview_rendered(design)}",
        }
        for design in get_designs(template_type)
    ]

    return templates.TemplateResponse(
        request,
        "template_gallery.html",
        {
            "template_type": template_type,
            "designs": designs,
            "current_design_key": current.design_key if current else None,
        },
    )


@router.post("/templates/{template_type}/select", response_class=HTMLResponse)
def template_select_submit(
    request: Request,
    template_type: TemplateType,
    design_key: str = Form(...),
    db: Session = Depends(get_db),
):
    """Handle the template_gallery.html "Use this design" form submission."""
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    select_template_design(db, supervisor, template_type, design_key)
    return RedirectResponse(url="/dashboard", status_code=303)


@router.get("/employees", response_class=HTMLResponse)
def employees_page(request: Request, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    employee_list = (
        db.query(Employee)
        .filter(Employee.supervisor_id == supervisor.id)
        .order_by(Employee.full_name)
        .all()
    )
    return templates.TemplateResponse(
        request,
        "employees.html",
        {"employees": employee_list, "error": request.query_params.get("error")},
    )


@router.get("/employees/add", response_class=HTMLResponse)
def add_employee_page(request: Request, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    return templates.TemplateResponse(
        request,
        "employee_form.html",
        {"employee": None, "action": "/employees/add", "error": None},
    )


@router.post("/employees/add", response_class=HTMLResponse)
def add_employee_submit(
    request: Request,
    full_name: str = Form(...),
    date_of_birth: date = Form(...),
    start_date: date = Form(...),
    photo: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Handle the employee_form.html submission for adding a new employee."""
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        create_employee(db, supervisor, full_name, date_of_birth, start_date, photo)
    except HTTPException as exc:
        return templates.TemplateResponse(
            request,
            "employee_form.html",
            {"employee": None, "action": "/employees/add", "error": exc.detail},
            status_code=exc.status_code,
        )

    return RedirectResponse(url="/employees", status_code=303)


@router.get("/employees/{employee_id}/edit", response_class=HTMLResponse)
def edit_employee_page(request: Request, employee_id: int, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        employee = get_owned_employee(db, supervisor, employee_id)
    except HTTPException:
        return RedirectResponse(url="/employees", status_code=303)

    return templates.TemplateResponse(
        request,
        "employee_form.html",
        {"employee": employee, "action": f"/employees/{employee_id}/edit", "error": None},
    )


@router.post("/employees/{employee_id}/edit", response_class=HTMLResponse)
def edit_employee_submit(
    request: Request,
    employee_id: int,
    full_name: str = Form(...),
    date_of_birth: date = Form(...),
    start_date: date = Form(...),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    """Handle the employee_form.html submission for editing an existing employee."""
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        employee = update_employee(db, supervisor, employee_id, full_name, date_of_birth, start_date, photo)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            return RedirectResponse(url="/employees", status_code=303)
        existing = get_owned_employee(db, supervisor, employee_id)
        return templates.TemplateResponse(
            request,
            "employee_form.html",
            {"employee": existing, "action": f"/employees/{employee_id}/edit", "error": exc.detail},
            status_code=exc.status_code,
        )

    return RedirectResponse(url="/employees", status_code=303)


@router.post("/employees/{employee_id}/delete")
def delete_employee_submit(request: Request, employee_id: int, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        delete_employee(db, supervisor, employee_id)
    except HTTPException:
        pass

    return RedirectResponse(url="/employees", status_code=303)


@router.post("/employees/{employee_id}/generate/{flyer_type}")
def generate_flyer_submit(
    request: Request, employee_id: int, flyer_type: TemplateType, db: Session = Depends(get_db)
):
    """Handle the "Generate Now" button on the employees list."""
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        employee = get_owned_employee(db, supervisor, employee_id)
    except HTTPException:
        return RedirectResponse(url="/employees", status_code=303)

    try:
        generate_and_email_flyer(db, supervisor, employee, flyer_type)
    except ValueError as exc:
        return RedirectResponse(url=f"/employees?error={quote(str(exc))}", status_code=303)

    return RedirectResponse(url="/flyers", status_code=303)


@router.get("/flyers", response_class=HTMLResponse)
def flyers_page(request: Request, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    flyer_list = (
        db.query(GeneratedFlyer)
        .filter(GeneratedFlyer.supervisor_id == supervisor.id)
        .order_by(GeneratedFlyer.generated_at.desc())
        .all()
    )
    return templates.TemplateResponse(request, "flyers.html", {"flyers": flyer_list})


@router.post("/flyers/{flyer_id}/delete")
def delete_flyer_submit(request: Request, flyer_id: int, db: Session = Depends(get_db)):
    supervisor = _current_supervisor_or_redirect(request, db)
    if isinstance(supervisor, RedirectResponse):
        return supervisor

    try:
        delete_generated_flyer(db, supervisor, flyer_id)
    except HTTPException:
        pass

    return RedirectResponse(url="/flyers", status_code=303)
