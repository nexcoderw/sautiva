# General engineering

- Read the repository rules and inspect the affected entry points, tests, and callers before editing. Preserve the user's work and keep the diff within the requested scope.
- Reuse established patterns while they still fit. Prefer clear names, typed boundaries, small cohesive changes, and comments that explain decisions or constraints. Remove dead code introduced by the change.
- Put each business rule in one authoritative layer. Keep naming consistent across Python, TypeScript, API payloads, database tables, and config while preserving public contracts.
- Group documentation with the behavior it describes. Update the affected README, environment example, or API schema when setup or contracts change.
- Review the full changed paths before handoff. Report known gaps and give the user the Git and PR deliverables in [Git](git.md).
