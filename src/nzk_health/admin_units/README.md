# admin_units: the 229 admin units and boundary harmonization

## What this step does

Makes the admin units of Korea's health baseline and assigns every KOSIS row of any year to
one of them. The admin units are the 229 KOSIS units of the 2021 districts, with each of the
11 cities that have non-autonomous gu (구) as one admin unit. KOSIS reports districts as they
were each year, in two code systems (KOSTAT and MOIS) that reuse the same five digits for
different districts. Every join therefore goes through one crosswalk (boundary
harmonization).

## Reads

The pinned 2021-10-01 행정동 GeoJSON from vuski/admdongkor, downloaded once into
`data/raw/boundaries/` and checked by SHA-256.

## Writes

Only that download. It returns the admin units, the crosswalk and the assigned rows to
`run/cli.py` and `health_baseline/tables.py`.

## How the files fit together

1. `boundaries.py`: `download` fetches and checks the boundary file. `read_dong` gives one
   row per 행정동 with its KOSTAT and MOIS codes and its admin unit (`admin_code_of`).
   `admin_units` dissolves the 행정동 into admin units, and `crosswalk` lists every KOSTAT and
   MOIS district code with its admin unit.
2. `districts.py`: `assign_admin_units` assigns each KOSIS district code to an admin unit, in
   the order of health-A3 (boundary-harmonization-rules). `harmonize` applies it to a whole
   table. It keeps a city's own row over the rows of its gu, drops abolished districts and the
   whole-province or whole-city rows in `AGGREGATE_ROWS`, and stops on anything it cannot
   assign, including any other row with data whose code is not five digits.

## Decisions

| Decision | Status | Where in the code |
| --- | --- | --- |
| health-A1 (admin-units-229-with-cities-whole) | decided | `boundaries.py`: `admin_units`, `admin_code_of` |
| health-A2 (boundary-map-2021-10-01) | decided | `boundaries.py`: `URL`, `SHA256`, `download` |
| health-A3 (boundary-harmonization-rules) | decided | `districts.py`: `MOVED`, `AGGREGATE_ROWS`, `assign_admin_units`, `harmonize` |

## Start reading at

The docstring of `boundaries.py`, which explains the two code systems, then
`assign_admin_units` in `districts.py`.
