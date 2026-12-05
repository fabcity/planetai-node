"""The words a community node never says, by language: the household's rooms, windows, purifiers and children.

One list for every test that holds a community text to it (test_placewords for rules, test_report_templates for the
report), so the two cannot drift apart.
"""
import re

HOUSEHOLD = {
    "en": re.compile(r"\b(rooms?|windows?|indoors?|purifiers?|kids?|children)\b", re.I),
    "id": re.compile(r"\b(ruang(an)?|kamar|jendela|purifier|pembersih udara|penyaring udara|anak(-anak)?)\b", re.I),
    "es": re.compile(r"\b(habitaci[oó]n(es)?|cuarto|ventanas?|interior(es)?|purificad(or|ores)|ni[ñn][oa]s?|hij[oa]s)\b", re.I),
}
