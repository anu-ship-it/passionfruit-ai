"""Deadline phrase -> real date. Pure code, no LLM.

The model only extracts the raw phrase and a tense hint; this module does the
arithmetic against the message/call date (IST). When the phrase can't be resolved
safely, it returns (None, note): a blank date plus a review flag beats a wrong date.
"""
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# Notes that should push a row to human review.
REVIEW_NOTES = {"ambiguous_kal", "ambiguous_parso", "unparsed", "vague",
                "next_weekday_ambiguous", "same_weekday_ambiguous"}

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "tues": 1, "tue": 1, "wednesday": 2,
    "thursday": 3, "thurs": 3, "thur": 3, "thu": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sunday": 6,
}
MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_WD_RE = "|".join(sorted(WEEKDAYS, key=len, reverse=True))


def to_ist_date(ts) -> date:
    """Timestamp -> calendar date in IST. Naive timestamps are assumed to be IST already
    (CONFIRM against the data: check whether sent_at carries a timezone)."""
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    if hasattr(ts, "to_pydatetime"):
        ts = ts.to_pydatetime()
    if isinstance(ts, datetime):
        return ts.date() if ts.tzinfo is None else ts.astimezone(IST).date()
    return ts


def _safe(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def resolve(phrase, anchor: date, tense: str | None = None):
    """Return (date | None, note). tense is 'future' / 'past' / None (from the LLM)."""
    if phrase is None or not str(phrase).strip():
        return None, ""
    p = str(phrase).lower().strip()
    day = timedelta

    # explicit dates: "20 dec", "20th of december", "dec 20", "20/12", "20-12-2026"
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?([a-z]{3,9})\b", p):
        if m.group(2) in MONTHS:
            d = _safe(anchor.year, MONTHS[m.group(2)], int(m.group(1)))
            if d:
                if d < anchor:
                    d = _safe(anchor.year + 1, MONTHS[m.group(2)], int(m.group(1)))
                return d, ""
    for m in re.finditer(r"\b([a-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?\b", p):
        if m.group(1) in MONTHS:
            d = _safe(anchor.year, MONTHS[m.group(1)], int(m.group(2)))
            if d:
                if d < anchor:
                    d = _safe(anchor.year + 1, MONTHS[m.group(1)], int(m.group(2)))
                return d, ""
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", p)
    if m:  # day/month (Indian convention)
        yr = anchor.year
        if m.group(3):
            y = int(m.group(3))
            yr = y + 2000 if y < 100 else y
        d = _safe(yr, int(m.group(2)), int(m.group(1)))
        if d:
            if not m.group(3) and d < anchor:
                d = _safe(yr + 1, int(m.group(2)), int(m.group(1)))
            return d, ""
    m = re.search(r"\b(?:on\s+(?:the\s+)?)?(\d{1,2})(?:st|nd|rd|th)?\b", p)
    if m:
        d = _safe(anchor.year, anchor.month, int(m.group(1)))
        if d:
            if d < anchor:
                d = _safe(anchor.year, anchor.month + 1 if anchor.month < 12 else 1,
                          int(m.group(1)))
                if anchor.month == 12:
                    d = _safe(anchor.year + 1, 1, int(m.group(1)))
            return d, ""

    # relative words
    if re.search(r"day after tomorrow|overmorrow", p):
        return anchor + day(days=2), ""
    if re.search(r"\b(tomorrow|tomorow|tmrw|tmr)\b", p):
        return anchor + day(days=1), ""
    if re.search(r"\bparso\b", p):
        if tense == "future":
            return anchor + day(days=2), ""
        if tense == "past":
            return anchor - day(days=2), ""
        return None, "ambiguous_parso"
    if re.search(r"\bkal\b", p):  # Hinglish: yesterday OR tomorrow
        if tense == "future":
            return anchor + day(days=1), ""
        if tense == "past":
            return anchor - day(days=1), ""
        return None, "ambiguous_kal"
    if re.search(r"\b(today|aaj|eod|tonight|end of (the )?day)\b", p):
        return anchor, ""
    m = re.search(r"\b(?:in|within)\s+(\d{1,2})\s+(?:days?|din)\b|\b(\d{1,2})\s*din\b", p)
    if m:
        return anchor + day(days=int(m.group(1) or m.group(2))), ""
    if re.search(r"\b(eow|end of (the )?week|this week)\b", p):
        return anchor + day(days=max(5 - anchor.weekday(), 0)), "approx"  # that Saturday
    if re.search(r"next week|following week|agle hafte|next hafta", p):
        return None, "vague"

    m = re.search(rf"\b(next\s+)?({_WD_RE})\b", p)
    if m:
        ahead = (WEEKDAYS[m.group(2)] - anchor.weekday()) % 7
        if m.group(1):
            return anchor + day(days=ahead or 7), "next_weekday_ambiguous"
        if ahead == 0:
            return anchor, "same_weekday_ambiguous"
        return anchor + day(days=ahead), ""

    return None, "unparsed"
