# Security

This repository is a **lab/pilot**, not production software. There is **no
bug bounty** and **no production SLA**.

## Contact

Report lab vulnerabilities **privately** to the repository owner,
**Michael Funke** (`funkymike7`). Prefer a GitHub private vulnerability
advisory on this repository.

Do **not** file secrets, passwords, tokens, or real customer records in
public issues. Lab tenants are synthetic (`tenant-alpha`, `tenant-beta`)
only.

## Out of scope as a “fix”

Do not treat a security report as authorization to:

- enable live or unmanaged-target execute
- pass live hosts to `POST /executions`
- add an LLM shell
- DISABLE RLS
- load customer data

`POST /executions` stays the Phase 5 gated lab mock path (R0/R1 fixtures
only).
