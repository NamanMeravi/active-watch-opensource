"""Pure time calculations for the workforce dashboard.

Every function here takes ActivityWatch events (dicts with ``timestamp``,
``duration`` and ``data``) and returns plain data. Nothing touches the
datastore or MongoDB, so the rules can be unit-tested with fixtures.

Event schemas (from the watchers spec):

- afk:     {"status": "afk" | "not-afk"}
- meeting: {"in_meeting": bool, "app": str | None, "platform": ...}
- remote:  {"remote": bool, "type": "rdp" | "tool", "tool": ..., "client_name": ...,
            "client_ip": ..., "confidence": ...}
- vpn:     {"vpn": bool, "product": ..., "tunnel": ..., "approved": bool}
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

Interval = Tuple[datetime, datetime]
Event = Dict[str, Any]

# A watcher polls every 5s and aw-client commits at least every 10s, so an
# event whose end is older than this means the watcher (or PC) stopped.
ONLINE_GRACE = timedelta(seconds=60)
# aw-watcher-afk ends a not-afk event at the *last input*, not at the last
# poll, and switches to afk only after its timeout (180 s by default). So its
# latest event stays the current state for longer than other watchers'.
AFK_GRACE = timedelta(seconds=300)
# Gaps shorter than this inside the same app count as one meeting/session
# (brief network drop, rejoin).
SESSION_MERGE_GAP = timedelta(seconds=120)


def parse_ts(value: Any) -> datetime:
    if isinstance(value, datetime):
        ts = value
    else:
        ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def event_span(event: Event) -> Interval:
    start = parse_ts(event["timestamp"])
    duration = event.get("duration", 0)
    if isinstance(duration, timedelta):
        seconds = duration.total_seconds()
    else:
        seconds = float(duration or 0)
    return start, start + timedelta(seconds=max(seconds, 0.0))


def merge(intervals: Iterable[Interval], gap: timedelta = timedelta(0)) -> List[Interval]:
    """Sort and merge overlapping intervals (and those separated by <= gap)."""
    result: List[Interval] = []
    for start, end in sorted(i for i in intervals if i[1] > i[0]):
        if result and start - result[-1][1] <= gap:
            if end > result[-1][1]:
                result[-1] = (result[-1][0], end)
        else:
            result.append((start, end))
    return result


def clip(interval: Interval, start: datetime, end: datetime) -> Optional[Interval]:
    s, e = max(interval[0], start), min(interval[1], end)
    return (s, e) if e > s else None


def intersect(a: List[Interval], b: List[Interval]) -> List[Interval]:
    """Intersection of two merged, sorted interval lists."""
    out: List[Interval] = []
    i = j = 0
    while i < len(a) and j < len(b):
        s, e = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if e > s:
            out.append((s, e))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def total_seconds(intervals: Iterable[Interval]) -> float:
    return sum((e - s).total_seconds() for s, e in intervals)


def intervals_where(
    events: Iterable[Event],
    predicate: Callable[[Dict[str, Any]], bool],
    start: datetime,
    end: datetime,
) -> List[Interval]:
    spans = []
    for event in events:
        if not predicate(event.get("data") or {}):
            continue
        clipped = clip(event_span(event), start, end)
        if clipped:
            spans.append(clipped)
    return merge(spans)


def _is_active(data: Dict[str, Any]) -> bool:
    return data.get("status") == "not-afk"


def _is_afk(data: Dict[str, Any]) -> bool:
    return data.get("status") == "afk"


def activity_report(afk_events: List[Event], start: datetime, end: datetime) -> Dict:
    active = intervals_where(afk_events, _is_active, start, end)
    afk = intervals_where(afk_events, _is_afk, start, end)
    return {
        "active_seconds": total_seconds(active),
        "afk_seconds": total_seconds(afk),
    }


def _grouped_sessions(
    events: List[Event],
    predicate: Callable[[Dict[str, Any]], bool],
    key: Callable[[Dict[str, Any]], str],
    start: datetime,
    end: datetime,
) -> Dict[str, List[Interval]]:
    """Group matching event spans by key and merge them into sessions."""
    spans: Dict[str, List[Interval]] = {}
    for event in events:
        data = event.get("data") or {}
        if not predicate(data):
            continue
        clipped = clip(event_span(event), start, end)
        if clipped:
            spans.setdefault(key(data), []).append(clipped)
    return {k: merge(v, SESSION_MERGE_GAP) for k, v in spans.items()}


def _in_meeting(data: Dict[str, Any]) -> bool:
    return data.get("in_meeting") is True


def meeting_report(
    meeting_events: List[Event],
    afk_events: List[Event],
    start: datetime,
    end: datetime,
) -> Dict:
    """Time in meetings per app, split into active (not-AFK) and idle time.

    Session merging (for the meeting count) bridges short gaps, but the time
    totals only count the seconds that were actually reported as in a meeting.
    """
    active = intervals_where(afk_events, _is_active, start, end)
    sessions = _grouped_sessions(
        meeting_events, _in_meeting, lambda d: d.get("app") or "unknown", start, end
    )
    exact = {
        app: intervals_where(
            meeting_events,
            lambda d, app=app: _in_meeting(d) and (d.get("app") or "unknown") == app,
            start,
            end,
        )
        for app in sessions
    }

    apps = []
    for app in sorted(sessions):
        in_meeting = exact[app]
        total = total_seconds(in_meeting)
        active_s = total_seconds(intersect(in_meeting, active))
        apps.append(
            {
                "app": app,
                "meetings": len(sessions[app]),
                "total_seconds": total,
                "active_seconds": active_s,
                "idle_seconds": max(total - active_s, 0.0),
                "sessions": [
                    {"start": s.isoformat(), "end": e.isoformat()}
                    for s, e in sessions[app]
                ],
            }
        )
    apps.sort(key=lambda a: a["total_seconds"], reverse=True)

    all_meeting = merge(i for v in exact.values() for i in v)
    total = total_seconds(all_meeting)
    active_s = total_seconds(intersect(all_meeting, active))
    return {
        "total_seconds": total,
        "active_seconds": active_s,
        "idle_seconds": max(total - active_s, 0.0),
        "meetings": sum(a["meetings"] for a in apps),
        "apps": apps,
    }


def _is_remote(data: Dict[str, Any]) -> bool:
    return data.get("remote") is True


def _remote_key(data: Dict[str, Any]) -> str:
    if data.get("type") == "rdp":
        return "rdp"
    return str(data.get("tool") or data.get("type") or "unknown")


CONFIDENCE_RANK = {"likely": 1, "confirmed": 2, "exact": 3}


def remote_report(remote_events: List[Event], start: datetime, end: datetime) -> Dict:
    """Time the PC was controlled remotely, per tool, with who connected."""
    by_tool = _grouped_sessions(remote_events, _is_remote, _remote_key, start, end)
    # One row per session, not per raw event: events of the same tool and
    # remote client separated by short gaps (agent restart, a change in the
    # injected-input ratio or confidence) belong to one session.
    rows: List[Dict[str, Any]] = []
    spans = []
    for event in remote_events:
        data = event.get("data") or {}
        if not _is_remote(data):
            continue
        clipped = clip(event_span(event), start, end)
        if clipped:
            spans.append((clipped, data))
    spans.sort(key=lambda item: item[0][0])
    for (s_start, s_end), data in spans:
        key = (_remote_key(data), data.get("client_name"), data.get("client_ip"))
        last = rows[-1] if rows else None
        if (last is not None and last["_key"] == key
                and s_start - last["_end"] <= SESSION_MERGE_GAP):
            last["_end"] = max(last["_end"], s_end)
            last["_covered"].append((s_start, s_end))
            if CONFIDENCE_RANK.get(data.get("confidence"), 0) > CONFIDENCE_RANK.get(
                    last["confidence"], 0):
                last["confidence"] = data.get("confidence")
            continue
        rows.append({"_key": key, "_start": s_start, "_end": s_end,
                     "_covered": [(s_start, s_end)], "confidence": data.get("confidence")})
    sessions = [
        {
            "start": row["_start"].isoformat(),
            "end": row["_end"].isoformat(),
            # time actually reported as remote (short gaps are not counted)
            "seconds": total_seconds(merge(row["_covered"])),
            "tool": row["_key"][0],
            "client_name": row["_key"][1],
            "client_ip": row["_key"][2],
            "confidence": row["confidence"],
        }
        for row in rows
    ]
    total = total_seconds(intervals_where(remote_events, _is_remote, start, end))
    return {
        "total_seconds": total,
        "tools": {
            tool: {
                "sessions": len(spans),
                "total_seconds": total_seconds(
                    intervals_where(
                        remote_events,
                        lambda d, tool=tool: _is_remote(d) and _remote_key(d) == tool,
                        start,
                        end,
                    )
                ),
            }
            for tool, spans in by_tool.items()
        },
        "sessions": sessions,
    }


def vpn_report(vpn_events: List[Event], start: datetime, end: datetime) -> Dict:
    on = intervals_where(vpn_events, lambda d: d.get("vpn") is True, start, end)
    approved = intervals_where(
        vpn_events,
        lambda d: d.get("vpn") is True and d.get("approved") is True,
        start,
        end,
    )
    total = total_seconds(on)
    approved_s = total_seconds(approved)
    return {
        "total_seconds": total,
        "approved_seconds": approved_s,
        "other_seconds": max(total - approved_s, 0.0),
    }


def _latest(events: List[Event]) -> Optional[Event]:
    if not events:
        return None
    return max(events, key=lambda e: event_span(e)[1])


def _current(
    events: List[Event], now: datetime, grace: timedelta = ONLINE_GRACE
) -> Tuple[Optional[Dict[str, Any]], Optional[datetime]]:
    """Return (data, started_at) of the latest event if it is still live."""
    latest = _latest(events)
    if latest is None:
        return None, None
    start, end = event_span(latest)
    if now - end > grace:
        return None, None
    return latest.get("data") or {}, start


def live_status(latest_by_watcher: Dict[str, List[Event]], now: datetime) -> Dict:
    """Current status of one device from the latest events of each watcher.

    ``latest_by_watcher`` maps "afk"/"meeting"/"remote"/"vpn"/"input" to a
    short list of that watcher's most recent events.
    """
    ends = [
        event_span(e)[1] for events in latest_by_watcher.values() for e in events
    ]
    last_seen = max(ends) if ends else None
    online = last_seen is not None and now - last_seen <= ONLINE_GRACE

    status: Dict[str, Any] = {
        "online": online,
        "last_seen": last_seen.isoformat() if last_seen else None,
        "activity": "offline",
        "meeting": None,
        "remote": None,
        "vpn": None,
    }
    if not online:
        return status

    afk, afk_since = _current(latest_by_watcher.get("afk", []), now, AFK_GRACE)
    if afk and afk.get("status") in ("afk", "not-afk"):
        status["activity"] = "active" if afk["status"] == "not-afk" else "afk"
        status["activity_since"] = afk_since.isoformat() if afk_since else None
    else:
        status["activity"] = "unknown"

    meeting, since = _current(latest_by_watcher.get("meeting", []), now)
    if meeting and meeting.get("in_meeting") is True:
        status["meeting"] = {
            "app": meeting.get("app"),
            "platform": meeting.get("platform"),
            "since": since.isoformat() if since else None,
            "seconds": (now - since).total_seconds() if since else None,
        }

    remote, since = _current(latest_by_watcher.get("remote", []), now)
    if remote and remote.get("remote") is True:
        status["remote"] = {
            "type": remote.get("type"),
            "tool": _remote_key(remote),
            "client_name": remote.get("client_name"),
            "client_ip": remote.get("client_ip"),
            "confidence": remote.get("confidence"),
            "since": since.isoformat() if since else None,
            "seconds": (now - since).total_seconds() if since else None,
        }

    vpn, since = _current(latest_by_watcher.get("vpn", []), now)
    if vpn and vpn.get("vpn") is True:
        status["vpn"] = {
            "product": vpn.get("product"),
            "tunnel": vpn.get("tunnel"),
            "approved": vpn.get("approved"),
            "since": since.isoformat() if since else None,
        }
    return status


def day_report(
    events_by_watcher: Dict[str, List[Event]], start: datetime, end: datetime
) -> Dict:
    afk = events_by_watcher.get("afk", [])
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "activity": activity_report(afk, start, end),
        "meetings": meeting_report(events_by_watcher.get("meeting", []), afk, start, end),
        "remote": remote_report(events_by_watcher.get("remote", []), start, end),
        "vpn": vpn_report(events_by_watcher.get("vpn", []), start, end),
    }
