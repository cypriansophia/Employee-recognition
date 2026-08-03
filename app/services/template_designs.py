"""
The built-in flyer design gallery.

Each design wraps a real background image (see app/static/source_designs/)
with fixed placement zones already mapped out for the photo, name, and
(for anniversary) years-of-service number - so picking a design is all
a supervisor has to do.

The clean background is copied into uploads/flyer_templates/ the first
time it's needed (that copy is what the flyer generator pastes onto).
A second "preview" copy - the same image with zone outlines drawn on
top - is generated for the gallery page so supervisors can see where
things will land before choosing.
"""
import os
import shutil
from dataclasses import dataclass
from typing import Literal, Optional

from PIL import Image, ImageDraw, ImageFont

TemplateType = Literal["birthday", "anniversary"]

SOURCE_DIR = "app/static/source_designs"
TEMPLATE_DIR = "uploads/flyer_templates"


@dataclass(frozen=True)
class Zone:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Design:
    key: str
    template_type: TemplateType
    label: str
    source_filename: str
    image_width: int
    image_height: int
    photo_zone: Zone
    name_zone: Zone
    text_color: tuple  # color for the name text
    photo_shape: Literal["rectangle", "circle"] = "rectangle"
    years_zone: Optional[Zone] = None
    years_text_color: Optional[tuple] = None  # falls back to text_color if unset
    date_zone: Optional[Zone] = None  # where to draw the employee's date of birth
    date_text_color: Optional[tuple] = None  # falls back to text_color if unset

    @property
    def filename(self) -> str:
        """The clean background image - used as the actual base for generated flyers."""
        return f"{self.template_type}_{self.key}.png"

    @property
    def preview_filename(self) -> str:
        """The gallery preview - same background, plus zone outlines/labels."""
        return f"{self.template_type}_{self.key}_preview.png"


BIRTHDAY_DESIGNS = [
    Design(
        key="parklikeaboss",
        template_type="birthday",
        label="Park Like A Boss",
        source_filename="birthday_parklikeaboss.png",
        image_width=2025,
        image_height=2558,
        photo_zone=Zone(567, 571, 886, 886),
        photo_shape="circle",
        name_zone=Zone(496, 2050, 1028, 138),
        text_color=(20, 40, 80),
        # The small navy box in the top-right corner of the design.
        date_zone=Zone(1567, 183, 238, 278),
        date_text_color=(255, 255, 255),
    ),
]

ANNIVERSARY_DESIGNS = [
    Design(
        key="parklikeaboss",
        template_type="anniversary",
        label="Park Like A Boss",
        source_filename="anniversary_parklikeaboss.png",
        image_width=2025,
        image_height=2654,
        photo_zone=Zone(603, 1023, 814, 818),
        photo_shape="rectangle",
        name_zone=Zone(627, 1924, 758, 148),
        text_color=(20, 40, 80),
        years_zone=Zone(819, 383, 378, 246),
        years_text_color=(255, 255, 255),
    ),
]


def get_designs(template_type: TemplateType) -> list[Design]:
    return BIRTHDAY_DESIGNS if template_type == "birthday" else ANNIVERSARY_DESIGNS


def get_design(template_type: TemplateType, key: str) -> Optional[Design]:
    for design in get_designs(template_type):
        if design.key == key:
            return design
    return None


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _draw_zone_outline(draw: ImageDraw.ImageDraw, zone: Zone, shape: str, label: str) -> None:
    """Draw a bright outline + labeled chip over a zone, readable on any background."""
    outline_color = (255, 0, 120)
    box = [zone.x, zone.y, zone.x + zone.width, zone.y + zone.height]
    if shape == "circle":
        draw.ellipse(box, outline=outline_color, width=8)
    else:
        draw.rectangle(box, outline=outline_color, width=8)

    font = _load_font(36)
    cx, cy = zone.x + zone.width / 2, zone.y + zone.height / 2
    left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
    pad = 12
    chip = [
        cx - (right - left) / 2 - pad,
        cy - (bottom - top) / 2 - pad,
        cx + (right - left) / 2 + pad,
        cy + (bottom - top) / 2 + pad,
    ]
    draw.rectangle(chip, fill=(0, 0, 0))
    draw.text((cx, cy), label, fill=(255, 255, 255), font=font, anchor="mm")


def ensure_design_rendered(design: Design) -> str:
    """Copy this design's clean background into uploads/flyer_templates/ if not cached already."""
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    filepath = os.path.join(TEMPLATE_DIR, design.filename)
    if not os.path.exists(filepath):
        shutil.copyfile(os.path.join(SOURCE_DIR, design.source_filename), filepath)
    return design.filename


def ensure_preview_rendered(design: Design) -> str:
    """Render this design's gallery preview (with zone outlines) to disk if not cached already."""
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    filepath = os.path.join(TEMPLATE_DIR, design.preview_filename)
    if not os.path.exists(filepath):
        ensure_design_rendered(design)
        image = Image.open(os.path.join(TEMPLATE_DIR, design.filename)).convert("RGB")
        draw = ImageDraw.Draw(image)
        _draw_zone_outline(draw, design.photo_zone, design.photo_shape, "photo")
        _draw_zone_outline(draw, design.name_zone, "rectangle", "name")
        if design.years_zone:
            _draw_zone_outline(draw, design.years_zone, "rectangle", "years")
        if design.date_zone:
            _draw_zone_outline(draw, design.date_zone, "rectangle", "date")
        image.save(filepath)
    return design.preview_filename


def ensure_all_designs_rendered() -> None:
    for design in BIRTHDAY_DESIGNS + ANNIVERSARY_DESIGNS:
        ensure_design_rendered(design)
        ensure_preview_rendered(design)
