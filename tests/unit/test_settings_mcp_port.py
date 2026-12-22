"""Phase 4a: the `DOCKET_MCP_PORT` setting, read like `DOCKET_WEB_PORT`."""

import pytest

from docket.config import MCP_PORT_MESSAGE, ConfigError, get_settings

MARK = "Phase 4a given test: remove this marker"


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_message_and_the_default() -> None:
    assert MCP_PORT_MESSAGE == "DOCKET_MCP_PORT must be 1024 to 65535"
    assert get_settings().mcp_port == 8768


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize("value", ["1024", "8768", "9000", "65535"])
def test_a_good_port_is_read(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("DOCKET_MCP_PORT", value)
    assert get_settings().mcp_port == int(value)


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    "value",
    ["80", "1023", "65536", "0", "-1", "8768.5", "", "eight", "87 68"],
    ids=["eighty", "below", "above", "zero", "negative", "fraction", "empty", "word", "spaced"],
)
def test_a_bad_port_is_refused_with_a_constant_message(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("DOCKET_MCP_PORT", value)
    with pytest.raises(ConfigError) as raised:
        get_settings()
    assert str(raised.value) == MCP_PORT_MESSAGE
    assert raised.value.__cause__ is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_bad_web_port_is_named_before_a_bad_mcp_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """`mcp_port` is last in `_FIELD_MESSAGES`, so every other field is named first."""
    monkeypatch.setenv("DOCKET_WEB_PORT", "80")
    monkeypatch.setenv("DOCKET_MCP_PORT", "80")
    with pytest.raises(ConfigError) as raised:
        get_settings()
    assert str(raised.value) == "DOCKET_WEB_PORT must be 1024 to 65535"
