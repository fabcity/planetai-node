"""Today's figures, built from hours: app/tgday.py's builders, no database.

The hours are node #1's own on 9 Dec 2026 at 09:30 WITA (the first ten measured, then the forecast). The tests read the
numbers and the hours a line names, not its wording, so a pass on the words does not break them.

    PYTHONPATH=app python3 tests/test_tgday.py
"""
import math
import re

import tgday

NOW = 9.5
_ = None
PM = [10.2, 10.1, 11.4, 18.0, 12.6, 16.2, 18.6, 19.0, 16.3, 13.7] + [_] * 38
FC_PM = [_] * 10 + [13.3, 13.2, 12.5, 11.4, 10.6, 9.7, 9.4, 9.9, 11.0, 13.5, 13.9, 15.7, 18.0, 21.7,
                    20.3, 18.4, 17.6, 16.8, 18.5, 20.7, 23.4, 29.6, 15.6, 15.1, 16.2, 16.8, 16.6, 15.6, 14.2, 12.6,
                    11.2, 10.7, 11.0, 13.8, 16.2, 19.9, 25.4, 30.2]
T = [29.6, 29.3, 29.2, 28.9, 28.8, 28.8, 28.9, 29.7, 30.7, 30.9] + [_] * 38
RH = [71.4, 73.4, 74.4, 75.3, 75.2, 77.5, 76.5, 69.0, 67.8, 63.5] + [_] * 38
FC_T = [_] * 10 + [31.3, 32.1, 32.3, 32.3, 32.1, 31.6, 30.3, 28.1, 25.0, 25.5, 25.6, 25.5, 25.7, 25.7,
                   25.6, 25.4, 25.3, 25.3, 25.4, 25.1, 25.0, 26.3, 27.5, 28.8, 30.2, 31.1, 31.4, 31.1, 30.7, 30.4,
                   30.1, 29.0, 27.8, 27.2, 25.2, 25.2, 25.7, 25.8]
FC_RH = [_] * 10 + [63, 59, 60, 61, 63, 65, 68, 75, 94, 91, 93, 95, 94, 94,
                    93, 92, 92, 92, 90, 92, 94, 86, 80, 74, 66, 62, 62, 65, 66, 67, 67, 74, 81, 87, 97, 96, 94, 93]
UV = [_] * 10 + [8.9, 11.7, 12.8, 11.8, 9.1, 5.8, 2.7, .7, .1, 0, 0, 0, 0, 0,
                 0, 0, 0, 0, 0, 0, .1, .6, 2.4, 5.3, 8.7, 11.3, 12.1, 10.8, 8.0, 5.1, 2.5, .7, .1, 0, 0, 0, 0, 0]
MM = [0] * 10 + [.1, .1, .1, 0, 0, 0, .2, .4, 1.7, 1.0, .1, 0, 0, 0,
                 .1, .1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, .1, .2, .2, .6, .8, .7, .6, .5, 0, 0]
PROB = [0] * 10 + [33, 47, 61, 75, 86, 93, 98, 100, 100, 100, 96, 82, 64, 49,
                   42, 39, 35, 30, 24, 18, 11, 5, 0, 0, 0, 2, 19, 43, 63, 78, 90, 96, 95, 88, 76, 56, 31, 14]
GUST = [_] * 10 + [28.8, 29.9, 35.6, 36.7, 36.4, 34.9, 32.4, 30.6, 22.7, 11.5, 15.1, 13.0, 10.8, 8.6,
                   9.4, 14.8, 11.2, 7.6, 4.7, 5.8, 5.8, 11.9, 14.0, 15.1, 17.3, 18.0, 22.0, 26.6, 28.4, 29.2,
                   28.1, 25.9, 25.6, 20.9, 13.0, 18.4, 6.8, 6.8]
SWELL = [.8] * 10 + [_] * 38
FC_SWELL = [_] * 10 + [.7, .7, .8, .8, .8, .8, .8, .8, .8, .8, .8, .8, .8, .8] + [.8] * 6 + [.7] * 11 + [.8] * 5 + [.9] * 2
NONE = [_] * 48
assert all(len(x) == 48 for x in (PM, FC_PM, T, RH, FC_T, FC_RH, UV, MM, PROB, GUST, SWELL, FC_SWELL)), "48 slots each"
KEYS = {"head", "bars", "past", "scale", "line", "text"}


def has(text, *bits):
    text = text.replace("\u00a0", " ")   # a number keeps its unit on the line: the words join them with a no-break space
    for b in bits:
        assert b in text, f"{b!r} not in {text!r}"


def hours(text):
    return re.findall(r"\b\d\d[:.]00\b", text)


# air: the fine dust now, then the most left today and tomorrow
a = tgday.air(PM, FC_PM, 35.0, NOW, "en")
assert KEYS <= set(a), a
assert a["head"] == "14\u00a0µg/m³", a["head"]
assert a["past"] == 10 and a["line"] == 35.0 and len(a["bars"]) == 48, a
assert a["bars"][:10] == PM[:10] and a["bars"][10] == 13.3, "measured up to now, the forecast after"
has(a["text"], "22", "23:00", "30")
assert a["scale"][0] == 0 and a["scale"][1] >= 40
print("ok  air: 14 now, 22 at 23:00, 30 tomorrow")

# heat: felt now and the air beside it, the hottest stretch, tomorrow, UV
h = tgday.heat(T, RH, FC_T, FC_RH, UV, NOW, "en")
assert h["head"] == "feels 36\u00a0°C", h["head"]
assert h["text"].startswith("31\u00a0°C"), h["text"]
has(h["text"], "38", "11:00", "37", "UV 13")
assert h["past"] == 10 and h["bars"][9] == round(h["bars"][9], 1)
print("ok  heat: feels 36, the hottest stretch at 38 from 11:00, tomorrow 37, UV 13")

# rain: all forecast, so nothing is drawn solid; the wettest stretch today and tomorrow, the strongest gusts
r = tgday.rain(MM, PROB, GUST, NOW, "en")
assert r["head"] == "dry so far" and r["past"] == 0, r
assert r["strength"][18] == 1.0 and len(r["strength"]) == 48
has(r["text"], "16:00", "21:00", "3 mm", "14:00", "22:00", "4 mm", "37 km/h", "13:00")
dry = tgday.rain([0] * 48, [10] * 48, [5] * 48, NOW, "en")
assert dry["bars"] == [0] * 48 and not re.search(r"\d+ mm", dry["text"]), dry
assert dry["text"] == tgday.WORDS["en"]["rain_none_today"] + " " + tgday.WORDS["en"]["rain_none_tomorrow"], dry["text"]
small = tgday.rain([0] * 18 + [.3, .2] + [0] * 28, [0] * 18 + [80, 80] + [0] * 28, NONE, NOW, "en")
has(small["text"], "under 1 mm")
# a node with its own outdoor rain gauge draws its hours solid and counts the rain so far from it
gauge = [0] * 6 + [1.2, 0.4, 0, 0] + [_] * 38
rm = tgday.rain(MM, PROB, GUST, NOW, "en", meas=gauge)
assert rm["past"] == 10 and rm["bars"][6] == 1.2 and rm["bars"][18] == 1.7, rm
assert rm["head"].replace("\u00a0", " ") == "2 mm so far", rm["head"]
print("ok  rain: 16:00 to 21:00 about 3 mm, tomorrow 14:00 to 22:00 about 4 mm, gusts 37; dry says dry")

# sea: the swell now, its period, the same through tomorrow
s = tgday.sea(SWELL, 8.7, FC_SWELL, NOW, "en")
assert s["head"] == "0.8\u00a0m", s["head"]
has(s["text"], "9 s")
assert s["text"].endswith(tgday.WORDS["en"]["sea_same"]), s["text"]
up = tgday.sea(SWELL, None, FC_SWELL[:40] + [1.6] * 8, NOW, "en")
has(up["text"], "1.6 m")
print("ok  sea: 0.8 m at 9 s, about the same; a bigger swell ahead is named")

# fire: none, or how many and how near, and where the wind comes from
f0 = tgday.fire(0, None, None, "en")
assert f0["head"] == "none" and f0["bars"] is None and f0["text"] == tgday.WORDS["en"]["fire_none"], f0
f2 = tgday.fire(2, 14, 95, "en")
assert f2["head"] == "2 fires", f2["head"]
has(f2["text"], "14 km", "east")
assert tgday.fire(1, 3, None, "en")["head"] == "1 fire"
assert tgday.fire(None, None, None, "en") is None
print("ok  fire: none, or 2 fires, 14 km, wind from the east")

# no forecast: each row keeps its measured part and its line names no forecast number
na = tgday.air(PM, NONE, 35.0, NOW, "en")
assert na["head"] == "14\u00a0µg/m³" and na["bars"][:10] == PM[:10] and na["text"] == "", na
nh = tgday.heat(T, RH, NONE, NONE, NONE, NOW, "en")
assert nh["head"] == "feels 36\u00a0°C" and nh["text"] == "31\u00a0°C in the air.", nh["text"]
assert tgday.rain(NONE, NONE, NONE, NOW, "en") is None
ns = tgday.sea(SWELL, None, NONE, NOW, "en")
assert ns["head"] == "0.8\u00a0m" and ns["text"] == "", ns
assert tgday.air(NONE, NONE, None, NOW, "en") is None and tgday.heat(NONE, NONE, NONE, NONE, NONE, NOW, "en") is None
assert tgday.sea(NONE, None, NONE, NOW, "en") is None
print("ok  no forecast: the measured part stays and nothing is said about what is ahead")

# no station yet this morning: the forecast's own hour is the figure now, and the row says so with no head
fa = tgday.air(NONE, FC_PM, 35.0, NOW, "en")
assert fa["head"] is None and fa["past"] == 0 and fa["bars"][10] == 13.3, fa
print("ok  no measurement: the strip is all forecast and no number claims to be measured")

# a gap in the measured hours stays a gap
gap = PM[:4] + [None] + PM[5:]
assert tgday.air(gap, FC_PM, 35.0, NOW, "en")["bars"][4] is None
print("ok  a station gap stays a gap")

# Indonesian: its own words, the decimal comma, and every English key has one
ih = tgday.heat(T, RH, FC_T, FC_RH, UV, NOW, "id")
assert ih["head"] == "terasa 36\u00a0°C" and "11.00" in ih["text"], ih
assert tgday.sea(SWELL, 8.7, FC_SWELL, NOW, "id")["head"] == "0,8\u00a0m"
missing = set(tgday.WORDS["en"]) ^ set(tgday.WORDS["id"])
assert not missing, missing
assert all(v == v.strip() and v for w in tgday.WORDS.values() for v in w.values() if isinstance(v, str))
assert len(tgday.WORDS["en"]["compass"]) == len(tgday.WORDS["id"]["compass"]) == 8
print("ok  Indonesian: own words, 0,8 m, 11.00, every key in both")

# nothing in a figure is NaN or infinite: JSON has neither
for fig in (a, h, r, s, f2):
    for v in fig["bars"] or []:
        assert v is None or math.isfinite(v)
print("ok  every bar is a number or null")

# review, 9 Dec: a row says nothing ahead with no forecast behind it, a cool place still draws, and an old reading is not now
r = tgday.rain(NONE, NONE, NONE, NOW, "en", meas=[0.0] * 10 + [_] * 38)
assert r and r["head"] == "dry so far" and r["text"] == "", r
c = tgday.heat([12.0] * 10 + [_] * 38, [70.0] * 10 + [_] * 38, [_] * 10 + [13.0] * 38, [_] * 10 + [70.0] * 38, NONE, NOW, "en")
assert c["scale"][0] < min(v for v in c["bars"] if v is not None), c["scale"]
old = lambda xs: xs[:3] + [_] * 45  # noqa: E731 — the stations went quiet after 02:00
assert tgday.air(old(PM), FC_PM, 35, 18.0, "en")["head"] is None
h2 = tgday.heat(old(T), old(RH), FC_T, FC_RH, UV, 18.0, "en")
assert h2["head"] is None and "in the air" not in h2["text"], h2
assert tgday.sea(old(SWELL), 9, FC_SWELL, 18.0, "en")["head"] is None
assert tgday.air(PM[:8] + [_] * 40, FC_PM, 35, NOW, "en")["head"] is not None, "the hour before last still counts"
print("ok  no forecast says nothing ahead, a cool day draws, a reading hours old is not now")

# the street stations read warmer than the forecast point, as on node #1 on 9 Dec: the row never names a hottest
# figure lower than the one now, and says nothing of a hottest stretch once the day's peak has passed
ST_T = [30.0, 29.6, 29.3, 29.3, 29.1, 28.9, 29.0, 29.7, 30.7, 32.1, 33.3, 34.0, 34.3, 34.6, 34.3, 32.3, 31.6, 31.3, 31.1]
ST_RH = [65.5, 68.1, 69.2, 70.0, 69.5, 69.5, 69.3, 67.0, 64.8, 63.0, 60.5, 59.0, 57.9, 55.2, 56.1, 58.9, 60.3, 63.5, 63.5]
OM_T = [27.2, 26.9, 26.6, 26.0, 26.0, 25.9, 26.6, 28.3, 29.7, 30.6, 31.3, 32.1, 32.4, 32.1, 32.3, 31.5, 29.9, 27.8, 26.6,
        25.4, 25.4, 25.2, 25.3, 25.2, 25.3, 25.4, 25.3, 25.6, 25.5, 25.6]
OM_RH = [88, 92, 94, 93, 93, 94, 87, 77, 70, 66, 63, 59, 58, 61, 61, 65, 68, 76, 86, 93, 93, 92, 93, 92, 91, 91, 90, 88, 89, 88]
pad = lambda xs: xs + [_] * (48 - len(xs))  # noqa: E731
ev = tgday.heat(pad(ST_T), pad(ST_RH), pad(OM_T), pad(OM_RH), NONE, 18.12, "en")
assert ev["head"].replace(" ", " ") == "feels 37 °C", ev["head"]
assert "Hottest" not in ev["text"], ev["text"]
cut = lambda xs, n: xs[:n] + [_] * (48 - n)  # noqa: E731 — the stations up to the hour now
mid = tgday.heat(cut(pad(ST_T), 11), cut(pad(ST_RH), 11), pad(OM_T), pad(OM_RH), NONE, 10.5, "en")
assert mid["head"].replace(" ", " ") == "feels 39 °C", mid["head"]
has(mid["text"], "Hottest from 11:00 to 16:00.")
assert "feeling like" not in mid["text"], "the forecast's 38 under the stations' 39 is not named"
early = tgday.heat(cut(pad(ST_T), 8), cut(pad(ST_RH), 8), pad(OM_T), pad(OM_RH), NONE, 7.5, "en")
has(early["text"], "Hottest from 11:00 to 16:00, feeling like 38 °C.")
print("ok  heat: stations warmer than the forecast never show a lower hottest, and no hottest after the peak")
