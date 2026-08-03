"""
The entry point for the whole application. This is what uvicorn runs.

Phase 1 responsibilities:
- create the database tables if they don't exist yet
- wire up the routers (JSON API + HTML pages)
- serve the static/ folder (CSS/JS)

Phase 2 adds:
- the templates API router (choose a birthday/anniversary flyer design)
- pre-rendering the built-in design gallery to disk on startup
- a mount for uploads/ so template images can be displayed in the browser

Phase 3 adds:
- the employees API router (add/edit/delete/list, with photo upload)

Phase 4 adds:
- flyer generation (app/services/flyer_generator.py) and the manual
  "Generate Now" endpoints in the employees router

Phase 5 adds:
- the daily APScheduler job (app/services/scheduler.py) that checks
  every employee for a birthday/anniversary match and emails the
  supervisor a flyer automatically
"""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine
from app.routers import employees, supervisors, pages, templates
from app.services.scheduler import start_scheduler
from app.services.template_designs import ensure_all_designs_rendered

# Creates any tables defined in models.py that don't already exist in
# recognition.db. Safe to call every time the app starts.
Base.metadata.create_all(bind=engine)

# Renders each built-in flyer design to uploads/flyer_templates/ if it
# isn't already cached there, so the gallery has images ready to show.
ensure_all_designs_rendered()

# Starts the daily midnight birthday/anniversary check in the background.
start_scheduler()

app = FastAPI(title="Employee Recognition Automation")

app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(supervisors.router)
app.include_router(templates.router)
app.include_router(employees.router)
app.include_router(pages.router)
