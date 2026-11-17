"""Version 1 router: mounts every v1 route module."""

from fastapi import APIRouter

from app.api.v1 import auth_dev, contracts, health

router = APIRouter()
router.include_router(health.router)
router.include_router(auth_dev.router)
router.include_router(contracts.router)
