# Dependency audit (Phase 1)

CI runs `pip-audit` against the frozen uv lock and `pnpm audit` against the
JS workspace. **Neither job uses `continue-on-error`.** A finding fails the
build unless it is listed in [audit-triage.json](audit-triage.json) with a
reason and an expiry date.

## Local

```bash
uv export --frozen --no-hashes -o /tmp/itsm-req.txt
uvx pip-audit -r /tmp/itsm-req.txt --format json -o /tmp/pip-audit.json
pnpm audit --json > /tmp/pnpm-audit.json
python tests/security/check_dependency_audit.py \
  --pip-json /tmp/pip-audit.json \
  --pnpm-json /tmp/pnpm-audit.json \
  --triage docs/runbooks/audit-triage.json
```

## Triage rules

- Do not silence scanners. Do not `|| true` or `continue-on-error`.
- Each ignore needs `id`, `ecosystem` (`pip` or `pnpm`), `package`, `until`
  (`YYYY-MM-DD`), and `reason`.
- `until` is a review deadline, not a license to ship forever. Expired ignores
  fail CI even if the advisory is still present.
- Prefer upgrading the pin in a later task over extending `until`.
- This task does not edit `apps/web` or lockfiles; remaining findings stay in
  the triage file until a dedicated bump.

## Recorded 2026-12-02 (America/Phoenix)

- `pip-audit` on `uv export --frozen`: no known vulnerabilities.
- `pnpm audit`: 0 advisories (info/low/moderate/high/critical all 0).
- `audit-triage.json` `ignored` list is empty.
