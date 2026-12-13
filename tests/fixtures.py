from email.message import Message
from urllib.error import HTTPError

from models.runner_api import LabelBody, PageBody, RunnerBody

REPOSITORY = "example-owner/example-repository"
REPOSITORY_SCOPE = f"repos/{REPOSITORY}"
ORGANIZATION_SCOPE = "orgs/example-owner"
SCOPES = [REPOSITORY_SCOPE, ORGANIZATION_SCOPE]
PREFERRED = ["self-hosted", "Linux", "ARM64"]
FALLBACK = ["ubuntu-latest"]


def runner(status: str, *labels: str) -> RunnerBody:
    """Return one runner as the runners API serializes it."""

    return RunnerBody(
        id=1,
        name="example-runner",
        os="Linux",
        status=status,
        busy=False,
        labels=[LabelBody(id=index, name=label, type="custom") for index, label in enumerate(labels)],
    )


def page(total: int, *runners: RunnerBody) -> PageBody:
    """Return one runners API page."""

    return PageBody(total_count=total, runners=list(runners))


MATCHING = runner("online", "self-hosted", "Linux", "ARM64")
OFFLINE_MATCHING = runner("offline", "self-hosted", "Linux", "ARM64")
OTHER_LABELS = runner("online", "self-hosted", "Linux", "X64")


class FakeApi:
    """Serve recorded runners API responses by path, raising HTTP errors where given."""

    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses

    def __call__(self, path: str) -> object:
        response = self.responses.get(path, 404)

        if isinstance(response, BaseException):
            raise response

        if isinstance(response, int):
            raise HTTPError(path, response, "error", Message(), None)

        return response


def pages_of(scope: str, *bodies: object) -> dict[str, object]:
    """Map a scope's numbered page paths to their bodies."""

    return {
        f"{scope}/actions/runners?per_page=100&page={number}": body for number, body in enumerate(bodies, 1)
    }
