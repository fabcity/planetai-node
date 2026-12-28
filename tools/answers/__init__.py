"""What each tab of the new page asks the node for, answered with no database, for tools/next_serve.py.

A tab keeps its answers in its own file here, tools/answers/<tab>.py, so two people can work on two tabs without meeting
in one file. The file holds one name:

    ROUTES: dict[str, Callable[[dict], dict]]      # "/address" -> what it answers, given the query as parse_qs reads it

A tab that sends changes adds a second:

    SENDS: dict[str, Callable[[str, str, dict], tuple[int, dict]]]    # "/address" and what is under it -> (method, path, body)
"""
from __future__ import annotations

import runpy
from functools import lru_cache
from pathlib import Path
from typing import Callable


@lru_cache
def _read(f: Path, text: str) -> dict:
    """A tab's file, run once for what it holds, so what it answers and what it takes are one state."""
    return runpy.run_path(str(f))


def sends(folder: Path = Path(__file__).parent) -> dict[str, Callable[[str, str, dict], tuple[int, dict]]]:
    return {path: take for f in sorted(folder.glob("*.py")) if f.name != "__init__.py" for path, take in _read(f, f.read_text()).get("SENDS", {}).items()}


def routes(folder: Path = Path(__file__).parent) -> dict[str, Callable[[dict], dict]]:
    """Every address the tabs answer. Two tabs with one address is a mistake, and it is said here."""
    found, whose = {}, {}
    for f in sorted(folder.glob("*.py")):
        if f.name == "__init__.py":
            continue
        for path, answer in _read(f, f.read_text())["ROUTES"].items():
            if path in found:
                raise ValueError(f"{path} is answered by {whose[path]} and by {f.stem}")
            found[path], whose[path] = answer, f.stem
    return found
