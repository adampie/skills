#!/usr/bin/env python3
"""Collect one time window of activity from this machine, as JSON.

Reads shell history (Atuin), Claude Code transcripts and git commits. Counting
happens here because repetition is the whole signal, and a model skimming raw
history miscounts it. Every source is read only and optional: one that is
missing or broken is reported in its own "status" and the others still run.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import clip, parse_time

TIMEOUT = 60
TOP = 40
IDLE = timedelta(minutes=10)

# Commands that move around or look, which would drown the sequences.
NOISE = {"cd", "ls", "ll", "la", "pwd", "clear", "exit", "cat", "echo", "which", "history", "z", "less", "man"}
# How many words after the program still say what the command does.
SUBCOMMANDS = {
    **dict.fromkeys(
        ("git", "kubectl", "helm", "terraform", "tofu", "cargo", "go", "brew", "make", "just", "task",
         "devenv", "nix", "uv", "pip", "poetry", "bundle", "rails", "yarn", "bun", "systemctl", "flyctl", "claude",
         "mise", "argocd", "flux", "vercel"), 1),
    **dict.fromkeys(("docker", "gh", "aws", "gcloud", "az", "npm", "pnpm", "linear", "op", "vault"), 2),
}
# Options whose value is a separate word, so that it is not read as a subcommand.
VALUE_OPTIONS = {"-C", "-c", "-n", "-f", "-R", "--namespace", "--context", "--profile", "--region", "--repo",
                 "--project", "--kubeconfig", "--prefix", "--filter"}
INTERPRETERS = {"python", "python3", "node", "bash", "sh", "zsh", "ruby", "deno", "tsx"}
AGENTS = {"claude", "claude-code", "codex", "copilot", "gemini", "opencode", "hermes", "kiro", "amp", "cursor", "pi"}


# --- shell ---------------------------------------------------------------


def _simple_template(words: list[str]) -> str:
    while words and (re.match(r"^\w+=", words[0]) or words[0] in ("sudo", "time", "command", "env", "noglob")):
        words = words[1:]
    if not words:
        return ""
    program = os.path.basename(words[0])
    if program in ("do", "done", "then", "fi", "else"):
        return ""
    wanted = SUBCOMMANDS.get(program, 1 if program in INTERPRETERS else 0)
    kept, skip = [], False
    for word in words[1:]:
        if len(kept) >= wanted:
            break
        if skip:
            skip = False
        elif word.startswith("-"):
            if program in INTERPRETERS and word in ("-c", "-e"):
                break
            skip = word in VALUE_OPTIONS
        elif program in INTERPRETERS:
            kept.append(os.path.basename(word))
        elif re.match(r"^[A-Za-z][\w:.-]*$", word):
            kept.append(word)
        else:
            break
    return " ".join([program, *kept])


def template(command: str) -> str:
    """Reduce a command to what it does, dropping the arguments that vary."""
    # Only the first line: the rest of a multi-line command is usually data.
    line = command.strip().split("\n", 1)[0]
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return clip(_simple_template(line.split()), 120)
    out, words = [], []
    for token in [*tokens, ";"]:
        if token in ("&&", "||", "|", ";", "&", "|&"):
            simple = _simple_template(words)
            if simple:
                out.append(simple)
                out.append("|" if token.startswith("|") and token != "||" else "&&")
            words = []
        else:
            words.append(token)
    return clip(" ".join(out[:-1]), 120)


def _atuin(args: list[str]) -> subprocess.CompletedProcess:
    # A session id must be set or some filter modes refuse to run.
    env = {"ATUIN_SESSION": "0" * 32, **os.environ}
    return subprocess.run(["atuin", *args], capture_output=True, text=True, timeout=TIMEOUT, env=env)


def read_atuin(start: datetime, end: datetime) -> list[dict]:
    # Without --include-duplicates Atuin returns each distinct command once,
    # which would hide every repetition. --filter-mode overrides a configured
    # default that may cover only this session or directory.
    result = _atuin(["search", "--include-duplicates", "--filter-mode", "global", "--style", "ndjson",
                     "--after", start.isoformat(), "--before", end.isoformat()])
    rows = []
    # Atuin exits 1 with nothing on stderr when no command matched.
    if result.returncode == 0 or (result.returncode == 1 and not result.stderr.strip()):
        for line in result.stdout.splitlines():
            entry = json.loads(line)
            rows.append({
                "time": parse_time(entry["timestamp"]),
                "exit": entry["exit"],
                "seconds": max(entry["duration_ns"], 0) / 1e9,
                "cwd": entry["cwd"],
                "session": entry["session"],
                "command": entry["command"],
                "agent": entry.get("author_kind") == "agent" or str(entry.get("author")).lower() in AGENTS,
            })
    else:
        # An older Atuin rejects those options. `history list` has no date
        # filter and no duration in a fixed unit, but does list every run.
        fields = "\x1f".join(("{time}", "{exit}", "{directory}", "{command}"))
        result = _atuin(["history", "list", "--print0", "--timezone", "+0", "--format", fields])
        if result.returncode != 0:
            raise RuntimeError(clip(result.stderr, 200) or f"atuin exited {result.returncode}")
        for line in result.stdout.split("\0"):
            if line.count("\x1f") < 3:
                continue
            when, code, cwd, command = line.strip("\n").split("\x1f", 3)
            stamp = datetime.fromisoformat(when.strip()).replace(tzinfo=timezone.utc)
            rows.append({"time": stamp, "exit": int(code), "seconds": None, "cwd": cwd, "session": cwd,
                         "command": command, "agent": False})
    return sorted((r for r in rows if start <= r["time"] < end), key=lambda r: r["time"])


def find_sequences(by_session: dict[str, list[str]]) -> list[dict]:
    counts: Counter = Counter()
    for steps in by_session.values():
        for size in range(2, 6):
            last_end: dict[tuple, int] = {}
            for i in range(len(steps) - size + 1):
                gram = tuple(steps[i : i + size])
                if len(set(gram)) > 1 and i >= last_end.get(gram, 0):
                    counts[gram] += 1
                    last_end[gram] = i + size
    repeated = {g: n for g, n in counts.items() if n >= 3}

    def covered(gram: tuple) -> bool:
        return any(
            len(other) > len(gram) and n >= repeated[gram]
            and any(other[i : i + len(gram)] == gram for i in range(len(other) - len(gram) + 1))
            for other, n in repeated.items()
        )

    # A loop of steps also matches from its second and third step. Most frequent
    # first, so the version that starts where the person starts is the one kept.
    kept: list[tuple] = []
    for gram in sorted((g for g in repeated if not covered(g)), key=lambda g: (-repeated[g], -len(g))):
        rotations = {gram[i:] + gram[:i] for i in range(len(gram))}
        if rotations.isdisjoint(kept):
            kept.append(gram)
    return [{"steps": list(g), "count": repeated[g]} for g in kept[:15]]


def collect_shell(start: datetime, end: datetime) -> tuple[dict, set[str]]:
    if not shutil.which("atuin"):
        return {"status": "unavailable", "detail": "atuin is not on PATH"}, set()
    rows = read_atuin(start, end)
    mine = [r for r in rows if not r["agent"]]
    groups: dict[str, list[dict]] = defaultdict(list)
    by_session: dict[str, list[str]] = defaultdict(list)
    for row in mine:
        name = template(row["command"])
        if not name:
            continue
        groups[name].append(row)
        steps = by_session[row["session"]]
        if name.split()[0] not in NOISE and (not steps or steps[-1] != name):
            steps.append(name)
    ranked = sorted(groups.items(), key=lambda kv: -len(kv[1]))
    commands = []
    for name, runs in ranked[:TOP]:
        seconds = [r["seconds"] for r in runs if r["seconds"] is not None]
        commands.append({
            "command": name,
            "count": len(runs),
            "failed": sum(r["exit"] not in (0, -1) for r in runs),
            "run_minutes": round(sum(seconds) / 60, 1) if seconds else None,
            "directories": len({r["cwd"] for r in runs}),
            "example": clip(runs[-1]["command"], 160),
        })
    exact = Counter(clip(r["command"], 160) for r in mine if len(r["command"].split()) > 2)
    return {
        "status": "ok",
        "commands_run": len(mine),
        "agent_commands_run": len(rows) - len(mine),
        "commands": commands,
        "commands_omitted": max(len(ranked) - TOP, 0),
        "typed_identically": [{"command": c, "count": n} for c, n in exact.most_common(15) if n >= 3],
        "sequences": find_sequences(by_session),
    }, {r["cwd"] for r in mine}


# --- Claude Code sessions ------------------------------------------------


def _prompt_text(entry: dict) -> str | None:
    """Return what the person typed, or None for anything the harness wrote."""
    if entry.get("isMeta") or entry.get("isSidechain") or entry.get("isCompactSummary"):
        return None
    if (entry.get("origin") or {}).get("kind", "human") != "human":
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(content, str):
        return None
    content = re.sub(r"<system-reminder>.*?</system-reminder>", "", content, flags=re.S).strip()
    name = re.search(r"<command-name>\s*/?(.*?)\s*</command-name>", content, re.S)
    if name:
        args = re.search(r"<command-args>(.*?)</command-args>", content, re.S)
        content = f"/{name.group(1)} {args.group(1) if args else ''}".strip()
    elif content.startswith(("<", "Caveat:", "[Request interrupted")):
        return None
    # This skill's own invocation is not work.
    if not content or re.search(r"^/toil\b|\btoil:toil\b", content):
        return None
    return content


def collect_sessions(start: datetime, end: datetime) -> tuple[dict, set[str]]:
    root = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    if not root.is_dir():
        return {"status": "unavailable", "detail": f"no transcripts at {root}"}, set()
    sessions, directories, unreadable = [], set(), 0
    # One level down only: subagent transcripts sit deeper and are not prompts.
    for path in root.glob("*/*.jsonl"):
        try:
            if path.stat().st_mtime < start.timestamp():
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            unreadable += 1
            continue
        times, prompts, tools, cwd = [], [], Counter(), None
        for line in lines:
            try:
                entry = json.loads(line)
                if entry.get("type") not in ("user", "assistant"):
                    continue
                when = parse_time(entry["timestamp"])
            except (ValueError, KeyError, AttributeError):
                continue
            if not start <= when < end:
                continue
            times.append(when)
            cwd = cwd or entry.get("cwd")
            if entry["type"] == "user":
                text = _prompt_text(entry)
                if text:
                    prompts.append(text)
            else:
                for block in (entry.get("message") or {}).get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        tools[block.get("name", "?")] += 1
        if not prompts:
            continue
        times.sort()
        active = sum((min(b - a, IDLE) for a, b in zip(times, times[1:])), timedelta())
        if cwd:
            directories.add(cwd)
        sessions.append({
            "project": os.path.basename(cwd or path.parent.name),
            "started": times[0].astimezone().isoformat(timespec="minutes"),
            "active_minutes": round(active.total_seconds() / 60),
            "prompt_count": len(prompts),
            "prompts": [clip(p, 240) for p in prompts[:12]],
            "tools": dict(tools.most_common(6)),
        })
    sessions.sort(key=lambda s: s["started"])
    result = {"status": "ok", "session_count": len(sessions), "sessions": sessions[:TOP],
              "sessions_omitted": max(len(sessions) - TOP, 0)}
    if unreadable:
        result["unreadable_files"] = unreadable
    return result, directories


# --- git -----------------------------------------------------------------


def _git(directory: str, *args: str) -> str | None:
    result = subprocess.run(["git", "-C", directory, *args], capture_output=True, text=True, timeout=TIMEOUT)
    return result.stdout.strip() if result.returncode == 0 else None


def collect_git(start: datetime, end: datetime, directories: set[str]) -> dict:
    if not shutil.which("git"):
        return {"status": "unavailable", "detail": "git is not on PATH"}
    # Keyed by the shared .git directory, so worktrees are counted once.
    repos: dict[str, str] = {}
    for directory in sorted(directories):
        if os.path.isdir(directory):
            common = _git(directory, "rev-parse", "--path-format=absolute", "--git-common-dir")
            if common:
                repos.setdefault(common, directory)
    if not repos:
        return {"status": "unavailable", "detail": "no repository among the directories used in this window"}
    found = []
    for common, directory in repos.items():
        email = _git(directory, "config", "user.email")
        if not email:
            continue
        log = _git(directory, "log", "--all", "--no-merges", "--fixed-strings", f"--author={email}",
                   f"--since={start.isoformat()}", f"--until={end.isoformat()}", "--format=%s")
        if log:
            subjects = log.splitlines()
            name = Path(common).parent.name if Path(common).name == ".git" else Path(common).stem
            found.append({"repository": name, "commits": len(subjects),
                          "subjects": [clip(s, 120) for s in subjects[:20]]})
    return {"status": "ok", "repositories_checked": len(repos), "repositories": found}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="start", required=True, help="start of the window, ISO 8601")
    parser.add_argument("--to", dest="end", required=True, help="end of the window, ISO 8601")
    args = parser.parse_args()
    try:
        start, end = parse_time(args.start), parse_time(args.end)
    except ValueError as error:
        sys.exit(f"error: {error}")
    if start >= end:
        sys.exit("error: --from must be before --to")

    output: dict = {"from": args.start, "to": args.end}
    directories: set[str] = set()
    for name, collector in (("shell", collect_shell), ("sessions", collect_sessions)):
        try:
            output[name], seen = collector(start, end)
            directories |= seen
        except Exception as error:  # one broken source must not cost the others
            output[name] = {"status": "error", "detail": clip(f"{type(error).__name__}: {error}", 200)}
    try:
        output["git"] = collect_git(start, end, directories)
    except Exception as error:
        output["git"] = {"status": "error", "detail": clip(f"{type(error).__name__}: {error}", 200)}
    json.dump(output, sys.stdout, indent=1, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
