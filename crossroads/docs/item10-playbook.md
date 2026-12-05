# Plan item 10: TypeScript run playbook

Written on 2026-12-04 for item 10 in `crossroads-plan.md`. The TypeScript batch landed on `main` with PR #11 on 2026-12-03, with six idiom entries scoped to TypeScript: `owned-listeners`, `owned-state`, `typed-failures`, `options-parameter`, `focused-try` and `constructor-local-state`. TypeScript counts as landed when at least three decisions pick an idiom entry. Each run should also be checked for `same`, the score Jev gives when it judges whether the idiom proposal and the open proposal are the same change. An entry with `same` at 0.8 or above in most of its runs is removed, because the open track already proposes what it does.

## Where things stand

The relai-board log holds five decisions, made between 2026-11-30 and 2026-12-02: `startPush`, `handleAddFromMarkdown`, `parseWorkflowDispatchInputs`, `fetchAll` and `RepoSelector`. None of them carries a `catalog_version`, so the new catalog has no decisions yet. The log report groups those five as `unversioned`.

The installed plugin is stale. The copy in `~/.claude/plugins/cache/crossroads-local/crossroads/0.2.0` was installed on 2026-12-02. Its `catalog.toml` has no `version` line and none of the six idiom entries. Because the repository still said `0.2.0`, an update could have reported "up to date", since the cache is keyed by version. This branch therefore raises the plugin to `0.3.0` (`plugin.json` and `lib/crossroads/__init__.py`), and the case files of new runs will record it.

## What a unit has to show

`tracks.candidates` adds up the weight of each grounded smell over the entries the smell points to, and leaves out any smell or entry whose `languages` excludes the unit. Jev then picks one candidate or none. The idiom smells weigh 2 or 3. `io_mixed_with_logic` and `state_dispatch` weigh 4, so a unit that also mixes I/O with logic will usually go to `functional-core-shell`, and the idiom loses. The best units show their idiom smell clearly and little else from the vocabulary. `long_function` and `deep_nesting` point at no entry and do no harm.

## The runs

| Step | Unit | Target entry | Why it fits | Risk |
|---|---|---|---|---|
| A | `src/api/github.ts:searchIssues` | `options-parameter` | Three defaulted knobs after `query` (`perPage`, `sort`, `order`), and `widgets/Triage.tsx:73` calls it as `searchIssues(query, 100, 'created', 'asc')` | Low. The card keeps `query` positional, as it should |
| B | `src/App.tsx:loadBoard` | `focused-try` | The try covers about seven statements, but only the `Promise.all` of `getIssues` and `getMilestones` is expected to throw | `parseIssuesToTree` may throw too, which makes the wide try partly intended |
| C | `src/storage/pinnedRepos.ts:write` | `owned-state` | A module-level `listeners` set, written by `subscribePinned` and read by `write` | Medium. A module-level pub/sub registry in a browser SPA may be judged fine, and then the answer is "none" or "leave" |

Spares, all weak, in the order to try them: `src/components/Dashboard.tsx:runWidget` for `focused-try`, although its try has four statements, one below the cue, and a `return` inside it, which is the card's trap; `src/api/github.ts:removeLabel` for `typed-failures`, because it checks `err.status === 404`, although that is already on a typed `GitHubError`; and `src/components/Workflows.tsx:run` inside `DispatchModal` for `focused-try`. `src/api/github.ts:isAlreadyExists` is a regexp on the error body, but the `typed-failures` cue excludes a single adapter that translates a code into a typed failure, which is exactly what it is. Run it only if you want to see the exclusion hold. relai-board has no unit for `owned-listeners` or `constructor-local-state`. Its only `addEventListener` removes the same reference, and its two classes read every field from their methods.

Three good units for three needed picks leaves no slack. If two of A to C end in "none" or "leave", the remaining picks have to come from another TypeScript repository, and that repository should be chosen before the spares are used up.

## Before the first run

1. **Update the plugin from `main`.** The marketplace is a directory source that points at this repository's `crossroads/` folder, so it reads whatever branch is checked out. Merge this branch first, then:

   ```sh
   cd ~/source/repos/ai-assisted-workflows && git switch main && git pull --ff-only
   claude plugin marketplace update crossroads-local
   claude plugin update crossroads@crossroads-local
   grep '^version' ~/.claude/plugins/cache/crossroads-local/crossroads/0.3.0/catalog/catalog.toml
   ```

   The last line should print `version = "2026-12-03.1"`. If it prints nothing, reinstall:

   ```sh
   claude plugin uninstall crossroads@crossroads-local && claude plugin install crossroads@crossroads-local
   ```

2. **Bring relai-board up to date.** The branch `chore/crossroads-log` holds the `fetchAll` decision as one commit ahead of `master` and has never been pushed. PRs #39, #40 and #41 are open, and #40 changes `src/api/github.ts`, where steps A and the spares live. Merge or close all four, so the runs judge the code that stays and every decision lands in one log:

   ```sh
   cd ~/source/repos/relai-board
   git push -u origin chore/crossroads-log && gh pr create --fill   # then merge it with #39-#41
   git switch master && git pull --ff-only && git switch -c chore/crossroads-item10-runs
   ```

3. **Use the key.** `TYPESAFE_API_KEY` is exported from `~/.zshrc`, so a plain `claude` has it. Every item 10 run should be calibrated. The entry pick and `same` both come from Jev, and the stand-in gives neither a probability nor a `same` score.

## How to run one unit

```sh
cd ~/source/repos/relai-board && claude
```

```
/crossroads:smell src/api/github.ts:searchIssues
```

Read the card. Check that the case is on catalog `2026-12-03.1`, and note which entry the catalog track got and the `same` score. Choose as you honestly would. If you go against a clear verdict, give a one-line reason when asked. Let the skill apply the brief, run the tests and close the case. Then commit the log line together with the refactoring:

```sh
git add .crossroads/decisions.jsonl && git add -p && git commit
```

Repeat for `src/App.tsx:loadBoard` and `src/storage/pinnedRepos.ts:write`, each in a fresh session. Steps A and C both change code that other units call, so finish and commit one before starting the next.

## Checking progress

In a session in relai-board, `/crossroads:log 10` shows the picks split by catalog version. To see the idiom picks and their `same` scores directly (`kind` is not in the log, so it is read from the catalog):

```sh
cd ~/source/repos/relai-board && python3 - <<'EOF'
import json, tomllib, pathlib
cat = tomllib.loads(pathlib.Path.home().joinpath(
    "source/repos/ai-assisted-workflows/crossroads/catalog/catalog.toml").read_text())["entries"]
rows = [json.loads(l) for l in open(".crossroads/decisions.jsonl") if l.strip()]
picks = [r for r in rows if r.get("type") == "decision" and r.get("catalog_version") == "2026-12-03.1"]
idiom = [r for r in picks if cat.get(r.get("catalog_entry") or "", {}).get("kind") == "idiom"]
for r in picks:
    print(f'{r["unit"]:<28} entry={r.get("catalog_entry")} p={r.get("catalog_p")} '
          f'close={r.get("catalog_pick_close")} same={r.get("same")} verdict={r.get("verdict")} '
          f'pick={r.get("pick")} clear={r.get("clear")}')
print(f"\nidiom picks: {len(idiom)} of {len(picks)} on 2026-12-03.1 (target 3)")
print("same >= 0.8:", [(r["catalog_entry"], r["same"]) for r in idiom if (r.get("same") or 0) >= 0.8])
EOF
```

## When the target is reached

Write the result under item 10 in `crossroads-plan.md`. Say which entries were picked and at what probability, the `same` score for each idiom proposal, whether any entry reached 0.8 in most of its runs and was removed for that reason, and what the "none" and "leave" answers say about the cues, especially `owned-state` in a browser module. Then decide how to keep the `open_case` description from growing (about 810 tokens on 2026-12-03), choosing between shorter cues and full cues only in the `open_case` reply, before the Python batch starts.
