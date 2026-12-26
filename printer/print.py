"""The printer: opens this node's own Place report the way a stranger would, and prints it to a PDF the app serves.

It carries no token and shares no network with the app beyond the compose one, so the page it prints is the page any
reader of a community node gets. Before it saves anything it reads the page's text for words about a house; a hit
refuses the print and leaves yesterday's PDF where it was. Every outcome, good or bad, goes into place-report.json,
which is what the app reads to say when the node last printed."""
import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

# Words that mean the page is speaking about a home. Whole words, any case, an optional plural s: an OSM name such as
# "Rumah Makan Padang" or "Guest House Bingin" does not match, "the households here" does.
PHRASES = ("this house", "the house", "your house", "household", "indoor", "rumah ini", "rumah tangga", "dalam ruangan")
_PATTERNS = [(p, re.compile(r"\b" + re.escape(p) + r"s?\b", re.I)) for p in PHRASES]


def guard(text):
    for phrase, pat in _PATTERNS:
        m = pat.search(text)
        if m:
            start = max(text.rfind(c, 0, m.start()) for c in ".!?\n") + 1
            ends = [i for i in (text.find(c, m.end()) for c in ".!?\n") if i >= 0]
            sentence = text[start:(min(ends) + 1 if ends else len(text))].strip()
            return phrase, sentence[:200]
    return None


def next_run(now, at):
    """The next local HH:MM strictly after now. A blank or malformed value prints at 06:00 instead of stopping the loop."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", (at or "").strip())
    h, mi = (int(m.group(1)), int(m.group(2))) if m else (6, 0)
    if h > 23 or mi > 59:
        h, mi = 6, 0
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)


RETRY_EVERY = timedelta(minutes=5)
RETRIES = 3


def retry_at(outcome, retries, now):
    """When to try again after an attempt, or None. Only a plain failure is retried (the app may still be starting), at most
    RETRIES times, five minutes apart; a refusal by the guard or a node that may not print would come out the same again."""
    return now + RETRY_EVERY if outcome == "failed" and retries < RETRIES else None


def eligible(health, settings):
    """None when this node may print, otherwise why not, in a plain sentence."""
    kind = str((health or {}).get("kind", "")).lower()
    if kind not in ("community", "district"):
        return f"This node is kind '{kind or 'unknown'}'; only community and district nodes print the report."
    level = next((r.get("value") for r in (settings or {}).get("runtime", []) if r.get("key") == "SHARE_LEVEL"), None)
    if level != "open":
        return f"Sharing is '{level or 'unknown'}'; the report prints only when SHARE_LEVEL is open."
    return None


def readable(text):
    """The page's text, or an error when there is none: a guard that read nothing has checked nothing."""
    if not (text or "").strip():
        raise RuntimeError("Blocked: the page text could not be read, so it was not checked.")
    return text


def swap(tmp, pdf, prev):
    """Today's file replaces yesterday's in one step, and yesterday's stays as .prev."""
    if pdf.exists():
        shutil.copyfile(pdf, prev)
    os.replace(tmp, pdf)


def record(meta, now, ok=None, error=None):
    try:
        cur = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    if ok is not None:
        cur.update(printed_at=now.isoformat(), pages=ok["pages"], bytes=ok["bytes"], version=ok["version"])
        cur.pop("failed_at", None)
        cur.pop("error", None)
    elif error is not None:
        cur.update(failed_at=now.isoformat(), error=error)
    tmp = meta.with_name(meta.name + ".tmp")
    tmp.write_text(json.dumps(cur, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, meta)
    return cur


def _get(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


async def print_once(base, out):
    import websockets  # only the driver needs it; the pure parts above import without it
    port = 9222
    prof = tempfile.mkdtemp(prefix="print-")
    # Software WebGL because the container has no GPU; --no-sandbox because it runs as root inside a container of its own.
    proc = subprocess.Popen(["chromium", "--headless=new", "--no-sandbox", "--disable-gpu-sandbox", "--use-angle=swiftshader",
                             "--enable-unsafe-swiftshader", "--disable-dev-shm-usage", "--hide-scrollbars", "--window-size=1440,900",
                             f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(60):
            try:
                ws_url = next(t["webSocketDebuggerUrl"] for t in _get(f"http://127.0.0.1:{port}/json/list") if t.get("type") == "page")
                break
            except Exception:
                await asyncio.sleep(0.5)
        if not ws_url:
            raise RuntimeError("Chromium did not start.")
        async with websockets.connect(ws_url, max_size=None) as ws:
            n = 0

            async def cdp(method, **params):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": method, "params": params}))
                while True:
                    m = json.loads(await asyncio.wait_for(ws.recv(), 60))
                    if m.get("id") == n:
                        if "error" in m:
                            raise RuntimeError(f"{method}: {m['error'].get('message')}")
                        return m.get("result", {})

            async def js(expr):
                r = await cdp("Runtime.evaluate", expression=expr, returnByValue=True)
                if r.get("exceptionDetails"):
                    raise RuntimeError("The page could not be read: " + str(r["exceptionDetails"].get("text", ""))[:100])
                return r.get("result", {}).get("value")

            await cdp("Page.enable")
            await cdp("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=2, mobile=False)
            await cdp("Page.navigate", url=base + "/ui?layout=doors#place/report")
            state = None
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                # Right after Page.navigate the new document may not exist yet: read nothing then, and look again.
                state = await js("(document.documentElement && document.documentElement.dataset.preport) || ''")
                if state in ("ready", "failed"):
                    break
                await asyncio.sleep(0.5)
            if state != "ready":
                if state == "failed":
                    why = str(await js("(document.documentElement && document.documentElement.dataset.preportwhy) || ''") or "").strip()
                    raise RuntimeError(f"The page said it failed to draw: {why}." if why else "The page said it failed to draw.")
                raise RuntimeError("The page was not drawn within 120 seconds.")
            hit = guard(readable(await js("document.getElementById('psheets').innerText")))
            if hit:
                raise RuntimeError(f"Blocked: the page says '{hit[0]}': {hit[1]}")
            res = await cdp("Page.printToPDF", preferCSSPageSize=True, printBackground=True)
        data = base64.b64decode(res["data"])
        version = str(_get(base + "/health").get("version", ""))  # before the swap: a failure here must not leave a new file the JSON does not know
        pdf = out / "reports" / "place-report.pdf"
        tmp = pdf.with_name(pdf.name + ".tmp")
        tmp.write_bytes(data)
        swap(tmp, pdf, out / "reports" / "place-report.prev.pdf")
        return {"pages": len(re.findall(rb"/Type\s*/Page\b", data)), "bytes": len(data), "version": version}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        shutil.rmtree(prof, ignore_errors=True)


def _log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def attempt(base, out, meta):
    now = datetime.now().astimezone()
    try:
        why = eligible(_get(base + "/health"), _get(base + "/settings"))
        if why:
            record(meta, now, error=why)
            _log("not printing: " + why)
            return "skipped"
        res = asyncio.run(asyncio.wait_for(print_once(base, out), 240))  # a crashed renderer must not stop the loop
        record(meta, now, ok=res)
        _log(f"printed {res['pages']} pages, {res['bytes']} bytes")
        return "ok"
    except Exception as e:
        msg = str(e)[:300] or e.__class__.__name__
        record(meta, now, error=msg)
        _log("print failed: " + msg)
        return "blocked" if msg.startswith("Blocked") else "failed"


def main():
    base = os.environ.get("PRINT_BASE", "http://planetai-app:8080")
    out = Path(os.environ.get("PRINT_OUT", "/out"))
    at = os.environ.get("PRINT_AT", "06:00")
    (out / "reports").mkdir(parents=True, exist_ok=True)
    meta, ask = out / "reports" / "place-report.json", out / "reports" / "print-now"
    try:
        last = datetime.fromisoformat(json.loads(meta.read_text(encoding="utf-8"))["printed_at"]).astimezone().date()
    except (OSError, ValueError, KeyError):
        last = None
    due = None if last == datetime.now().astimezone().date() else datetime.now().astimezone()
    nxt = next_run(datetime.now().astimezone(), at)
    _log(f"printer up, prints at {at}")
    again, retries = None, 0  # the start-up print can beat the app's restart: a failure is tried again soon, not at the next PRINT_AT
    while True:
        now = datetime.now().astimezone()
        go = due is not None
        fresh = go
        if now >= nxt:
            go, fresh, nxt = True, True, next_run(now, at)
        if ask.exists():
            ask.unlink(missing_ok=True)
            go = fresh = True
        if again is not None and now >= again:
            go = True
        if go:
            due = None
            if fresh:
                retries = 0
            outcome = attempt(base, out, meta)
            again = retry_at(outcome, retries, datetime.now().astimezone())
            if again is not None:
                retries += 1
                _log(f"trying again at {again:%H:%M} (retry {retries} of {RETRIES})")
        time.sleep(30)


if __name__ == "__main__":
    sys.exit(main())
