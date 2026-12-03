"""Write the short email to HR / TA. LLM if available, template otherwise."""
from __future__ import annotations
import os
from .models import Job


def template_email(job: Job, cfg: dict, track: dict, matched: list[str] | None = None,
                   recruiter_name: str | None = None) -> tuple[str, str]:
    p = cfg["profile"]
    greet = f"Hi {recruiter_name}," if recruiter_name else "Hello Hiring Team,"
    skills = ", ".join((matched or track.get("skills", []))[:5])
    links = " | ".join(p.get("links", []))
    subject = f"Application: {job.title}, {p['name']}"
    body = (
        f"{greet}\n\n"
        f"I'm writing to apply for the {job.title} role at {job.company.title()}. "
        f"{' '.join(track.get('summary', '').split())}\n\n"
        f"The role lines up with my experience in {skills}. "
        f"My CV is attached, and I'd welcome a chance to talk.\n\n"
        f"Thank you for your time.\n\n"
        f"Best regards,\n{p['name']}\n{p.get('phone', '')}\n{p.get('email', '')}\n{links}\n"
    )
    return subject, body


def llm_email(job: Job, cfg: dict, cv_text: str, recruiter_name: str | None) -> tuple[str, str] | None:
    if not os.environ.get("ANTHROPIC_API_KEY") or not cfg.get("llm", {}).get("use_for_drafting") or not cv_text:
        return None
    try:
        import anthropic
        p = cfg["profile"]
        prompt = (
            "Write a concise, genuine application email (90-130 words, no hype, no placeholders) "
            "from an entry-level candidate to a recruiter. First line of output is the subject "
            "prefixed 'Subject: '. Mention 2 specific CV points relevant to the job. CV attached. "
            f"Greet {recruiter_name or 'the Hiring Team'}. Sign as {p['name']}, {p.get('phone','')}, {p.get('email','')}.\n\n"
            f"CV:\n{cv_text[:5000]}\n\nJOB: {job.title} at {job.company}\n{job.description[:4000]}"
        )
        msg = anthropic.Anthropic().messages.create(
            model=cfg["llm"]["model"], max_tokens=600, messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        first, _, rest = text.partition("\n")
        if first.lower().startswith("subject:"):
            return first.split(":", 1)[1].strip(), rest.strip() + "\n"
    except Exception:
        pass
    return None


def draft_email(job: Job, cfg: dict, track: dict, cv_text: str = "", matched: list[str] | None = None,
                recruiter_name: str | None = None) -> tuple[str, str]:
    return llm_email(job, cfg, cv_text, recruiter_name) or template_email(job, cfg, track, matched, recruiter_name)
