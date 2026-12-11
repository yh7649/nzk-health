# config: where the files are

## What this step does

This folder holds the paths every step shares rather than a step of the build. `paths.py`
says where the packaged reference tables are and where every downloaded and generated file
goes.

## Reads

The environment variable `NZK_HEALTH_HOME`, which the caller (APHIAM or you) sets to the
workspace root. Without it, the workspace is the folder the command is run from.

## Writes

Nothing.

## How the files fit together

`paths.py` has two roots. `REFERENCE_DIR` holds the packaged, read-only tables
(`src/nzk_health/reference/`). The workspace root holds everything a build makes, in
`data/raw/` (downloads, with the WPP 2024 files in `data/raw/wpp/`), `data/interim/`
(normalized KOSIS tables) and
`data/processed/health_baseline/` (the standalone output). The workspace is disposable,
because a build fetches or remakes every file in it.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |

None.

## Start reading at

`paths.py`.
