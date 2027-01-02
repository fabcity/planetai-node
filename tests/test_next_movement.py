#!/usr/bin/env python3
"""The movement of the new page has one clock. The rules are in next-bar.css, beside the colours: how long, on which curve.
No other sheet writes a time of its own, one place asks whether the reader wants less movement, and a script counts by
the same beat as the sheets."""
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
read = lambda name: (STATIC / name).read_text()
bare = lambda css: re.sub(r"/\*.*?\*/", "", css, flags=re.S)
PAGE = read("next.html")
SHEETS = [s for s in re.findall(r'href="static/(next[\w-]*\.css)"', PAGE)]
SCRIPTS = [s for s in re.findall(r'src="static/(next[\w-]*\.js)"', PAGE)]
RULES = dict(re.findall(r"(--nx-(?:ease|t|beat|tick|come|over)):\s*([^;]+);", bare(read("next-bar.css"))))
LAYER = bare(read("planetai-theme.css"))

# A wait for words, which must run for a reader who wants no movement too, so it cannot be a share of the beat.
WAITS = {"animation: nx-load-late 1ms 8s forwards !important"}


def the_rules_are_in_one_place():
    assert set(RULES) == {"--nx-ease", "--nx-t", "--nx-beat", "--nx-tick", "--nx-come", "--nx-over"}, RULES
    assert RULES["--nx-beat"] == "var(--motion-reading-pulse)", "the beat is the layer's, which is nothing under less movement"
    for name in ("--nx-tick", "--nx-come", "--nx-over"):
        assert re.fullmatch(r"calc\(var\(--nx-beat\) / \d+\)", RULES[name]), (name, RULES[name], "is not a share of the beat")
    for name in SHEETS:
        if name != "next-bar.css":
            assert not set(RULES) & set(re.findall(r"(--nx-[\w-]+)\s*:", bare(read(name)))), (name, "gives the clock another value")


def no_sheet_writes_a_time_or_a_curve_of_its_own():
    for name in SHEETS:
        for said in re.findall(r"(?:^|[;{\s])((?:transition|animation)[\w-]*\s*:\s*[^;}]+)", bare(read(name))):
            said = re.sub(r"\s+", " ", said).strip()
            if said in WAITS:
                continue
            own = re.findall(r"(?<![\w.-])-?\d*\.?\d+m?s\b|cubic-bezier|(?<![\w-])ease[\w-]*", said)
            assert not own, (name, said, own)


def no_script_writes_one_either():
    for name in SCRIPTS:
        for said in re.findall(r"(?:transition|animation)[\w-]*\s*:\s*[^;\"'<>]+", read(name)):
            assert "var(--nx-" in said, (name, said)
        assert ".animate(" not in read(name), name


def what_moves_costs_the_page_no_layout():
    """Only what the screen can move by itself: nothing that makes the page lay itself out again at every frame."""
    light = {"opacity", "fill-opacity", "transform", "offset-distance", "animation-timing-function", "visibility"}
    for name in SHEETS:
        for frames, body in re.findall(r"@keyframes ([\w-]+) \{((?:[^{}]*\{[^{}]*\})*)", bare(read(name))):
            moved = set(re.findall(r"([\w-]+)\s*:", " ".join(re.findall(r"\{([^{}]*)\}", body))))
            assert moved and moved <= light, (name, frames, moved - light)


def one_place_asks_for_less_movement():
    asks = {n: read(n).count("prefers-reduced-motion") for n in SCRIPTS if "prefers-reduced-motion" in read(n)}
    assert asks == {"next-pile.js": 1}, asks
    stops = [n for n in SHEETS if re.search(r"(?:transition|animation):\s*none", bare(read(n)))]
    assert stops == ["next-bar.css"], (stops, "one rule stops all of it, in the sheet every page loads")


def the_scripts_keep_the_same_beat():
    got = subprocess.run(["node", "-e", read("next-pile.js") + "\nconsole.log(NXPile.BEAT, NXPile.TICK, typeof NXPile.still);"],
                         capture_output=True, text=True, check=True).stdout.split()
    beat = re.search(r"--motion-reading-pulse:\s*([\d.]+)s;", LAYER).group(1)
    assert float(got[0]) == float(beat) * 1000, (got, beat)
    assert abs(float(got[1]) - float(got[0]) / int(re.search(r"/ (\d+)", RULES["--nx-tick"]).group(1))) < 1e-9, got
    assert got[2] == "function"


if __name__ == "__main__":
    bad = 0
    for check in (the_rules_are_in_one_place, no_sheet_writes_a_time_or_a_curve_of_its_own, no_script_writes_one_either,
                  what_moves_costs_the_page_no_layout, one_place_asks_for_less_movement, the_scripts_keep_the_same_beat):
        try:
            check()
            print("  ·", check.__name__.replace("_", " "))
        except Exception as e:
            bad += 1
            print("  FAIL", check.__name__, str(e)[:300])
    raise SystemExit(f"{bad} failed" if bad else 0)
