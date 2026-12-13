"""v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import audit, auth, health, models, providers, sessions, settings

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(models.router)
router.include_router(providers.router)
router.include_router(sessions.router)
router.include_router(audit.router)
router.include_router(settings.router)

__all__ = ["router"]
