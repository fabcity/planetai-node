"""GET /could for tools/next_serve.py: the packs' own sentences, as a node with no could.yml of its own lists them."""
from __future__ import annotations


def listing(_query: dict) -> dict:
    import could  # noqa: PLC0415
    could._ideas_or_none = lambda: []                # the ideas are worked out from a database, and there is none
    return could.listing()


ROUTES = {"/could": listing}
