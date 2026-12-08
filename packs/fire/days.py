"""Write the smoke-day record for the days the node holds readings for.   planetai run fire days [--since YYYY-MM-DD]

One row a local day in smoke_days: how many hours the outdoor particle reading was a smoke hour, when the first came
and which of eight sectors the wind came from. Without --since it carries on from the day after the newest row made
under the current rule, or starts at the oldest reading; rows made under older numbers are written again.
"""
import argparse
import os
import sys
from datetime import date

sys.path.insert(0, "/app")                    # in the container the app is /app, and `planetai run` replaces sys.path[0]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app"))      # a checkout
import db  # noqa: E402
import issues  # noqa: E402
import smoke  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(prog="planetai run fire days")
    ap.add_argument("--since", type=date.fromisoformat, help="first day to write, YYYY-MM-DD")
    a = ap.parse_args(argv)
    with db.db() as con, con.cursor() as cur:
        decl = issues.load()
        n = smoke.write(cur, decl, since=a.since)
        rows = smoke.rows(cur)
        begin = smoke.start(cur, decl)
    print(f"fire: {n} days written, {sum(1 for r in rows if r['smoke_hours'])} smoke days, "
          f"record from {begin or 'none'}")


if __name__ == "__main__":
    main()
