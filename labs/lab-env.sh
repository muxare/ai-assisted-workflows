# Helpers for the triage labs. From this folder:  source .venv/bin/activate && source lab-env.sh
# Needs: Python 3.11+, git, jq. Works in zsh (macOS default) and bash.

if [ -n "${ZSH_VERSION:-}" ]; then
  LABS_DIR="$(cd "$(dirname "${(%):-%x}")" && pwd)"
else
  LABS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi
export TRIAGE_HOME="${TRIAGE_HOME:-$(cd "$LABS_DIR/../jev-claude-triage" && pwd)}"
export LAB="${LAB:-$LABS_DIR/runs}"
export PYTHONPATH="$TRIAGE_HOME/.ai" AI_DIR="${AI_DIR:-$TRIAGE_HOME/.ai}" AI_WORK="$LAB/work"
export JEV_MOCK="${JEV_MOCK:-1}" JEV_TRACE="$LAB/jev-trace.jsonl"
mkdir -p "$LAB"
[ -f "$LABS_DIR/.env.local" ] && source "$LABS_DIR/.env.local"

# mklab: a small mixed repo (3 C# files, 1 TS file) in runs/repo to triage against
mklab() {
  rm -rf "$LAB/repo" && mkdir -p "$LAB/repo/src/Features/Orders" "$LAB/repo/web"
  for f in PlaceOrder GetOrder CancelOrder; do echo "class $f {}" > "$LAB/repo/src/Features/Orders/$f.cs"; done
  echo 'export const x = 1' > "$LAB/repo/web/app.ts"
  (cd "$LAB/repo" && git init -q && git add -A && git -c user.name=lab -c user.email=lab@example.com commit -qm "lab start")
  echo "lab repo: $LAB/repo"
}

# issue "title" "body" ["label1,label2"]: run stages 0-4 as if an issue got the ai-implement label
issue() {
  rm -rf "$AI_WORK" && : > "$JEV_TRACE"
  (cd "$LAB/repo" && AI_EVENT=issues AI_NUMBER=1 AI_TITLE="$1" AI_BODY="$2" AI_ISSUE_LABELS="${3:-ai-implement}" \
     python3 -m triage run > "$LAB/outputs.txt") || return
  jq -c '.outcome' "$AI_WORK/decision.json"
}

# show [jq args] [filter]: inspect the decision record (default: all of it), e.g. show -c .select
show() { [ $# -eq 0 ] && set -- .; jq "$@" "$AI_WORK/decision.json"; }

# out NAME: one step output of the last run (status, model, max_turns, allowed_tools, ...)
out() { grep "^$1=" "$LAB/outputs.txt" | cut -d= -f2-; }

# trace [n]: what Jev was asked in call n (1 = filter, 2 = select, 3 = route) and what it answered
trace() { sed -n "${1:-1}p" "$JEV_TRACE" | jq '{state, questions: (.questions | map_values(.instructions)), answers}'; }

# mock FILE|JSON: override specific Jev answers; everything not overridden keeps the default mock
mock() {
  if [ -f "$1" ]; then cp "$1" "$LAB/mock.json"; else echo "$1" > "$LAB/mock.json"; fi
  export JEV_MOCK="$LAB/mock.json"; echo "Jev: mock with overrides from ${1##*/}"
}
unmock()  { export JEV_MOCK=1; echo "Jev: default mock"; }
realjev() { unset JEV_MOCK; [ -n "$TYPESAFE_API_KEY" ] && echo "Jev: real API" || echo "Jev: real API, but TYPESAFE_API_KEY is empty (see .env.local.example)"; }

suggest() { python3 -m triage suggest "$@"; }

# variant NAME: copy config + catalog + prompts to runs/variants/NAME and point AI_DIR at it (undo: base)
variant() {
  local v="$LAB/variants/$1"
  [ -d "$v" ] || { mkdir -p "$v" && cp -r "$TRIAGE_HOME/.ai/config.toml" "$TRIAGE_HOME/.ai/catalog" "$TRIAGE_HOME/.ai/prompts" "$v/"; }
  export AI_DIR="$v"; echo "AI_DIR -> $v (edit config.toml / catalog/ there)"
}
base() { export AI_DIR="$TRIAGE_HOME/.ai"; echo "AI_DIR -> base"; }

# implement [max_turns]: run Claude exactly as the CI implement job would (costs tokens; needs ANTHROPIC_API_KEY)
implement() {
  echo "claude -p <user-prompt.md> --model $(out model) --append-system-prompt <system-prompt.md> --allowedTools '$(out allowed_tools)' --max-turns ${1:-10}"
  (cd "$LAB/repo" && claude -p "$(cat "$AI_WORK/user-prompt.md")" --model "$(out model)" \
     --append-system-prompt "$(cat "$AI_WORK/system-prompt.md")" --permission-mode acceptEdits \
     --allowedTools "$(out allowed_tools)" --max-turns "${1:-10}" --output-format json > "$AI_WORK/claude-result.json"
   git add -A; git diff --cached --stat)
}

# conform: score the staged diff against the selected entries (VERIFY_OK forced true: the lab repo has no build)
conform() { (cd "$LAB/repo" && AI_DIFF_BASE=HEAD VERIFY_OK=true python3 -m triage conform > /dev/null) && show .conform; }

echo "triage labs ready · code: $TRIAGE_HOME · runs: $LAB · Jev: $([ -n "$JEV_MOCK" ] && echo mock || echo real)"
