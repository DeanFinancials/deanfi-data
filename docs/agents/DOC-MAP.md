# Doc map

doc-sync reads this file. Keep it under 60 lines. Put each glob or phrase in backticks: the script parses those bullets.

## Owning records

| Fact | Owner |
| --- | --- |
| Workflows, R2 mirror, delete guards, secrets | `DEVELOPER_REQUIREMENTS.md` |
| Dataset inventory and cadence for consumers | `README.md` (Available Data table) |
| Combine outputs and triggers (incl. Worker recovery), Market Pulse input contract | `dailycombined/README.md` |
| `metadata.json` upkeep (hand-maintained) | `DEVELOPER_REQUIREMENTS.md` (For Manual Updates) |
| One dataset's files and fields | `<dataset>/README.md` |
| Collector schedules (source of truth) | deanfi-collectors `docs/workflows.md` (consumer wording: `shared/update_schedules.py`); Worker times in deanfi-workers `deanfi-actions-backstop/src/backstop.ts` |

## Code to docs

| Code path | Docs |
| --- | --- |
| `.github/workflows/*.yml` | `DEVELOPER_REQUIREMENTS.md`, `README.md` |
| `scripts/r2_mirror.py` | `DEVELOPER_REQUIREMENTS.md` |
| `dailycombined/*.py`, `dailycombined/*.schema.json` | `dailycombined/README.md` |

## Areas

- `*.md`: root docs
- `dailycombined/*.md`: combine
- `*/README.md`: dataset READMEs

## Historical records

- `CHANGELOG_AND_IMPLEMENTATION_LOG.md`

## Skip

- `**/.pytest_cache/**`
