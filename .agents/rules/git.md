# Git and pull requests

## The user runs every Git write and PR action

**AI assistants must never execute Git writes, publish or modify a pull request, or ask another tool or agent to perform those actions. The user runs the commands and submits the PR.**

- Read-only local inspection is allowed, such as `git --no-optional-locks status --short`, `git diff`, and `git log`. Use commands and options that leave Git state untouched.
- The prohibition covers staging and unstaging, commits and amendments, branches and worktrees, tags, stashing, merges, rebases, cherry-picks, resets, restores, fetching, pulling, pushing, and changes to Git config, remotes, or hooks.
- PR actions are human-only through every interface, including GitHub CLI, APIs, browser tools, integrations, and automation. This includes creating drafts, editing PRs, posting reviews or comments, requesting reviewers, updating branches, and merging or closing PRs.
- Return the proposed commands as plain copy-paste shell text. Never run those commands, place them in an automatically executed script, or present them as already completed.

## Commit and branch conventions

- Propose a focused branch such as `feat/ticket-assignment` when a branch is needed. Inspect the current state before drafting branch or publish commands.
- Each commit must contain changes to exactly one file. Give each file its own commit with a unique subject that describes the change to that file. Never reuse a commit subject for another file in the same handoff. Use Conventional Commit subjects in the form `type(scope): imperative summary`. Common scopes include `api`, `admin`, `organization`, `db`, and `agents`.
- Stage explicit, task-owned paths only. Use selective staging when a file contains unrelated user changes. Never propose broad staging, force-pushes, or rewriting history as a default.
- Include related files, including manifests, lockfiles, and migrations, in the same PR as separate commits. Order commits so their dependencies are clear. Keep real environment files, secrets, generated output, and unrelated changes out of proposed commits.

## Protecting `main`

- `main` is the protected default branch. Commit and push work on a separate branch. Direct pushes to `main` are prohibited for everyone, including administrators, bots, and automation.
- Changes enter `main` only through a pull request merged on GitHub from a separate branch. The PR targets `main` and can merge only after all required CI/CD checks for the current PR revision pass. A missing, pending, or failing required check blocks the merge.
- Enforce this with an active GitHub branch ruleset targeting `main`. Require a pull request and passing status checks before merging, and leave the bypass list empty. Configure any required pre-merge deployment as a deployment gate. [GitHub ruleset settings](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)

## Required handoff for every change

Every delivery that creates or edits code, tests, configuration, or documentation must include one copy-paste shell block for the user. Start with `git switch -c` when creating a branch, or `git switch` when switching to an existing work branch. Omit that step when the user is already on the intended branch. Start with an empty staging area. For each changed file, put `git add -- <path>` on its own line, then immediately put `git commit -m` with that file's unique message on the next line. Repeat the pair for every file before the push.

When the destination is verified, continue with `git push -u` naming the remote and feature branch, then `gh pr create --title "…" --body "…"` with the prepared title and complete description inline. The PR targets `main` from the pushed branch. Use `--repo`, `--base main`, or `--head` when needed to identify those destinations explicitly. Include a summary and actual verification in the body, plus any relevant migration, configuration, rollout, or risk notes. Shell-quote the title and body so that Markdown and punctuation remain literal.

Put each command on a new line. End every command line before the final command with `&&` and a single backslash (`&& \`) so the next command runs only after the previous one succeeds. Leave the final command without a continuation. If publishing prerequisites are missing, provide the available branch, staging, and commit commands and include the PR title and description as copyable text. State which publishing prerequisites are missing.

For example, with `origin` configured, `main` established as its default branch, and a new `docs/protect-main` branch:

```sh
git switch -c docs/protect-main && \
git add -- .agents/rules/git.md && \
git commit -m "docs(agents): require passing CI/CD before merging to main" && \
git add -- .agents/workflows/code-review.md && \
git commit -m "docs(agents): add the merge gate to code review" && \
git push -u origin docs/protect-main && \
gh pr create --title "docs(agents): require passing CI/CD before merging to main" --body "Document the CI/CD requirement for merging into main in the Git rules and code review workflow. Verification: checked the example shell syntax."
```

Use the actual paths, change, and check results in the handoff. Never claim that a check ran, a commit exists, or a PR was published without evidence.
