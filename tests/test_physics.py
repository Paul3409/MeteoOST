import numpy as np
import pytest
from datetime import datetime, timezone

from meteoost.physics.thermodynamics import (
    hypsometric_thickness, kelvin_to_celsius, pascal_to_hpa,
    potential_temperature, virtual_temperature, specific_humidity_from_relative_humidity,
)
from meteoost.physics.dynamics import (
    coriolis_parameter, geostrophic_wind, horizontal_divergence, relative_vorticity,
)
from meteoost.validation import require_initial_step, require_same_reference_time


def test_temperature_and_pressure_conversions():
    assert float(kelvin_to_celsius(273.15)) == pytest.approx(0.0)
    assert float(pascal_to_hpa(101325.0)) == pytest.approx(1013.25)
    assert np.isnan(kelvin_to_celsius(np.nan))


def test_potential_temperature_poisson_equation():
    theta = potential_temperature(np.array([300.0]), 85000.0)
    assert theta[0] == pytest.approx(314.2685, abs=0.02)


def test_virtual_temperature_increases_with_moisture():
    tv = virtual_temperature(np.array([280.0]), np.array([0.01]))
    assert tv[0] > 280.0


def test_hypsometric_thickness_positive_and_reasonable():
    dz = hypsometric_thickness(270.0, 85000.0, 50000.0)
    assert 4000 < float(dz) < 6000


def test_hypsometric_rejects_reversed_pressure_order():
    with pytest.raises(ValueError):
        hypsometric_thickness(270.0, 50000.0, 85000.0)


def test_coriolis_sign_northern_and_southern_hemisphere():
    f = coriolis_parameter(np.array([45.0, -45.0]))
    assert f[0] > 0 and f[1] < 0


def test_geostrophic_wind_on_flat_field_is_zero():
    lat = np.linspace(35, 65, 12)
    lon = np.linspace(-60, 40, 20)
    phi = np.full((lat.size, lon.size), 5.5e4)
    u, v = geostrophic_wind(phi, lat, lon)
    assert np.nanmax(np.abs(u)) == pytest.approx(0.0)
    assert np.nanmax(np.abs(v)) == pytest.approx(0.0)


def test_spherical_divergence_metric_term_is_included():
    lat = np.linspace(35, 65, 12)
    lon = np.linspace(-60, 40, 20)
    u = np.zeros((lat.size, lon.size))
    v = np.ones_like(u) * 10.0
    div = horizontal_divergence(u, v, lat, lon)
    expected = -10.0 * np.tan(np.deg2rad(lat[:, None])) / 6_371_000.0
    assert np.allclose(div, expected, rtol=1e-10, atol=1e-12)


def test_spherical_vorticity_metric_term_is_included():
    lat = np.linspace(35, 65, 12)
    lon = np.linspace(-60, 40, 20)
    u = np.ones((lat.size, lon.size)) * 10.0
    v = np.zeros_like(u)
    vort = relative_vorticity(u, v, lat, lon)
    expected = 10.0 * np.tan(np.deg2rad(lat[:, None])) / 6_371_000.0
    assert np.allclose(vort, expected, rtol=1e-10, atol=1e-12)


def test_start_step_guard_accepts_only_zero():
    require_initial_step(0, 0, 0)
    for values in ((0, 3, 3), (6, 6, 6), (0, 1, 0)):
        with pytest.raises(ValueError):
            require_initial_step(*values)


def test_reference_time_must_match_exactly():
    a = datetime(2026, 12, 12, 0, tzinfo=timezone.utc)
    require_same_reference_time(a, a)
    with pytest.raises(ValueError):
        require_same_reference_time(a, datetime(2026, 12, 12, 6, tzinfo=timezone.utc))


def test_kelvin_conversion_rejects_infinity():
    with pytest.raises(ValueError):
        kelvin_to_celsius(np.inf)


def test_pressure_conversion_rejects_nonpositive_pressure():
    with pytest.raises(ValueError):
        pascal_to_hpa(0.0)


def test_virtual_temperature_rejects_unphysical_specific_humidity():
    with pytest.raises(ValueError):
        virtual_temperature(np.array([280.0]), np.array([0.2]))


def test_potential_temperature_preserves_nan_without_fabrication():
    result = potential_temperature(np.array([280.0, np.nan]), 85000.0)
    assert np.isfinite(result[0])
    assert np.isnan(result[1])


def test_geostrophic_wind_masks_equatorial_band():
    lat = np.linspace(-15, 15, 13)
    lon = np.linspace(-20, 20, 17)
    phi = np.tile(np.linspace(0, 1000, lon.size), (lat.size, 1))
    u, v = geostrophic_wind(phi, lat, lon, equatorial_cutoff_deg=10)
    assert np.isnan(u[np.abs(lat) < 10]).all()
    assert np.isfinite(u[np.abs(lat) >= 10]).all()


def test_reference_time_rejects_timezone_mismatch():
    a = datetime(2026, 12, 12, 0, tzinfo=timezone.utc)
    b = datetime(2026, 12, 12, 1).replace(tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        require_same_reference_time(a, b)


def test_specific_humidity_increases_with_relative_humidity():
    t = np.array([280.0, 280.0])
    rh = np.array([40.0, 80.0])
    qv = specific_humidity_from_relative_humidity(t, rh, 85000.0)
    assert qv[1] > qv[0] > 0


def test_specific_humidity_rejects_grossly_invalid_relative_humidity():
    with pytest.raises(ValueError):
        specific_humidity_from_relative_humidity(np.array([280.0]), np.array([125.0]), 85000.0)


def test_specific_humidity_uses_water_saturation_curve_below_zero():
    qv = specific_humidity_from_relative_humidity(
        np.array([263.15]), np.array([100.0]), 85000.0
    )
    assert float(qv[0]) == pytest.approx(0.00210, abs=0.00005)


def test_specific_humidity_accepts_small_water_supersaturation():
    qv105 = specific_humidity_from_relative_humidity(
        np.array([263.15]), np.array([105.0]), 85000.0
    )
    qv100 = specific_humidity_from_relative_humidity(
        np.array([263.15]), np.array([100.0]), 85000.0
    )
    assert qv105[0] > qv100[0]
