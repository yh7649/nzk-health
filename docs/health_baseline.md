# The health baseline for APHIAM: `aphiam/health-baseline/1`

`nzk-health build --output-dir <dir>` writes five files into `<dir>`:

```text
manifest.json
admin_units.geojson
population.csv
mortality.csv
crfs.csv
```

APHIAM reads `manifest.json` first and refuses it unless `schema` is
`aphiam/health-baseline/1`. Paths in the manifest are relative to the manifest itself.
APHIAM's `docs/schemas/health-baseline.md` gives the region-neutral layout, with required and
optional columns. This page says what Korea puts in it.

The manifest's `citations` list the four KOSIS tables, the boundary map, the UN's World
Population Prospects 2024 and the five papers behind the Korean CRFs. APHIAM copies them into
each run's bibliography.

## The admin units

`admin_level` is `district` and `parent_levels` is `[province]`, so APHIAM reports health
impacts by district, by province and nationally.

The 229 districts are the KOSIS units of the 2021 districts (si-gun-gu, 시군구). The 11
cities that have non-autonomous gu (구) stay whole (수원, 성남, 안양, 안산, 고양, 용인, 청주,
천안, 전주, 포항, 창원), each as one admin unit, because KOSIS projects those cities'
population as a whole.

`admin_id` is `KOR-` plus the Statistics Korea (KOSTAT) district code, `admin_name` the
Korean name, and `admin_code` the bare code (종로구 = `11010`). `province_id` and
`province_name` give each district's province (si-do, 시도). In `province_id` (`KOR-11`),
the number after `KOR-` is the KOSTAT province code, not ISO 3166-2. Polygons are the
2021-10-01 행정동 boundaries dissolved to admin units, in WGS84.

## The tables

| File | Columns | Years |
|---|---|---|
| `population.csv` | `admin_id, year, age_band, population, source` | 2015–2042 |
| `mortality.csv` | `admin_id, year, age_band, endpoint, rate_per_person, deaths, source` | 2015–2100 (to `--end-year`) |
| `crfs.csv` | APHIAM's CRF columns (`crf_id`, `model_type`, `endpoint`, `beta_per_ugm3`, ...) | n/a |

Age bands are `0-4`, `5-9`, ..., `75-79`, `80+`, both sexes together. `source` is
`registered` through 2024, `projected` (`DT_1BPB002E`) from 2025, or
`province_projected_2024_share` for the admin units of 전라남도 and 세종. The registered
population is resident registration at year end (`DT_1B04006`). Before this release the
values were `registered` and `held_from_2024_registered`, and before that `observed` and
`held_from_2024_observed`. APHIAM never reads `source`, so these renames keep version 1.

`endpoint` is `all_cause`. `rate_per_person` is the baseline mortality rate. Through 2024
(`source` `registered`) it is KOSIS's death rate (`DT_1B80A18`) divided by 100,000, and
`deaths` gives the registered deaths. From 2025 (`source` `wpp2024_scaled_2024_rate`) it is
the admin unit and age band's 2024 rate times the change in Korea's death rate for that band
since 2024 in the UN's World Population Prospects 2024, medium variant (health-M3
(mortality-after-2024-follows-wpp)). These rows have no `deaths`. A band's WPP rate is the
deaths of every WPP age inside it over their mid-year population, so the 80+ rate follows the
share of people over 85 as it grows. The rates run to the build's `--end-year`, 2100 by
default and at most, since WPP 2024 ends there. `source` is an optional column, so version 1
stays.

All four rows of `crfs.csv` have `specification_role` `sensitivity`. Each row's `notes`
start with its sub-role (the main Korean cohort CRF, the lower Korean estimate, the
policy-HIA benchmark, the elderly cohort CRF). The WHO HRAPIE / Hoek et al. 2013 row is
`hoek_2013_hrapie_all_cause`, named for the coefficient's origin. It was
`korea_guide_hoek_2013_policy` before this release, so runs made before it show the old ID.

APHIAM uses population only for shares. It multiplies each admin unit and age band's share
of the national population by GCAM's national total for the model year.

## How every year lands on the 2021 admin units

KOSIS reports districts as they were each year, in two code systems. Mortality and
projections use KOSTAT codes, and resident population uses the Ministry of the Interior
(MOIS) codes. The same five digits name different districts in the two (`11110` is 노원구 to
KOSTAT, 종로구 to MOIS), so every row goes through the crosswalk the 행정동 map provides.
`src/nzk_health/admin_units/districts.py` assigns rows in this order:

1. **Moved, renamed or oddly coded districts**: 인천 남구 became 미추홀구 in 2018, 군위군
   moved from 경상북도 to 대구 in 2023, and the projection codes 광주's five gu with seven
   digits (`1224010` to `1224050`).
2. **The 2021 crosswalk**, after undoing KOSIS's province renumbering of MOIS codes, which it
   applies to every year (강원 `42` → `51`, 전북 `45` → `52`).
3. **A gu onto its city.** When a city is reported both whole and by gu, the city's own row
   is used.
4. **The same name in the same province**, which covers KOSTAT's 2024 renumbering of every
   county (gun, 군), such as 담양군 `36310` → `36510`.

Rows that remain unassigned must be empty (KOSIS keeps abolished districts as rows of zeros),
and any other unassigned row stops the build. Three rows total a whole province or city at the
district level and are dropped, because the admin units they total come in their own rows:
세종 in resident population (MOIS `36`) and in mortality (KOSTAT `29`), and 광주 in the
projection (KOSTAT `1224`). Any other row with data whose code is not five digits stops the
build. Each year's admin units add up to KOSIS's
national total. If they are more than 0.5% apart, the build stops. The manifest's
`harmonization` (boundary harmonization) records what was dropped and how each district was
assigned.

## Known gaps

- **No district projection for 전라남도 or 세종.** KOSIS's `DT_1BPB002E` has no rows for
  them. From 2025 each of their 23 admin units keeps its 2024 registered share of its province
  in each age band, times KOSIS's province projection (`DT_1BPB001`), and `source` says so.
  세종 is one admin unit, so it takes its province projection as it is. The province
  projection has four scenarios, and the build reads the medium one (중위 추계, KOSIS's base
  projection). That is the district projection's own series: in every year from 2025 to 2042
  the districts of `DT_1BPB002E` add up exactly to `DT_1BPB001`'s medium scenario for each
  province it covers, and all admin units together equal its national total. Within each
  province the admin units' shares stay at 2024's, so a county ageing faster than its province
  is not seen (health-P3 (unprojected-admin-units-scaled-by-province)).
- **Population projections end in 2042.** This package does not extend them. For later
  model years APHIAM is to carry population on with GCAM's (aphiam-H7), and until that is
  in APHIAM's code it holds 2042's shares (aphiam-H6).
- **Baseline mortality rates after 2024 follow one national trend.** Every admin unit keeps
  its 2024 rate in each age band and moves with Korea's WPP 2024 rate for that band, so
  districts do not converge or diverge after 2024. Single-year rates are noisy in small
  districts, and a 2024 rate of zero (553 admin unit and age band cells, 423 of them under
  age 20) stays zero. Still, each year keeps its own rates, because a pooled average would mix
  in the COVID-19 deaths of 2022 (health-M2 (single-year-mortality-rates)). WPP rounds deaths
  to the person, so the bands under 35 move up and down by a few percent from year to year,
  mostly after 2060. 20-24, 25-29 and 30-34 are inside APHIAM's CRF ages, but their deaths
  are few.
- **Only all-cause mortality.** Non-accidental and NCD+LRI rates by age and district are
  not in public KOSIS tables, so CRFs on those endpoints (Byun et al. 2024 here, GEMM in APHIAM)
  are reported as blocked.

## Changing the schema

Adding optional columns, files, or manifest keys keeps version 1. Renaming a required
column, or changing its type, unit, or meaning, needs `aphiam/health-baseline/2` and a
matching change in APHIAM.
