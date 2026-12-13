from typing import TypedDict


class RunnerLabel(TypedDict):
    """A label on a self-hosted runner, as far as the picker reads it."""

    name: str


class Runner(TypedDict):
    """A self-hosted runner, as far as the picker reads it."""

    status: str
    labels: list[RunnerLabel]


class RunnerPage(TypedDict):
    """One page of the runners API response, as far as the picker reads it."""

    total_count: int
    runners: list[Runner]
