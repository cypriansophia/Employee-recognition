"""
The daily automation: once a day at midnight, check every employee
across every department, and for anyone whose birthday or work
anniversary is today, generate a flyer and email it to their
supervisor. If multiple people share a day, each gets their own flyer
and email.

`generate_and_email_flyer()` is also used by the manual "Generate Now"
button (routers/employees.py, routers/pages.py) so testing the email
flow doesn't require waiting for midnight or a real birthday.
"""
import logging
from datetime import date
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Employee, GeneratedFlyer, Supervisor
from app.services.emailer import is_email_configured, send_flyer_email
from app.services.flyer_generator import generate_flyer
from app.services.template_designs import TemplateType

logger = logging.getLogger(__name__)


def generate_and_email_flyer(
    db: Session,
    supervisor: Supervisor,
    employee: Employee,
    flyer_type: TemplateType,
    as_of: Optional[date] = None,
) -> GeneratedFlyer:
    """
    Generate a flyer and email it to the supervisor. Raises ValueError
    (from generate_flyer) if the department hasn't picked a template
    of this type yet. Email failures are logged but don't raise - the
    flyer is still generated and saved either way.
    """
    flyer = generate_flyer(db, supervisor, employee, flyer_type, as_of=as_of)

    if is_email_configured():
        try:
            send_flyer_email(supervisor, employee, flyer)
        except Exception:
            logger.exception(
                "Failed to email %s flyer for %s to %s", flyer_type, employee.full_name, supervisor.email
            )
    else:
        logger.warning(
            "Email not configured - generated %s flyer for %s but did not send it", flyer_type, employee.full_name
        )

    return flyer


def run_daily_check(as_of: Optional[date] = None) -> None:
    """Generate + email a flyer for every employee whose birthday/anniversary is today."""
    today = as_of or date.today()
    db = SessionLocal()
    try:
        for employee in db.query(Employee).all():
            supervisor = db.query(Supervisor).filter(Supervisor.id == employee.supervisor_id).first()
            if not supervisor:
                continue

            matches = []
            if (employee.date_of_birth.month, employee.date_of_birth.day) == (today.month, today.day):
                matches.append("birthday")
            if (employee.start_date.month, employee.start_date.day) == (today.month, today.day):
                matches.append("anniversary")

            for flyer_type in matches:
                try:
                    generate_and_email_flyer(db, supervisor, employee, flyer_type, as_of=today)
                except ValueError as exc:
                    logger.warning("Skipping %s flyer for %s: %s", flyer_type, employee.full_name, exc)
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler:
    """Start the background job that runs run_daily_check() every day at midnight."""
    scheduler = BackgroundScheduler()
    scheduler.add_job(run_daily_check, "cron", hour=0, minute=0, id="daily_birthday_anniversary_check")
    scheduler.start()
    return scheduler
