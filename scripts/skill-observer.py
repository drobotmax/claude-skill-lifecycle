#!/usr/bin/env python3
"""
Skill Observer - SessionEnd hook for Claude Code.
Parses JSONL transcript, extracts skill execution data,
and appends entries to skill-executions.jsonl.

Input: JSON on stdin from Claude Code SessionEnd hook:
  {"session_id": "...", "transcript_path": "...", "reason": "...", ...}

Output: Append entries to ~/.claude/skill-lifecycle/skill-executions.jsonl

Part of claude-skill-lifecycle: https://github.com/drobotmax/claude-skill-lifecycle
"""

import json
import sys
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter

DATA_DIR = Path(os.environ.get("CLAUDE_SKILL_DATA", Path.home() / ".claude" / "skill-lifecycle"))
LOG_FILE = DATA_DIR / "skill-executions.jsonl"
SKILLS_DIR = Path(os.environ.get("CLAUDE_SKILLS_DIR", Path.home() / ".claude" / "skills"))

# Feedback detection patterns (English + Russian)
NEGATIVE_PATTERNS = re.compile(
    r"wrong|redo|start over|not what|cancel|don't like|no,|bad|incorrect|"
    r"не то|не так(?!\s+как)|нет,|переделай|заново|стоп|отмена|не нравится|"
    r"не надо|неправильно|ошибка|плохо",
    re.IGNORECASE,
)
POSITIVE_PATTERNS = re.compile(
    r"perfect|great|thanks|approved|good|nice|excellent|awesome|love it|"
    r"отлично|супер|спасибо|да,?\s*отправляй|ок,?\s*го|хорошо|класс|"
    r"идеально|круто|замечательно|да,?\s*давай|👍|👏|🔥",
    re.IGNORECASE,
)
ERROR_PATTERNS = re.compile(
    r"error|failed|traceback|exception|timeout|ECONNREFUSED|"
    r"401|403|500|TypeError|KeyError|AttributeError",
    re.IGNORECASE,
)


def get_skill_version(skill_name: str) -> str:
    """Read version from SKILL.md frontmatter."""
    skill_md = SKILLS_DIR / skill_name / "SKILL.md"
    if not skill_md.exists():
        return ""
    try:
        content = skill_md.read_text(errors="ignore")
        parts = content.split("---", 2)
        if len(parts) >= 3:
            m = re.search(r"^version:\s*(.+)", parts[1], re.MULTILINE)
            if m:
                return m.group(1).strip()
    except Exception:
        pass
    return ""


def parse_timestamp(ts_str: str) -> str:
    """Parse ISO timestamp to local time string."""
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        return ts.astimezone().isoformat()
    except (ValueError, TypeError):
        return datetime.now().astimezone().isoformat()


def classify_feedback(text: str) -> str:
    """Classify user feedback as positive/negative/neutral."""
    if not text or len(text.strip()) < 2:
        return "neutral"
    if "<system-reminder>" in text or "<ide_" in text:
        return "neutral"
    if NEGATIVE_PATTERNS.search(text):
        return "negative"
    if POSITIVE_PATTERNS.search(text):
        return "positive"
    return "neutral"


def extract_skill_executions(transcript_path: str, session_id: str) -> list:
    """Parse JSONL transcript and extract skill execution data."""
    messages = []
    with open(transcript_path, "r") as f:
        for line in f:
            try:
                messages.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    executions = []
    i = 0
    while i < len(messages):
        msg = messages[i]

        if msg.get("type") != "assistant":
            i += 1
            continue

        inner = msg.get("message", msg)
        content = inner.get("content", [])
        if not isinstance(content, list):
            i += 1
            continue

        for block in content:
            if block.get("type") != "tool_use" or block.get("name") != "Skill":
                continue

            inp = block.get("input", {})
            skill_name = inp.get("skill", "unknown")
            skill_args = inp.get("args", "")
            timestamp = parse_timestamp(msg.get("timestamp", ""))

            # Scan forward to collect execution data
            output_tokens = 0
            tools_used = Counter()
            error_text = None
            feedback_sentiment = "neutral"
            feedback_raw = ""
            last_assistant_ts = timestamp
            found_feedback = False

            j = i + 1
            while j < len(messages):
                fmsg = messages[j]
                ftype = fmsg.get("type", "")

                if ftype == "assistant":
                    finner = fmsg.get("message", fmsg)
                    usage = finner.get("usage", {})
                    output_tokens += usage.get("output_tokens", 0)
                    if fmsg.get("timestamp"):
                        last_assistant_ts = fmsg["timestamp"]
                    fcontent = finner.get("content", [])
                    if isinstance(fcontent, list):
                        for fb in fcontent:
                            if fb.get("type") == "text":
                                text = fb.get("text", "")
                                if ERROR_PATTERNS.search(text) and not error_text:
                                    match = ERROR_PATTERNS.search(text)
                                    start = max(0, match.start() - 20)
                                    error_text = text[start : match.end() + 80].strip()
                                    if len(error_text) > 150:
                                        error_text = error_text[:150]
                            elif fb.get("type") == "tool_use":
                                tname = fb.get("name", "unknown")
                                if tname == "Skill":
                                    break
                                tools_used[tname] += 1
                        else:
                            j += 1
                            continue
                        break

                elif ftype == "user" and not found_feedback:
                    finner = fmsg.get("message", fmsg)
                    fcontent = finner.get("content", [])
                    if isinstance(fcontent, list):
                        for fb in fcontent:
                            if fb.get("type") == "text":
                                text = fb["text"].strip()
                                if "<system-reminder>" in text or "<ide_" in text:
                                    continue
                                if text:
                                    feedback_raw = text[:200]
                                    feedback_sentiment = classify_feedback(text)
                                    found_feedback = True
                                    break
                    if found_feedback:
                        j += 1
                        continue

                j += 1

            # Calculate duration
            duration_s = 0
            try:
                t_start = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                t_end = datetime.fromisoformat(
                    parse_timestamp(last_assistant_ts).replace("Z", "+00:00")
                )
                duration_s = max(0, int((t_end - t_start).total_seconds()))
            except (ValueError, TypeError):
                pass

            # Determine outcome
            if error_text:
                outcome = "error"
            elif feedback_sentiment == "negative" and duration_s < 5:
                outcome = "aborted"
            else:
                outcome = "completed"

            executions.append(
                {
                    "ts": timestamp,
                    "sid": session_id[:8],
                    "skill": skill_name,
                    "version": get_skill_version(skill_name),
                    "args": str(skill_args)[:200] if skill_args else "",
                    "outcome": outcome,
                    "feedback": feedback_sentiment,
                    "feedback_raw": feedback_raw,
                    "tokens_out": output_tokens,
                    "tools": dict(tools_used.most_common(10)),
                    "duration_s": duration_s,
                    "error": error_text,
                }
            )

        i += 1

    return executions


def main():
    try:
        hook_input = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, Exception) as e:
        print(f"skill-observer: error reading hook input: {e}", file=sys.stderr)
        sys.exit(1)

    transcript_path = hook_input.get("transcript_path", "")
    session_id = hook_input.get("session_id", "unknown")

    if not transcript_path or not os.path.exists(transcript_path):
        sys.exit(0)

    executions = extract_skill_executions(transcript_path, session_id)

    if not executions:
        sys.exit(0)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        for ex in executions:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    print(
        f"skill-observer: logged {len(executions)} skill execution(s)",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
