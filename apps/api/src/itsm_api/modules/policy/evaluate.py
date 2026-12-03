"""Default-deny in-process evaluator. Compose policy profile stays off."""

from __future__ import annotations

from itsm_api.modules.policy.types import (
    CHANGE_OK,
    DIGEST_RE,
    IMPLEMENTED_RISKS,
    EvaluationInput,
    EvaluationResult,
    IdentityUnavailableError,
    PolicyDocument,
)

_EXECUTE_CAPABILITY = "execute_approved_action"


def evaluate_document(
    document: PolicyDocument,
    inp: EvaluationInput,
    *,
    policy_version: int | None = None,
    policy_digest: str | None = None,
) -> EvaluationResult:
    actor = (inp.actor or "").strip()
    if not actor:
        raise IdentityUnavailableError("identity context is missing")
    reasons: list[str] = []
    environment = (inp.environment or "").strip()
    if environment != "lab" or environment not in document.allowed_environments:
        reasons.append(f"environment {environment or '(missing)'} is not allowed")
    risk = (inp.risk or "").strip()
    if risk not in IMPLEMENTED_RISKS or risk not in document.allowed_risks:
        reasons.append(f"risk {risk or '(missing)'} is denied")
    capability = (inp.capability or "").strip()
    if (
        not capability
        or capability == _EXECUTE_CAPABILITY
        or capability not in document.allowed_capabilities
    ):
        reasons.append(f"capability {capability or '(missing)'} is denied")
    digest = (inp.artifact_digest or "").strip().lower()
    if not DIGEST_RE.match(digest):
        reasons.append("G3 artifact digest is missing or not SHA-256")
    parameter_digest = (inp.parameter_digest or "").strip().lower()
    if not DIGEST_RE.match(parameter_digest):
        reasons.append("parameter digest is missing or not SHA-256")
    if not (inp.target_id or "").strip():
        reasons.append("target_id is required")
    if inp.execute_automatically:
        reasons.append("execute_automatically is never authorization")
    needs_g5 = risk == "R1" or risk in document.require_isolated_tests_for_risks
    needs_g7 = risk == "R1" or risk in document.require_change_for_risks
    needs_g8 = risk == "R1" or risk in document.require_g8_for_risks
    if needs_g5 and not inp.isolated_tests_recorded:
        reasons.append("G5 isolated tests are not recorded")
    if needs_g7:
        state = (inp.change_state or "").strip()
        if state not in CHANGE_OK:
            reasons.append("G7 change is not authorized")
    if needs_g8 and (not inp.approval_present or inp.approval_expired):
        reasons.append("G8 execution approval is missing or expired")
    decision: str = "allow" if not reasons else "deny"
    return EvaluationResult(
        decision=decision,  # type: ignore[arg-type]
        reasons=reasons,
        policy_key=document.id,
        policy_version=policy_version,
        policy_digest=policy_digest,
    )
