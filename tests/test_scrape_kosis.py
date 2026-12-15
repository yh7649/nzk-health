from __future__ import annotations

import json
from pathlib import Path

import pytest

from nzk_health.scrape import kosis as scraper


def test_build_params_uses_year_chunks_and_all_required_dimensions() -> None:
    params = scraper.build_params(scraper.DATASETS["age-mortality"], 2024, "secret")

    assert params["startPrdDe"] == "2024"
    assert params["endPrdDe"] == "2024"
    assert params["orgId"] == "101"
    assert params["objL1"] == "ALL"
    assert params["objL2"] == "ALL"
    assert params["objL3"] == "ALL"
    assert params["apiKey"] == "secret"


def test_session_uses_kosis_compatible_identifiable_user_agent() -> None:
    user_agent = scraper.build_session().headers["User-Agent"]

    assert user_agent.startswith("Mozilla/5.0")
    assert "nzk-health" in user_agent


def test_parse_integer_retains_asterisk_suppression_as_missing() -> None:
    assert scraper.parse_integer("*") is None
    assert scraper.parse_number("X") is None


def test_geography_level_retains_sejong_as_district_equivalent() -> None:
    assert scraper.geography_level("00") == "national"
    assert scraper.geography_level("11") == "province"
    assert scraper.geography_level("29", "세종특별자치시") == "district_equivalent"
    assert scraper.geography_level("36", "세종특별자치시") == "district_equivalent"
    assert scraper.geography_level("11110") == "district"


def test_validate_payload_surfaces_kosis_error() -> None:
    with pytest.raises(RuntimeError, match="KOSIS error 20"):
        scraper.validate_payload(
            {"err": "20", "errMsg": "필수요청변수값이 누락되었습니다. (objL)"},
            scraper.DATASETS["age-mortality"],
            2024,
        )


def test_kosis_keeps_only_the_tables_the_build_reads() -> None:
    assert set(scraper.DATASETS) == {
        "age-population",
        "age-mortality",
        "population-projection-age",
        "population-projection-province",
    }


def test_scrape_dataset_rebuilds_from_preserved_raw_file(tmp_path: Path) -> None:
    dataset = scraper.DATASETS["age-mortality"]
    raw_root = tmp_path / "raw"
    interim_root = tmp_path / "interim"
    raw_dir = raw_root / "age_mortality"
    raw_dir.mkdir(parents=True)
    record = {
        "PRD_DE": "2024",
        "C1": "0",
        "C1_NM": "계",
        "C2": "05",
        "C2_NM": "30 - 34세",
        "C3": "11010",
        "C3_NM": "종로구",
        "UNIT_NM": "명",
    }
    payload = [
        record | {"ITM_ID": "T2", "ITM_NM": "사망자수", "DT": "10"},
        record | {"ITM_ID": "T4", "ITM_NM": "사망률", "DT": "50.0"},
    ]
    (raw_dir / f"{dataset.table_id}_2024.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )

    result = scraper.scrape_dataset(
        session=None,  # type: ignore[arg-type]
        dataset=dataset,
        raw_root=raw_root,
        interim_root=interim_root,
        start_year=2024,
        end_year=2024,
        api_key="unused",
        timeout=1,
        overwrite=False,
    )

    assert result["normalized_rows"] == 1
    csv_text = (interim_root / "age_mortality" / "age_mortality.csv").read_text()
    assert "종로구" in csv_text
    assert result["files"][0]["status"] == "reused"
    assert result["files"][0]["raw_file"] == "age_mortality/DT_1B80A18_2024.json"
    assert result["normalized_file"] == "age_mortality/age_mortality.csv"


def test_mortality_skips_the_open_total_that_overlaps_its_own_bands() -> None:
    assert scraper.mortality_age_band("80세 이상") is None
    assert scraper.mortality_age_band("90세 이상") == "80+"
    assert scraper.mortality_age_band("80 - 84세") == "80+"


def _province_record(age: str, value: int) -> dict[str, str]:
    """One record of the province projection, with the classification names KOSIS returns."""
    return {
        "PRD_DE": "2030",
        "C1": "36",
        "C1_NM": "전라남도",
        "C1_OBJ_NM": "시도별",
        "C2": "0",
        "C2_NM": "계",
        "C2_OBJ_NM": "성별",
        "C3": age,
        "C3_NM": age,
        "C3_OBJ_NM": "연령별",
        "ITM_ID": "T1",
        "ITM_NM": "추계인구",
        "DT": str(value),
    }


def test_province_projection_counts_each_person_once() -> None:
    # 80세 이상 overlaps the closed bands above it, and 15-64세 and 3세 are not five-year bands.
    labels = [f"{low} - {low + 4}세" for low in range(0, 100, 5)] + ["100세 이상"]
    records = [_province_record(label, 10) for label in labels]
    records += [
        _province_record("계", 10 * len(labels)),
        _province_record("80세 이상", 50),
        _province_record("15-64세", 500),
        _province_record("3세", 2),
    ]
    rows = [scraper.normalize_province_population_projection(record) for record in records]
    bands = {
        row["age_band"]: row["population_projected"]
        for row in scraper.aggregate_province_population_projection(rows)
    }
    assert bands["80+"] == 50
    assert bands["0-4"] == 10
    assert sum(bands.values()) == 10 * len(labels)


def test_province_projection_refuses_bands_that_miss_the_total() -> None:
    records = [_province_record("0 - 4세", 10), _province_record("계", 11)]
    rows = [scraper.normalize_province_population_projection(record) for record in records]
    with pytest.raises(RuntimeError, match="do not add up"):
        scraper.aggregate_province_population_projection(rows)


def test_a_rejected_key_says_where_to_fix_it() -> None:
    payload = {"err": "11", "errMsg": "유효하지 않은 인증KEY입니다."}
    with pytest.raises(
        scraper.KosisKeyError, match="KOSIS rejected KOSIS_API_KEY: check it in .env"
    ):
        scraper.validate_payload(payload, scraper.DATASETS["age-mortality"], 2024)


def test_build_reports_a_rejected_key_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from nzk_health.run import cli

    def reject(*args: object, **kwargs: object) -> None:
        raise scraper.KosisKeyError("KOSIS rejected KOSIS_API_KEY: check it in .env")

    monkeypatch.setattr(cli, "build", reject)
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["build"])
    assert exit_info.value.code == 1
    assert "nzk-health: KOSIS rejected KOSIS_API_KEY" in capsys.readouterr().err


def test_age_population_bands_sum_their_ages_in_order_of_first_appearance() -> None:
    def record(age: int, count: str) -> dict[str, str]:
        return {
            "PRD_DE": "2021",
            "ITM_ID": "T2",
            "ITM_NM": "총인구수",
            "C1": "11110",
            "C1_NM": "종로구",
            "C2": str(age),
            "C2_NM": f"{age}세",
            "DT": count,
            "UNIT_NM": "명",
        }

    ages = [(5, "1"), (0, "2"), (6, "3"), (1, "*"), (2, "4")]
    rows = [scraper.normalize_age_population(record(age, count)) for age, count in ages]
    bands = scraper.aggregate_age_population(rows)
    # A band with a suppressed cell stays blank, even when a later age in it has a count.
    assert [(row["age_band"], row["population"]) for row in bands] == [("5-9", 4), ("0-4", None)]


def test_mortality_bands_sum_deaths_and_rebuild_the_rate_from_each_sub_band() -> None:
    def record(age: str, measure: str, value: str) -> dict[str, str]:
        return {
            "PRD_DE": "2021",
            "C1": "0",
            "C1_NM": "계",
            "C2": age,
            "C2_NM": age,
            "C3": "11010",
            "C3_NM": "종로구",
            "ITM_ID": measure,
            "ITM_NM": "사망자수" if measure == "T2" else "사망률",
            "DT": value,
        }

    records = [
        record("0세", "T2", "2"),
        record("0세", "T4", "200.0"),  # 1,000 persons
        record("1 - 4세", "T2", "3"),
        record("1 - 4세", "T4", "100.0"),  # 3,000 persons
        record("5 - 9세", "T2", "-"),
        record("5 - 9세", "T4", "-"),
    ]
    rows = [scraper.normalize_age_mortality(record) for record in records]
    bands = scraper.aggregate_age_mortality(rows)
    assert [(row["age_band"], row["deaths"]) for row in bands] == [("0-4", 5), ("5-9", None)]
    assert bands[0]["mortality_rate_per_100k"] == pytest.approx(5 / 4000 * 100000)
    assert bands[1]["mortality_rate_per_100k"] is None
