"""API router exports."""

from app.api.budget import router as budget_router
from app.api.guests import router as guests_router
from app.api.seating import router as seating_router
from app.api.tasks import router as tasks_router
from app.api.vendors import router as vendors_router
from app.api.weddings import router as weddings_router

__all__ = [
    "budget_router",
    "guests_router",
    "seating_router",
    "tasks_router",
    "vendors_router",
    "weddings_router",
]
