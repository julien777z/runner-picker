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


def is_object(value: object) -> TypeGuard[dict[str, object]]:
    """Report whether a parsed JSON value is an object, whose keys JSON makes strings."""

    return isinstance(value, dict)


def is_array(value: object) -> TypeGuard[list[object]]:
    """Report whether a parsed JSON value is an array."""

    return isinstance(value, list)


def runner_labels(runner: object) -> frozenset[str] | None:
    """Return a runner's lowercased label names while it is online, else None."""

    if not is_object(runner):
        raise ValueError("A runner entry is not an object")

    status = runner.get("status")
    labels = runner.get("labels")

    if not isinstance(status, str) or not is_array(labels):
        raise ValueError("A runner entry lacks its status or labels")

    names = [label.get("name") if is_object(label) else None for label in labels]

    if not all(isinstance(name, str) for name in names):
        raise ValueError("A runner label lacks a name")

    return frozenset(str(name).casefold() for name in names) if status == "online" else None


def online_runners(fetch: Fetch, scope: str) -> list[frozenset[str]]:
    """Return the label sets of every online self-hosted runner registered to a scope."""

    found: list[frozenset[str]] = []
    seen = 0
    page = 1

    while True:
        body = fetch(f"{scope}/actions/runners?per_page={PAGE_SIZE}&page={page}")
        total = body.get("total_count") if is_object(body) else None
        runners = body.get("runners") if is_object(body) else None

        if not isinstance(total, int) or not is_array(runners):
            raise ValueError("The runners response lacks total_count or runners")

        found += [names for names in map(runner_labels, runners) if names is not None]
        seen += len(runners)

        if seen >= total or not runners:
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
