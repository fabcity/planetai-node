#!/usr/bin/env python3
"""Dev helper: print the URL fragment Telegram would add when it opens /tg/, signed with a TEST bot token.

    python3 tools/tg_dev_url.py 123456:TEST-TOKEN 42 [light|dark] [en|id]

Run the app with that same token (TELEGRAM_BOT_TOKEN=123456:TEST-TOKEN, NODE_KIND=community), open
http://localhost:<port>/tg/ plus the printed fragment, and the page behaves as if the bot had opened it for user 42.
Never give this a real bot token: the fragment is printed to the terminal.
"""
import hashlib
import hmac
import json
import sys
import time
import urllib.parse

THEMES = {
    "light": {"bg_color": "#ffffff", "text_color": "#000000", "hint_color": "#707579", "link_color": "#168acd",
              "button_color": "#40a7e3", "button_text_color": "#ffffff", "secondary_bg_color": "#f4f4f5",
              "section_bg_color": "#ffffff", "section_header_text_color": "#168acd"},
    "dark": {"bg_color": "#212121", "text_color": "#ffffff", "hint_color": "#aaaaaa", "link_color": "#8774e1",
             "button_color": "#8774e1", "button_text_color": "#ffffff", "secondary_bg_color": "#181818",
             "section_bg_color": "#212121", "section_header_text_color": "#8774e1"},
}


def fragment(token: str, uid: int, theme: str = "light", lang: str = "en") -> str:
    fields = {"auth_date": str(int(time.time())), "query_id": "AAdevtest",
              "user": json.dumps({"id": uid, "first_name": "Dev", "language_code": lang}, separators=(",", ":"))}
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return "#" + urllib.parse.urlencode({"tgWebAppData": urllib.parse.urlencode(fields),
                                          "tgWebAppThemeParams": json.dumps(THEMES[theme], separators=(",", ":")),
                                          "tgWebAppVersion": "8.0", "tgWebAppPlatform": "web"})


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or (len(a) > 2 and a[2] not in THEMES):
        sys.exit(__doc__)
    print(fragment(a[0], int(a[1]), a[2] if len(a) > 2 else "light", a[3] if len(a) > 3 else "en"))
