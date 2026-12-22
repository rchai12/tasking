"""Phase 4a: the Hermes token, issued like a client token but refused by the intake API."""

import re

import pytest

from docket import domain
from docket.clients import (
    CLIENTS,
    UNKNOWN_CLIENT_MESSAGE,
    ClientError,
    client_tokens,
    issue_token,
    mcp_token,
    token_name,
)
from docket.keychain import KeychainUnavailable
from tests.fakes import FakeKeychain

MARK = "Phase 4a given test: remove this marker"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_names() -> None:
    assert domain.HERMES_CLIENT == "hermes"
    assert domain.MCP_CLIENTS == ("hermes",)
    assert domain.API_CLIENTS == ("email",)
    assert CLIENTS == ("email", "hermes")
    assert UNKNOWN_CLIENT_MESSAGE == "Clients are: email, hermes."
    assert token_name("hermes") == "client.hermes"


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_hermes_token_is_issued_and_read_back(fake_keychain: FakeKeychain) -> None:
    assert mcp_token() is None
    token = issue_token("hermes")
    assert TOKEN.fullmatch(token)
    assert fake_keychain.secrets[("docket", "client.hermes")] == token
    assert mcp_token() == token


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_intake_api_never_accepts_the_hermes_token(fake_keychain: FakeKeychain) -> None:
    hermes = issue_token("hermes")
    assert client_tokens() == {}
    email = issue_token("email")
    assert client_tokens() == {email: "email"}
    assert hermes not in client_tokens()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_second_hermes_token_needs_replace(fake_keychain: FakeKeychain) -> None:
    first = issue_token("hermes")
    with pytest.raises(ClientError) as raised:
        issue_token("hermes")
    assert str(raised.value) == "hermes already has a token; use --replace to issue a new one."
    assert mcp_token() == first
    second = issue_token("hermes", replace=True)
    assert second != first
    assert mcp_token() == second


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_keychain_failure_reading_the_hermes_token_is_not_hidden(
    fake_keychain: FakeKeychain,
) -> None:
    fake_keychain.error = KeychainUnavailable("keychain unavailable: client.hermes")
    with pytest.raises(KeychainUnavailable):
        mcp_token()
