"""What each tab of the new page asks the node for, answered with no database, for tools/next_serve.py.

A tab keeps its answers in its own file here, tools/answers/<tab>.py, so two people can work on two tabs without meeting
in one file. The file holds one name:

    ROUTES: dict[str, Callable[[dict], dict]]      # "/address" -> what it answers, given the query as parse_qs reads it
"""
from __future__ import annotations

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
