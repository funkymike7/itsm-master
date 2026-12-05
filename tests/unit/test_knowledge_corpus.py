from __future__ import annotations

import pytest

from itsm_api.knowledge_corpus.application import (
    APPLICATION_ISSUE_COUNT,
    APPLICATION_PLATFORM,
    APPLICATION_VERSION,
    application_display_id,
    iter_application_articles,
)
from itsm_api.knowledge_corpus.aws import (
    AWS_ISSUE_COUNT,
    AWS_PLATFORM,
    AWS_VERSION,
    aws_display_id,
    iter_aws_articles,
)
from itsm_api.knowledge_corpus.azure import (
    AZURE_ISSUE_COUNT,
    AZURE_PLATFORM,
    AZURE_VERSION,
    azure_display_id,
    iter_azure_articles,
)
from itsm_api.knowledge_corpus.database import (
    DATABASE_ISSUE_COUNT,
    DATABASE_PLATFORM,
    DATABASE_VERSION,
    database_display_id,
    iter_database_articles,
)
from itsm_api.knowledge_corpus.iseries import (
    ISERIES_ISSUE_COUNT,
    ISERIES_PLATFORM,
    ISERIES_VERSION,
    iseries_display_id,
    iter_iseries_articles,
)
from itsm_api.knowledge_corpus.kubernetes import (
    KUBERNETES_ISSUE_COUNT,
    KUBERNETES_PLATFORM,
    KUBERNETES_VERSION,
    iter_kubernetes_articles,
    kubernetes_display_id,
)
from itsm_api.knowledge_corpus.linux import (
    LINUX_ISSUE_COUNT,
    LINUX_PLATFORM,
    LINUX_VERSION,
    iter_linux_articles,
    linux_display_id,
)
from itsm_api.knowledge_corpus.middleware import (
    MIDDLEWARE_ISSUE_COUNT,
    MIDDLEWARE_PLATFORM,
    MIDDLEWARE_VERSION,
    iter_middleware_articles,
    middleware_display_id,
)
from itsm_api.knowledge_corpus.network import (
    NETWORK_ISSUE_COUNT,
    NETWORK_PLATFORM,
    NETWORK_VERSION,
    iter_network_articles,
    network_display_id,
)
from itsm_api.knowledge_corpus.windows import (
    WINDOWS_ISSUE_COUNT,
    WINDOWS_PLATFORM,
    WINDOWS_VERSION,
    iter_windows_articles,
    windows_display_id,
)


@pytest.mark.unit
def test_windows_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_windows_articles()
    assert WINDOWS_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-WIN-0001"
    assert display_ids[-1] == windows_display_id(200)
    assert display_ids[-1] == "KB-WIN-0200"
    for row in articles:
        assert row["platform"] == WINDOWS_PLATFORM
        assert row["version"] == WINDOWS_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No WinRM, JEA, or live host" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open WinRM" not in row["proposed_resolution"]


@pytest.mark.unit
def test_linux_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_linux_articles()
    assert LINUX_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-LNX-0001"
    assert display_ids[-1] == linux_display_id(200)
    assert display_ids[-1] == "KB-LNX-0200"
    win_titles = {row["title"] for row in iter_windows_articles()}
    assert not (set(titles) & win_titles)
    for row in articles:
        assert row["platform"] == LINUX_PLATFORM
        assert row["version"] == LINUX_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No SSH, Ansible, or live host" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]


@pytest.mark.unit
def test_kubernetes_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_kubernetes_articles()
    assert KUBERNETES_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-K8S-0001"
    assert display_ids[-1] == kubernetes_display_id(200)
    assert display_ids[-1] == "KB-K8S-0200"
    win_titles = {row["title"] for row in iter_windows_articles()}
    lnx_titles = {row["title"] for row in iter_linux_articles()}
    assert not (set(titles) & win_titles)
    assert not (set(titles) & lnx_titles)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == KUBERNETES_PLATFORM
        assert row["version"] == KUBERNETES_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No kubectl exec, live API, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_network_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_network_articles()
    assert NETWORK_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-NET-0001"
    assert display_ids[-1] == network_display_id(200)
    assert display_ids[-1] == "KB-NET-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == NETWORK_PLATFORM
        assert row["version"] == NETWORK_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No SSH, SNMP write, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_database_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_database_articles()
    assert DATABASE_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-DB-0001"
    assert display_ids[-1] == database_display_id(200)
    assert display_ids[-1] == "KB-DB-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == DATABASE_PLATFORM
        assert row["version"] == DATABASE_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "No live SQL, SSH, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_iseries_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_iseries_articles()
    assert ISERIES_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-ISE-0001"
    assert display_ids[-1] == iseries_display_id(200)
    assert display_ids[-1] == "KB-ISE-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
        | {row["title"] for row in iter_database_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == ISERIES_PLATFORM
        assert row["version"] == ISERIES_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "IBM i is not certified" in row["uncertainty"]
        assert "No 5250, live QSYS, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]
        assert "open 5250" not in row["proposed_resolution"]


@pytest.mark.unit
def test_middleware_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_middleware_articles()
    assert MIDDLEWARE_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-MDW-0001"
    assert display_ids[-1] == middleware_display_id(200)
    assert display_ids[-1] == "KB-MDW-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
        | {row["title"] for row in iter_database_articles()}
        | {row["title"] for row in iter_iseries_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == MIDDLEWARE_PLATFORM
        assert row["version"] == MIDDLEWARE_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "Not a certified vendor runbook" in row["uncertainty"]
        assert "No SSH, live JVM attach, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_application_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_application_articles()
    assert APPLICATION_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-APP-0001"
    assert display_ids[-1] == application_display_id(200)
    assert display_ids[-1] == "KB-APP-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
        | {row["title"] for row in iter_database_articles()}
        | {row["title"] for row in iter_iseries_articles()}
        | {row["title"] for row in iter_middleware_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == APPLICATION_PLATFORM
        assert row["version"] == APPLICATION_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "Not a certified vendor runbook" in row["uncertainty"]
        assert "Not an Operational Intelligence error catalog" in row["uncertainty"]
        assert "No SSH, live process attach, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_azure_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_azure_articles()
    assert AZURE_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-AZU-0001"
    assert display_ids[-1] == azure_display_id(200)
    assert display_ids[-1] == "KB-AZU-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
        | {row["title"] for row in iter_database_articles()}
        | {row["title"] for row in iter_iseries_articles()}
        | {row["title"] for row in iter_middleware_articles()}
        | {row["title"] for row in iter_application_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == AZURE_PLATFORM
        assert row["version"] == AZURE_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "Not a certified vendor runbook" in row["uncertainty"]
        assert "Not an Operational Intelligence error catalog" in row["uncertainty"]
        assert "No az login, live Azure API, SSH, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]


@pytest.mark.unit
def test_aws_corpus_is_two_hundred_unique_lab_articles() -> None:
    articles = iter_aws_articles()
    assert AWS_ISSUE_COUNT == 200
    assert len(articles) == 200
    titles = [row["title"] for row in articles]
    display_ids = [row["display_id"] for row in articles]
    codes = [row["error_codes"][0] for row in articles]
    ids = [row["id"] for row in articles]
    assert len(set(titles)) == 200
    assert len(set(display_ids)) == 200
    assert len(set(codes)) == 200
    assert len(set(ids)) == 200
    assert display_ids[0] == "KB-AWS-0001"
    assert display_ids[-1] == aws_display_id(200)
    assert display_ids[-1] == "KB-AWS-0200"
    prior = (
        {row["title"] for row in iter_windows_articles()}
        | {row["title"] for row in iter_linux_articles()}
        | {row["title"] for row in iter_kubernetes_articles()}
        | {row["title"] for row in iter_network_articles()}
        | {row["title"] for row in iter_database_articles()}
        | {row["title"] for row in iter_iseries_articles()}
        | {row["title"] for row in iter_middleware_articles()}
        | {row["title"] for row in iter_application_articles()}
        | {row["title"] for row in iter_azure_articles()}
    )
    assert not (set(titles) & prior)
    assert "Memory pressure in the lab cluster" not in titles
    for row in articles:
        assert row["platform"] == AWS_PLATFORM
        assert row["version"] == AWS_VERSION
        assert row["uncertainty"]
        assert "Synthetic lab knowledge" in row["uncertainty"]
        assert "Not a certified vendor runbook" in row["uncertainty"]
        assert "Not an Operational Intelligence error catalog" in row["uncertainty"]
        assert "No aws login, live AWS API, SSH, or unmanaged target" in row["prerequisites"]
        assert "Do not" in row["proposed_resolution"]
        assert "open SSH" not in row["proposed_resolution"]
        assert "kubectl exec" not in row["proposed_resolution"]
