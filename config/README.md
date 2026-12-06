# config/

`revolt.yaml` is the single source of truth for every tunable constant (CLAUDE.md §7.8).

- Each key is `{value, unit, source}`; `unit: "-"` marks a dimensionless factor.
- `source` is a citation, `assumption` (verify before a real deployment) or `design choice`.
- Code must load this file and must never hard-code these numbers.
- The file's hash is part of every appraisal record so results stay auditable (§13).
