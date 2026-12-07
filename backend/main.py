"""
Irish - AI-Powered Resume Tailoring and Job Application Agent.

Run from the Irish/ folder:
    uvicorn backend.main:app --reload
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.api.dependent.application_routes import router as application_router
from backend.api.dependent.apply_routes import router as apply_router
from backend.api.dependent.cover_letter_routes import router as cover_letter_router
from backend.api.dependent.followup_routes import router as followup_router
from backend.api.dependent.other_routes import cred_router, graph_router, profile_router, system_router
from backend.api.dependent.resume_routes import router as resume_router
from backend.api.dependent.semantic_routes import router as semantic_router
from backend.api.dependent.tracker_routes import router as tracker_router
from backend.apply_agent.dependent import agent_service
from backend.job_tracker.dependent.mailbox import auto_check_loop
from backend.semantic_match.dependent import semantic_service
from backend.text_recognition.dependent.posting_reader import DEMO_SITE_DIR
from configuration.settings import ROOT_DIR, settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # C7: the job tracker agent checks the allowed mailbox on a schedule (if set up in .env).
    task = asyncio.create_task(auto_check_loop())
    # Semantic match: load the embedding model in the background, so the first
    # upload does not wait for it (and a missing model is known early).
    warm = asyncio.create_task(asyncio.to_thread(semantic_service.warm_up))
    yield
    warm.cancel()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    # C9: close any browser window the apply agent still has open.
    await asyncio.to_thread(agent_service.shutdown)


app = FastAPI(
    title="Irish API",
    version="0.1.0",
    description="AI-Powered Resume Tailoring and Job Application Agent",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (
    system_router, resume_router, semantic_router, cover_letter_router, application_router, apply_router,
    tracker_router, followup_router, cred_router, profile_router, graph_router,
):
    app.include_router(r, prefix=settings.api_prefix)


# Demo test website (made-up company) for the C8 sign-in / C9 apply demo:
# http://127.0.0.1:8000/demo-site/  - test account in README -> "Demo test website".
app.mount("/demo-site", StaticFiles(directory=DEMO_SITE_DIR, html=True), name="demo-site")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/logo.png", include_in_schema=False)
def logo():
    return FileResponse(ROOT_DIR / "assets" / "logo.png")
