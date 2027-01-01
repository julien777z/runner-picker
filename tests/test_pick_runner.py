import json
import logging
from http import HTTPStatus
from http.client import IncompleteRead
from pathlib import Path

import pytest

from fixtures import (
    FALLBACK,
    GROUP_RUNNERS,
    GROUP_WITHOUT_ID,
    MATCHING,
    OFFLINE_MATCHING,
    ONE_GROUP,
    OTHER_LABELS,
    PREFERRED,
    REPOSITORY,
    REPOSITORY_RUNNERS,
    VISIBLE_GROUPS,
    WIRE_PAGE,
    FakeApi,
    pages_of,
    runners,
)
from pick_runner.__main__ import labels, main, pick


class TestPickRunner:
    """Test which runner the action sends a job to."""

    @pytest.mark.parametrize(
        ("responses", "expected", "warns"),
        [
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, runners(1, MATCHING)), PREFERRED, False, id="online-match"
            ),
            pytest.param(pages_of(REPOSITORY_RUNNERS, WIRE_PAGE), PREFERRED, False, id="full-api-response"),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, runners(1, OFFLINE_MATCHING)),
                FALLBACK,
                False,
                id="offline-match",
            ),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, runners(1, OTHER_LABELS)), FALLBACK, False, id="missing-label"
            ),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, runners(2, OTHER_LABELS), runners(2, MATCHING)),
                PREFERRED,
                False,
                id="second-page",
            ),
            pytest.param(
                {
                    **pages_of(REPOSITORY_RUNNERS, runners(0)),
                    **pages_of(VISIBLE_GROUPS, ONE_GROUP),
                    **pages_of(GROUP_RUNNERS, runners(1, MATCHING)),
                },
                PREFERRED,
                False,
                id="organization-runner",
            ),
            pytest.param(
                {
                    **pages_of(REPOSITORY_RUNNERS, HTTPStatus.INTERNAL_SERVER_ERROR),
                    **pages_of(VISIBLE_GROUPS, ONE_GROUP),
                    **pages_of(GROUP_RUNNERS, runners(1, MATCHING)),
                },
                PREFERRED,
                False,
                id="organization-runner-after-server-error",
            ),
            pytest.param(
                {
                    **pages_of(REPOSITORY_RUNNERS, runners(0)),
                    **pages_of(VISIBLE_GROUPS, {"total_count": 0, "runner_groups": []}),
                    **pages_of(GROUP_RUNNERS, runners(1, MATCHING)),
                },
                FALLBACK,
                False,
                id="group-closed-to-repository",
            ),
            pytest.param(
                {
                    **pages_of(REPOSITORY_RUNNERS, runners(0)),
                    **pages_of(VISIBLE_GROUPS, HTTPStatus.FORBIDDEN),
                },
                FALLBACK,
                True,
                id="unreadable-organization",
            ),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, HTTPStatus.FORBIDDEN), FALLBACK, True, id="unreadable-repository"
            ),
            pytest.param(
                {
                    **pages_of(REPOSITORY_RUNNERS, runners(0)),
                    **pages_of(VISIBLE_GROUPS, GROUP_WITHOUT_ID),
                    **pages_of(GROUP_RUNNERS, runners(1, MATCHING)),
                },
                FALLBACK,
                True,
                id="group-without-id",
            ),
            pytest.param(pages_of(REPOSITORY_RUNNERS, {"runners": "none"}), FALLBACK, True, id="malformed"),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, {"total_count": 1, "runners": [{"status": "online"}]}),
                FALLBACK,
                True,
                id="runner-without-labels",
            ),
            pytest.param(
                pages_of(REPOSITORY_RUNNERS, IncompleteRead(b"")), FALLBACK, True, id="cut-off-body"
            ),
        ],
    )
    def test_picks(
        self,
        responses: dict[str, object],
        expected: list[str],
        warns: bool,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Test that a job moves to its fallback only without a usable runner, warning when one was unread."""

        with caplog.at_level(logging.WARNING):
            assert pick(FakeApi(responses), REPOSITORY, PREFERRED, FALLBACK) == expected

        assert any("::warning::" in record.message for record in caplog.records) is warns

    def test_label_case_is_ignored(self) -> None:
        """Test that labels match in any case, as GitHub matches them."""

        api = FakeApi(pages_of(REPOSITORY_RUNNERS, runners(1, MATCHING)))

        assert pick(api, REPOSITORY, ["SELF-HOSTED", "linux"], FALLBACK) == ["SELF-HOSTED", "linux"]

    def test_labels_are_trimmed(self) -> None:
        """Test that spaces and empty entries around commas are dropped."""

        assert labels("fallback", " ubuntu-latest , ,") == ["ubuntu-latest"]

    def test_empty_label_list_is_refused(self) -> None:
        """Test that an input naming no label fails the step."""

        with pytest.raises(SystemExit, match="preferred input needs at least one label"):
            labels("preferred", " , ")

    def test_empty_token_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that a missing secret fails the step instead of always falling back."""

        monkeypatch.setenv("TOKEN", "")

        with pytest.raises(SystemExit, match="token input is empty"):
            main()

    def test_unreachable_api_writes_the_fallback(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Test that the step output holds the fallback when GitHub can't be reached."""

        output = tmp_path / "output"
        monkeypatch.setenv("TOKEN", "test-token")
        monkeypatch.setenv("PREFERRED", ", ".join(PREFERRED))
        monkeypatch.setenv("FALLBACK", ", ".join(FALLBACK))
        monkeypatch.setenv("GITHUB_REPOSITORY", REPOSITORY)
        monkeypatch.setenv("GITHUB_API_URL", "http://127.0.0.1:9")
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))

        main()

        assert output.read_text() == f"runs-on={json.dumps(FALLBACK)}\n"
