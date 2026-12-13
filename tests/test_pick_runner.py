import json
import logging
from http.client import IncompleteRead
from pathlib import Path

import pytest

from fixtures import (
    FALLBACK,
    MATCHING,
    OFFLINE_MATCHING,
    ORGANIZATION_SCOPE,
    OTHER_LABELS,
    PREFERRED,
    REPOSITORY,
    REPOSITORY_SCOPE,
    SCOPES,
    WIRE_PAGE,
    FakeApi,
    page,
    pages_of,
)
from pick_runner.__main__ import labels, main, pick


class TestPick:
    @pytest.mark.parametrize(
        ("responses", "expected", "warns"),
        [
            pytest.param(pages_of(REPOSITORY_SCOPE, page(1, MATCHING)), PREFERRED, False, id="online-match"),
            pytest.param(pages_of(REPOSITORY_SCOPE, WIRE_PAGE), PREFERRED, False, id="full-api-response"),
            pytest.param(
                pages_of(REPOSITORY_SCOPE, page(1, OFFLINE_MATCHING)), FALLBACK, False, id="offline-match"
            ),
            pytest.param(
                pages_of(REPOSITORY_SCOPE, page(1, OTHER_LABELS)), FALLBACK, False, id="missing-label"
            ),
            pytest.param(
                {**pages_of(REPOSITORY_SCOPE, 403), **pages_of(ORGANIZATION_SCOPE, page(1, MATCHING))},
                PREFERRED,
                False,
                id="organization-runner",
            ),
            pytest.param(
                pages_of(REPOSITORY_SCOPE, page(2, OTHER_LABELS), page(2, MATCHING)),
                PREFERRED,
                False,
                id="second-page",
            ),
            pytest.param({**pages_of(REPOSITORY_SCOPE, 403)}, FALLBACK, True, id="no-readable-scope"),
            pytest.param(
                {**pages_of(REPOSITORY_SCOPE, 500), **pages_of(ORGANIZATION_SCOPE, page(1, OTHER_LABELS))},
                FALLBACK,
                True,
                id="server-error",
            ),
            pytest.param(pages_of(REPOSITORY_SCOPE, {"runners": "none"}), FALLBACK, True, id="malformed"),
            pytest.param(
                pages_of(REPOSITORY_SCOPE, {"total_count": 1, "runners": [{"status": "online"}]}),
                FALLBACK,
                True,
                id="runner-without-labels",
            ),
            pytest.param(pages_of(REPOSITORY_SCOPE, IncompleteRead(b"")), FALLBACK, True, id="cut-off-body"),
        ],
    )
    def test_picks(
        self,
        responses: dict[str, object],
        expected: list[str],
        warns: bool,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(logging.WARNING):
            assert pick(FakeApi(responses), SCOPES, PREFERRED, FALLBACK) == expected

        assert any("::warning::" in record.message for record in caplog.records) is warns

    def test_matches_labels_case_insensitively(self) -> None:
        api = FakeApi(pages_of(REPOSITORY_SCOPE, page(1, MATCHING)))

        assert pick(api, SCOPES, ["SELF-HOSTED", "linux"], FALLBACK) == ["SELF-HOSTED", "linux"]


class TestLabels:
    def test_trims_and_drops_empty_entries(self) -> None:
        assert labels("fallback", " ubuntu-latest , ,") == ["ubuntu-latest"]

    def test_rejects_an_empty_list(self) -> None:
        with pytest.raises(SystemExit, match="preferred input needs at least one label"):
            labels("preferred", " , ")


class TestMain:
    def test_rejects_an_empty_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TOKEN", "")

        with pytest.raises(SystemExit, match="token input is empty"):
            main()

    def test_writes_the_fallback_when_runners_are_unreadable(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        output = tmp_path / "output"
        monkeypatch.setenv("TOKEN", "test-token")
        monkeypatch.setenv("PREFERRED", ", ".join(PREFERRED))
        monkeypatch.setenv("FALLBACK", ", ".join(FALLBACK))
        monkeypatch.setenv("GITHUB_REPOSITORY", REPOSITORY)
        monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", "example-owner")
        monkeypatch.setenv("GITHUB_API_URL", "http://127.0.0.1:9")
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))

        main()

        assert output.read_text() == f"runs-on={json.dumps(FALLBACK)}\n"
