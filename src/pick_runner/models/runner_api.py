from typing import TypedDict


class RunnerLabel(TypedDict):
    """A label on a self-hosted runner, as far as the picker reads it."""

    name: str


class Runner(TypedDict):
    """A self-hosted runner, as far as the picker reads it."""

    status: str
    labels: list[RunnerLabel]


class RunnerGroup(TypedDict):
    """An organization's runner group, as far as the picker reads it."""

    id: int


class Page(TypedDict):
    """One page of a list response, with its entries still unread."""

    total_count: int
    entries: list[object]
