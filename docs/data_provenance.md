# Data provenance

Nothing downloaded is tracked in Git. `make build` fetches the KOSIS tables and the
boundary file into the workspace (`NZK_HEALTH_HOME`). The two WPP 2024 files are fetched only
by `nzk-health wpp-rates`, into `data/raw/wpp/`, to remake the packaged table of Korea's death
rates.

| Source | What | Terms |
|---|---|---|
| [KOSIS OpenAPI](https://kosis.kr/openapi/) (Statistics Korea) | `DT_1B04006` resident population by age, `DT_1B80A18` deaths and death rates by age, `DT_1BPB002E` projected population by age, `DT_1BPB001` projected population by province and age | Korean public statistics. A free API key is required (`KOSIS_API_KEY`) and never committed |
| [vuski/admdongkor](https://github.com/vuski/admdongkor) `ver20211001` | 행정동 boundaries with KOSTAT and MOIS codes, downloaded from commit `7360288` and pinned by SHA-256 in `src/nzk_health/admin_units/boundaries.py` | CC BY 4.0, derived from Statistics Korea SGIS boundaries (KOGL Type 1) |
| [UN World Population Prospects 2024](https://population.un.org/wpp/) (UN DESA, Population Division) | Medium variant: deaths by single age and sex, 2024 to 2100 (`WPP2024_DeathsBySingleAgeSex_Medium_2024-2100.csv.gz`, SHA-256 `c66a441c5688f168511f9b776b8f6ea8e6092bbb0999203d96e34d93e8eb0efe`), and population by five-year age group and sex (`WPP2024_PopulationByAge5GroupSex_Medium.csv.gz`, SHA-256 `a04d7d1486a5eb2832cc812d599448f0a71e8ac9e1e7e6fa4066673d6a2487cd`), from the UN's CSV downloads (https://population.un.org/wpp/downloads, read 2026-12-11). Pinned in `src/nzk_health/health_baseline/wpp.py`. Only Korea's death rates by year and age band derived from them are packaged, as `src/nzk_health/reference/wpp2024_korea_death_rates.csv` | CC BY 3.0 IGO |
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

The UN's World Population Prospects 2024 are under the Creative Commons Attribution 3.0 IGO
license (CC BY 3.0 IGO), as the UN's WPP 2024 publications state. It allows sharing and
adapting the data, commercially or not, with credit and a note of what was changed. The
packaged table changes the data in three ways: it keeps Korea only, sums WPP's ages into this
package's 17 age bands, and divides deaths by mid-year population. Cite it as: United Nations,
Department of Economic and Social Affairs, Population Division (2024). World Population
Prospects 2024, Online Edition.
