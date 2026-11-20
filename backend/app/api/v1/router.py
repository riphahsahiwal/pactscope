"""Version 1 router: mounts every v1 route module."""

from fastapi import APIRouter

from app.api.v1 import (
    analysis,
    auth_dev,
    clauses,
    contracts,
    documents,
    health,
    retrieval,
    segmentation_quality,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(auth_dev.router)
router.include_router(contracts.router)
router.include_router(documents.router)
router.include_router(clauses.router)
router.include_router(segmentation_quality.router)
router.include_router(retrieval.router)
router.include_router(analysis.router)
