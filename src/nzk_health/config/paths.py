"""Where nzk-health's files live: the packaged reference tables and the workspace.

Reference tables (the Korean concentration-response functions and WPP 2024's Korean death
rates) ship *inside* the package.
Every downloaded and generated file lands under a workspace root the caller controls, which
is the current working directory unless ``NZK_HEALTH_HOME`` points elsewhere.

Reads: the environment variable ``NZK_HEALTH_HOME``.
Writes: nothing.
Decisions: none.
"""

from __future__ import annotations

import os
from pathlib import Path

# Packaged, read-only reference tables.
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_DIR = PACKAGE_ROOT / "reference"


def _workspace_root() -> Path:
    configured = os.environ.get("NZK_HEALTH_HOME")
    return Path(configured).expanduser().resolve() if configured else Path.cwd().resolve()


WORKSPACE_ROOT = _workspace_root()

DATA_DIR = WORKSPACE_ROOT / "data"

# Raw KOSIS responses (one JSON per table and year) and their normalized tables.
KOSIS_RAW_DIR = DATA_DIR / "raw" / "kosis"
KOSIS_INTERIM_DIR = DATA_DIR / "interim" / "kosis"

# The 2021 행정동 boundaries the districts are dissolved from.
BOUNDARY_RAW_DIR = DATA_DIR / "raw" / "boundaries"

# The UN's World Population Prospects 2024 files the Korean death rate table is derived from.
WPP_RAW_DIR = DATA_DIR / "raw" / "wpp"

# The health baseline APHIAM reads (aphiam/health-baseline/1), for a standalone `make build`.
HEALTH_BASELINE_DIR = DATA_DIR / "processed" / "health_baseline"
