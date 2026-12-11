# Data provenance

Nothing downloaded is tracked in Git. `make build` fetches the KOSIS tables and the
boundary file into the workspace (`NZK_HEALTH_HOME`).

| Source | What | Terms |
|---|---|---|
| [KOSIS OpenAPI](https://kosis.kr/openapi/) (Statistics Korea) | `DT_1B04006` resident population by age, `DT_1B80A18` deaths and death rates by age, `DT_1BPB002E` projected population by age, `DT_1BPB001` projected population by province and age | Korean public statistics. A free API key is required (`KOSIS_API_KEY`) and never committed |
| [vuski/admdongkor](https://github.com/vuski/admdongkor) `ver20211001` | 행정동 boundaries with KOSTAT and MOIS codes, downloaded from commit `7360288` and pinned by SHA-256 in `src/nzk_health/admin_units/boundaries.py` | CC BY 4.0, derived from Statistics Korea SGIS boundaries (KOGL Type 1) |
| `src/nzk_health/reference/` | Korean CRFs (cohorts: Byun et al. 2024, Kim et al. 2020, Lim et al. 2020, and the WHO HRAPIE / Hoek et al. 2013 coefficient as transcribed from Kim et al. 2025) and the evidence for each parameter | Values transcribed from the cited publications. Each row gives its `source_url` |

Raw KOSIS responses are kept as returned, one JSON per table and year under
`data/raw/kosis/`. `metadata*.json` records each file's SHA-256 and whether it was
downloaded or reused.

KOSIS's usage guide (https://kosis.kr/serviceInfo/useGuide.do, read 2026-12-10) lets anyone
use, reuse and redistribute KOSIS statistics, commercially or not, as long as the source is
stated and the figures are not changed or distorted. The source names the producing agency,
the survey, the compilation date, the date retrieved, the table title and its URL. The
admdongkor boundaries are under CC BY 4.0, and their `LICENSE-DATA` (section 3) asks users to
keep this notice: "This data is derived from administrative-dong boundaries released by Statistics Korea SGIS (https://sgis.kostat.go.kr) under KOGL Type 1, modified by vuski/admdongkor (https://github.com/vuski/admdongkor), distributed under CC BY 4.0." Neither is shipped in this repository. The build downloads both at
run time. The health baseline is built from them, so credit both when you publish it.
