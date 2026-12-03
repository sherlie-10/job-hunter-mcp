"""CV tracks: each track = one CV + the job titles / skills / summary that go with it."""
from __future__ import annotations
from .models import Job


def get_tracks(cfg: dict) -> list[dict]:
    if cfg.get("tracks"):
        return cfg["tracks"]
    p = cfg["profile"]   # backwards compatible single-CV setup
    return [{"name": "default", "cv_path": p.get("cv_path", ""),
             "titles": cfg["search"].get("target_titles", []),
             "skills": p.get("skills", []), "summary": p.get("summary", "")}]


def classify(job: Job, cfg: dict) -> dict | None:
    """Pick the track whose title keyword matches the job title (longest keyword wins)."""
    title = job.title.lower()
    best, best_len = None, 0
    for tr in get_tracks(cfg):
        for kw in tr.get("titles", []):
            k = kw.lower()
            if k in title and len(k) > best_len:
                best, best_len = tr, len(k)
    return best


def track_by_name(cfg: dict, name: str | None) -> dict:
    tracks = get_tracks(cfg)
    for t in tracks:
        if name and t["name"] == name:
            return t
    return tracks[0]
