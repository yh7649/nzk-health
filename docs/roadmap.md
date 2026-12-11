# Roadmap

Open work for nzk-health. Finished items are deleted, because Git keeps the history.

## Decisions to review

Every row of `docs/decisions.csv` dated 2026-12-10 whose `decided_by_and_notes` starts with
"Claude, on the project owner's delegation" was approved on his delegation. Most of them keep
what the code already did. Each stays decided until the project owner confirms or reverses it.

## Follow-ups from the delegated decisions

- **The seam between registered and projected population** (health-P2
  (registered-population-at-year-end)). Registered population counts Korean nationals only.
  If KOSIS's district projection also counts foreign residents, as Statistics Korea's
  national projection does, districts with many foreign residents jump in share between 2024
  and 2025. One build would show whether it does.
- **Splitting 80+** (health-P5 (five-year-age-bands-both-sexes)). Within 80+, the share over
  85 grows as Korea ages, and its death rates are several times those of 80-84. Since
  health-M3 (mortality-after-2024-follows-wpp), the 80+ rate after 2024 follows WPP 2024's
  rate for all of 80+, which counts that growing share, so the band's rate already reflects
  it. A split would still let a CRF or a report treat the oldest ages apart. KOSIS's mortality
  table has 80-84, 85-89 and 90+. A split needs the projection to give the same bands and
  APHIAM to accept bands past 80+. It is open for the project owner.
- **The details of health-M3** (mortality-after-2024-follows-wpp). The project owner chose to
  scale by WPP 2024. How a band's WPP rate is formed, the packaged table and the other
  details in its notes were settled by Claude on his delegation and await his review. The
  largest is 80+: counting the growing share over 85, Korea's 80+ rate falls 9% from 2024 to
  2100, while holding 2024's age mix within 80+ would make it fall 56%. Three more are listed
  here so he sees them.
  - The join at 2024 keeps the level but not the slope. Up to 2024 each series moves with its
    registered year-to-year change, and after it with WPP's, so it is continuous at 2024 but
    has a kink there. He asked for joins that are continuous and differentiable. Matching the
    slope would carry one year's noise in the registered rates forward (health-M2), so the
    code does not try.
  - WPP and KOSIS agree on Korea's 2024 deaths (357,949 against 358,541) but not on their
    spread over ages. WPP's 2024 rate over the registered national rate is 0.86 at 0-4, 0.40
    at 15-19, 0.36 at 20-24, 0.32 at 25-29, 0.39 at 30-34, 0.55 at 40-44, 1.38 at 65-69, 1.22
    at 75-79 and 0.95 at 80+. Only WPP's change since 2024 enters the output, never its
    level. Still, the trends for ages 15 to 49 come from a modelled age pattern up to three
    times lower than Korea's registered one.
  - WPP rounds deaths to the person, so the bands under 35 move up and down by a few percent
    from year to year, mostly after 2060. 20-24, 25-29 and 30-34 are inside APHIAM's CRF
    ages. Their deaths are few, so the effect on results is small.
- **The 0-4 rate is too high** (pre-existing, from `aggregate_age_mortality` in
  `scrape/kosis.py`). KOSIS publishes a rate for ages 0 and 1-4, and the build turns each
  into a denominator as deaths over rate. A sub-band with no deaths gives no denominator, so
  a district with an infant death but none at ages 1-4 divides by its infants alone. In the
  2024 build, the 0-4 rates times registered population give 1,511 deaths against 717
  registered, and a district's 0-4 rate reaches 0.0198 per person. Since health-M3 these 2024
  rates are carried to 2100. APHIAM applies no CRF below age 20 (health-C4), so attributable
  deaths do not change, but the published `mortality.csv` is wrong for 0-4. A fix would take
  a zero-death sub-band's denominator from the population table.

## English term for 행정동

APHIAM's glossary has no entry for 행정동 yet, because no checked source names it in
English. Once it has one, the prose and the identifiers that say `dong` (`read_dong`, the
`dong` fixture) will follow it.

## The spelling of exposure_metric

`korean_crfs.csv` spells the averaging windows `annual_PM2.5`,
`PM2.5_5_year_moving_average` and `PM2.5_36_month_moving_average`, as APHIAM's own CRF table
does. The glossary asks for `pm25` in snake_case identifiers. Both tables should change in
one pass.

## Release

`pyproject.toml` says 0.3.0. Once it is published, APHIAM's `configs/regions/korea.yaml`
moves its pin to the release commit.

## KOSIS covariates for the research repository

The KOSIS collector used to define 35 tables. The build reads 3 of them, so the other 32
were removed from `src/nzk_health/scrape/kosis.py` on 2026-12-10. They are district
covariates for research and belong in the research repository. It can copy their
definitions (the `Dataset` entries, their normalizers and the chunked requests for monthly
and cause tables) from commit `6e4155e` of `src/nzk_health/scrape/kosis.py`.

| Key | KOSIS table | Organization ID | What | Years |
|---|---|---|---|---|
| `monthly-deaths` | `DT_1B82A01` | 101 | Monthly deaths by city, county, and district | 1997 on |
| `cause-deaths` | `DT_1B34E13` | 101 | Annual deaths by district, 50-cause group, and sex | 1998 on |
| `population` | `DT_1B040A3` | 101 | Monthly resident population by district and sex | 2011 on |
| `aging` | `DT_1YL20631` | 101 | Monthly aged population indicators by district | 2008 on |
| `sex-ratio` | `DT_1YL20701` | 101 | Monthly male and female population indicators by district | 2008 on |
| `foreign-residents` | `TX_11025_A001_A` | 110 | Annual foreign resident composition by district, category, and sex | 2015 on |
| `fiscal-independence` | `DT_1YL20921` | 101 | Annual local fiscal independence indicators by district | 2003 on |
| `elderly-living-alone` | `DT_1YL12701` | 101 | Annual elderly one-person household indicators by district | 2015 on |
| `registered-disability` | `DT_11761_N009` | 117 | Annual registered disabled population by district, severity, and sex | 2019 on |
| `health-insurance-population` | `DT_1YL202114E` | 101 | Annual health-insurance covered population by district | 2004 on |
| `one-person-households` | `DT_1YL21161` | 101 | Annual one-person household indicators by district | 2015 on |
| `one-person-households-age-sex` | `DT_1PL1502` | 101 | Annual one-person households by district, age, and sex | 2015 on |
| `migration` | `DT_1B26001_A01` | 101 | Monthly migration counts by district | 1970 on |
| `old-housing` | `DT_1YL202004` | 101 | Annual old-housing indicators by district | 2015 on |
| `vacant-housing` | `DT_1YL202005` | 101 | Annual vacant-housing indicators by district | 2015 on |
| `longterm-care-facilities` | `DT_35006_N021` | 350 | Annual long-term-care institutions and capacity by district | 2010 on |
| `medical-coverage-seoul-incheon-gyeonggi-gangwon` | `TX_35003_A018` | 350 | NHIS medical coverage for seoul-incheon-gyeonggi-gangwon | 2006 to 2024 |
| `medical-coverage-daejeon-sejong-chungcheong` | `TX_35003_A047` | 350 | NHIS medical coverage for daejeon-sejong-chungcheong | 2006 to 2024 |
| `medical-coverage-gwangju-jeolla-jeju` | `TX_35003_A076` | 350 | NHIS medical coverage for gwangju-jeolla-jeju | 2006 to 2024 |
| `medical-coverage-busan-daegu-ulsan-gyeongsang` | `TX_35003_A105` | 350 | NHIS medical coverage for busan-daegu-ulsan-gyeongsang | 2006 to 2024 |
| `medical-institutions-seoul-incheon-gyeonggi-gangwon` | `TX_35003_A019` | 350 | NHIS medical institutions for seoul-incheon-gyeonggi-gangwon | 2006 to 2023 |
| `medical-institutions-daejeon-sejong-chungcheong` | `TX_35003_A048` | 350 | NHIS medical institutions for daejeon-sejong-chungcheong | 2006 to 2023 |
| `medical-institutions-gwangju-jeolla-jeju` | `TX_35003_A077` | 350 | NHIS medical institutions for gwangju-jeolla-jeju | 2006 to 2023 |
| `medical-institutions-busan-daegu-ulsan-gyeongsang` | `TX_35003_A106` | 350 | NHIS medical institutions for busan-daegu-ulsan-gyeongsang | 2006 to 2023 |
| `medical-workforce-seoul-incheon-gyeonggi-gangwon` | `TX_35003_A020` | 350 | NHIS medical workforce for seoul-incheon-gyeonggi-gangwon | 2006 to 2023 |
| `medical-workforce-daejeon-sejong-chungcheong` | `TX_35003_A049` | 350 | NHIS medical workforce for daejeon-sejong-chungcheong | 2006 to 2023 |
| `medical-workforce-gwangju-jeolla-jeju` | `TX_35003_A078` | 350 | NHIS medical workforce for gwangju-jeolla-jeju | 2006 to 2023 |
| `medical-workforce-busan-daegu-ulsan-gyeongsang` | `TX_35003_A107` | 350 | NHIS medical workforce for busan-daegu-ulsan-gyeongsang | 2006 to 2023 |
| `insurance-premiums-seoul-incheon-gyeonggi-gangwon` | `TX_35003_A021` | 350 | NHIS insurance premiums for seoul-incheon-gyeonggi-gangwon | 2006 to 2024 |
| `insurance-premiums-daejeon-sejong-chungcheong` | `TX_35003_A050` | 350 | NHIS insurance premiums for daejeon-sejong-chungcheong | 2006 to 2024 |
| `insurance-premiums-gwangju-jeolla-jeju` | `TX_35003_A079` | 350 | NHIS insurance premiums for gwangju-jeolla-jeju | 2006 to 2024 |
| `insurance-premiums-busan-daegu-ulsan-gyeongsang` | `TX_35003_A108` | 350 | NHIS insurance premiums for busan-daegu-ulsan-gyeongsang | 2006 to 2024 |

The four NHIS topics come as one table per group of provinces. `cause-deaths` is the one
public table with annual deaths by district and cause, though without age. It could later
give non-accidental baseline mortality rates for Byun et al. 2024's CRF, so it may come
back here if that option is chosen.
