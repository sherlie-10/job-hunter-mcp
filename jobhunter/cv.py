from __future__ import annotations
from .config import resolve


def read_cv_text(cv_path: str) -> str:
    path = resolve(cv_path) if cv_path else None
    if not path or not path.exists():
        return ""
    try:
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
    except Exception:
        return ""
