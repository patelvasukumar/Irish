"""Cover letter endpoints (C2): write, edit, save to History."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.api.independent.schemas import CoverLetterRequest, SaveRequest, TailoredEdit
from backend.profile.dependent.profile_service import profile_resume_text
from backend.storage.dependent.store import COVER_LETTERS, POSTINGS, RESUMES, TAILORED, get_store
from backend.text_generation.dependent.cover_letter_writer import write_cover_letter
from backend.text_generation.independent.cover_letter_prompts import number_keys
from backend.text_recognition.independent.skill_extractor import extract_skills
from configuration.google_cloud_upload import upload_if_enabled
from configuration.local_save import safe_name, save_resume
from configuration.settings import settings

router = APIRouter(prefix="/cover-letters", tags=["Cover letters"])


def _get_or_404(collection: str, row_id: str, what: str) -> dict:
    row = get_store().get(collection, row_id)
    if not row:
        raise HTTPException(404, f"{what} not found")
    return row


def _source_text(body: CoverLetterRequest) -> tuple[str, str]:
    """
    The facts the letter may use: always the ORIGINAL resume (or the profile),
    never the tailored one, because an AI-tailored resume can contain invented
    numbers that would then be repeated in the letter.
    """
    resume_id = body.resume_id
    if body.tailored_id:
        tailored = _get_or_404(TAILORED, body.tailored_id, "tailored resume")
        if tailored.get("posting_id") != body.posting_id:
            raise HTTPException(400, "This tailored resume was written for a different job posting.")
        resume_id = tailored.get("resume_id")  # None = it was written from the profile
    if resume_id:
        return _get_or_404(RESUMES, resume_id, "resume")["text"], "resume"
    try:
        return profile_resume_text(), "profile"
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("", summary="Write a cover letter for a job posting (free AI model, offline fallback)")
async def create_cover_letter(body: CoverLetterRequest):
    posting = _get_or_404(POSTINGS, body.posting_id, "job posting")
    resume_text, based_on = _source_text(body)
    try:
        result = await run_in_threadpool(
            write_cover_letter, resume_text, posting["text"], body.tone, body.instructions, body.provider
        )
    except Exception as exc:  # noqa: BLE001 - LLM errors when fallback disabled
        raise HTTPException(502, str(exc)) from exc
    row = get_store().insert(COVER_LETTERS, {
        "posting_id": body.posting_id, "resume_id": body.resume_id, "tailored_id": body.tailored_id,
        "based_on": based_on, "company": posting.get("company"), "title": posting.get("title"),
        "tone": result["tone"], "instructions": body.instructions,
        "text": result["cover_letter"], "llm": result["llm"], "edited": False,
        "check_skills": result["check_skills"], "check_numbers": result["check_numbers"],
    })
    return {**row, "warning": result["warning"]}


@router.get("", summary="Cover letters, newest first (optionally for one posting)")
def list_cover_letters(posting_id: str | None = None):
    rows = get_store().all(COVER_LETTERS, where=(lambda r: r.get("posting_id") == posting_id) if posting_id else None)
    return [{k: v for k, v in r.items() if k != "text"} for r in rows]


@router.get("/{letter_id}")
def get_cover_letter(letter_id: str):
    return _get_or_404(COVER_LETTERS, letter_id, "cover letter")


@router.put("/{letter_id}", summary="Save the user's edits to a cover letter")
def edit_cover_letter(letter_id: str, body: TailoredEdit):
    letter = _get_or_404(COVER_LETTERS, letter_id, "cover letter")
    # Re-check after the user's edits, so a fixed line stops being flagged.
    skills = [s for s in letter.get("check_skills", []) if s in extract_skills(body.text)]
    found = number_keys(body.text)
    numbers = [n for n in letter.get("check_numbers", []) if n in found]
    return get_store().update(COVER_LETTERS, letter_id, {
        "text": body.text, "edited": True, "check_skills": skills, "check_numbers": numbers,
    })


@router.post("/{letter_id}/save", summary="Save as DOCX, PDF or TXT into history/<company>/")
def save_cover_letter(letter_id: str, body: SaveRequest):
    letter = _get_or_404(COVER_LETTERS, letter_id, "cover letter")
    company = body.company or letter.get("company") or "unknown_company"
    name = body.file_name or f"{safe_name(letter.get('title') or 'job')}_cover_letter"
    path = save_resume(company, name, letter["text"], body.format)
    rel = path.relative_to(settings.history_dir).as_posix()
    get_store().update(COVER_LETTERS, letter_id, {"saved_path": rel})
    return {"saved": rel, "download_url": f"{settings.api_prefix}/history/download?path={rel}",
            **upload_if_enabled(path)}


@router.delete("/{letter_id}")
def delete_cover_letter(letter_id: str):
    if not get_store().delete(COVER_LETTERS, letter_id):
        raise HTTPException(404, "cover letter not found")
    return {"deleted": letter_id}
