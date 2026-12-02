# Development and release

Use [uv](https://docs.astral.sh/uv/) and a supported CPython:

```sh
uv sync --locked
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked mypy
uv run --locked pytest --cov --cov-report=term-missing --cov-report=xml
APPENDZIP_HYPOTHESIS_PROFILE=extended uv run --locked pytest
```

The test suite compares exact binary contents and covers nested and Unicode names, ZIP64, duplicate entries, metadata, archive comments, supported compression methods, malformed input, and rollback. Hypothesis exercises single rewrites and randomized operation sequences against a dictionary model. The minimized baseline failures are kept as ordinary tests for adding an empty member at `a/a` and preserving an archive comment containing one NUL byte. The scheduled workflow uploads the Hypothesis database and JUnit report on failure.

The Linux Atheris check complements these tests by mutating ZIP bytes and checking successful output and rollback. It uses stored or DEFLATE data, bounded input sizes, and a small generated corpus. The job limits runs, wall time, per-input time, RSS, and per-file disk usage, and uploads failing inputs as artifacts. To run it locally on Linux:

```sh
uv run --locked --python 3.12 --group fuzz python scripts/fuzz_zip.py --seed /tmp/appendzip-corpus
mkdir -p fuzz-artifacts
(
  ulimit -f 1024
  timeout --kill-after=10s 100s uv run --locked --python 3.12 --group fuzz \
    python scripts/fuzz_zip.py /tmp/appendzip-corpus -max_len=16384 -max_total_time=60 \
    -runs=20000 -timeout=5 -rss_limit_mb=512 -artifact_prefix=fuzz-artifacts/
)
```

## Benchmarking

On Linux, run `python scripts/benchmark.py /path/to/original-checkout` to compare wall time and peak resident memory. The script runs each operation in a fresh Python process, alternates which version runs first, and reports medians over five runs. It verifies every resulting archive against the same expected member names and SHA-256 digests.

## Build and release

```sh
uv build --no-sources
uv run --locked twine check --strict dist/*
for artifact in dist/*.tar.gz dist/*.whl; do
  uv run --isolated --no-project --with "./$artifact" -- python scripts/smoke_install.py 0.2.0
done
```

GitHub Actions runs the full test matrix on pull requests and pushes to `main`. The release workflow runs the same checks on `v*` tags and requires the tag to equal `v` followed by the package version. After publishing, it creates a GitHub release with generated notes for that existing tag.

Publishing is disabled during PyPI account recovery. After recovery, configure these settings once:

1. In GitHub, create a `pypi` environment, restrict deployment to version tags, and require maintainer approval where the repository plan supports required reviewers.
2. In the existing `appendzip` project on PyPI, add a GitHub Actions Trusted Publisher. Enter owner `barakplasma`, repository `append-zip`, workflow filename `release.yml`, and environment `pypi`.
3. Set the repository variable `APPENDZIP_ENABLE_PYPI_PUBLISH` to `true` only once the maintainer is ready to publish from version tags. After approval, tag the verified commit, for example `v0.2.0`, and push that tag explicitly. The publish job uses GitHub's OIDC token. Existing credentials remain available until the maintainer decides they can be removed.

## Download dashboard

The weekly collector queries the [PyPI Stats API](https://pypistats.org/api/packages/appendzip/overall?mirrors=false) with mirrors excluded. It merges daily counts into [version-controlled JSON](../site/downloads.json) by UTC date. API revisions refresh the same date and older records survive beyond the 180-day API window. The dashboard shows counts for recorded dates with denominators for incomplete months and rolling windows. Repeat downloads and automated installs count as separate events. The site serves its own JSON, JavaScript, and styles.

Enable GitHub Actions on the fork if needed and set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. Allow the collector's `GITHUB_TOKEN` to commit the JSON update to `main` under the repository's branch rules. If those rules prohibit bot commits, run `python scripts/collect_downloads.py` and submit the JSON update by pull request until a repository-specific collection route is configured. The workflow's manual run on `main` performs collection and deploys the dashboard. Scheduled workflows run from `main` and may need to be enabled in the Actions tab on a fork.
