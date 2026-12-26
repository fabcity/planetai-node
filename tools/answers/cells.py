"""What the Cells part of the Node tab asks and sends, answered by the node's own handlers over a table kept in memory.

The node stands in the open ocean, where nothing is. A community node starts at its nineteen cells with their maps here,
and a private one with two of its six added. A cell added on the page has its map still coming."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone

import h3

import cells

KIND = os.environ.get("NODE_KIND", "home")
HOME = h3.latlng_to_cell(-21.5, 80.3, cells.RES)
NOW = datetime.now(timezone.utc)
START = sorted(h3.grid_disk(HOME, 2)) if KIND == "community" else [HOME, *sorted(cells.ring(HOME)[1:])[:2]]
TABLE = {c: {"cell": c, "claimed_by": "home" if c == HOME else "start", "fetched_at": NOW, "error": None} for c in START}
LEDGER = [{"ts": NOW - timedelta(days=40), "note": "added: " + " ".join(START), "choice": "cells:new"}] if KIND == "community" else []


class Cursor:
    """The few statements app/cells.py makes, over TABLE and LEDGER."""
    rows: list = []

    def execute(self, sql, args=()):
        self.rows = []
        if sql.startswith("SELECT cell, claimed_by"):
            self.rows = [TABLE[args[0]]] if args[0] in TABLE else []
        elif sql.startswith(("SELECT cell, fetched_at", "SELECT cell FROM node_cells")):
            self.rows = list(TABLE.values())
        elif sql.startswith("SELECT ts, note, choice"):
            self.rows = list(LEDGER)
        elif sql.startswith("INSERT INTO node_cells"):
            TABLE.setdefault(args[0], {"cell": args[0], "claimed_by": "keeper", "fetched_at": None, "error": None})
        elif sql.startswith("DELETE FROM node_cells"):
            TABLE.pop(args[0], None)
        elif sql.startswith("INSERT INTO actions"):
            note, choice = (args[1], args[2])
            LEDGER.append({"ts": datetime.now(timezone.utc), "note": note, "choice": choice})

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class Connection:
    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(Cursor())


@contextmanager
def held():
    yield Connection()


class Request:
    headers: dict = {}


cells._db = held
cells._home = lambda: HOME


def send(method: str, path: str, body: dict) -> tuple[int, dict]:
    """A change sent to /place/cells, through the node's own checks."""
    try:
        if path == "/place/cells/look" and method == "POST":
            out = cells.look(body)
        elif path == "/place/cells" and method == "POST":
            out = cells.choose(Request(), body, "")
        elif path.endswith("/claim"):
            cell = path.split("/")[3]
            out = (cells.claim if method == "POST" else cells.release)(cell, Request(), "")
        else:
            return 404, {"detail": f"this node takes no {path}"}
    except cells.HTTPException as e:
        return e.status_code, {"detail": e.detail}
    if isinstance(out, cells.JSONResponse):
        return out.status_code, json.loads(out.body)
    return 200, json.loads(json.dumps(out, default=datetime.isoformat))


ROUTES = {"/place/cells": lambda q: json.loads(json.dumps(cells.place_cells(), default=datetime.isoformat))}
SENDS = {"/place/cells": send}
