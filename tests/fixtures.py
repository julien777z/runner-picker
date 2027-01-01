from email.message import Message
from http import HTTPStatus
from urllib.error import HTTPError

from pick_runner.models.runner_api import Runner, RunnerLabel

REPOSITORY = "example-owner/example-repository"
REPOSITORY_RUNNERS = f"repos/{REPOSITORY}/actions/runners?"
GROUPS = "orgs/example-owner/actions/runner-groups"
VISIBLE_GROUPS = f"{GROUPS}?visible_to_repository=example-repository&"
GROUP_RUNNERS = f"{GROUPS}/7/runners?"
PREFERRED = ["self-hosted", "Linux", "ARM64"]
FALLBACK = ["ubuntu-latest"]


def runner(status: str, *labels: str) -> Runner:
    """Return one runner with the fields the picker reads."""

    return Runner(status=status, labels=[RunnerLabel(name=label) for label in labels])


def runners(total: int, *entries: Runner) -> object:
    """Return one page of a runners response."""

    return {"total_count": total, "runners": list(entries)}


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

ONE_GROUP: object = {"total_count": 1, "runner_groups": [{"id": 7, "name": "example-group"}]}
GROUP_WITHOUT_ID: object = {"total_count": 1, "runner_groups": [{"name": "example-group"}]}

MATCHING = runner("online", "self-hosted", "Linux", "ARM64")
OFFLINE_MATCHING = runner("offline", "self-hosted", "Linux", "ARM64")
OTHER_LABELS = runner("online", "self-hosted", "Linux", "X64")


class FakeApi:
    """Serve recorded API responses by path, raising HTTP errors where given and 404 elsewhere."""

    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses

    def __call__(self, path: str) -> object:
        response = self.responses.get(path, HTTPStatus.NOT_FOUND)

        if isinstance(response, BaseException):
            raise response

        if isinstance(response, HTTPStatus):
            raise HTTPError(path, response, response.phrase, Message(), None)

        return response


def pages_of(path: str, *bodies: object) -> dict[str, object]:
    """Map a list's numbered page paths to their bodies."""

    return {f"{path}per_page=100&page={number}": body for number, body in enumerate(bodies, 1)}
