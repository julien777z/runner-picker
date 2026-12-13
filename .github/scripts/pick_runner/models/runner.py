from pydantic import BaseModel, ConfigDict


class RunnerLabel(BaseModel):
    """A label on a self-hosted runner."""

    model_config = ConfigDict(frozen=True)

    name: str


class Runner(BaseModel):
    """A self-hosted runner as the runners API reports it."""

    model_config = ConfigDict(frozen=True)

    status: str
    labels: list[RunnerLabel]

    @property
    def online(self) -> bool:
        """Report whether GitHub sees the runner connected."""

        return self.status == "online"

    @property
    def label_names(self) -> frozenset[str]:
        """Return the runner's label names, lowercased for matching."""

        return frozenset(label.name.casefold() for label in self.labels)


class RunnerPage(BaseModel):
    """One page of the runners API response."""

    model_config = ConfigDict(frozen=True)

    total_count: int
    runners: list[Runner]
