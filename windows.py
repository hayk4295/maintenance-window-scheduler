"""Plan one-off maintenance windows locally; no scheduler or service is changed."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import combinations
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
MAX_BYTES = 512 * 1024
REQUIRED = {"id", "service", "zone", "start", "end"}
EXTRA = {"start_fold", "end_fold"}


@dataclass(frozen=True)
class Window:
    id: str
    service: str
    zone: str
    start: datetime
    end: datetime

    def plain(self):
        return {"id": self.id, "service": self.service, "zone": self.zone,
                "start_utc": self.start.isoformat(), "end_utc": self.end.isoformat(),
                "duration_minutes": (self.end - self.start).total_seconds() / 60}


def wall_to_utc(value, zone, fold=None):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Use an ISO local date-time with T, e.g. 2026-11-01T02:30")
    wall = datetime.fromisoformat(value)
    if wall.tzinfo is not None:
        raise ValueError("Window dates must be local times without numeric offsets")
    if fold is not None and (type(fold) is not int or fold not in (0, 1)):
        raise ValueError("A fold must be the integer 0 or 1")
    valid = {}
    for i in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=i).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            valid[i] = instant
    if not valid:
        raise ValueError("Nonexistent local time during a daylight-saving transition")
    if len(set(valid.values())) == 2 and fold is None:
        raise ValueError("Ambiguous local time; specify fold 0 (first) or 1 (second)")
    if fold is not None and fold not in valid:
        raise ValueError("Invalid fold for this local time")
    return valid[fold] if fold is not None else next(iter(valid.values()))


def load(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Plan exceeds 512 KiB")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list) or not 1 <= len(data) <= 500:
        raise ValueError("Plan must contain 1–500 windows")
    result = []
    ids = set()
    for item in data:
        if not isinstance(item, dict) or not REQUIRED <= item.keys() or item.keys() - (REQUIRED | EXTRA):
            raise ValueError("Each window requires id, service, zone, start and end")
        if any(not isinstance(item[key], str) or not item[key].strip() or len(item[key]) > 128
               for key in REQUIRED):
            raise ValueError("Window fields must contain 1–128 characters")
        name = item["id"]
        if name in ids:
            raise ValueError(f"Duplicate window id: {name}")
        try:
            zone = ZoneInfo(item["zone"])
            start = wall_to_utc(item["start"], zone, item.get("start_fold"))
            end = wall_to_utc(item["end"], zone, item.get("end_fold"))
        except (ValueError, OverflowError, ZoneInfoNotFoundError) as exc:
            raise ValueError(f"{name}: {exc}") from exc
        if end <= start:
            raise ValueError(f"{name}: end must follow start in UTC")
        ids.add(name)
        result.append(Window(name, item["service"], item["zone"], start, end))
    return sorted(result, key=lambda window: (window.start, window.id))


def parse_at(value):
    if value is None:
        return datetime.now(UTC)
    if "T" not in value:
        raise ValueError("--at must be an ISO date-time with a UTC offset")
    at = datetime.fromisoformat(value.replace("Z", "+00:00") if value.endswith("Z") else value)
    if at.tzinfo is None:
        raise ValueError("--at must contain a UTC offset or Z")
    return at.astimezone(UTC)


def report(plan, at, service=None):
    if service is not None:
        plan = [w for w in plan if w.service == service]
    active = [w.plain() for w in plan if w.start <= at < w.end]
    upcoming = [w.plain() for w in plan if w.start > at]
    overlaps = [{"service": a.service, "windows": [a.id, b.id],
                 "start_utc": max(a.start, b.start).isoformat(),
                 "end_utc": min(a.end, b.end).isoformat()}
                for a, b in combinations(plan, 2)
                if a.service == b.service and max(a.start, b.start) < min(a.end, b.end)]
    return {"at_utc": at.isoformat(), "active": active,
            "next": upcoming[0] if upcoming else None, "overlaps": overlaps, "windows": len(plan)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--at", metavar="ISO_TIMESTAMP")
    cli.add_argument("--service")
    args = cli.parse_args(argv)
    try:
        data = report(load(args.plan), parse_at(args.at), args.service)
    except (ValueError, OSError, RecursionError, OverflowError) as exc:
        print(f"maintenance-windows: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(data, indent=2, sort_keys=True))
    return 1 if data["overlaps"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
