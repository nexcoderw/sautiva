# Code review

1. Inspect the requested diff and read affected callers. Apply the relevant rules from the [root index](../../AGENTS.md).
2. Prioritize concrete bugs, authorization or data leaks, broken contracts, unsafe migrations, and missing verification for high-risk cases. Give each finding a location, trigger, and impact.
3. Report findings in severity order and state verification gaps. If the review also produces edits, include the human-run handoff required by [Git](../rules/git.md).
