"""Verify the Git tag matches the package version exactly."""

import os
import tomllib
from pathlib import Path

project = Path(__file__).resolve().parents[1] / "pyproject.toml"
version = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
tag = os.environ["GITHUB_REF_NAME"]
if tag != f"v{version}":
    raise SystemExit(f"Expected tag v{version}, got {tag}")
