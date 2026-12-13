from typing import TypedDict


class LabelBody(TypedDict):
    id: int
    name: str
    type: str


class RunnerBody(TypedDict):
    id: int
    name: str
    os: str
    status: str
    busy: bool
    labels: list[LabelBody]


class PageBody(TypedDict):
    total_count: int
    runners: list[RunnerBody]
