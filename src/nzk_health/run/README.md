# run: the `nzk-health build` command

## What this step does

`nzk-health build` runs the package from start to end. It downloads the four KOSIS tables
and the boundary file if they are missing and assigns every KOSIS row to the 2021 admin
units. Then it builds population and baseline mortality rates and writes the health baseline
APHIAM reads. Each output records which nzk-health wrote it (`provenance.py`), so APHIAM can
check the output against the commit its region config pins.

## Reads

- The KOSIS tables, through `scrape/kosis.py`. Only a missing table needs `KOSIS_API_KEY`.
- The 2021 행정동 boundary file, through `admin_units/boundaries.py`.
- The installed package's metadata, for the producer stamp.

## Writes

The health baseline, in `--output-dir` (APHIAM always passes one) or, for a standalone
`make build`, in `data/processed/health_baseline/` under the workspace root.

## How the files fit together

1. `cli.py`: `fetch` downloads and normalizes the four KOSIS tables. `build` reads the
   boundary map, makes the admin units and the crosswalk (`admin_units/`), builds the
   population and baseline mortality tables (`health_baseline/tables.py`) and writes them
   (`health_baseline/output.py`). `main` is the console script.
2. `provenance.py`: `producer` returns the package, version and commit, and whether the
   checkout had uncommitted changes. `health_baseline/output.py` puts it in the manifest.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |

No decision has its home here. The years `fetch` asks for are health-P1
(population-years-2015-to-2042).

## Start reading at

`build` in `cli.py`, which calls every other step in order.
