#!/usr/bin/env python3
"""List each route of the node that today's page (doors) calls. Each must be called by a file of the new page or by
Set up, or stand in docs/retired.md with one line saying why. A route in that list must not be called there. A route is
matched by its path, whatever the method."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ("/", "/ui", "/workbench", "/static/{name}")     # addresses a browser opens, and the page's own files
ROUTE = re.compile(r'^@(\w+)\.(?:get|post|put|patch|delete|api_route)\(\s*"([^"]*)"', re.M)
COMMENT = re.compile(r"(?<![\w'\"/])/\*.*?\*/|(?m:^\s*//[^\n]*)|<!--.*?-->", re.S)
PIECE = re.compile(r"\$\{(?:[^{}]|\{[^{}]*\})*\}")
JOINED = re.compile(r"""(['"`])\s*\+\s*(?:[\w.$\[\]]|\((?:[^()]|\([^()]*\))*\))+\s*\+\s*\1""")
PATH = re.compile(r"""(?<=['"`\0])/?[a-z][\w./\0-]*(?=['"`?#\0 ]|$)""", re.M)
CALL = re.compile(r"""\b(?:fetch|doorsFetch|get|ask|soft|send|file|read)\(\s*(?:'[A-Z]+',\s*)?['"`]$""")
TABLE = re.compile(r"const \w*ROUTES\w* = \{.*?\n\};", re.S)
EACH = re.compile(r"\[(?:\s*'[\w/.-]+'\s*,?)+\]\.map\(\s*\w+\s*=>\s*(?:\w+Fetch|fetch|get|ask|soft)\(")       # words handed to a fetch
WORDS = r"""['"`]([a-z][\w./-]*(?: [a-z][\w./-]*)*)['"`]"""
SPLIT = re.compile(WORDS + r"""\.split\(['"] ['"]\)""")                                        # words split on their spaces
NAMED = re.compile(r"\bconst (\w+) = " + WORDS)


def routes(root):
    found = set()
    for f in [*(root / "app").rglob("*.py"), *(root / "packs").rglob("*.py")]:
        text = f.read_text()
        prefix = re.search(r'APIRouter\(prefix="([^"]*)"', text)
        for who, path in ROUTE.findall(text):
            path = (prefix.group(1) if prefix and who == "router" else "") + path
            if path and path not in PAGES:
                found.add(path)
    return {r: re.compile("".join("[^/]+" if part[:1] == "{" else re.escape(part) for part in re.split(r"(\{[^}]*\})", r)))
            for r in found}


def calls(files, known):
    """The routes these files ask for: a path with a slash in it, one word handed to a fetch or listed in a table
    of routes, or a word of a string split on its spaces. A path put together from pieces is matched with any one part
    where a piece goes."""
    found = set()
    for f in files:
        text = COMMENT.sub(" ", f.read_text())
        inside = "\n".join(p[2:-1] for p in PIECE.findall(text))     # a path may be written inside a template's ${...}
        text = JOINED.sub("\0", PIECE.sub("\0", text) + "\n" + inside)
        tables = [t.span() for rx in (TABLE, EACH) for t in rx.finditer(text)]
        for m in PATH.finditer(text):
            word = m.group()
            if not (word.startswith("/") or "/" in word or "?" in text[m.end():m.end() + 1]
                    or CALL.search(text, max(0, m.start() - 40), m.start()) or any(a < m.start() < b for a, b in tables)):
                continue
            path = "/" + word.lstrip("/").replace("\0", "X")
            if path.endswith("/"):
                path += "X"
            hits = [r for r, rx in known.items() if rx.fullmatch(path)]
            if hits:
                found.add(max(hits, key=lambda r: len(re.sub(r"\{[^}]*\}", "", r))))     # the most exact one
        lists = SPLIT.findall(text) + [words for name, words in NAMED.findall(text) if f"{name}.split(' ')" in text]
        found |= {"/" + word for words in lists for word in words.split(" ")} & set(known)
    return found


def retired(root):
    f = root / "docs" / "retired.md"
    return dict(re.findall(r"^- `([^`]+)`:?[ \t]*(.*)$", f.read_text(), re.M)) if f.exists() else {}


def check(root=ROOT):
    static, known = root / "app" / "static", routes(root)
    today = [f for f in [*static.glob("doors*.js"), *static.glob("doors.html")] if f.name != "doors-setup.js"]
    new = [*static.glob("next*.js"), *static.glob("next.html"), *static.glob("setup*.js"), *static.glob("setup.html"),
           *static.glob("doors-setup.js"), *static.glob("report*.js")]
    gone, used = retired(root), calls(new, known)
    out = [f"{r} is called by today's page and by no file of the new page or Set up, and docs/retired.md has no line for it"
           for r in sorted(calls(today, known) - used - set(gone))]
    out += [f"{r} is in docs/retired.md and the new page or Set up still calls it" for r in sorted(set(gone) & used)]
    out += [f"{r} has no reason in docs/retired.md" for r, why in sorted(gone.items()) if not why.strip()]
    out += [f"{r} is in docs/retired.md and the node has no such route" for r in sorted(gone) if r not in known]
    return out


if __name__ == "__main__":
    problems = check(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT)
    print("\n".join(problems) if problems else "routes: every one today's page calls is covered")
    sys.exit(1 if problems else 0)
