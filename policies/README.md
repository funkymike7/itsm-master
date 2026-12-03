# Remediation policy

ITSM-POL-001: in-process fail-closed evaluator (D34). Lab YAML is the source
loaded into `approval.policy_revisions`. `execution-deny.rego` is documentation
for a future OPA profile and is **not** evaluated. Compose profile `policy`
stays off.

Default deny. Missing policy, identity, or audit fails closed.
`POST /executions` remains 403.
