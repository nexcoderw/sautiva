# Feature development

1. Read the relevant rules from the [root index](../../AGENTS.md). Find the entry points and callers and identify the API, UI, tenant, and data contracts the feature touches.
2. Define the smallest complete change. Address permissions, validation, failure behavior, retries, and migrations where applicable.
3. Implement in the owning modules and update affected consumers, contracts, and setup instructions. Cover the important regressions.
4. Run the appropriate [verification](../rules/testing.md) and inspect the diff for scope and security.
5. Provide the human-run commit commands and PR title and body required by [Git](../rules/git.md).
