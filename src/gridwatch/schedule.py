"""When the daily GitHub Actions job should do real work.

Cron runs hourly (UTC), so a run lands soon after 10:00 Mountain time whether Alberta is on
UTC-6 or UTC-7 (tzdata 2026e: UTC-6 all year from November 2026), even when GitHub starts
scheduled runs hours late. The rule is "on or after 10:00 local and nothing issued yet
today", so every later run that day is a no-op, or a retry if an earlier one failed before
saving a forecast.
"""

import pandas as pd
import psycopg

from gridwatch.features import TZ


def should_run(now_utc: pd.Timestamp, issued_today: bool, manual: bool) -> bool:
    return manual or (now_utc.tz_convert(TZ).hour >= 10 and not issued_today)


def issued_today(conn: psycopg.Connection, now_utc: pd.Timestamp) -> bool:
    """A live forecast made today (issue_date is the local date it was issued)."""
    row = conn.execute("SELECT 1 FROM forecasts WHERE source = 'live' AND issue_date = %s LIMIT 1",
                       (now_utc.tz_convert(TZ).date(),)).fetchone()
    return row is not None
