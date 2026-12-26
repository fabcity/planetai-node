"""What each tab of the new page asks the node for, answered with no database, for tools/next_serve.py.

A tab keeps its answers in its own file here, tools/answers/<tab>.py, so two people can work on two tabs without meeting
in one file. The file holds one name:

    ROUTES: dict[str, Callable[[dict], dict | None]]    # "/address" -> what it answers, given the query as parse_qs reads it

An address may hold a name, "/layers/{key}/hours", and the name comes with the query. None is the node's own 404.
"""
from __future__ import annotations

import re
import runpy
from pathlib import Path
from typing import Callable


def routes(folder: Path = Path(__file__).parent) -> dict[str, Callable[[dict], dict]]:
    """Every address the tabs answer. Two tabs with one address is a mistake, and it is said here."""
    found, whose = {}, {}
    for f in sorted(folder.glob("*.py")):
        if f.name == "__init__.py":
            continue
        for path, answer in runpy.run_path(str(f))["ROUTES"].items():
            if path in found:
                raise ValueError(f"{path} is answered by {whose[path]} and by {f.stem}")
            found[path], whose[path] = answer, f.stem
    return found


def ask(table: dict, path: str, query: dict) -> tuple[int, dict] | None:
    """The status and the answer for one address, or None when no tab answers it. An exact address goes first."""
    found, named = table.get(path), {}
    if not found:
        for address, answer in table.items():
            m = "{" in address and re.fullmatch(re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", address), path)
            if m:
                found, named = answer, {k: [v] for k, v in m.groupdict().items()}
                break
    if not found:
        return None
    said = found({**query, **named})
    return (404, {"detail": "Not Found"}) if said is None else (200, said)
