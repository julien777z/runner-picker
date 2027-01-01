import json
import logging
import os
import sys
from collections.abc import Callable
from http import HTTPStatus
from http.client import HTTPException
from typing import Final, TypeGuard
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from pick_runner.models.runner_api import Page, Runner, RunnerGroup, RunnerLabel

PAGE_SIZE: Final[int] = 100

logger = logging.getLogger(__name__)

Fetch = Callable[[str], object]


def labels(name: str, value: str) -> list[str]:
    """Split a comma-separated input into its labels, failing when it names none."""

    found = [label.strip() for label in value.split(",") if label.strip()]

    if not found:
        raise SystemExit(f"::error::The {name} input needs at least one label")

    return found


def fetcher(api_url: str, token: str) -> Fetch:
    """Return a reader of GitHub API paths that authenticates with the token."""

    def fetch(path: str) -> object:
        request = Request(
            f"{api_url}/{path}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )

        with urlopen(request, timeout=30) as response:
            return json.load(response)

    return fetch


def is_object(value: object) -> TypeGuard[dict[str, object]]:
    """Report whether a parsed JSON value is an object, whose keys JSON makes strings."""

    return isinstance(value, dict)


def is_array(value: object) -> TypeGuard[list[object]]:
    """Report whether a parsed JSON value is an array."""

    return isinstance(value, list)


def parse_label(value: object) -> RunnerLabel:
    """Read one runner label, raising ValueError when its shape is unexpected."""

    name = value.get("name") if is_object(value) else None

    if not isinstance(name, str):
        raise ValueError("A runner label lacks a name")

    return RunnerLabel(name=name)


def parse_runner(value: object) -> Runner:
    """Read one runner, raising ValueError when its shape is unexpected."""

    status = value.get("status") if is_object(value) else None
    labels = value.get("labels") if is_object(value) else None

    if not isinstance(status, str) or not is_array(labels):
        raise ValueError("A runner entry lacks its status or labels")

    return Runner(status=status, labels=[parse_label(label) for label in labels])


def parse_group(value: object) -> RunnerGroup:
    """Read one runner group, raising ValueError when its shape is unexpected."""

    identifier = value.get("id") if is_object(value) else None

    if not isinstance(identifier, int):
        raise ValueError("A runner group lacks its id")

    return RunnerGroup(id=identifier)


def parse_page(value: object, field: str) -> Page:
    """Read one page of a list response, raising ValueError when its shape is unexpected."""

    total = value.get("total_count") if is_object(value) else None
    entries = value.get(field) if is_object(value) else None

    if not isinstance(total, int) or not is_array(entries):
        raise ValueError(f"The response lacks total_count or {field}")

    return Page(total_count=total, entries=entries)


def read_entries(fetch: Fetch, path: str, field: str) -> list[object]:
    """Return every entry of a paginated list response."""

    entries: list[object] = []
    separator = "&" if "?" in path else "?"
    page = 1

    while True:
        response = parse_page(fetch(f"{path}{separator}per_page={PAGE_SIZE}&page={page}"), field)
        entries += response["entries"]

        if len(entries) >= response["total_count"] or not response["entries"]:
            return entries

        page += 1


def read_runners(fetch: Fetch, path: str) -> list[Runner]:
    """Return the self-hosted runners listed under a repository or runner group path."""

    return [parse_runner(entry) for entry in read_entries(fetch, f"{path}/runners", "runners")]


def repository_runners(fetch: Fetch, repository: str) -> list[Runner]:
    """Return the runners registered to the repository."""

    return read_runners(fetch, f"repos/{repository}/actions")


def organization_runners(fetch: Fetch, repository: str) -> list[Runner]:
    """Return the organization's runners in the groups that the repository may use."""

    owner, _, name = repository.partition("/")
    groups = f"orgs/{owner}/actions/runner-groups"
    visible = f"{groups}?visible_to_repository={quote(name)}"

    try:
        entries = read_entries(fetch, visible, "runner_groups")
    except HTTPError as error:
        if error.code != HTTPStatus.NOT_FOUND:
            raise

        # GitHub answers 404 when the owner is a personal account, which has no runner groups.
        error.close()

        return []

    return [
        runner for entry in entries for runner in read_runners(fetch, f"{groups}/{parse_group(entry)['id']}")
    ]


def matches(runner: Runner, wanted: set[str]) -> bool:
    """Report whether a runner is online and carries every wanted label."""

    return runner["status"] == "online" and wanted <= {label["name"].casefold() for label in runner["labels"]}


def pick(fetch: Fetch, repository: str, preferred: list[str], fallback: list[str]) -> list[str]:
    """Choose the preferred labels while a matching runner is online, else the fallback."""

    wanted = {label.casefold() for label in preferred}
    unread: list[str] = []

    for scope, read in (("repository", repository_runners), ("organization", organization_runners)):
        try:
            if any(matches(runner, wanted) for runner in read(fetch, repository)):
                return preferred
        except (OSError, ValueError, HTTPException) as error:
            unread.append(f"{scope}: {error}")

            if isinstance(error, HTTPError):
                error.close()

    if unread:
        logger.warning("::warning::Using the fallback without reading every runner (%s)", "; ".join(unread))

    return fallback


def main() -> None:
    """Write the runs-on labels for the next job to the step output."""

    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    token = os.environ["TOKEN"]

    if not token:
        raise SystemExit("::error::The token input is empty")

    preferred = labels("preferred", os.environ["PREFERRED"])
    fallback = labels("fallback", os.environ["FALLBACK"])
    fetch = fetcher(os.environ["GITHUB_API_URL"], token)

    choice = pick(fetch, os.environ["GITHUB_REPOSITORY"], preferred, fallback)
    logger.info("Selected runs-on: %s", ", ".join(choice))

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"runs-on={json.dumps(choice)}\n")


if __name__ == "__main__":
    main()
