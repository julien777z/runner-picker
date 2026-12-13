import json
import logging
import os
import sys
from collections.abc import Callable
from http import HTTPStatus
from http.client import HTTPException
from typing import Final, TypeGuard
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pick_runner.models.runner_api import Runner, RunnerLabel, RunnerPage

PAGE_SIZE: Final[int] = 100
SKIPPED_STATUSES: Final[frozenset[int]] = frozenset({HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND})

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


# Responses are checked with the standard library into the shapes in models/runner_api.py, not
# parsed into Pydantic models: the action installs nothing, so a package install can never stop a
# pick from falling back to the hosted runner.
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


def parse_page(value: object) -> RunnerPage:
    """Read one runners API page, raising ValueError when its shape is unexpected."""

    total = value.get("total_count") if is_object(value) else None
    runners = value.get("runners") if is_object(value) else None

    if not isinstance(total, int) or not is_array(runners):
        raise ValueError("The runners response lacks total_count or runners")

    return RunnerPage(total_count=total, runners=[parse_runner(runner) for runner in runners])


def online_runners(fetch: Fetch, scope: str) -> list[frozenset[str]]:
    """Return the lowercased label sets of every online self-hosted runner registered to a scope."""

    found: list[frozenset[str]] = []
    seen = 0
    page = 1

    while True:
        response = parse_page(fetch(f"{scope}/actions/runners?per_page={PAGE_SIZE}&page={page}"))
        found += [
            frozenset(label["name"].casefold() for label in runner["labels"])
            for runner in response["runners"]
            if runner["status"] == "online"
        ]

        seen += len(response["runners"])

        if seen >= response["total_count"] or not response["runners"]:
            return found

        page += 1


def online(fetch: Fetch, scopes: list[str], preferred: list[str]) -> bool:
    """Report whether an online runner in any readable scope carries every preferred label."""

    wanted = {label.casefold() for label in preferred}
    skipped: list[str] = []

    for scope in scopes:
        try:
            registered = online_runners(fetch, scope)
        except HTTPError as error:
            error.close()

            if error.code not in SKIPPED_STATUSES:
                raise

            skipped.append(f"{scope}: HTTP {error.code}")
            continue

        if any(wanted <= names for names in registered):
            return True

    if len(skipped) == len(scopes):
        logger.warning("::warning::Could not read any runners (%s)", "; ".join(skipped))

    return False


def pick(fetch: Fetch, scopes: list[str], preferred: list[str], fallback: list[str]) -> list[str]:
    """Choose the preferred labels while a matching runner is online, else the fallback."""

    try:
        return preferred if online(fetch, scopes, preferred) else fallback
    except (OSError, ValueError, HTTPException) as error:
        logger.warning("::warning::Could not check runners, using the fallback: %s", error)

        return fallback


def main() -> None:
    """Write the runs-on labels for the next job to the step output."""

    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    token = os.environ["TOKEN"]

    if not token:
        raise SystemExit("::error::The token input is empty")

    preferred = labels("preferred", os.environ["PREFERRED"])
    fallback = labels("fallback", os.environ["FALLBACK"])
    scopes = [
        f"repos/{os.environ['GITHUB_REPOSITORY']}",
        f"orgs/{os.environ['GITHUB_REPOSITORY_OWNER']}",
    ]

    choice = pick(fetcher(os.environ["GITHUB_API_URL"], token), scopes, preferred, fallback)
    logger.info("Selected runs-on: %s", ", ".join(choice))

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"runs-on={json.dumps(choice)}\n")


if __name__ == "__main__":
    main()
