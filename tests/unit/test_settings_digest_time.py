"""Phase 5g: `DOCKET_DIGEST_TIME`, the home-zone time of the daily digest."""

from datetime import time

import pytest

from docket import config

MARK = "Phase 5g given test: remove this marker when docket run serves the API and the loop"


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_digest_time_defaults_to_seven() -> None:
    assert config.get_settings().digest_time == time(7)


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    ("value", "expected"),
    [("07:00", time(7)), ("18:30", time(18, 30)), ("00:00", time(0)), ("23:59", time(23, 59))],
    ids=["seven", "evening", "midnight", "last-minute"],
)
def test_the_digest_time_reads_hours_and_minutes(
    monkeypatch: pytest.MonkeyPatch, value: str, expected: time
) -> None:
    monkeypatch.setenv("DOCKET_DIGEST_TIME", value)
    assert config.get_settings().digest_time == expected


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "value",
    ["7:00", "24:00", "07:60", "07:00:00", "", " 07:00", "0700", "07:00Z", "٠٧:٠٠"],
    ids=[
        "one-digit-hour",
        "hour-24",
        "minute-60",
        "seconds",
        "empty",
        "leading-space",
        "no-colon",
        "zone-suffix",
        "non-ascii-digits",
    ],
)
def test_a_bad_digest_time_is_refused_with_a_constant_message(
    monkeypatch: pytest.MonkeyPatch, value: str, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DOCKET_DIGEST_TIME", value)
    with pytest.raises(config.ConfigError) as raised:
        config.get_settings()
    assert str(raised.value) == "DOCKET_DIGEST_TIME must be HH:MM"
    assert raised.value.__cause__ is None
    assert capsys.readouterr() == ("", "")


def test_a_bad_digest_time_is_named_after_every_other_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCKET_DIGEST_TIME", "24:00")
    monkeypatch.setenv("DOCKET_WEB_PORT", "80")
    with pytest.raises(config.ConfigError) as raised:
        config.get_settings()
    assert str(raised.value) == "DOCKET_WEB_PORT must be 1024 to 65535"
