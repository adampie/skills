#!/usr/bin/env python3
"""The long-term log behind the toil skill.

    worklog.py window [--date DATE]        the time window the next record covers
    worklog.py trends [--by day|week|month] [--last N]
    worklog.py record < record.json        validate, save, and print the report
    worklog.py mark PATTERN STATUS [--note TEXT]
    worklog.py merge OLD_PATTERN NEW_PATTERN

Files live in $TOIL_HOME, by default ~/.local/share/toil:

    days/DATE.json      one record per run, the source of every total
    suggestions.json    one suggestion per pattern, with its status
    reports/DATE.md     what `record` printed

Totals are always derived from days/, so nothing can drift out of step.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from common import clip, parse_time

STATUSES = ("proposed", "accepted", "done", "dismissed")
KINDS = ("toil", "work")
SOURCE_STATES = ("ok", "unavailable", "error")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\Z")
MAX_WINDOW = timedelta(days=7)
MAX_SUGGESTIONS = 3


def fail(*messages: str) -> None:
    for message in messages:
        print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


# --- storage -------------------------------------------------------------


def home() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(os.environ.get("TOIL_HOME") or Path(data) / "toil").expanduser().absolute()


def prepare(root: Path) -> None:
    """Create the log privately, and never where a commit could publish it."""
    existing = next(p for p in (root, *root.parents) if p.is_dir())
    try:
        inside = subprocess.run(["git", "-C", str(existing), "rev-parse", "--is-inside-work-tree"],
                                capture_output=True, text=True)
        ignored = subprocess.run(["git", "-C", str(existing), "check-ignore", "-q", str(root / "days" / "x.json")],
                                 capture_output=True)
    except FileNotFoundError:
        pass
    else:
        if inside.stdout.strip() == "true" and ignored.returncode != 0:
            fail(f"{root} is inside a git repository that does not ignore it, and the log holds private work data. "
                 "Set TOIL_HOME to a folder outside any repository, or ignore this one.")
    old_mask = os.umask(0o077)
    try:
        for name in ("days", "reports"):
            (root / name).mkdir(parents=True, exist_ok=True)
    finally:
        os.umask(old_mask)


def write(path: Path, text: str) -> None:
    # mkstemp creates the file readable by its owner only.
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def write_json(path: Path, value: object) -> None:
    write(path, json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def load_records(root: Path) -> list[dict]:
    records = []
    for path in sorted((root / "days").glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError as error:
            fail(f"{path} is not valid JSON ({error}). Repair or move it; totals would be wrong without it.")
    return records


def load_suggestions(root: Path) -> dict[str, dict]:
    path = root / "suggestions.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        fail(f"{path} is not valid JSON ({error})")
        raise  # unreachable, for type checkers


def record_date(end: datetime) -> str:
    """A record belongs to the day its window ends in; midnight ends the day before."""
    return (end - timedelta(seconds=1)).date().isoformat()


# --- window --------------------------------------------------------------


def midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day).astimezone()


def cmd_window(root: Path, args: argparse.Namespace) -> None:
    records = load_records(root)
    now = datetime.now().astimezone().replace(microsecond=0)
    today = now.date().isoformat()
    try:
        day = date.fromisoformat(args.date) if args.date else now.date()
    except ValueError:
        fail(f"{args.date!r} is not a date like 2026-01-31")
    key = day.isoformat()
    if key > today:
        fail(f"{key} is in the future")
    note = None
    existing = next((r for r in records if r["date"] == key), None)
    earlier = [r for r in records if r["date"] < key]
    later = [r for r in records if r["date"] > key]
    end = now if key == today else midnight(day + timedelta(days=1))
    if existing:
        start = parse_time(existing["from"])
        end = now if key == today else parse_time(existing["to"])
        note = f"{key} is already recorded; recording this window again replaces it"
    elif key == today:
        # Start where the last run stopped, so evenings, weekends and missed
        # runs are covered once and only once.
        start = parse_time(earlier[-1]["to"]) if earlier else midnight(day)
        if end - start > MAX_WINDOW:
            note = f"nothing is logged from {start.isoformat()} until this window; backfill a day with --date"
            start = end - MAX_WINDOW
    else:
        start = midnight(day)
        if earlier:
            start = max(start, parse_time(earlier[-1]["to"]))
        if later:
            end = min(end, parse_time(later[0]["from"]))
        if start >= end:
            fail(f"{key} is already covered by the record that follows it")
    print(json.dumps({"date": key, "from": start.astimezone().isoformat(), "to": end.astimezone().isoformat(),
                      "hours": round((end - start).total_seconds() / 3600, 1),
                      "records_so_far": len(records), "note": note}, indent=1))


# --- totals --------------------------------------------------------------


def totals(records: list[dict]) -> dict[str, dict]:
    """Per pattern: count, minutes, and the records it appeared in."""
    out: dict[str, dict] = {}
    for record in records:
        for item in record["activities"]:
            entry = out.setdefault(item["pattern"], {"count": 0, "minutes": 0, "dates": []})
            entry["count"] += item["count"]
            entry["minutes"] += item["minutes"] or 0
            entry["title"], entry["kind"] = item["title"], item["kind"]
            entry["dates"].append(record["date"])
    return out


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def cell(entry: dict | None) -> str:
    return f"{entry['count']}x {entry['minutes']:g}m" if entry else "-"


def period_of(day: str, by: str) -> str:
    if by == "day":
        return day
    if by == "month":
        return day[:7]
    year, week, _ = date.fromisoformat(day).isocalendar()
    return f"{year}-W{week:02}"


def cmd_trends(root: Path, args: argparse.Namespace) -> None:
    records = load_records(root)
    suggestions = load_suggestions(root)
    if not records:
        print("The log is empty.")
        return
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        grouped[period_of(record["date"], args.by)].append(record)
    periods = sorted(grouped)[-args.last:]
    shown = [r for p in periods for r in grouped[p]]
    per_period = {p: totals(grouped[p]) for p in periods}
    overall = totals(shown)

    print(f"Log: {root}")
    print(f"Showing {len(shown)} of {len(records)} records, {shown[0]['date']} to {shown[-1]['date']}, by {args.by}.")
    print("Cells are count and estimated minutes. Compare periods only where the coverage matches.\n")
    print("| | " + " | ".join(periods) + " | Total |")
    print("| --- |" + " --- |" * (len(periods) + 1))
    print("| records | " + " | ".join(str(len(grouped[p])) for p in periods) + f" | {len(shown)} |")
    for name in sorted({s for r in shown for s in r["sources"]}):
        def coverage(rs: list[dict]) -> str:
            return f"{sum(r['sources'].get(name, {}).get('status') == 'ok' for r in rs)}/{len(rs)}"
        print(f"| source {name} | " + " | ".join(coverage(grouped[p]) for p in periods) + f" | {coverage(shown)} |")
    for kind, heading in (("toil", "Repeated and manual"), ("work", "Other work")):
        names = sorted((n for n in overall if overall[n]["kind"] == kind),
                       key=lambda n: (-overall[n]["minutes"], -overall[n]["count"], n))
        if not names:
            continue
        print(f"\n## {heading}\n")
        print("| Pattern | Title | " + " | ".join(periods) + " | Total | Records | Last | Suggestion |")
        print("| --- | --- |" + " --- |" * (len(periods) + 4))
        for name in names:
            entry = overall[name]
            status = suggestions.get(name, {}).get("status", "-")
            print(f"| {name} | {entry['title']} | "
                  + " | ".join(cell(per_period[p].get(name)) for p in periods)
                  + f" | {cell(entry)} | {len(entry['dates'])} | {entry['dates'][-1]} | {status} |")
    if suggestions:
        print("\n## Suggestions\n")
        for name, item in sorted(suggestions.items(), key=lambda kv: (STATUSES.index(kv[1]["status"]), kv[0])):
            note = f" Note: {item['note']}" if item.get("note") else ""
            print(f"- {item['status']} since {item['since']}: {name}: {item['title']}.{note}")


# --- record --------------------------------------------------------------


def _number(value: object, low: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= low


def validate(data: dict, records: list[dict], suggestions: dict[str, dict]) -> tuple[dict, list[dict], list[str]]:
    """Return the cleaned record, its suggestions, and every error found."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return {}, [], ["the record must be a JSON object"]
    unknown = set(data) - {"from", "to", "summary", "sources", "activities", "suggestions"}
    if unknown:
        errors.append(f"unknown fields: {', '.join(sorted(unknown))}")
    start = end = None
    try:
        start, end = parse_time(data["from"]), parse_time(data["to"])
        if start >= end:
            errors.append("from must be before to")
        elif end > datetime.now().astimezone() + timedelta(minutes=5):
            errors.append("to is in the future")
    except (KeyError, ValueError, AttributeError, TypeError):
        errors.append("from and to must be the ISO 8601 times that `window` printed")

    def text(value: object, where: str, limit: int) -> str:
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{where} must be a non-empty string")
            return ""
        return clip(value, limit)

    sources = {}
    raw_sources = data.get("sources")
    if not isinstance(raw_sources, dict) or not raw_sources:
        errors.append("sources must name every source that was tried")
        raw_sources = {}
    for name, value in raw_sources.items():
        value = {"status": value} if isinstance(value, str) else value
        if not isinstance(value, dict) or value.get("status") not in SOURCE_STATES:
            errors.append(f"sources.{name}.status must be one of {', '.join(SOURCE_STATES)}")
            continue
        sources[name] = {"status": value["status"]}
        if value.get("detail"):
            sources[name]["detail"] = clip(str(value["detail"]), 200)

    activities, seen = [], set()
    raw = data.get("activities")
    if not isinstance(raw, list):
        errors.append("activities must be a list, empty if nothing happened")
        raw = []
    for i, item in enumerate(raw):
        where = f"activities[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{where} must be an object")
            continue
        pattern = item.get("pattern")
        if not isinstance(pattern, str) or not SLUG.match(pattern) or len(pattern) > 60:
            errors.append(f"{where}.pattern must be a short lowercase-with-hyphens name")
        elif pattern in seen:
            errors.append(f"{where}.pattern {pattern!r} is listed twice; combine them")
        seen.add(pattern if isinstance(pattern, str) else None)
        if item.get("kind") not in KINDS:
            errors.append(f"{where}.kind must be one of {', '.join(KINDS)}")
        if not isinstance(item.get("count"), int) or not _number(item.get("count"), 1):
            errors.append(f"{where}.count must be a whole number from 1")
        minutes = item.get("minutes")
        if minutes is not None and not _number(minutes, 0):
            errors.append(f"{where}.minutes must be a number, or null when there is no basis for one")
        used = item.get("sources")
        if not isinstance(used, list) or not used:
            errors.append(f"{where}.sources must list where this was seen")
            used = []
        for name in used:
            if sources.get(name, {}).get("status") != "ok":
                errors.append(f"{where} cites the source {name!r}, which is not marked ok in sources")
        activities.append({
            "pattern": pattern, "title": text(item.get("title"), f"{where}.title", 100), "kind": item.get("kind"),
            "count": item.get("count"), "minutes": minutes, "sources": used,
            "evidence": text(item.get("evidence"), f"{where}.evidence", 300),
        })

    known = {a["pattern"] for r in records for a in r["activities"]} | seen
    cleaned, proposed = [], data.get("suggestions", [])
    if not isinstance(proposed, list):
        errors.append("suggestions must be a list")
        proposed = []
    if len(proposed) > MAX_SUGGESTIONS:
        errors.append(f"at most {MAX_SUGGESTIONS} suggestions; keep the ones that pay back soonest")
    if len({s.get("pattern") for s in proposed if isinstance(s, dict)}) < len(proposed):
        errors.append("give each pattern one suggestion, and give every suggestion a pattern")
    for i, item in enumerate(proposed):
        where = f"suggestions[{i}]"
        if not isinstance(item, dict):
            continue
        pattern = item.get("pattern")
        if pattern not in known:
            errors.append(f"{where}.pattern {pattern!r} is not an activity in this record or the log")
        before = suggestions.get(pattern) if isinstance(pattern, str) else None
        if before and before["status"] != "proposed" and not item.get("reopen"):
            errors.append(f"{where}: {pattern!r} was marked {before['status']} on {before['since']}. Leave it out, or "
                          "if something has changed since, say what in a \"reopen\" field")
        if not _number(item.get("effort_minutes"), 1):
            errors.append(f"{where}.effort_minutes must be a number from 1")
        if not _number(item.get("saves_minutes_per_week"), 1):
            errors.append(f"{where}.saves_minutes_per_week must be a number from 1")
        cleaned.append({
            "pattern": pattern, "title": text(item.get("title"), f"{where}.title", 100),
            "how": text(item.get("how"), f"{where}.how", 700),
            "effort_minutes": item.get("effort_minutes"), "saves_minutes_per_week": item.get("saves_minutes_per_week"),
            **({"reopen": clip(str(item["reopen"]), 200)} if item.get("reopen") else {}),
        })
    record = {"date": record_date(end) if end else None, "from": data.get("from"), "to": data.get("to"),
              "summary": text(data.get("summary"), "summary", 600), "sources": sources, "activities": activities}
    return record, cleaned, errors


def render(record: dict, fresh: list[dict], records: list[dict], suggestions: dict[str, dict]) -> str:
    history = totals([r for r in records if r["date"] <= record["date"]])
    start, end = parse_time(record["from"]), parse_time(record["to"])
    day = date.fromisoformat(record["date"])
    lines = [f"# Toil report, {day:%A} {day.day} {day:%B %Y}", "", record["summary"], "", "## Automate next", ""]
    if not fresh:
        lines.append("Nothing new worth automating in this window.")
    for i, item in enumerate(fresh, 1):
        weeks = item["effort_minutes"] / item["saves_minutes_per_week"]
        seen = history.get(item["pattern"])
        lines.append(f"{i}. **{item['title']}** (`{item['pattern']}`)  ")
        lines.append(f"   {item['how']}  ")
        line = (f"   About {item['effort_minutes']:g} min to set up, saves about {item['saves_minutes_per_week']:g} "
                f"min a week, pays back in {'under a week' if weeks < 1 else f'{weeks:.1f} weeks'}.")
        if seen:
            line += (f" Logged {seen['count']}x, {seen['minutes']:g} min, in "
                     f"{plural(len(seen['dates']), 'record')} since {seen['dates'][0]}.")
        lines.append(line)
        if item.get("reopen"):
            lines.append(f"   Raised again because: {item['reopen']}")

    def order(items: list[dict]) -> list[dict]:
        return sorted(items, key=lambda a: (-(a["minutes"] or 0), -a["count"]))

    def table_text(value: str) -> str:
        return value.replace("|", "\\|")

    toil = order([a for a in record["activities"] if a["kind"] == "toil"])
    if toil:
        lines += ["", "## Repeated and manual work", "",
                  "| What | This time | Whole log | Evidence |", "| --- | --- | --- | --- |"]
        for a in toil:
            minutes = f", ~{a['minutes']:g} min" if a["minutes"] is not None else ""
            seen = history[a["pattern"]]
            lines.append(f"| {table_text(a['title'])} (`{a['pattern']}`) | {a['count']}x{minutes} | {seen['count']}x, "
                         f"{seen['minutes']:g} min, {plural(len(seen['dates']), 'record')} | {table_text(a['evidence'])} |")
    work = order([a for a in record["activities"] if a["kind"] == "work"])
    if work:
        lines += ["", "## Other work", ""]
        for a in work:
            minutes = f" (~{a['minutes']:g} min)" if a["minutes"] is not None else ""
            lines.append(f"- {a['title']}{minutes}: {a['evidence']}")

    names = {i["pattern"] for i in fresh}
    today = {a["pattern"] for a in record["activities"]}
    relapsed = [n for n, s in suggestions.items() if s["status"] == "done" and s["since"] < record["date"]
                and n in today and n not in names]
    if relapsed:
        lines += ["", "## Automated, but still happening", ""]
        lines += [f"- `{n}`: \"{suggestions[n]['title']}\" was marked done on {suggestions[n]['since']}."
                  for n in relapsed]
    waiting = [n for n, s in suggestions.items() if s["status"] in ("proposed", "accepted") and n not in names]
    if waiting:
        lines += ["", "## Still open from earlier", ""]
        lines += [f"- `{n}`: {suggestions[n]['title']} ({suggestions[n]['status']} {suggestions[n]['since']})"
                  for n in sorted(waiting, key=lambda n: -suggestions[n]["saves_minutes_per_week"])]
    if fresh or waiting:
        lines += ["", "Reply with which to accept, mark done, or dismiss."]
    good = [n for n, s in record["sources"].items() if s["status"] == "ok"]
    bad = [f"{n} ({s.get('detail') or s['status']})" for n, s in record["sources"].items() if s["status"] != "ok"]
    span = f"{start.astimezone():%a %d %b %H:%M} to {end.astimezone():%a %d %b %H:%M}"
    lines += ["", f"Covers {span}. Read: {', '.join(good) or 'nothing'}." + (f" Not read: {'; '.join(bad)}." if bad else "")]
    return "\n".join(lines) + "\n"


def cmd_record(root: Path, args: argparse.Namespace) -> None:
    prepare(root)
    try:
        data = json.load(sys.stdin)
    except ValueError as error:
        fail(f"standard input is not valid JSON: {error}")
    records, suggestions = load_records(root), load_suggestions(root)
    record, fresh, errors = validate(data, records, suggestions)
    if not errors:
        for other in records:
            if other["date"] != record["date"] and parse_time(other["from"]) < parse_time(record["to"]) \
                    and parse_time(record["from"]) < parse_time(other["to"]):
                errors.append(f"this window overlaps the record for {other['date']}, so activity would count twice. "
                              "Use the window that `window` printed")
    if errors:
        fail(*errors, "nothing was saved")
    for item in fresh:
        before = suggestions.get(item["pattern"])
        since = before["since"] if before and before["status"] == "proposed" else record["date"]
        suggestions[item["pattern"]] = {**{k: v for k, v in item.items() if k != "pattern"},
                                        "status": "proposed", "since": since}
    records = sorted([r for r in records if r["date"] != record["date"]] + [record], key=lambda r: r["date"])
    report = render(record, fresh, records, suggestions)
    write_json(root / "days" / f"{record['date']}.json", record)
    if fresh:
        write_json(root / "suggestions.json", suggestions)
    path = root / "reports" / f"{record['date']}.md"
    write(path, report)
    print(report)
    print(f"Saved to {path}")


# --- edits ---------------------------------------------------------------


def cmd_mark(root: Path, args: argparse.Namespace) -> None:
    suggestions = load_suggestions(root)
    if args.pattern not in suggestions:
        fail(f"no suggestion for {args.pattern!r}. Known: {', '.join(sorted(suggestions)) or 'none'}")
    item = suggestions[args.pattern]
    item["status"], item["since"] = args.status, date.today().isoformat()
    if args.note:
        item["note"] = clip(args.note, 300)
    write_json(root / "suggestions.json", suggestions)
    print(f"{args.pattern}: {args.status}")


def cmd_merge(root: Path, args: argparse.Namespace) -> None:
    records, suggestions = load_records(root), load_suggestions(root)
    known = totals(records)
    missing = [p for p in (args.old, args.new) if p not in known]
    if missing or args.old == args.new:
        fail(f"both must be different patterns in the log; not found: {', '.join(missing) or 'none'}")
    if args.old in suggestions and args.new in suggestions:
        fail("both patterns have a suggestion, so one would be lost. Edit suggestions.json first")
    changed = 0
    for record in records:
        old = next((a for a in record["activities"] if a["pattern"] == args.old), None)
        if not old:
            continue
        changed += 1
        target = next((a for a in record["activities"] if a["pattern"] == args.new), None)
        if target:
            target["count"] += old["count"]
            if old["minutes"] is not None:
                target["minutes"] = (target["minutes"] or 0) + old["minutes"]
            target["sources"] = sorted({*target["sources"], *old["sources"]})
            target["evidence"] = clip(f"{target['evidence']}; {old['evidence']}", 600)
            record["activities"].remove(old)
        else:
            old["pattern"], old["title"], old["kind"] = args.new, known[args.new]["title"], known[args.new]["kind"]
        write_json(root / "days" / f"{record['date']}.json", record)
    if args.old in suggestions:
        suggestions[args.new] = suggestions.pop(args.old)
        write_json(root / "suggestions.json", suggestions)
    print(f"merged {args.old} into {args.new} in {plural(changed, 'record')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    window = commands.add_parser("window")
    window.add_argument("--date", help="backfill this past day instead, as YYYY-MM-DD")
    trends = commands.add_parser("trends")
    trends.add_argument("--by", choices=("day", "week", "month"), default="week")
    trends.add_argument("--last", type=int, default=6, help="how many periods to show")
    commands.add_parser("record")
    mark = commands.add_parser("mark")
    mark.add_argument("pattern")
    mark.add_argument("status", choices=STATUSES)
    mark.add_argument("--note")
    merge = commands.add_parser("merge")
    merge.add_argument("old")
    merge.add_argument("new")
    args = parser.parse_args()
    if args.command == "trends" and args.last < 1:
        fail("--last must be at least 1")
    {"window": cmd_window, "trends": cmd_trends, "record": cmd_record,
     "mark": cmd_mark, "merge": cmd_merge}[args.command](home(), args)


if __name__ == "__main__":
    main()
