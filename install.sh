#!/bin/bash
# Installer for claude-skill-lifecycle
# Sets up self-improving skills loop for Claude Code
#
# Usage:
#   ./install.sh           # install
#   ./install.sh --uninstall  # remove

set -e

LIFECYCLE_DIR="$HOME/.claude/skill-lifecycle"
SKILLS_DIR="$HOME/.claude/skills"
SETTINGS_FILE="$HOME/.claude/settings.json"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# --- Uninstall ---
if [ "$1" = "--uninstall" ]; then
    echo "Removing claude-skill-lifecycle..."

    # Remove hooks from settings.json
    if [ -f "$SETTINGS_FILE" ]; then
        python3 -c "
import json
from pathlib import Path

path = Path('$SETTINGS_FILE')
settings = json.loads(path.read_text())
hooks = settings.get('hooks', {})

# Remove SessionEnd observer hook
se = hooks.get('SessionEnd', [])
hooks['SessionEnd'] = [h for h in se if 'skill-observer.py' not in str(h)]

# Remove PostToolUse regression hooks
ptu = hooks.get('PostToolUse', [])
hooks['PostToolUse'] = [h for h in ptu if 'skill-regression-check.sh' not in str(h)]

# Clean up empty arrays
for key in list(hooks.keys()):
    if not hooks[key]:
        del hooks[key]

settings['hooks'] = hooks
path.write_text(json.dumps(settings, indent=2) + '\n')
print('Hooks removed from settings.json')
" 2>/dev/null
    fi

    # Remove scripts (keep data for safety)
    rm -rf "$LIFECYCLE_DIR/scripts"
    rm -rf "$SKILLS_DIR/skill-health"

    echo -e "${GREEN}Uninstalled.${NC} Data preserved at $LIFECYCLE_DIR/"
    echo "To delete data too: rm -rf $LIFECYCLE_DIR"
    exit 0
fi

# --- Prerequisites ---
echo "Installing claude-skill-lifecycle..."

if ! command -v python3 &>/dev/null; then
    echo "Error: python3 is required" >&2
    exit 1
fi

if [ ! -d "$HOME/.claude" ]; then
    echo "Error: ~/.claude not found. Is Claude Code installed?" >&2
    exit 1
fi

# --- Step 1: Copy scripts ---
mkdir -p "$LIFECYCLE_DIR/scripts"
cp "$SCRIPT_DIR/scripts/skill-observer.py" "$LIFECYCLE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/skill-health-aggregate.py" "$LIFECYCLE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/skill-backlog.py" "$LIFECYCLE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/skill-regression-check.sh" "$LIFECYCLE_DIR/scripts/"
chmod +x "$LIFECYCLE_DIR/scripts/"*
echo -e "  ${GREEN}Scripts${NC} -> $LIFECYCLE_DIR/scripts/"

# --- Step 2: Install skill-health skill ---
if [ -d "$SKILLS_DIR/skill-health" ]; then
    echo -e "  ${YELLOW}skill-health already exists${NC} - skipping (won't overwrite your version)"
else
    mkdir -p "$SKILLS_DIR"
    cp -r "$SCRIPT_DIR/skill-health" "$SKILLS_DIR/"
    echo -e "  ${GREEN}Skill${NC} -> $SKILLS_DIR/skill-health/"
fi

# --- Step 3: Initialize skills git repo ---
if [ -d "$SKILLS_DIR" ] && [ ! -d "$SKILLS_DIR/.git" ]; then
    cd "$SKILLS_DIR"
    git init -q
    git add -A 2>/dev/null
    git commit -m "skills: initial commit" --no-gpg-sign -q 2>/dev/null
    echo -e "  ${GREEN}Git repo${NC} initialized in $SKILLS_DIR"
elif [ -d "$SKILLS_DIR/.git" ]; then
    echo -e "  ${GREEN}Git repo${NC} already exists in $SKILLS_DIR"
fi

# --- Step 4: Configure hooks in settings.json ---
python3 -c "
import json
from pathlib import Path

path = Path('$SETTINGS_FILE')
if path.exists():
    settings = json.loads(path.read_text())
else:
    settings = {}

hooks = settings.setdefault('hooks', {})

# SessionEnd: skill-observer
observer_cmd = 'python3 $LIFECYCLE_DIR/scripts/skill-observer.py'
se = hooks.setdefault('SessionEnd', [])
if not any(observer_cmd in str(h) for h in se):
    se.append({
        'hooks': [{
            'type': 'command',
            'command': observer_cmd,
            'timeout': 30
        }]
    })

# PostToolUse: skill-regression-check (Edit + Write)
regression_cmd = '$LIFECYCLE_DIR/scripts/skill-regression-check.sh'
ptu = hooks.setdefault('PostToolUse', [])

for matcher in ['Edit', 'Write']:
    if not any(regression_cmd in str(h) and h.get('matcher') == matcher for h in ptu):
        ptu.append({
            'matcher': matcher,
            'hooks': [{
                'type': 'command',
                'command': regression_cmd,
                'timeout': 30
            }]
        })

path.write_text(json.dumps(settings, indent=2) + '\n')
print('  Hooks configured in settings.json')
"

# --- Step 5: Add version to existing skills ---
echo ""
SKILLS_UPDATED=0
for skill_dir in "$SKILLS_DIR"/*/; do
    skill_md="$skill_dir/SKILL.md"
    if [ -f "$skill_md" ]; then
        if ! grep -q "^version:" "$skill_md"; then
            python3 -c "
from pathlib import Path
p = Path('$skill_md')
content = p.read_text()
parts = content.split('---', 2)
if len(parts) >= 3:
    if 'version:' not in parts[1]:
        parts[1] = parts[1].rstrip() + '\nversion: 1.0.0\n'
        p.write_text('---' + parts[1] + '---' + parts[2])
        print('  Added version: 1.0.0 to $(basename $skill_dir)')
" 2>/dev/null
            SKILLS_UPDATED=$((SKILLS_UPDATED + 1))
        fi
    fi
done
if [ $SKILLS_UPDATED -gt 0 ]; then
    echo -e "  ${GREEN}Versioned${NC} $SKILLS_UPDATED skills"
fi

# --- Done ---
echo ""
echo -e "${GREEN}Installed!${NC}"
echo ""
echo "What happens now:"
echo "  1. Every session end -> skill executions logged automatically"
echo "  2. Every SKILL.md edit -> version auto-bumped + git committed"
echo "  3. Run /skill-health to see your skills report"
echo ""
echo "Data: $LIFECYCLE_DIR/"
echo "Uninstall: ./install.sh --uninstall"
