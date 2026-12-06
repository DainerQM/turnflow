import pytest

from app.services.wait_time_estimator import estimate_wait_minutes


def test_nobody_ahead_means_no_wait():
    assert estimate_wait_minutes([], 3) == 0


@pytest.mark.parametrize(
    ("durations", "stations", "expected"),
    [
        ([20, 20, 20], 1, 60),
        ([20, 20, 20], 2, 30),
        ([20, 30], 2, 25),
        ([25], 2, 13),  # siempre se redondea hacia arriba: mejor avisar de más que de menos
        ([10, 10], 5, 4),
    ],
)
def test_wait_is_total_work_divided_by_stations(durations, stations, expected):
    assert estimate_wait_minutes(durations, stations) == expected


@pytest.mark.parametrize("stations", [0, -1])
def test_no_active_stations_is_treated_as_one(stations):
    assert estimate_wait_minutes([15, 15], stations) == 30
