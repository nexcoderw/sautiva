# Bug fixing

1. Establish the expected and actual behavior using safe local reproduction, existing tests, or available evidence.
2. Trace the failure to its owning layer. Preserve supported cases and check whether retries, concurrency, or tenant boundaries contributed.
3. Fix the underlying issue and add a regression test when existing coverage would miss it. Verify the affected path and report any limits on reproduction.
4. Provide the human-run commit commands and PR title and body required by [Git](../rules/git.md).
