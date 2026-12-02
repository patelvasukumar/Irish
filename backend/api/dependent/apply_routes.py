"""
C9 - Apply agent: Tailor step 5 "Open job portal to apply".

The app starts a session, then polls GET /apply-agent/{id} and answers what
the agent asks: missing answers, "is this section correct?", "submit?".
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.api.independent.schemas import (
    AgentAnswers,
    AgentReview,
    AgentSubmit,
    SavedAnswerUpdate,
    StartApplyAgent,
)
from backend.applications.independent.application_rules import ApplicationError
from backend.apply_agent.dependent import agent_service as svc

router = APIRouter(tags=["Apply agent"])


def _call(fn, *args):
    try:
        return fn(*args)
    except ApplicationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/apply-agent/status", summary="Is the apply agent ready on this computer (Playwright installed)?")
def agent_status():
    return svc.status()


@router.post("/applications/{app_id}/apply-agent",
             summary="Open the job portal and start filling the application (asks before it submits)")
def start_agent(app_id: str, body: StartApplyAgent | None = None):
    return _call(svc.start, app_id, body.credential_id if body else None)


@router.get("/applications/{app_id}/apply-agent", summary="The latest apply session of this application (or null)")
def latest_agent(app_id: str):
    return svc.latest_for_application(app_id)


@router.get("/apply-agent/{session_id}", summary="What the apply agent is doing, and what it is asking")
def get_agent(session_id: str):
    return _call(svc.get, session_id)


@router.post("/apply-agent/{session_id}/answers", summary="Answer the questions Irish could not fill by itself")
def send_answers(session_id: str, body: AgentAnswers):
    return _call(svc.command, session_id, "answers", body.model_dump())


@router.post("/apply-agent/{session_id}/review", summary="'All correct, continue' (with your changes) or stop")
def send_review(session_id: str, body: AgentReview):
    return _call(svc.command, session_id, "review", body.model_dump())


@router.post("/apply-agent/{session_id}/submit", summary="Your permission to submit (approve=false: do not submit)")
def send_submit(session_id: str, body: AgentSubmit):
    return _call(svc.command, session_id, "submit", body.model_dump())


@router.post("/apply-agent/{session_id}/continue", summary="You finished the step in the browser (CAPTCHA, sign-in)")
def send_continue(session_id: str):
    return _call(svc.command, session_id, "continue")


@router.post("/apply-agent/{session_id}/stop", summary="Stop the agent (the browser window stays open)")
def send_stop(session_id: str):
    return _call(svc.command, session_id, "stop")


@router.post("/apply-agent/{session_id}/close", summary="Close the agent's browser window")
def send_close(session_id: str):
    return _call(svc.command, session_id, "close")


# ---- Saved answers ------------------------------------------------------------------
@router.get("/apply-answers", summary="Answers the apply agent reuses on the next application")
def list_saved_answers():
    return svc.list_answers()


@router.put("/apply-answers/{answer_id}")
def update_saved_answer(answer_id: str, body: SavedAnswerUpdate):
    row = svc.update_answer(answer_id, body.answer.strip())
    if not row:
        raise HTTPException(404, "saved answer not found")
    return row


@router.delete("/apply-answers/{answer_id}")
def delete_saved_answer(answer_id: str):
    if not svc.delete_answer(answer_id):
        raise HTTPException(404, "saved answer not found")
    return {"deleted": answer_id}
