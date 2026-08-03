"""
JSON API routes for choosing a department's birthday/anniversary
flyer design from the built-in gallery (app/services/template_designs.py),
instead of uploading a custom image. Each design already has fixed
placement zones baked in, so "selecting" a design is all it takes to
create a usable Template row.

The core logic lives in `select_template_design()` so both this JSON
API and the HTML gallery page in routers/pages.py can share it.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_supervisor
from app.database import get_db
from app.models import Supervisor, Template
from app.schemas import TemplateOut
from app.services.template_designs import (
    TemplateType,
    ensure_design_rendered,
    ensure_preview_rendered,
    get_design,
    get_designs,
)

router = APIRouter(prefix="/api/templates", tags=["templates"])


class DesignChoice(BaseModel):
    design_key: str


def select_template_design(
    db: Session, supervisor: Supervisor, template_type: TemplateType, design_key: str
) -> Template:
    """
    Save a supervisor's choice of built-in design as their department's
    template for this type. If they already have one, it's replaced in
    place (same row, same unique-per-type guarantee as before).
    """
    design = get_design(template_type, design_key)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown {template_type} design '{design_key}'",
        )

    filename = ensure_design_rendered(design)

    template = (
        db.query(Template)
        .filter(Template.supervisor_id == supervisor.id, Template.template_type == template_type)
        .first()
    )
    if not template:
        template = Template(supervisor_id=supervisor.id, template_type=template_type)
        db.add(template)

    template.design_key = design.key
    template.image_filename = filename
    template.image_width, template.image_height = design.image_width, design.image_height
    template.photo_shape = design.photo_shape
    template.photo_x, template.photo_y = design.photo_zone.x, design.photo_zone.y
    template.photo_width, template.photo_height = design.photo_zone.width, design.photo_zone.height
    template.name_x, template.name_y = design.name_zone.x, design.name_zone.y
    template.name_width, template.name_height = design.name_zone.width, design.name_zone.height
    if design.years_zone:
        template.years_x, template.years_y = design.years_zone.x, design.years_zone.y
        template.years_width, template.years_height = design.years_zone.width, design.years_zone.height
    else:
        template.years_x = template.years_y = None
        template.years_width = template.years_height = None

    if design.date_zone:
        template.date_x, template.date_y = design.date_zone.x, design.date_zone.y
        template.date_width, template.date_height = design.date_zone.width, design.date_zone.height
    else:
        template.date_x = template.date_y = None
        template.date_width = template.date_height = None

    db.commit()
    db.refresh(template)
    return template


@router.get("/{template_type}/designs")
def list_designs(template_type: TemplateType):
    """List the built-in gallery designs available for this flyer type."""
    designs = []
    for design in get_designs(template_type):
        preview_filename = ensure_preview_rendered(design)
        designs.append(
            {
                "key": design.key,
                "label": design.label,
                "preview_image_url": f"/uploads/flyer_templates/{preview_filename}",
            }
        )
    return designs


@router.post("/{template_type}/select", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def select_template(
    template_type: TemplateType,
    choice: DesignChoice,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    """Choose one of the built-in gallery designs as this department's template."""
    return select_template_design(db, supervisor, template_type, choice.design_key)


@router.get("/{template_type}", response_model=TemplateOut)
def get_template(
    template_type: TemplateType,
    db: Session = Depends(get_db),
    supervisor: Supervisor = Depends(get_current_supervisor),
):
    """Fetch this department's current birthday/anniversary template, if any."""
    template = (
        db.query(Template)
        .filter(Template.supervisor_id == supervisor.id, Template.template_type == template_type)
        .first()
    )
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No {template_type} template selected yet",
        )
    return template
