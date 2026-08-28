"""Turn everyday phrases into reminder/alarm times."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import dateparser

from eyob_call.storage import Kind

_DURATION = re.compile(
    r"""
    (?:in\s+)?
    (?:(?P<hours>\d+)\s*(?:h|hr|hrs|hour|hours))?
    [,\s]*
    (?:(?P<minutes>\d+)\s*(?:m|min|mins|minute|minutes))?
    [,\s]*
    (?:(?P<seconds>\d+)\s*(?:s|sec|secs|second|seconds))?
    """,
    re.IGNORECASE | re.VERBOSE,
)

_REMIND_ME = re.compile(
    r"""
    ^\s*
    (?:please\s+)?
    (?:remind\s+me|set\s+(?:a\s+)?(?:reminder|alarm)|wake\s+me|alarm)
    \s*(?:to|that|about|for|:)?\s*
    """,
    re.IGNORECASE | re.VERBOSE,
)


@dataclass
class ParsedIntent:
    kind: Kind
    title: str
    when: datetime
    repeat_seconds: int | None
    raw: str


def parse_intent(text: str, timezone: str, now: datetime | None = None) -> ParsedIntent | None:
    """
    Understand messages like:
      remind me in 10 minutes to drink water
      alarm at 6am gym
      wake me in 2 hours
    """
    tz = ZoneInfo(timezone)
    now = now or datetime.now(tz)
    original = text.strip()
    if not original:
        return None

    lowered = original.lower()
    has_cue = bool(
        _REMIND_ME.search(original)
        or re.search(r"\b(alarm|reminder|wake me|notify me)\b", lowered)
        or re.search(r"\bin\s+\d+", lowered)
    )
    if not has_cue:
        return None
    kind: Kind = "alarm" if any(
        word in lowered for word in ("alarm", "wake me", "wake-up")
    ) else "reminder"

    repeat_seconds = 300 if kind == "alarm" else None

    when = _parse_relative(original, now)
    leftover = original
    if when is None:
        when, leftover = _parse_absolute(original, timezone, now)
    else:
        leftover = _DURATION.sub("", leftover, count=1)

    leftover = _REMIND_ME.sub("", leftover)
    leftover = re.sub(
        r"\b(at|on|in|by|for|to|that|about)\b",
        " ",
        leftover,
        flags=re.IGNORECASE,
    )
    leftover = re.sub(r"\s+", " ", leftover).strip(" .,!?:;-")
    title = leftover or original

    if when is None:
        return None
    if when <= now:
        when = when + timedelta(days=1)
    return ParsedIntent(
        kind=kind,
        title=title,
        when=when,
        repeat_seconds=repeat_seconds,
        raw=original,
    )


def parse_when(text: str, timezone: str, now: datetime | None = None) -> datetime | None:
    tz = ZoneInfo(timezone)
    now = now or datetime.now(tz)
    when = _parse_relative(text, now)
    if when is not None:
        return when
    when, _ = _parse_absolute(text, timezone, now)
    if when is not None and when <= now:
        when = when + timedelta(days=1)
    return when


def _parse_relative(text: str, now: datetime) -> datetime | None:
    match = _DURATION.search(text)
    if not match:
        return None
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    if hours + minutes + seconds == 0:
        return None
    # Require that this looks like a duration, not a clock time like "6:30".
    if not re.search(r"\b(in|min|minute|hour|hr|sec|second)\b", text, re.I):
        if not re.search(r"\d+\s*(h|m|s)\b", text, re.I):
            return None
    return now + timedelta(hours=hours, minutes=minutes, seconds=seconds)


def _parse_absolute(
    text: str, timezone: str, now: datetime
) -> tuple[datetime | None, str]:
    settings = {
        "TIMEZONE": timezone,
        "RETURN_AS_TIMEZONE_AWARE": True,
        "PREFER_DATES_FROM": "future",
        "RELATIVE_BASE": now,
    }
    parsed = dateparser.parse(text, settings=settings)
    if parsed is None:
        return None, text
    return parsed.astimezone(ZoneInfo(timezone)), text
