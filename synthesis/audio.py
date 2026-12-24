"""When a spoken alert may play: quiet hours, a free/busy read, the mute flag and a timed override (BACKLOG A26).

Speakers are heard in the room and on any call. The principal asked on 2026-11-20 for audio to stay quiet in weekday
working hours, to play in the evening and weekend windows only while free/busy shows no meeting under way, and to stay
quiet whenever the calendar cannot be read, with the mute flag kept and a timed override added. Each alert decides
when it fires: the mute flag mutes; a live override plays; working hours are quiet; inside an evening or weekend
window audio plays only on a fresh read with no busy time now; outside every window it is quiet. Banners and on-screen
reports are not decided here: they show as before, a count and a pointer.

    synthesis audio status [--json]      whether audio may play now and why: exit 0 when it may, 1 when quiet
    synthesis audio on --until WHEN      play until WHEN (HH:MM today, YYYY-MM-DDTHH:MM or end-of-day, at most a day
                                         ahead), lifting the mute flag; the schedule decides again after it
    synthesis audio off                  set the mute flag and end any override
    synthesis audio busy --read FILE     keep the busy times of a free/busy answer or a saved calendar read, never a title

Settings are `audio` in the principal's preferences (~/.synthesis/chief-of-staff/preferences.json), read in its
`timezone`; DEFAULTS below are the principal's proposal of 2026-11-20. Any setting it cannot read is quiet.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from synthesis import paths  # noqa: E402

DEFAULTS = {"working_days": [0, 1, 2, 3, 4], "working_hours": ["09:00", "18:00"], "evening": ["18:00", "22:00"],
            "weekend": ["09:00", "22:00"], "freebusy_max_minutes": 60}
HM = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
UNREAD = "the calendar has not been read: quiet until it is"


def mute_flag() -> Path:
    return Path.home() / ".synthesis" / "quiet-audio"


def preferences() -> Path:
    return Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json"


def folder() -> Path:
    return paths.home() / "audio"


def settings(prefs: dict | None = None):
    """(the audio settings over their defaults, the principal's zone), or a ValueError that says what cannot be read."""
    from zoneinfo import ZoneInfo
    if prefs is None:
        try:
            prefs = json.loads(preferences().read_text(encoding="utf-8")) if preferences().exists() else {}
        except (OSError, ValueError) as exc:
            raise ValueError(f"the preferences cannot be read ({exc})") from None
    given = prefs.get("audio", {}) if isinstance(prefs, dict) else None
    if not isinstance(given, dict):
        raise ValueError("the preferences' audio is not an object")
    conf = {**DEFAULTS, **given}
    days, minutes = conf["working_days"], conf["freebusy_max_minutes"]
    if not (isinstance(days, list) and all(type(d) is int and 0 <= d <= 6 for d in days)):
        raise ValueError("working_days is a list of weekdays, 0 for Monday to 6 for Sunday")
    if not all(isinstance(w, list) and len(w) == 2 and all(isinstance(t, str) and HM.fullmatch(t) for t in w) and w[0] < w[1]
               for w in (conf["working_hours"], conf["evening"], conf["weekend"])):
        raise ValueError('working_hours, evening and weekend are each ["HH:MM", "HH:MM"], the start before the end')
    if type(minutes) is not int or minutes < 1:
        raise ValueError("freebusy_max_minutes is a whole number of minutes")
    try:
        zone = ZoneInfo(str(prefs["timezone"])) if prefs.get("timezone") else datetime.now().astimezone().tzinfo
    except (KeyError, ValueError) as exc:
        raise ValueError(f"the time zone cannot be read ({exc})") from None
    return conf, zone


def _read(name: str):
    try:
        found = json.loads((folder() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _moment(value, zone) -> datetime | None:
    """A start, end or time as an aware moment in `zone`; None for an all-day date or what is no time."""
    if isinstance(value, dict):
        value = value.get("dateTime") or value.get("date_time") or value.get("date")
    text = re.sub(r"(\d{2}:\d{2}:\d{2})\.\d+", r"\1", str(value or "").strip()).replace("Z", "+00:00")  # Python 3.9 reads these
    if not re.match(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", text):
        return None
    try:
        found = datetime.fromisoformat(text)
    except ValueError:
        return None
    return found.astimezone(zone) if found.tzinfo else found.replace(tzinfo=zone)


def decide(now: datetime | None = None, prefs: dict | None = None) -> tuple:
    """(whether audio may play now, why), the why fit for a line on the screen; anything that cannot be read is quiet."""
    if mute_flag().exists():
        return False, "mute flag"
    try:
        conf, zone = settings(prefs)
    except ValueError as exc:
        return False, f"the audio settings cannot be read: {exc}"
    moment = (now or datetime.now(timezone.utc)).astimezone(zone)
    until = _moment((_read("on.json") or {}).get("until"), zone)  # the principal's timed `audio on`
    if until and until > moment:
        return True, f"audio on until {until:%H:%M}"
    clock, working = moment.strftime("%H:%M"), moment.weekday() in conf["working_days"]
    if working and conf["working_hours"][0] <= clock < conf["working_hours"][1]:
        return False, "working hours, " + "-".join(conf["working_hours"])
    name, window = ("evening", conf["evening"]) if working else ("weekend", conf["weekend"])
    if not window[0] <= clock < window[1]:
        return False, "outside the audio windows"
    read = _read("freebusy.json") or {}
    try:  # a record that is not what `audio busy` keeps is no read
        at, first, last = (_moment(read.get(key), zone) for key in ("read_at", "from", "through"))
        spans = [(_moment(s, zone), _moment(e, zone)) for s, e in read.get("busy") or []]
    except (TypeError, ValueError):
        at = None
    if not (at and first and last) or not all(s and e for s, e in spans):
        return False, UNREAD
    if read.get("not_read"):
        return False, "a calendar could not be read: quiet until it is"
    if moment - at > timedelta(minutes=conf["freebusy_max_minutes"]):
        return False, f"the calendar was last read at {at:%H:%M}, more than {conf['freebusy_max_minutes']} minutes ago"
    if not first <= moment <= last:
        return False, "the last calendar read does not cover now"
    under = [e for s, e in spans if s <= moment < e]
    return (False, f"in a meeting until {max(under):%H:%M}") if under else (True, f"the {name} window, with no meeting now")


def _write(name: str, record: dict) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    temporary = folder() / f".{name}.{os.getpid()}"
    temporary.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, folder() / name)


def turn_on(until: datetime, now: datetime | None = None) -> str:
    """Play until `until`, at most a day ahead, lifting the mute flag; a ValueError says why not."""
    moment = now or datetime.now(timezone.utc)
    if until <= moment:
        raise ValueError(f"{until:%Y-%m-%d %H:%M} has passed: give a time still to come")
    if until - moment > timedelta(days=1):
        raise ValueError("an override lasts at most a day: the schedule decides after it")
    _write("on.json", {"until": until.isoformat(timespec="seconds"), "set_at": moment.isoformat(timespec="seconds")})
    lifted = mute_flag().exists()
    if lifted:
        mute_flag().unlink()
    return f"audio on until {until:%a %H:%M}; the schedule decides after it" + ("; the mute flag is lifted" if lifted else "")


def keep_busy(answer: dict, read_at: datetime | None = None) -> dict:
    """Keep the busy times of a free/busy answer (Google's freeBusy: timeMin, timeMax, calendars with busy or errors) or
    of a saved calendar read (window, calendars, events): times only, never a title. A ValueError when it is neither."""
    try:
        _, zone = settings()
    except ValueError:  # the times are kept with their offsets; the zone only places a day's bounds and a naive time
        zone = datetime.now().astimezone().tzinfo
    if isinstance(answer, dict) and isinstance(answer.get("calendars"), dict) and answer.get("timeMin"):
        first, last = _moment(answer["timeMin"], zone), _moment(answer.get("timeMax"), zone)
        found = [c for c in answer["calendars"].values() if isinstance(c, dict)]
        not_read = [name for name, c in answer["calendars"].items() if not isinstance(c, dict) or c.get("errors")]
        spans = [(b.get("start"), b.get("end")) for c in found for b in c.get("busy") or [] if isinstance(b, dict)]
    elif isinstance(answer, dict) and isinstance(answer.get("events"), list) and isinstance(answer.get("window"), dict):
        days = [str(answer["window"].get(key) or "")[:10] for key in ("from", "through")]
        first, last = (_moment(f"{day}T{clock}", zone) for day, clock in zip(days, ("00:00", "23:59:59")))
        not_read = [str(c.get("id")) for c in answer.get("calendars") or [] if isinstance(c, dict) and c.get("read") is False]
        spans = [(e.get("start"), e.get("end")) for e in answer["events"] if isinstance(e, dict)
                 and str(e.get("status") or "").lower() != "cancelled" and str(e.get("transparency") or "").lower() != "transparent"
                 and not any(isinstance(p, dict) and p.get("self") is True and str(p.get("responseStatus")).lower() == "declined"
                             for p in e.get("attendees") or [])]
    else:
        raise ValueError("this is neither a free/busy answer (timeMin, timeMax, calendars) nor a saved calendar read "
                         "(window, calendars, events)")
    busy = [(_moment(s, zone), _moment(e, zone)) for s, e in spans]
    if not (first and last):
        raise ValueError("the free/busy answer does not say which times it covers")
    record = {"read_at": (read_at or datetime.now(timezone.utc)).astimezone(zone).isoformat(timespec="seconds"),
              "from": first.isoformat(timespec="seconds"), "through": last.isoformat(timespec="seconds"), "not_read": not_read,
              "busy": [[s.isoformat(timespec="seconds"), e.isoformat(timespec="seconds")] for s, e in busy if s and e and s < e]}
    # In the file itself, never through a link: a sandboxed session may write this one file (paths.WRITABLE) and none
    # beside it. Read half written it is no record, and audio stays quiet.
    folder().mkdir(parents=True, exist_ok=True)
    kept = os.open(folder() / "freebusy.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o666)
    with open(kept, "w", encoding="utf-8") as file:
        file.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def _until(text: str, zone) -> datetime:
    now = datetime.now(zone)
    if text == "end-of-day":
        return datetime.combine(now.date(), time(23, 59, 59), zone)
    if HM.fullmatch(text):
        return datetime.combine(now.date(), time(int(text[:2]), int(text[3:])), zone)
    found = _moment(text, zone)
    if found is None:
        raise ValueError(f"--until {text!r} is HH:MM today, YYYY-MM-DDTHH:MM, or end-of-day")
    return found


def status(prefs: dict | None = None) -> dict:
    heard, why = decide(prefs=prefs)
    read, on = _read("freebusy.json"), _read("on.json")
    return {"audio": heard, "why": why, "mute_flag": mute_flag().exists(), "override": (on or {}).get("until"),
            "freebusy": {"read_at": read.get("read_at"), "from": read.get("from"), "through": read.get("through"),
                         "busy_times": len(read.get("busy") or []), "not_read": read.get("not_read") or []} if read else None}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="synthesis audio", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="whether audio may play now and why").add_argument("--json", action="store_true")
    sub.add_parser("on", help="play until a time, lifting the mute flag").add_argument("--until", required=True)
    sub.add_parser("off", help="set the mute flag and end any override")
    sub.add_parser("busy", help="keep the busy times of a free/busy answer or a calendar read").add_argument("--read", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            found = status()
            print(json.dumps(found, indent=2) if args.json else f"audio: {'on' if found['audio'] else 'quiet'} ({found['why']})")
            return 0 if found["audio"] else 1
        if args.command == "on":
            _, zone = settings()
            print(turn_on(_until(args.until.strip(), zone)))
        elif args.command == "off":
            mute_flag().parent.mkdir(parents=True, exist_ok=True)
            mute_flag().touch()
            (folder() / "on.json").unlink(missing_ok=True)
            print(f"muted: {mute_flag()} holds until `synthesis audio on` or the console lifts it")
        else:
            kept = keep_busy(json.loads(Path(args.read).read_text(encoding="utf-8")))
            print(f"kept {len(kept['busy'])} busy time{'s' * (len(kept['busy']) != 1)} from {kept['from']} through "
                  f"{kept['through']}" + (f"; {len(kept['not_read'])} calendar(s) not read, so audio stays quiet" if kept["not_read"] else ""))
    except (OSError, ValueError) as exc:
        print(f"synthesis audio: {exc}" + (" (a free/busy answer or a saved calendar read)" if args.command == "busy" else ""),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
