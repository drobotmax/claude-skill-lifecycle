#!/usr/bin/env python3
"""
Skill Backlog Generator - reads skill-health.json, identifies top problem skills,
outputs actionable items.

Usage:
  python3 skill-backlog.py              # print top-3 issues
  python3 skill-backlog.py --json       # output as JSON
  python3 skill-backlog.py --max 5      # top-5 issues

Part of claude-skill-lifecycle: https://github.com/drobotmax/claude-skill-lifecycle
"""

import json
import os
import sys
from pathlib import Path

DATA_DIR = Path(os.environ.get("CLAUDE_SKILL_DATA", Path.home() / ".claude" / "skill-lifecycle"))
HEALTH_FILE = DATA_DIR / "skill-health.json"


def load_health() -> dict:
    if not HEALTH_FILE.exists():
        print("No skill-health.json found. Run skill-health-aggregate.py first.", file=sys.stderr)
        sys.exit(1)
    return json.loads(HEALTH_FILE.read_text())


def find_issues(health: dict, max_issues: int = 3) -> list:
    """Score skills by urgency and return top issues."""
    skills = health.get("skills", {})
    issues = []

    for name, s in skills.items():
        total = s.get("total", 0)
        if total < 2:
            continue

        score = 0
        reasons = []

        error_rate = s.get("error_rate", 0)
        negative_rate = s.get("negative_rate", 0)
        avg_tokens = s.get("avg_tokens", 0)
        avg_duration = s.get("avg_duration_s", 0)

        if error_rate > 0.15:
            score += error_rate * 100
            reasons.append(f"error rate {error_rate:.0%}")

        if negative_rate > 0.20:
            score += negative_rate * 50
            reasons.append(f"negative feedback {negative_rate:.0%}")

        if avg_tokens > 15000:
            score += (avg_tokens / 1000) * 0.5
            reasons.append(f"avg {avg_tokens:,} tokens/run")

        if avg_duration > 600:
            score += (avg_duration / 60) * 0.3
            reasons.append(f"avg {avg_duration // 60}min/run")

        if score > 0:
            if error_rate > 0.3:
                fix_type = "fix"
            elif negative_rate > 0.4:
                fix_type = "improve"
            elif avg_tokens > 30000:
                fix_type = "optimize"
            else:
                fix_type = "review"

            issues.append({
                "skill": name,
                "score": round(score, 1),
                "reasons": reasons,
                "fix_type": fix_type,
                "version": s.get("current_version", ""),
                "total_runs": total,
                "error_samples": s.get("error_samples", [])[:2],
                "negative_samples": s.get("negative_samples", [])[:2],
            })

    issues.sort(key=lambda x: x["score"], reverse=True)
    return issues[:max_issues]


def main():
    health = load_health()

    max_issues = 3
    if "--max" in sys.argv:
        idx = sys.argv.index("--max")
        if idx + 1 < len(sys.argv):
            try:
                max_issues = int(sys.argv[idx + 1])
            except ValueError:
                pass

    issues = find_issues(health, max_issues)

    if not issues:
        print("All skills healthy. No backlog items needed.")
        return

    if "--json" in sys.argv:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        print(f"Top {len(issues)} skill issues:\n")
        for i, issue in enumerate(issues, 1):
            reasons = ", ".join(issue["reasons"])
            ver = f" v{issue['version']}" if issue["version"] else ""
            print(f"  {i}. [{issue['fix_type'].upper()}] {issue['skill']}{ver} (score {issue['score']})")
            print(f"     {reasons}")
            if issue["error_samples"]:
                print(f"     Errors: {issue['error_samples'][0][:80]}")
            print()


if __name__ == "__main__":
    main()
