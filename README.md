# Runner Picker

Send a job to your self-hosted runners while one is online, and to another runner while none is.

## Features

- Chooses the preferred labels while an online runner carries all of them.
- Falls back to the labels you give, such as a GitHub-hosted runner, otherwise.
- Checks the repository's runners and, for an organization, those in the runner groups the repository may use.
- Counts busy runners as available, so jobs wait for your runners rather than move.
- Falls back, with a warning, when any of those runners can't be read.
- Takes labels as comma-separated lists and returns a value for `runs-on`.
- Runs on the runner's own `python3` (3.10 or later) with only the standard library, installing nothing and leaving the job's Python as it was.

## Example

Pick once, then run a job on the result:

```yaml
jobs:
  pick-runner:
    runs-on: ubuntu-latest
    outputs:
      runs-on: ${{ steps.pick.outputs.runs-on }}
    steps:
      - id: pick
        uses: julien777z/runner-picker@main
        with:
          preferred: self-hosted, linux, x64
          fallback: ubuntu-latest
          token: ${{ secrets.RUNNER_STATUS_TOKEN }}

  build:
    needs: pick-runner
    runs-on: ${{ fromJSON(needs.pick-runner.outputs.runs-on) }}
    steps:
      - run: echo "Running on $RUNNER_NAME"
```

Call it once per fallback when jobs fall back to different runners, each step with its own `id` and job output.

## Inputs

| Name | Default | Purpose |
|---|---|---|
| `preferred` | required | Comma-separated labels a runner must all carry to be chosen while online |
| `fallback` | required | Comma-separated labels to use while no such runner is online |
| `token` | required | Token that can read the self-hosted runners: a fine-grained token with repository **Administration: read** for the repository's runners and, for an organization, **Self-hosted runners: read** for its runners |

The `runs-on` output is a JSON list of labels for `fromJSON()`.

## Local Development

With the Python in `.python-version` and [uv](https://docs.astral.sh/uv/) installed:

```sh
uv sync --locked
uv run --locked black --check .
uv run --locked pyright
uv run --locked pytest
```

Run the picker against a repository; it appends `runs-on=...` to the file `GITHUB_OUTPUT` names:

```sh
GITHUB_API_URL=https://api.github.com GITHUB_REPOSITORY=owner/name \
  GITHUB_OUTPUT=/dev/stdout TOKEN="$(gh auth token)" PREFERRED="self-hosted" FALLBACK="ubuntu-latest" \
  uv run --locked python -m pick_runner
```
