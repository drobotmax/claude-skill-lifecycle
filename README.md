# claude-skill-lifecycle

Self-improving loop for [Claude Code](https://docs.anthropic.com/en/docs/claude-code) skills. Every skill gets versioning, execution metrics, and automated health diagnostics.

## What it does

```
SKILL ─→ RUN ─→ OBSERVE ─→ INSPECT ─→ BACKLOG ─→ AMEND
  ↑                                                  │
  └──────────────────────────────────────────────────┘
```

1. **Observe** - After every session, a hook logs which skills ran, how many tokens they used, how long they took, whether they errored, and whether the user was happy with the result.

2. **Inspect** - An aggregator reads the execution log and computes per-skill health metrics: error rate, negative feedback rate, token efficiency, version history.

3. **Backlog** - A scoring algorithm identifies the top problem skills, ranked by urgency.

4. **Amend** - The `/skill-health` skill presents the analysis and proposes targeted fixes. When you edit a skill, the version auto-bumps and the change is git-committed.

All data stays local. No external services. No dependencies beyond Python 3.8+ (stdlib only).

## Install

```bash
git clone https://github.com/drobotmax/claude-skill-lifecycle.git
cd claude-skill-lifecycle
./install.sh
```

This will:
- Copy scripts to `~/.claude/skill-lifecycle/`
- Install the `/skill-health` skill
- Add hooks to `~/.claude/settings.json`
- Initialize a git repo in `~/.claude/skills/` (if not already one)
- Add `version: 1.0.0` to any skill missing a version

## How it works

### Execution logging (automatic)

A `SessionEnd` hook runs `skill-observer.py` after every Claude Code session. It parses the transcript and extracts:

| Field | Description |
|-------|-------------|
| `skill` | Skill name |
| `version` | Skill version from SKILL.md frontmatter |
| `outcome` | `completed`, `error`, or `aborted` |
| `feedback` | `positive`, `negative`, or `neutral` (from user's next message) |
| `tokens_out` | Output tokens consumed |
| `duration_s` | Approximate execution time |
| `error` | First error snippet (if any) |

Data is appended to `~/.claude/skill-lifecycle/skill-executions.jsonl`.

### Health aggregation (on demand)

```bash
python3 ~/.claude/skill-lifecycle/scripts/skill-health-aggregate.py --days 14
```

Reads the JSONL log and produces `skill-health.json` with per-skill metrics:
- Error rate, negative feedback rate
- Average tokens and duration per run
- Version history (which versions were seen)
- Error and feedback samples

### Backlog (on demand)

```bash
python3 ~/.claude/skill-lifecycle/scripts/skill-backlog.py
```

Scores problem skills by urgency (error rate, negative feedback, token bloat, slow runs) and outputs the top 3 issues. Use `--json` for machine-readable output, `--max N` to change the limit.

### Version auto-bump (automatic)

A `PostToolUse` hook fires whenever a `SKILL.md` file is edited. It:
1. Increments the patch version in frontmatter (e.g., `1.0.2` -> `1.0.3`)
2. Git-commits the change (if `~/.claude/skills/` is a git repo)

This gives you a full version history of every skill change.

### Health report (interactive)

Say `/skill-health` (or "skill health", "skill report") in Claude Code to get a structured analysis of your skills with recommendations.

## Configuration

| Env var | Default | Description |
|---------|---------|-------------|
| `CLAUDE_SKILL_DATA` | `~/.claude/skill-lifecycle/` | Where execution logs and reports are stored |
| `CLAUDE_SKILLS_DIR` | `~/.claude/skills/` | Where your skills live |

## Data format

### skill-executions.jsonl

```json
{"ts": "2026-03-19T10:30:00+03:00", "sid": "abc12345", "skill": "morning-checkin", "version": "1.0.1", "outcome": "completed", "feedback": "positive", "tokens_out": 4200, "duration_s": 120, "error": null}
```

### skill-health.json

```json
{
  "updated": "2026-03-19",
  "total_executions": 57,
  "skills": {
    "morning-checkin": {
      "total": 5, "errors": 1, "error_rate": 0.2,
      "negative_rate": 0.0, "avg_tokens": 4500,
      "current_version": "1.0.3", "versions_seen": ["1.0.0", "1.0.1", "1.0.3"]
    }
  }
}
```

## Uninstall

```bash
cd claude-skill-lifecycle
./install.sh --uninstall
```

Removes hooks and scripts. Preserves your execution data (delete manually with `rm -rf ~/.claude/skill-lifecycle` if you want).

## Requirements

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (any version with hooks support)
- Python 3.8+
- No pip packages needed (stdlib only)

## License

MIT
