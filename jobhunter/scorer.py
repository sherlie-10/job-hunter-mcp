"""Fit scoring: LLM when an API key exists, keyword overlap otherwise."""
from __future__ import annotations
import json
import os
import re
from .models import Job
from .tracks import get_tracks


def keyword_score(job: Job, cfg: dict, track: dict | None = None) -> dict:
    text = f"{job.title}\n{job.description}".lower()
    if track:
        skills = [s.lower() for s in track.get("skills", [])]
    else:
        skills = sorted({s.lower() for t in get_tracks(cfg) for s in t.get("skills", [])})
    matched = [s for s in skills if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", text)]
    gaps = [s for s in skills if s not in matched][:5]
    title_hit = track is not None
    score = round(40 * title_hit + 60 * min(len(matched), 8) / 8)
    return {"score": score, "matched": matched, "gaps": gaps, "method": "keyword",
            "reason": f"track={track['name'] if track else 'none'}, {len(matched)} of your skills appear in the JD"}


def llm_score(job: Job, cfg: dict, cv_text: str) -> dict | None:
    if not os.environ.get("ANTHROPIC_API_KEY") or not cfg.get("llm", {}).get("use_for_scoring") or not cv_text:
        return None
    try:
        import anthropic
        prompt = (
            "You screen jobs for an entry-level candidate. Compare the CV to the job. "
            'Reply with ONLY JSON: {"score": 0-100, "matched": [str], "gaps": [str], "reason": str}.\n\n'
            f"CV:\n{cv_text[:6000]}\n\nJOB: {job.title} at {job.company} ({job.location})\n{job.description[:6000]}"
        )
        msg = anthropic.Anthropic().messages.create(
            model=cfg["llm"]["model"], max_tokens=500, messages=[{"role": "user", "content": prompt}])
        raw = "".join(b.text for b in msg.content if b.type == "text")
        data = json.loads(re.sub(r"```(?:json)?", "", raw).strip())
        data["score"] = int(data["score"])
        data["method"] = "llm"
        return data
    except Exception:
        return None


def score_job(job: Job, cfg: dict, cv_text: str = "", track: dict | None = None) -> dict:
    return llm_score(job, cfg, cv_text) or keyword_score(job, cfg, track)
