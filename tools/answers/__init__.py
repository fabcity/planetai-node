"""What each tab of the new page asks the node for, answered with no database, for tools/next_serve.py.

A tab keeps its answers in its own file here, tools/answers/<tab>.py, so two people can work on two tabs without meeting
in one file. The file holds one name:

    ROUTES: dict[str, Callable[[dict], dict]]      # "/address" -> what it answers, given the query as parse_qs reads it

and, where the tab also sends something, WRITES: a list of (method, address pattern, answer(match, query, body) -> (code, body)).
"""
from __future__ import annotations

import runpy
from pathlib import Path
from typing import Callable


def tabs(folder: Path = Path(__file__).parent) -> list:
    """Each tab's file, run once, so what is sent to a tab changes what that tab answers."""
    return [(f.stem, runpy.run_path(str(f))) for f in sorted(folder.glob("*.py")) if f.name != "__init__.py"]


def routes(folder: Path = Path(__file__).parent, held: list | None = None) -> dict[str, Callable[[dict], dict]]:
    """Every address the tabs answer. Two tabs with one address is a mistake, and it is said here."""
    found, whose = {}, {}
    for name, tab in held or tabs(folder):
        for path, answer in tab["ROUTES"].items():
            if path in found:
                raise ValueError(f"{path} is answered by {whose[path]} and by {name}")
            found[path], whose[path] = answer, name
    return found


def writes(held: list) -> list:
    """Every address the tabs send to."""
    return [w for _, tab in held for w in tab.get("WRITES", [])]
