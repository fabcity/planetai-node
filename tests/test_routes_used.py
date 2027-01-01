#!/usr/bin/env python3
"""tools/check_routes_used.py: every route today's page calls is called by the new page or Set up, or is in docs/retired.md."""
import importlib.util
import pathlib
import shutil
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_routes_used", ROOT / "tools" / "check_routes_used.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

PY = '''
@app.get("/health")
def a(): pass
@app.get("/place/marks/{mark_id}")
def b(): pass
@app.post("/place/marks/{mark_id}/ask")
def c(): pass
@router.get("/place/maps/{map_id:int}.{ext}")
def d(): pass
@router.get("/place/maps/{map_id}")
def e(): pass
@app.get("/rho")
def f(): pass
@app.get("/events")
def g(): pass
'''


def node(old, new, retired="", py=PY, setup=""):
    d = pathlib.Path(tempfile.mkdtemp())
    for name, text in (("app/main.py", py), ("app/static/doors-a.js", old), ("app/static/next-a.js", new),
                       ("app/static/doors-setup.js", setup), ("docs/retired.md", retired)):
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    return d


def fails(d, *words):
    found = tool.check(d)
    assert any(all(w in line for w in words) for line in found), (words, found)


def test_this_tree_passes():
    assert tool.check(ROOT) == [], "\n".join(tool.check(ROOT))


def test_a_call_taken_out_of_the_new_page_fails_by_name():
    d = node("fetch('/health')", "NX.get('health')")
    assert tool.check(d) == []
    (d / "app/static/next-a.js").write_text("")
    fails(d, "/health")
    real = pathlib.Path(tempfile.mkdtemp())
    for part in ("app", "docs"):
        shutil.copytree(ROOT / part, real / part, ignore=shutil.ignore_patterns("__pycache__", "vendor", "site"))
    for f in [*(real / "app/static").glob("next*.js"), real / "app/static/doors-setup.js", real / "app/static/setup-core.js"]:
        f.write_text(f.read_text().replace("health/sources", "health/elsewhere"))
    fails(real, "/health/sources")


def test_a_path_built_from_pieces_is_found():
    d = node("fetch(`/place/marks/${id}`); send('POST', 'place/marks/' + m.id + '/ask')", "")
    fails(d, "/place/marks/{mark_id}")
    fails(d, "/place/marks/{mark_id}/ask")
    d = node("fetch(`${API}place/maps/${m.id}.${ext}?actor=${a}`)", "send('PATCH', `place/maps/${id}`)")
    fails(d, "/place/maps/{map_id:int}.{ext}")
    assert len(tool.check(d)) == 1, tool.check(d)


def test_a_table_of_routes_is_read_and_a_bare_word_is_not_a_call():
    d = node("const DOORS_ROUTES = {\n  rho: 'rho',\n};\nif (kind === 'events') draw();", "")
    fails(d, "/rho")
    assert len(tool.check(d)) == 1, tool.check(d)


def test_the_words_of_a_split_string_are_calls():
    old = "fetch('/rho'); fetch('/events')"
    assert tool.check(node(old, "for (const r of 'days rho events'.split(' ')) NX.get(r);")) == []
    assert tool.check(node(old, "const READS = 'rho events';\nREADS.split(' ').map(optional);")) == []
    d = node(old, "const WORDS = 'rho events';\ntext.split(' ').forEach(draw);")       # words nobody splits are no calls
    assert [line.split()[0] for line in tool.check(d)] == ["/events", "/rho"], tool.check(d)


def test_a_word_in_a_comment_is_not_a_call():
    d = node("/* once read `/health` */\n// and '/rho'\nx.accept = 'image/*'; fetch('/events'); /* end */", "")
    assert [line.split()[0] for line in tool.check(d)] == ["/events"], tool.check(d)


def test_set_up_counts_and_a_retired_line_counts():
    assert tool.check(node("fetch('/health')", "", setup="get('health')")) == []
    assert tool.check(node("fetch('/rho')", "", retired="- `/rho`: the house score; no longer shown.\n")) == []


def test_a_retired_route_with_no_reason_fails():
    fails(node("fetch('/rho')", "", retired="- `/rho`:\n"), "/rho", "reason")
    fails(node("fetch('/rho')", "", retired="- `/rho`\n"), "/rho", "reason")


def test_a_retired_route_that_does_not_exist_fails():
    fails(node("", "", retired="- `/gone`: it was here.\n"), "/gone", "no such route")


def test_a_retired_route_the_new_page_calls_fails():
    line = "- `/rho`: the house score; no longer shown.\n"
    fails(node("fetch('/rho')", "NX.get('rho')", retired=line), "/rho", "still calls")
    fails(node("fetch('/rho')", "'days rho'.split(' ').map(ask)", retired=line), "/rho", "still calls")
    fails(node("fetch('/rho')", "", setup="get('rho')", retired=line), "/rho", "still calls")
    fails(node("fetch('/rho')", "const rho = await read('rho');", retired=line), "/rho", "still calls")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("routes used: ok")
