"""AuthorizationService: who the caller is and what they may read, from the data as it is now."""

from datetime import date

import pytest
from support.builders import make_retrieval

from kb.authorization.service import AuthorizationService
from kb.models import Employee, ItemId, group_principal, user_principal
from kb.storage.database import Repositories

pytestmark = pytest.mark.integration

SALARY = ItemId("policies:policy:salary-bands")
GIULIA = "giulia.rossi@example.com"


@pytest.fixture
def authorization(synced, repos: Repositories) -> AuthorizationService:
    return AuthorizationService(repos.principals, repos.items)


def test_unknown_and_inactive_callers_are_refused(
    authorization: AuthorizationService, repos: Repositories
) -> None:
    assert authorization.caller("nobody@example.com") is None
    giulia = authorization.caller(GIULIA.upper())
    assert isinstance(giulia, Employee) and giulia.email == GIULIA
    repos.principals.replace_directory([])
    assert authorization.caller(GIULIA) is None


def test_chunk_filter_carries_the_callers_current_principals(
    authorization: AuthorizationService,
) -> None:
    giulia = authorization.caller(GIULIA)
    assert giulia is not None
    chunk_filter = authorization.chunk_filter(
        giulia, today=date(2026, 11, 27), include_history=True
    )
    assert user_principal(GIULIA) in chunk_filter.principals
    assert group_principal("all-employees") in chunk_filter.principals
    assert chunk_filter.include_history is True


def test_can_read_follows_the_item_acl(authorization: AuthorizationService) -> None:
    giulia = authorization.caller(GIULIA)
    assert giulia is not None
    assert not authorization.can_read(giulia, SALARY)
    assert authorization.can_read(giulia, ItemId("policies:policy:remote-work"))
    people = giulia.model_copy(update={"groups": [*giulia.groups, "people-team"]})
    assert authorization.can_read(people, SALARY)


def test_retrieval_reads_only_through_authorization(synced, repos: Repositories) -> None:
    _, embedder, search, _ = synced
    retrieval = make_retrieval(repos, search, embedder)
    assert isinstance(retrieval.authorization, AuthorizationService)
    assert not hasattr(retrieval, "principals")
