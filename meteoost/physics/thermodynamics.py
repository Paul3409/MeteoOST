"""Thermodynamic diagnostics with explicit SI units.

These are diagnostic relationships, not a time-stepping forecast model.
References: standard dry/moist thermodynamics and the hydrostatic hypsometric
relationship used in operational NWP systems.
"""
from __future__ import annotations

import numpy as np

RD = 287.05          # J kg-1 K-1, dry-air gas constant
CP = 1004.0          # J kg-1 K-1, dry-air specific heat at constant pressure
G = 9.80665          # m s-2
P0 = 100000.0        # Pa, reference pressure for potential temperature
EPSILON = 0.622      # ratio of molecular weights water vapour / dry air


def kelvin_to_celsius(temperature_k: np.ndarray | float) -> np.ndarray:
    values = np.asarray(temperature_k, dtype=float)
    if np.any(np.isinf(values)):
        raise ValueError("Temperatur enthält unendliche Werte.")
    return values - 273.15


def pascal_to_hpa(pressure_pa: np.ndarray | float) -> np.ndarray:
    values = np.asarray(pressure_pa, dtype=float)
    if np.any(np.isinf(values)) or np.any(values[np.isfinite(values)] <= 0):
        raise ValueError("Druck muss positiv und darf nicht unendlich sein.")
    return values / 100.0


def virtual_temperature(temperature_k: np.ndarray, specific_humidity: np.ndarray) -> np.ndarray:
    """First-order virtual temperature: Tv = T (1 + 0.608 qv)."""
    t, q = np.broadcast_arrays(np.asarray(temperature_k, float), np.asarray(specific_humidity, float))
    if np.any(np.isinf(t)) or np.any(np.isinf(q)):
        raise ValueError("T und qv dürfen keine unendlichen Werte enthalten.")
    valid = np.isfinite(t) & np.isfinite(q)
    if np.any(t[valid] <= 0) or np.any((q[valid] < 0) | (q[valid] >= 0.1)):
        raise ValueError("Unphysikalische Temperatur oder spezifische Feuchte.")
    return t * (1.0 + 0.608 * q)


def potential_temperature(temperature_k: np.ndarray, pressure_pa: np.ndarray | float) -> np.ndarray:
    """Poisson equation: theta = T (p0/p)^(Rd/cp)."""
    t, p = np.broadcast_arrays(np.asarray(temperature_k, float), np.asarray(pressure_pa, float))
    if np.any(np.isinf(t)) or np.any(np.isinf(p)):
        raise ValueError("T und p dürfen keine unendlichen Werte enthalten.")
    valid = np.isfinite(t) & np.isfinite(p)
    if np.any(t[valid] <= 0) or np.any(p[valid] <= 0):
        raise ValueError("T und p müssen positiv sein (K bzw. Pa).")
    return t * (P0 / p) ** (RD / CP)


def hypsometric_thickness(
    mean_virtual_temperature_k: np.ndarray | float,
    pressure_lower_pa: np.ndarray | float,
    pressure_upper_pa: np.ndarray | float,
) -> np.ndarray:
    """Hydrostatic layer thickness: Δz = Rd Tv/g ln(p_lower/p_upper).

    pressure_lower_pa is the larger pressure (lower altitude).
    pressure_upper_pa is the smaller pressure (higher altitude).
    """
    tv, p_lo, p_hi = np.broadcast_arrays(
        np.asarray(mean_virtual_temperature_k, float),
        np.asarray(pressure_lower_pa, float),
        np.asarray(pressure_upper_pa, float),
    )
    if any(np.any(np.isinf(x)) for x in (tv, p_lo, p_hi)):
        raise ValueError("Eingaben dürfen keine unendlichen Werte enthalten.")
    valid = np.isfinite(tv) & np.isfinite(p_lo) & np.isfinite(p_hi)
    if (np.any(tv[valid] <= 0) or np.any(p_lo[valid] <= p_hi[valid])
            or np.any(p_hi[valid] <= 0)):
        raise ValueError("Erwartet werden Tv > 0 und p_lower > p_upper > 0.")
    return RD * tv / G * np.log(p_lo / p_hi)


def dewpoint_from_specific_humidity(
    specific_humidity: np.ndarray, pressure_pa: np.ndarray | float
) -> np.ndarray:
    """Approximate dew point (K) from qv and pressure using vapour pressure.

    Uses e = q p / (epsilon + (1-epsilon) q) and the Magnus formula.
    Valid for ordinary tropospheric conditions; input qv is kg/kg, p is Pa.
    """
    q, p = np.broadcast_arrays(np.asarray(specific_humidity, float), np.asarray(pressure_pa, float))
    if np.any(np.isinf(q)) or np.any(np.isinf(p)):
        raise ValueError("qv und p dürfen keine unendlichen Werte enthalten.")
    valid = np.isfinite(q) & np.isfinite(p)
    if np.any((q[valid] <= 0) | (q[valid] >= 0.1)) or np.any(p[valid] <= 0):
        raise ValueError("qv oder Druck außerhalb des zulässigen Bereichs.")
    e_hpa = (q * p / (EPSILON + (1.0 - EPSILON) * q)) / 100.0
    ln_ratio = np.log(e_hpa / 6.112)
    td_c = 243.5 * ln_ratio / (17.67 - ln_ratio)
    return td_c + 273.15


def specific_humidity_from_relative_humidity(
    temperature_k: np.ndarray, relative_humidity_percent: np.ndarray, pressure_pa: np.ndarray | float
) -> np.ndarray:
    """Derive qv from ICON relative humidity with respect to liquid water.

    DWD's ICON RELHUM pressure-level field is RH over water. Therefore the
    water saturation-vapour-pressure curve is used at all temperatures,
    including sub-zero temperatures; switching to saturation over ice would
    silently change the meaning of the source field. RH is percent, T in K,
    p in Pa and the result is specific humidity in kg/kg.
    """
    t, rh, p = np.broadcast_arrays(
        np.asarray(temperature_k, float),
        np.asarray(relative_humidity_percent, float),
        np.asarray(pressure_pa, float),
    )
    if any(np.any(np.isinf(x)) for x in (t, rh, p)):
        raise ValueError("T, RH und p dürfen keine unendlichen Werte enthalten.")
    valid = np.isfinite(t) & np.isfinite(rh) & np.isfinite(p)
    if (np.any(t[valid] <= 0) or np.any((rh[valid] < 0) | (rh[valid] > 120))
            or np.any(p[valid] <= 0)):
        raise ValueError("T, RH oder p außerhalb des zulässigen Bereichs.")
    tc = t - 273.15
    # Buck (1981) saturation vapour pressure over liquid water, Pa.
    es_water = 611.21 * np.exp((18.678 - tc / 234.5) * (tc / (257.14 + tc)))
    vapour_pressure = (rh / 100.0) * es_water
    denominator = p - (1.0 - EPSILON) * vapour_pressure
    if np.any(denominator[valid] <= 0):
        raise ValueError("Wasserdampf-Partialdruck ist größer als der Gesamtdruck.")
    return EPSILON * vapour_pressure / denominator
