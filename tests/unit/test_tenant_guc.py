from __future__ import annotations

from uuid import uuid4

import pytest

from itsm_api.tenancy import require_tenant_id


@pytest.mark.unit
def test_require_tenant_id_rejects_missing() -> None:
    with pytest.raises(ValueError, match="never the body"):
        require_tenant_id(None)


@pytest.mark.unit
def test_require_tenant_id_accepts_uuid() -> None:
    tenant_id = uuid4()
    assert require_tenant_id(tenant_id) == tenant_id
