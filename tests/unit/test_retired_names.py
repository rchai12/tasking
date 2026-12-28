"""Phase 4e: no retired client's name survives in the package.

Conductor (the `langgraph` project) was retired on 2026-12-28, and Hermes is the only agent that
calls this app. The name is prose only: nothing here renames the `agent` audit actor, the
`client="agent"` request-key string, a Keychain item, a tool or a field.
"""

from pathlib import Path

import pytest

MARK = "Phase 4e given test: remove this marker"
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
RETIRED = "conductor"
SERVER = SRC / "docket" / "mcp_server" / "server.py"
DOC = '"""The docket MCP server: the tools Hermes calls, over local HTTP or over stdio."""'


@pytest.mark.xfail(reason=MARK, strict=True)
def test_no_source_file_names_the_retired_client() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in sorted(SRC.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if RETIRED in line.lower()
    ]
    assert found == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_server_module_says_what_it_serves_and_to_whom() -> None:
    """Read as text, so no test imports the MCP SDK outside `docket mcp serve`'s own path."""
    assert SERVER.read_text(encoding="utf-8").splitlines()[0] == DOC
