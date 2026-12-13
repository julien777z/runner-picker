from email.message import Message
from urllib.error import HTTPError

from pick_runner.models.runner_api import Runner, RunnerLabel, RunnerPage

REPOSITORY = "example-owner/example-repository"
REPOSITORY_SCOPE = f"repos/{REPOSITORY}"
ORGANIZATION_SCOPE = "orgs/example-owner"
SCOPES = [REPOSITORY_SCOPE, ORGANIZATION_SCOPE]
PREFERRED = ["self-hosted", "Linux", "ARM64"]
FALLBACK = ["ubuntu-latest"]


def runner(status: str, *labels: str) -> Runner:
    """Return one runner with the fields the picker reads."""

    return Runner(status=status, labels=[RunnerLabel(name=label) for label in labels])


def page(total: int, *runners: Runner) -> RunnerPage:
    """Return one runners API page."""

    return RunnerPage(total_count=total, runners=list(runners))


# The API sends more fields than the picker reads; it ignores the rest.
WIRE_PAGE: object = {
    "total_count": 1,
    "runners": [
        {
            "id": 1,
            "name": "example-runner",
            "os": "Linux",
            "status": "online",
            "busy": True,
            "labels": [
                {"id": 1, "name": "self-hosted", "type": "read-only"},
                {"id": 2, "name": "Linux", "type": "read-only"},
                {"id": 3, "name": "ARM64", "type": "custom"},
            ],
        }
    ],
}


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
