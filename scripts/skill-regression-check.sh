#!/bin/bash
# PostToolUse hook: when SKILL.md is edited/written:
#   1. Auto-bump patch version in frontmatter
#   2. Git commit the skill change (if skills dir is a git repo)
#
# Reads hook JSON from stdin.
# Part of claude-skill-lifecycle: https://github.com/drobotmax/claude-skill-lifecycle

INPUT=$(cat)

SKILLS_DIR="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"

# Extract file path and skill name using Python (cross-platform)
eval "$(echo "$INPUT" | python3 -c "
import sys, json, re
try:
    data = json.load(sys.stdin)
    fp = data.get('tool_input', {}).get('file_path', '')
    if 'SKILL.md' not in fp:
        sys.exit(0)
    m = re.search(r'skills/([^/]+)', fp)
    if m:
        print(f'SKILL_NAME={m.group(1)}')
        print(f'SKILL_PATH={fp}')
except: pass
" 2>/dev/null)"

if [ -z "$SKILL_NAME" ]; then
    exit 0
fi

# --- Step 1: Auto-bump patch version ---
NEW_VER=$(python3 -c "
import re, sys
from pathlib import Path

path = Path('$SKILL_PATH')
if not path.exists():
    sys.exit(0)

content = path.read_text()
parts = content.split('---', 2)
if len(parts) < 3:
    sys.exit(0)

frontmatter = parts[1]
m = re.search(r'^version:\s*(\d+)\.(\d+)\.(\d+)', frontmatter, re.MULTILINE)
if not m:
    sys.exit(0)

major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
new_patch = patch + 1
old_ver = f'{major}.{minor}.{patch}'
new_ver = f'{major}.{minor}.{new_patch}'

new_frontmatter = frontmatter.replace(f'version: {old_ver}', f'version: {new_ver}', 1)
new_content = '---' + new_frontmatter + '---' + parts[2]
path.write_text(new_content)
print(new_ver)
" 2>/dev/null)

BUMP_RESULT=$?

# --- Step 2: Git commit the skill change ---
if [ $BUMP_RESULT -eq 0 ] && [ -n "$NEW_VER" ]; then
    cd "$SKILLS_DIR" 2>/dev/null
    if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        git add "$SKILL_NAME/SKILL.md" 2>/dev/null
        git commit -m "skill($SKILL_NAME): bump to v$NEW_VER" --no-gpg-sign 2>/dev/null
    fi
    echo "skill-regression-check: $SKILL_NAME bumped to v$NEW_VER" >&2
fi
