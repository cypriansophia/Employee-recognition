"""
SQLAlchemy models - these classes define the tables in our database.

Phase 1 added Supervisor (for auth). Phase 2 added Template (the
birthday/anniversary flyer templates + their placement zones). Phase 3
added Employee (the people the flyers get generated for). Phase 4 adds
GeneratedFlyer (a record of each finished flyer).
"""
from sqlalchemy import Column, Date, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database import Base


class Supervisor(Base):
    __tablename__ = "supervisors"

    id = Column(Integer, primary_key=True, index=True)
    department_name = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Template(Base):
    """
    A department's birthday or anniversary flyer template: a
    background design picked from the built-in gallery (see
    app/services/template_designs.py), plus the placement zones
    (boxes) that tell the flyer generator (Phase 4) where to paste the
    employee's photo, name, and - for anniversary flyers -
    years-of-service number.

    Each supervisor can have at most one row per template_type
    ("birthday" or "anniversary"); picking a new design replaces it.
    """
    __tablename__ = "templates"
    __table_args__ = (
        UniqueConstraint("supervisor_id", "template_type", name="uq_one_template_per_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    supervisor_id = Column(Integer, ForeignKey("supervisors.id"), nullable=False)
    template_type = Column(String, nullable=False)  # "birthday" or "anniversary"

    # Which built-in gallery design this department chose, e.g. "parklikeaboss".
    design_key = Column(String, nullable=False)
    image_filename = Column(String, nullable=False)
    image_width = Column(Integer, nullable=False)
    image_height = Column(Integer, nullable=False)

    # "rectangle" or "circle" - how the employee's photo gets cropped/masked.
    photo_shape = Column(String, nullable=False, default="rectangle")

    # Box where the employee's photo gets pasted.
    photo_x = Column(Integer, nullable=False)
    photo_y = Column(Integer, nullable=False)
    photo_width = Column(Integer, nullable=False)
    photo_height = Column(Integer, nullable=False)

    # Box where the employee's name gets drawn.
    name_x = Column(Integer, nullable=False)
    name_y = Column(Integer, nullable=False)
    name_width = Column(Integer, nullable=False)
    name_height = Column(Integer, nullable=False)

    # Box where "X years" gets drawn. Only set for anniversary templates.
    years_x = Column(Integer, nullable=True)
    years_y = Column(Integer, nullable=True)
    years_width = Column(Integer, nullable=True)
    years_height = Column(Integer, nullable=True)

    # Box where the employee's date of birth gets drawn. Only set for
    # templates whose design defines a date_zone (currently birthday).
    date_x = Column(Integer, nullable=True)
    date_y = Column(Integer, nullable=True)
    date_width = Column(Integer, nullable=True)
    date_height = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    supervisor = relationship("Supervisor")


class Employee(Base):
    """
    A single employee belonging to one supervisor's department. Holds
    the raw material the flyer generator (Phase 4) needs: a photo,
    name, birth date (for birthday flyers), and start date (for
    anniversary flyers - years worked is calculated from this).
    """
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    supervisor_id = Column(Integer, ForeignKey("supervisors.id"), nullable=False)

    full_name = Column(String, nullable=False)
    photo_filename = Column(String, nullable=False)
    date_of_birth = Column(Date, nullable=False)
    start_date = Column(Date, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    supervisor = relationship("Supervisor")
    generated_flyers = relationship("GeneratedFlyer", back_populates="employee")


class GeneratedFlyer(Base):
    """
    A record of one finished flyer: an employee's photo, name, and
    (for anniversaries) years-of-service number, pasted onto their
    department's template. `years` is stored so the dashboard can
    display it without recalculating - it reflects the value at the
    moment this flyer was generated.
    """
    __tablename__ = "generated_flyers"

    id = Column(Integer, primary_key=True, index=True)
    supervisor_id = Column(Integer, ForeignKey("supervisors.id"), nullable=False)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)

    flyer_type = Column(String, nullable=False)  # "birthday" or "anniversary"
    years = Column(Integer, nullable=True)  # anniversary flyers only
    image_filename = Column(String, nullable=False)

    generated_at = Column(DateTime(timezone=True), server_default=func.now())

    supervisor = relationship("Supervisor")
    employee = relationship("Employee", back_populates="generated_flyers")
