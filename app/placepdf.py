"""The printed Place report: GET /place/report.pdf serves the file the printer container wrote.

The printer is a separate container that opens this node's own Place report in a browser with no token, prints it
and writes out/reports/place-report.pdf next to place-report.json (printed_at, pages, bytes, version, and on a failed
print failed_at and error). This module only reads those two files. A community node hands the PDF to anyone it
reaches (SHARE_LEVEL=open); a house has no such page, so the route says 404 before it looks at the disk, even
when a file is left in out/reports/ from an earlier role.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, PlainTextResponse

import placewords
import settings

router = APIRouter()

NOT_PRINTED = "This node has not printed its Place report yet."


def reports_dir() -> Path:
    """Looked up at each call, so a test (or a moved volume) can point PACK_OUT elsewhere."""
    return Path(os.getenv("PACK_OUT", "/app/out")) / "reports"


def pdf_path() -> Path:
    return reports_dir() / "place-report.pdf"


def status() -> dict:
    """The printer's JSON, {} when it is missing or unreadable."""
    try:
        doc = json.loads((reports_dir() / "place-report.json").read_text())
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def fresh(now: datetime | None = None, days: int = 8) -> bool:
    """The PDF is there and was printed within `days`, by the JSON's printed_at and not the file's mtime
    (a restored backup or a copy would reset that)."""
    if not pdf_path().is_file():
        return False
    try:
        printed = datetime.fromisoformat(str(status().get("printed_at", "")))
    except ValueError:
        return False
    if printed.tzinfo is None:
        return False
    return (now or datetime.now(timezone.utc)) - printed <= timedelta(days=days)


def version() -> str:
    """The first 14 digits of printed_at (2026-12-09T11:29:47... -> 20261209112947), "" when there is none.
    A new print is a new value, so a link carrying it as ?v= never meets an old copy in a browser."""
    return "".join(re.findall(r"\d", str(status().get("printed_at", ""))))[:14]


def filename(place: str, printed_at: str) -> str:
    """<place>-place-report-<date>.pdf: the date is the one printed_at itself carries, in the node's own time."""
    folded = unicodedata.normalize("NFKD", place or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-") or "place"
    return f"{slug}-place-report-{(printed_at or '')[:10]}.pdf"


@router.api_route("/place/report.pdf", methods=["GET", "HEAD"])
def report_pdf(request: Request):
    if placewords.is_house():
        return PlainTextResponse(NOT_PRINTED, status_code=404)
    path = pdf_path()
    if not path.is_file():
        return PlainTextResponse(NOT_PRINTED, status_code=404)
    place = settings.get("PLACE_NAME", "").strip() or os.getenv("NODE_NAME", "node")   # what /health calls `place`
    name = filename(place, str(status().get("printed_at", "")))
    # This print's own address (?v= its version) never changes, so a browser keeps it and the Telegram page's handover
    # opens the copy it just fetched; the plain address, or an old print's, is asked about every time.
    v = version()
    cache = "public, max-age=31536000, immutable" if v and request.query_params.get("v") == v else "no-cache"
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": cache})
