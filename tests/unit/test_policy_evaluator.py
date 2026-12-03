"""In-process evaluator: default deny, R0 allow, R2/non-lab/unknown deny."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.modules.policy.evaluate import evaluate_document
from itsm_api.modules.policy.types import (
    EMBEDDED_LAB_POLICY,
    IdentityUnavailableError,
    PolicyDocument,
    digest_policy,
    lab_policy_path,
    load_lab_policy_document,
)

pytestmark = pytest.mark.unit

SHA = "a" * 64
PARAMS = "b" * 64
ROOT = Path(__file__).resolve().parents[2]


def _doc() -> PolicyDocument:
    return PolicyDocument.model_validate(load_lab_policy_document())


def _r0(**overrides: object):
    from itsm_api.modules.policy.types import EvaluationInput

    payload = {
        "artifact_digest": SHA,
        "parameter_digest": PARAMS,
        "target_id": "ci-lab-workload",
        "environment": "lab",
        "risk": "R0",
        "capability": "collect_diagnostics",
        "actor": "lab-alpha-agent",
    }
    payload.update(overrides)
    return EvaluationInput.model_validate(payload)


def test_lab_yaml_matches_embedded_document() -> None:
    from_disk = load_lab_policy_document()
    embedded = PolicyDocument.model_validate(EMBEDDED_LAB_POLICY).model_dump()
    assert from_disk == embedded
    assert lab_policy_path().is_file()
    assert digest_policy(from_disk) == digest_policy(embedded)


def test_rego_is_documentation_and_not_imported() -> None:
    import itsm_api.modules.policy.evaluate as evaluate_mod

    source = Path(evaluate_mod.__file__).read_text(encoding="utf-8")
    assert ".rego" not in source
    assert "openpolicyagent" not in source.lower()
    assert "import opa" not in source.lower()
    text = (ROOT / "policies" / "execution-deny.rego").read_text(encoding="utf-8")
    assert "default allow := false" in text
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "opa" not in compose.lower()
    assert "openpolicyagent" not in compose.lower()


def test_r0_diagnostics_allow_without_g8() -> None:
    result = evaluate_document(_doc(), _r0())
    assert result.decision == "allow"
    assert result.reasons == []
    assert result.policy_key == "lab.execution"


def test_default_deny_for_r2_non_lab_and_unknown_capability() -> None:
    r2 = evaluate_document(_doc(), _r0(risk="R2"))
    assert r2.decision == "deny"
    assert any("R2" in reason for reason in r2.reasons)

    prod = evaluate_document(_doc(), _r0(environment="production"))
    assert prod.decision == "deny"
    assert any("production" in reason for reason in prod.reasons)

    unknown = evaluate_document(_doc(), _r0(capability="reboot"))
    assert unknown.decision == "deny"

    execute = evaluate_document(_doc(), _r0(capability="execute_approved_action"))
    assert execute.decision == "deny"


def test_r1_requires_g5_g7_g8() -> None:
    missing = evaluate_document(_doc(), _r0(risk="R1", capability="simulate"))
    assert missing.decision == "deny"
    joined = " ".join(missing.reasons)
    assert "G5" in joined
    assert "G7" in joined
    assert "G8" in joined

    allowed = evaluate_document(
        _doc(),
        _r0(
            risk="R1",
            capability="simulate",
            isolated_tests_recorded=True,
            change_state="authorized",
            approval_present=True,
        ),
    )
    assert allowed.decision == "allow"
    assert allowed.reasons == []


def test_missing_identity_fails_closed() -> None:
    with pytest.raises(IdentityUnavailableError):
        evaluate_document(_doc(), _r0(actor=""))


def test_execute_automatically_never_allows() -> None:
    result = evaluate_document(_doc(), _r0(execute_automatically=True))
    assert result.decision == "deny"
    assert any("execute_automatically" in reason for reason in result.reasons)


def test_missing_artifact_digest_is_g3_deny() -> None:
    result = evaluate_document(_doc(), _r0(artifact_digest="not-a-digest"))
    assert result.decision == "deny"
    assert any("G3" in reason for reason in result.reasons)
