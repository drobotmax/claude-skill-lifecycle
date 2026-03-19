---
name: skill-health
version: 1.0.0
description: >
  Skill health report: analyze skill execution logs, detect underperformers,
  and propose targeted fixes.
  Triggers: skill health, skill report, skill performance, skill issues,
  skill stats, self-improve skills.
  Do NOT use for creating new skills (use skill-creator).
---

# Skill Health Report

Analyze skill execution data to find underperformers and improvement opportunities.

## Paths

- **Execution log:** `~/.claude/skill-lifecycle/skill-executions.jsonl`
- **Health report:** `~/.claude/skill-lifecycle/skill-health.json`
- **Skills directory:** `~/.claude/skills/`

## Process

### Phase 1 - Aggregate

Run the aggregator:

```bash
python3 ~/.claude/skill-lifecycle/scripts/skill-health-aggregate.py --days 14
python3 ~/.claude/skill-lifecycle/scripts/skill-backlog.py
```

Read `~/.claude/skill-lifecycle/skill-health.json`. Backlog shows top-3 priority issues.

### Phase 2 - Analyze

Read `~/.claude/skill-lifecycle/skill-executions.jsonl` for raw data. For each skill, evaluate:

1. **Error rate** - flag if > 15% (2+ errors). Categorize: infra (MCP timeout, auth) vs skill logic
2. **Negative feedback rate** - flag if > 20%. Read `feedback_raw` samples to understand why
3. **Token efficiency** - flag outliers > 2x median `avg_tokens` across all skills
4. **Version tracking** - note `current_version` and `versions_seen` per skill from health.json
5. **Dormant skills** - `last_used` > 14 days ago. Candidate for archive or trigger improvement

### Phase 3 - Report

Output a structured markdown report:

```
# Skill Health Report - DD MMM YYYY

## Summary
- N skills active, M dormant
- X executions (period), Y errors (Z%), W negative (V%)

## Underperforming Skills (if any)
### skill-name (metric that flagged it)
- Pattern: what's going wrong
- Evidence: concrete samples from feedback_raw / error_samples
- Suggested fix: specific change to SKILL.md

## Dormant Skills (if any)
- skill-name: last used N days ago

## Top Performers (optional)
- skill-name: N runs, 0 errors, high positive rate

## Recommendations
1. Numbered, actionable fixes (top 3 most impactful)
```

### Phase 4 - Propose Fix (on request)

If user says "fix X" or "patch skill-name":

1. Read the skill's SKILL.md
2. Read its execution history from JSONL (filter by skill name)
3. Propose a specific edit (show old -> new diff)
4. After approval, apply edit

## Rules

- Never auto-patch skills - always show diff, wait for approval
- If no execution data exists yet, say so and suggest running skills for 1-2 weeks first
- Keep recommendations to top 3 most impactful
