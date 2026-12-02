# Plan item 6: run playbook

Written on 2026-12-02 for item 6 in `crossroads-plan.md`. The goal is at least ten decisions, at least six of them calibrated (made with the Jev key), in at least two languages, and at least three units run both with and without the key.

## Where the log stands

The log in relai-board holds three decisions, all calibrated and all TypeScript: `startPush`, `handleAddFromMarkdown` and `parseWorkflowDispatchInputs`. The third is only on the branch `refactor/parse-workflow-inputs` (relai-board PR #38, still open on 2026-12-02), so `master` has two. Merge PR #38 before you start, so every new run appends to the same log.

`parseWorkflowDispatchInputs` was refactored after its run, so a keyless run on it now would judge different code. It has been dropped as a pair, and `RepoSelector`, a Python unit and a Go unit take its place.

## What this plan gets you

| Step | Repo | Unit | Runs | Decisions | Calibrated |
|---|---|---|---|---|---|
| A | relai-board | `src/components/RepoSelector.tsx:RepoSelector` | pair | 2 | 1 |
| B | FlowTeam | `agent/src/cli.py:chat_loop` | pair | 2 | 1 |
| C | HollowWard | `cmd/balance/main.go:run` | pair | 2 | 1 |
| D | relai-board | `src/api/github.ts:GitHubAPI` | with key | 1 | 1 |

That adds seven decisions to the three already logged: ten in all, seven calibrated, in TypeScript, Python and Go, and three pairs. The Go pair also gives `options-parameter` from item 10 the Go run its threshold is waiting on. Spares, if a run ends in `nothing_grounded` or you want more: `Dashboard` (`src/components/Dashboard.tsx`) and `Workflows` (`src/components/Workflows.tsx`) in relai-board, and `(*autoplay).step` (`game/autoplay.go`) and `NewCity` (`game/model/city.go`) in HollowWard. All run with the key.

Note that FlowTeam and HollowWard each get their own `.crossroads/decisions.jsonl`. The item 6 note has to read all three logs together.

## Before the first run

`TYPESAFE_API_KEY` is exported from `~/.zshrc`, so every new shell has it set. A keyless session therefore has to be started with `env -u`.

Each session must be opened in the target repository's root, because the MCP server takes its project root from `CLAUDE_PROJECT_DIR`, refuses files outside it, and writes the log there.

Check that the plugin is 0.2.0 or later. After the first run, the newest line of the log should carry `"version": "0.2.0"`:

```sh
tail -1 .crossroads/decisions.jsonl | python3 -c 'import json,sys; print(json.load(sys.stdin).get("version"))'
```

Run on a branch of its own in each repository, so the log and any applied refactoring arrive as a reviewable PR:

```sh
git switch <main-branch> && git pull --ff-only && git switch -c chore/crossroads-item6-runs
```

The main branch is `master` in relai-board and FlowTeam and `main` in HollowWard. HollowWard is on the branch `ui` with untracked files (`Claude outputs/`, `UI_BUILD_PROMPT.md`), so switch from there with care. FlowTeam has uncommitted changes (`.claude/settings.json`, `README.md`, a Prisma migration) and is three commits ahead of `origin/master`. Commit or stash those first.

## How to run a pair

Both runs of a pair have to judge the same code, so the first run records its choice without changing anything. Run the keyless one first.

1. **Keyless run, recorded but not applied.**

   ```sh
   cd <repo> && env -u TYPESAFE_API_KEY claude
   ```

   In the session:

   ```
   /crossroads:smell <path>:<unit>
   ```

   The card should say the verdict comes from the stand-in, with no probabilities. Choose as you honestly would. When the skill moves on to carry out the brief, stop it and say: "Do not apply it. Close the case as abandoned with tests none." Then check that the tree is clean (`git status`). Only `.crossroads/decisions.jsonl` should have changed.

2. **Run with the key, for real.**

   ```sh
   cd <repo> && claude
   ```

   ```
   /crossroads:smell <path>:<unit>
   ```

   Choose without looking back at the first card. If you go against a clear verdict, give a one-line reason when asked. That reason is the data item 6 is missing most. Let the skill apply the brief and close the case.

3. **Commit** the log, plus the refactoring if one was applied:

   ```sh
   git add .crossroads/decisions.jsonl && git add -p && git commit
   ```

## The runs

**A. relai-board, RepoSelector (pair).**

```sh
cd ~/source/repos/relai-board && env -u TYPESAFE_API_KEY claude
#   /crossroads:smell src/components/RepoSelector.tsx:RepoSelector   -> choose, do not apply, close abandoned
cd ~/source/repos/relai-board && claude
#   /crossroads:smell src/components/RepoSelector.tsx:RepoSelector   -> choose, apply, close
```

**B. FlowTeam, chat_loop (pair, Python).**

```sh
cd ~/source/repos/FlowTeam && env -u TYPESAFE_API_KEY claude
#   /crossroads:smell agent/src/cli.py:chat_loop
cd ~/source/repos/FlowTeam && claude
#   /crossroads:smell agent/src/cli.py:chat_loop
```

**C. HollowWard, run (pair, Go).**

```sh
cd ~/source/repos/HollowWard && env -u TYPESAFE_API_KEY claude
#   /crossroads:smell cmd/balance/main.go:run
cd ~/source/repos/HollowWard && claude
#   /crossroads:smell cmd/balance/main.go:run
```

**D. relai-board, GitHubAPI (with key only).**

```sh
cd ~/source/repos/relai-board && claude
#   /crossroads:smell src/api/github.ts:GitHubAPI
```

## Checking progress

After each run, in a session in that repository:

```
/crossroads:log 10
```

Or, across all three repositories at once:

```sh
for r in relai-board FlowTeam HollowWard; do
  f=~/source/repos/$r/.crossroads/decisions.jsonl
  [ -f "$f" ] && python3 - "$r" "$f" <<'EOF'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[2]) if l.strip()]
d = [r for r in rows if r.get("type") == "decision"]
print(sys.argv[1], "decisions:", len(d), "calibrated:", sum(bool(r.get("calibrated")) for r in d),
      "langs:", sorted({r.get("lang") for r in d}))
EOF
done
```

## When the target is reached

Write the note item 6 asks for, under item 6 in `crossroads-plan.md`. It should cover how often the chooser follows the verdict, whether the verdict favours the proposal shown first, the spread of entry-pick confidence, how often the stand-in agrees with Jev on the three pairs, and each threshold in `config.toml` kept or changed, with the reason. That note unblocks item 10's move into `catalog/` and item 9.
