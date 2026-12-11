from __future__ import annotations

import pandas as pd

from nzk_health.admin_units import boundaries


def test_admin_units_keep_cities_with_gu_whole(admin_units: pd.DataFrame) -> None:
    assert admin_units["admin_code"].tolist() == ["11010", "31010", "32310", "36310"]
    assert admin_units.set_index("admin_code").loc["31010", "admin_name"] == "수원시"
    assert boundaries.admin_code_of("31011") == "31010"
    assert boundaries.admin_code_of("11010") == "11010"


def test_crosswalk_gives_the_city_code_only_for_city_gu(crosswalk: pd.DataFrame) -> None:
    mois = crosswalk.loc[crosswalk["system"] == "mois"].set_index("code")
    assert mois.loc["41110", "admin_code"] == "31010"
    assert not mois.loc["41110", "city_gu"]
    assert mois.loc["41111", "city_gu"]
    # 종로구 is not a gu of a city, so no other code is invented for it.
    assert set(mois.index) == {"11110", "41110", "41111", "41113", "42720", "46710"}
