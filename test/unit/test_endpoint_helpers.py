from datetime import datetime, timedelta, timezone

import pytest

from app.api.v1.endpoint import _as_utc

pytestmark = pytest.mark.unit


def test_as_utc_none_devuelve_none():
    assert _as_utc(None) is None


def test_as_utc_fecha_sin_zona_se_asume_utc():
    result = _as_utc(datetime(2026, 9, 1, 10, 0))

    assert result == datetime(2026, 9, 1, 10, 0, tzinfo=timezone.utc)
    assert result.tzinfo == timezone.utc


def test_as_utc_fecha_con_zona_no_se_modifica():
    guayaquil = timezone(timedelta(hours=-5))
    original = datetime(2026, 9, 1, 10, 0, tzinfo=guayaquil)

    result = _as_utc(original)

    assert result is original
    assert result.utcoffset() == timedelta(hours=-5)
