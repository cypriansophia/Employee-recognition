"""
Pillow logic for generating a finished flyer: paste an employee's
photo and draw their name (and, for anniversaries, years of service)
onto their department's chosen flyer template.

This is called both by the manual "Generate Now" button/endpoint
(routers/employees.py, routers/pages.py) and, in Phase 5, by the
daily scheduler.
"""
import os
import uuid
from datetime import date
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps
from sqlalchemy.orm import Session

from app.models import Employee, GeneratedFlyer, Supervisor, Template
from app.services.template_designs import TEMPLATE_DIR, TemplateType, get_design

# Shared with routers/employees.py, which imports this constant from
# here (services never import from routers, to avoid an import cycle).
PHOTO_DIR = "uploads/employee_photos"
GENERATED_DIR = "uploads/generated_flyers"


def calculate_years_of_service(start_date: date, as_of: Optional[date] = None) -> int:
    """How many full years have passed since start_date, as of `as_of` (default: today)."""
    as_of = as_of or date.today()
    years = as_of.year - start_date.year
    if (as_of.month, as_of.day) < (start_date.month, start_date.day):
        years -= 1
    return max(years, 0)


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _fit_font_to_box(
    draw: ImageDraw.ImageDraw, text: str, box_width: int, box_height: int, max_size: int = 140
) -> ImageFont.FreeTypeFont:
    """Pick the largest font size (up to max_size) that keeps `text` inside the box, with some padding."""
    size = max(min(max_size, int(box_height * 0.7)), 10)
    while size > 10:
        font = _load_font(size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        if (right - left) <= box_width - 20:
            return font
        size -= 2
    return _load_font(10)


def _paste_photo(base: Image.Image, fitted_photo: Image.Image, x: int, y: int, shape: str) -> None:
    """Paste a photo already sized to fit its zone - masked to a circle if the zone calls for it."""
    if shape == "circle":
        mask = Image.new("L", fitted_photo.size, 0)
        ImageDraw.Draw(mask).ellipse([0, 0, fitted_photo.width, fitted_photo.height], fill=255)
        base.paste(fitted_photo, (x, y), mask)
    else:
        base.paste(fitted_photo, (x, y))


def generate_flyer(
    db: Session,
    supervisor: Supervisor,
    employee: Employee,
    flyer_type: TemplateType,
    as_of: Optional[date] = None,
) -> GeneratedFlyer:
    """
    Build a flyer for one employee and save both the image (to
    uploads/generated_flyers/) and a GeneratedFlyer DB row. Raises
    ValueError if the department hasn't picked a template of this
    type yet.
    """
    template = (
        db.query(Template)
        .filter(Template.supervisor_id == supervisor.id, Template.template_type == flyer_type)
        .first()
    )
    if not template:
        raise ValueError(f"No {flyer_type} template selected for this department yet")

    as_of = as_of or date.today()

    base = Image.open(os.path.join(TEMPLATE_DIR, template.image_filename)).convert("RGB")
    photo = Image.open(os.path.join(PHOTO_DIR, employee.photo_filename)).convert("RGB")

    fitted_photo = ImageOps.fit(
        photo, (template.photo_width, template.photo_height), centering=(0.5, 0.5)
    )
    _paste_photo(base, fitted_photo, template.photo_x, template.photo_y, template.photo_shape)

    draw = ImageDraw.Draw(base)
    design = get_design(flyer_type, template.design_key)
    name_color = design.text_color if design else (0, 0, 0)
    years_color = (design.years_text_color or design.text_color) if design else (0, 0, 0)
    date_color = (design.date_text_color or design.text_color) if design else (0, 0, 0)

    name_font = _fit_font_to_box(draw, employee.full_name, template.name_width, template.name_height)
    draw.text(
        (template.name_x + template.name_width / 2, template.name_y + template.name_height / 2),
        employee.full_name,
        fill=name_color,
        font=name_font,
        anchor="mm",
    )

    years = None
    if flyer_type == "anniversary":
        years = calculate_years_of_service(employee.start_date, as_of)
        years_text = f"{years} Year{'s' if years != 1 else ''}"
        years_font = _fit_font_to_box(draw, years_text, template.years_width, template.years_height)
        draw.text(
            (template.years_x + template.years_width / 2, template.years_y + template.years_height / 2),
            years_text,
            fill=years_color,
            font=years_font,
            anchor="mm",
        )

    if template.date_width:
        date_text = employee.date_of_birth.strftime("%B %d")
        date_font = _fit_font_to_box(draw, date_text, template.date_width, template.date_height)
        draw.text(
            (template.date_x + template.date_width / 2, template.date_y + template.date_height / 2),
            date_text,
            fill=date_color,
            font=date_font,
            anchor="mm",
        )

    os.makedirs(GENERATED_DIR, exist_ok=True)
    filename = f"{flyer_type}_{employee.id}_{uuid.uuid4().hex}.png"
    base.save(os.path.join(GENERATED_DIR, filename))

    flyer = GeneratedFlyer(
        supervisor_id=supervisor.id,
        employee_id=employee.id,
        flyer_type=flyer_type,
        years=years,
        image_filename=filename,
    )
    db.add(flyer)
    db.commit()
    db.refresh(flyer)
    return flyer
