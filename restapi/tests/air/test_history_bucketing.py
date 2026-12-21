from datetime import timedelta

import pytest

from restapi.air.postgres_repository import HISTORY_TARGET_POINTS, bucket_width_for_range


@pytest.mark.parametrize(
    "span",
    [
        timedelta(hours=6),
        timedelta(hours=24),
        timedelta(days=7),
        timedelta(days=30),
        timedelta(days=3650),
    ],
)
def test_bucket_width_for_range_always_yields_the_target_point_count(span):
    width = bucket_width_for_range(span)
    assert span / width == pytest.approx(HISTORY_TARGET_POINTS)


def test_bucket_width_for_range_never_goes_below_the_nodes_own_reading_interval():
    assert bucket_width_for_range(timedelta(seconds=1)) == timedelta(seconds=30)
    # 1h / HISTORY_TARGET_POINTS would be 6s - fewer, full buckets instead.
    assert bucket_width_for_range(timedelta(hours=1)) == timedelta(seconds=30)


def test_bucket_width_for_range_scales_proportionally_with_the_span():
    assert bucket_width_for_range(timedelta(hours=48)) == bucket_width_for_range(timedelta(hours=24)) * 2


def test_bucket_width_for_a_day_is_a_few_readings_so_the_chart_is_close_to_raw():
    # ~2 px per bucket on the dashboard's chart; at 30s per reading a 24h
    # bucket then holds about 5 readings.
    assert bucket_width_for_range(timedelta(hours=24)) == timedelta(minutes=2, seconds=24)
