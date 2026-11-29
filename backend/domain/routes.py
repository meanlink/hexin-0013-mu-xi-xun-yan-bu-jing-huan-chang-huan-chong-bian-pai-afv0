from fastapi import APIRouter

from domain import cue_api, plan_api, show_api, timing_api, trial_api

router = APIRouter()
router.include_router(show_api.router)
router.include_router(cue_api.router)
router.include_router(timing_api.router)
router.include_router(plan_api.router)
router.include_router(trial_api.router)
