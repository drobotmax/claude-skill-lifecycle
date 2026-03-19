#!/usr/bin/env python3
"""
Skill Health Aggregator - reads skill-executions.jsonl and generates skill-health.json.

Usage:
  python3 skill-health-aggregate.py              # all data
  python3 skill-health-aggregate.py --days 7     # last 7 days
  python3 skill-health-aggregate.py --days 30    # last 30 days

Part of claude-skill-lifecycle: https://github.com/drobotmax/claude-skill-lifecycle
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path(os.environ.get("CLAUDE_SKILL_DATA", Path.home() / ".claude" / "skill-lifecycle"))
EXECUTIONS_FILE = DATA_DIR / "skill-executions.jsonl"
OUTPUT_FILE = DATA_DIR / "skill-health.json"


def load_executions(days: int = 0) -> list:
    """Load executions from JSONL, optionally filtered by days."""
    if not EXECUTIONS_FILE.exists():
        return []

    cutoff = None
    if days > 0:
        cutoff = datetime.now().astimezone() - timedelta(days=days)

    entries = []
    with open(EXECUTIONS_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            if cutoff and entry.get("ts"):
                try:
                    ts = datetime.fromisoformat(entry["ts"])
                    if ts < cutoff:
                        continue
                except (ValueError, TypeError):
                    pass

            entries.append(entry)

    return entries


def aggregate(entries: list) -> dict:
    """Aggregate executions into per-skill health metrics."""
    skills = defaultdict(lambda: {
        "total": 0, "completed": 0, "errors": 0, "aborted": 0,
        "positive": 0, "negative": 0, "neutral": 0,
        "tokens_total": 0, "duration_total": 0, "last_used": "",
        "current_version": "", "versions_seen": [],
        "error_samples": [], "negative_samples": [],
    })

    for e in entries:
        name = e.get("skill", "unknown")
        s = skills[name]
        s["total"] += 1

        outcome = e.get("outcome", "completed")
        if outcome == "error":
            s["errors"] += 1
            if e.get("error") and len(s["error_samples"]) < 3:
                s["error_samples"].append(e["error"][:100])
        elif outcome == "aborted":
            s["aborted"] += 1
        else:
            s["completed"] += 1

        feedback = e.get("feedback", "neutral")
        s[feedback] = s.get(feedback, 0) + 1
        if feedback == "negative" and len(s["negative_samples"]) < 3:
            raw = e.get("feedback_raw", "")
            if raw:
                s["negative_samples"].append(raw[:100])

        s["tokens_total"] += e.get("tokens_out", 0)
        s["duration_total"] += e.get("duration_s", 0)

        ts = e.get("ts", "")
        if ts > s["last_used"]:
            s["last_used"] = ts

        ver = e.get("version", "")
        if ver and ver not in s["versions_seen"]:
            s["versions_seen"].append(ver)
        if ver:
            s["current_version"] = ver

    result = {}
    for name, s in skills.items():
        total = s["total"]
        result[name] = {
            "total": total,
            "completed": s["completed"],
            "errors": s["errors"],
            "aborted": s["aborted"],
            "error_rate": round(s["errors"] / total, 2) if total else 0,
            "negative_rate": round(s["negative"] / total, 2) if total else 0,
            "positive_rate": round(s["positive"] / total, 2) if total else 0,
            "avg_tokens": round(s["tokens_total"] / total) if total else 0,
            "avg_duration_s": round(s["duration_total"] / total) if total else 0,
            "last_used": s["last_used"][:10] if s["last_used"] else "never",
            "current_version": s["current_version"],
            "versions_seen": s["versions_seen"],
            "error_samples": s["error_samples"],
            "negative_samples": s["negative_samples"],
        }

    return result


def main():
    days = 0
    if "--days" in sys.argv:
        idx = sys.argv.index("--days")
        if idx + 1 < len(sys.argv):
            try:
                days = int(sys.argv[idx + 1])
            except ValueError:
                pass

    entries = load_executions(days)
    now = datetime.now().astimezone().strftime("%Y-%m-%d")

    if not entries:
        print("No skill executions found.", file=sys.stderr)
        report = {"updated": now, "total_executions": 0, "skills": {}}
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(0)

    skills_data = aggregate(entries)

    total = sum(s["total"] for s in skills_data.values())
    total_errors = sum(s["errors"] for s in skills_data.values())
    total_negative = sum(1 for e in entries if e.get("feedback") == "negative")

    report = {
        "updated": now,
        "period_days": days if days else "all",
        "total_executions": total,
        "total_errors": total_errors,
        "total_negative_feedback": total_negative,
        "unique_skills": len(skills_data),
        "skills": dict(sorted(skills_data.items(), key=lambda x: x[1]["total"], reverse=True)),
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2))

    print(f"Skill health: {total} executions, {len(skills_data)} skills, "
          f"{total_errors} errors, {total_negative} negative feedback", file=sys.stderr)
    print(f"Report: {OUTPUT_FILE}", file=sys.stderr)

    for name, s in skills_data.items():
        if s["error_rate"] > 0.15:
            print(f"  Warning: {name}: error rate {s['error_rate']:.0%}", file=sys.stderr)
        if s["negative_rate"] > 0.20:
            print(f"  Warning: {name}: negative feedback {s['negative_rate']:.0%}", file=sys.stderr)


if __name__ == "__main__":
    main()
