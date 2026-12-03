"""CLI: python -m jobhunter.poll [once|loop|check] [--dry-run]"""
from __future__ import annotations
import argparse
import time
import httpx
from .config import load_config
from .fetchers import URLS, fetch_board
from .pipeline import run_once


def check(cfg: dict) -> None:
    with httpx.Client(timeout=20) as c:
        for source, tokens in (cfg.get("boards") or {}).items():
            for t in tokens or []:
                try:
                    print(f"OK   {source}/{t}: {len(fetch_board(c, source, t))} open jobs")
                except Exception as e:
                    print(f"FAIL {source}/{t}: {e}  (check the slug in the careers URL)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", default="once", choices=["once", "loop", "check"])
    ap.add_argument("--dry-run", action="store_true", help="no DB writes, no Gmail drafts")
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = load_config(a.config)
    if a.mode == "check":
        return check(cfg)
    while True:
        r = run_once(cfg, dry_run=a.dry_run)
        print(f"[{time.strftime('%H:%M:%S')}] fetched={r['fetched']} matches={len(r['matches'])} errors={len(r['errors'])}")
        for e in r["errors"]:
            print("  !", e)
        if a.mode == "once":
            break
        time.sleep(cfg["poll"]["interval_minutes"] * 60)


if __name__ == "__main__":
    main()
