# ai-assisted-workflows

## Keep track of what is next

The context of a session is cleared often, so what comes next must never live only in the conversation. `NEXT.md` at the repository root is the single place that says what to do next, for every project in this repository.

- **At the start of a session**, read `NEXT.md` before anything else, and use it to understand where the work stands.
- **Whenever the next step changes**, update `NEXT.md` in the same turn: when a step is finished, when a plan is approved or changed, when a decision opens or closes a branch of work, and before ending a turn that leaves work unfinished. Do not wait to be asked.
- **What goes in it**, per project: the next one to three concrete steps, each with enough context to start cold (what, why, and where the details are); anything waiting on the user, such as a decision or an approval; and links to the plan document and phase the steps come from. Write the date it was last updated, as an absolute date.
- **What does not go in it**: the history of what was done (that is in git and in the plan documents) and the full plan (that is in the project's `docs/`). Remove steps once they are done.
- `NEXT.md` is committed with the work it describes, so the branch always carries its own next step.
