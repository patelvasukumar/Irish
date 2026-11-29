"""Follow-up reminders (C7) and the follow-up email (C2)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.api.independent.schemas import FollowUpEdit, FollowUpMute, FollowUpRequest
from backend.job_tracker.dependent import followup_service as svc

router = APIRouter(prefix="/tracker", tags=["Follow-up reminders"])


def _call(fn, *args):
    try:
        return fn(*args)
    except svc.FollowUpError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/follow-ups", summary="Applications that need a follow-up now, waiting longest first")
def due_follow_ups():
    return svc.due()


@router.post("/jobs/{job_id}/follow-up/draft", summary="Write a follow-up email (free AI model, offline fallback)")
async def write_follow_up(job_id: str, body: FollowUpRequest):
    try:
        return await run_in_threadpool(svc.write_draft, job_id, body.instructions, body.provider)
    except svc.FollowUpError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - LLM errors when fallback disabled
        raise HTTPException(502, str(exc)) from exc


@router.put("/jobs/{job_id}/follow-up/draft", summary="Save the user's edits to the follow-up email")
def edit_follow_up(job_id: str, body: FollowUpEdit):
    return _call(svc.save_draft, job_id, body.subject, body.body)


@router.post("/jobs/{job_id}/follow-up/sent", summary="I sent the follow-up: record it and restart the reminder clock")
def follow_up_sent(job_id: str):
    return _call(svc.mark_sent, job_id)


@router.put("/jobs/{job_id}/follow-up/mute", summary="Stop (or restart) follow-up reminders for this job")
def mute_follow_up(job_id: str, body: FollowUpMute):
    return _call(svc.set_muted, job_id, body.muted)
