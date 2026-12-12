"""Horizontal atmospheric diagnostics on latitude/longitude grids.

Wind formulas use geopotential Phi in m2 s-2. Grid spacing is computed in metres.
No forecast tendency or synthetic wind field is generated here.
"""
from __future__ import annotations

import numpy as np

OMEGA = 7.292115e-5  # s-1
EARTH_RADIUS = 6_371_000.0  # m


def coriolis_parameter(latitude_deg: np.ndarray | float) -> np.ndarray:
    lat = np.asarray(latitude_deg, dtype=float)
    if np.any(~np.isfinite(lat)) or np.any(np.abs(lat) > 90):
        raise ValueError("Ungültige geografische Breite.")
    return 2.0 * OMEGA * np.sin(np.deg2rad(lat))


def horizontal_gradient(
    field: np.ndarray, latitude_deg: np.ndarray, longitude_deg: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Return (dF/dx, dF/dy) with x eastward and y northward, per metre.

    Supports 1-D regular latitude/longitude coordinates and a 2-D mesh.
    Field dimensions must be (latitude, longitude).
    """
    array = np.asarray(field, dtype=float)
    latitude = np.asarray(latitude_deg, dtype=float)
    longitude = np.asarray(longitude_deg, dtype=float)
    if array.ndim != 2 or np.any(np.isinf(array)):
        raise ValueError("Feld muss ein 2-D-Array ohne unendliche Werte sein.")
    if latitude.ndim == 1 and longitude.ndim == 1:
        if array.shape != (latitude.size, longitude.size) or latitude.size < 2 or longitude.size < 2:
            raise ValueError("Feldform passt nicht zu den Koordinaten.")
        lat2, lon2 = np.meshgrid(latitude, longitude, indexing="ij")
    elif latitude.shape == array.shape and longitude.shape == array.shape:
        lat2, lon2 = latitude, longitude
    else:
        raise ValueError("Koordinaten müssen 1-D-Achsen oder 2-D-Meshes sein.")

    lat_rad = np.deg2rad(lat2)
    dlat = np.gradient(lat2, axis=0) * np.pi / 180.0 * EARTH_RADIUS
    dlon = np.gradient(lon2, axis=1) * np.pi / 180.0 * EARTH_RADIUS * np.cos(lat_rad)
    if np.any(np.abs(dlat) < 1e-6) or np.any(np.abs(dlon) < 1e-6):
        raise ValueError("Koordinatengitter hat degenerierte Abstände.")
    dF_dj, dF_di = np.gradient(array, axis=(0, 1), edge_order=1)
    return dF_di / dlon, dF_dj / dlat


def geostrophic_wind(
    geopotential_m2_s2: np.ndarray,
    latitude_deg: np.ndarray,
    longitude_deg: np.ndarray,
    equatorial_cutoff_deg: float = 10.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Geostrophic (u east, v north) from geopotential: u=-Phi_y/f, v=Phi_x/f.

    The approximation is masked equatorward of the configured cutoff.
    """
    geopotential = np.asarray(geopotential_m2_s2, dtype=float)
    dphi_dx, dphi_dy = horizontal_gradient(geopotential, latitude_deg, longitude_deg)
    latitude = np.asarray(latitude_deg, dtype=float)
    if latitude.ndim == 1:
        lat2 = np.broadcast_to(latitude[:, None], geopotential.shape)
    else:
        lat2 = latitude
    coriolis = coriolis_parameter(lat2)
    safe_f = np.where(np.abs(lat2) < equatorial_cutoff_deg, np.nan, coriolis)
    return -dphi_dy / safe_f, dphi_dx / safe_f


def horizontal_divergence(
    u_east_ms: np.ndarray,
    v_north_ms: np.ndarray,
    latitude_deg: np.ndarray,
    longitude_deg: np.ndarray,
) -> np.ndarray:
    """Spherical horizontal divergence: du/dx + dv/dy - v tan(phi)/a (s-1)."""
    du_dx, _ = horizontal_gradient(u_east_ms, latitude_deg, longitude_deg)
    _, dv_dy = horizontal_gradient(v_north_ms, latitude_deg, longitude_deg)
    latitude = np.asarray(latitude_deg, dtype=float)
    if latitude.ndim == 1:
        lat2 = np.broadcast_to(latitude[:, None], np.shape(u_east_ms))
    else:
        lat2 = latitude
    v = np.asarray(v_north_ms, dtype=float)
    return du_dx + dv_dy - v * np.tan(np.deg2rad(lat2)) / EARTH_RADIUS


def relative_vorticity(
    u_east_ms: np.ndarray,
    v_north_ms: np.ndarray,
    latitude_deg: np.ndarray,
    longitude_deg: np.ndarray,
) -> np.ndarray:
    """Spherical vertical vorticity: dv/dx - du/dy + u tan(phi)/a (s-1)."""
    dv_dx, _ = horizontal_gradient(v_north_ms, latitude_deg, longitude_deg)
    _, du_dy = horizontal_gradient(u_east_ms, latitude_deg, longitude_deg)
    latitude = np.asarray(latitude_deg, dtype=float)
    if latitude.ndim == 1:
        lat2 = np.broadcast_to(latitude[:, None], np.shape(u_east_ms))
    else:
        lat2 = latitude
    u = np.asarray(u_east_ms, dtype=float)
    return dv_dx - du_dy + u * np.tan(np.deg2rad(lat2)) / EARTH_RADIUS


def native_to_regular_grid(
    values: np.ndarray,
    latitude_deg: np.ndarray,
    longitude_deg: np.ndarray,
    lon_bounds: tuple[float, float] = (-130.0, 50.0),
    lat_bounds: tuple[float, float] = (5.0, 88.0),
    resolution_deg: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Remap native ICON points to a coarse regular lat/lon grid for diagnostics.

    Inverse-distance weighting from the four nearest native ICON points is
    performed on the unit sphere. This is diagnostic remapping only; it does
    not add observations or create time evolution.
    """
    from scipy.spatial import cKDTree

    data = np.asarray(values, dtype=float)
    latitude = np.asarray(latitude_deg, dtype=float)
    longitude = np.asarray(longitude_deg, dtype=float)
    if data.ndim != 1 or latitude.shape != data.shape or longitude.shape != data.shape:
        raise ValueError("Native ICON values and coordinates must be matching 1-D arrays.")
    valid = np.isfinite(data) & np.isfinite(latitude) & np.isfinite(longitude)
    if valid.sum() < 4:
        raise ValueError("Zu wenige gültige ICON-Punkte für die diagnostische Remappung.")

    lat_r = np.deg2rad(latitude[valid])
    lon_r = np.deg2rad(longitude[valid])
    xyz = np.column_stack((
        np.cos(lat_r) * np.cos(lon_r),
        np.cos(lat_r) * np.sin(lon_r),
        np.sin(lat_r),
    ))
    tree = cKDTree(xyz)

    target_lon = np.arange(lon_bounds[0], lon_bounds[1] + resolution_deg / 2, resolution_deg)
    target_lat = np.arange(lat_bounds[0], lat_bounds[1] + resolution_deg / 2, resolution_deg)
    lon2, lat2 = np.meshgrid(target_lon, target_lat)
    lat_t = np.deg2rad(lat2.ravel())
    lon_t = np.deg2rad(lon2.ravel())
    target_xyz = np.column_stack((
        np.cos(lat_t) * np.cos(lon_t),
        np.cos(lat_t) * np.sin(lon_t),
        np.sin(lat_t),
    ))
    distance, index = tree.query(target_xyz, k=4)
    source_values = data[valid]
    weights = 1.0 / np.maximum(distance, 1e-10) ** 2
    exact = distance[:, 0] < 1e-10
    remapped = np.sum(weights * source_values[index], axis=1) / np.sum(weights, axis=1)
    remapped[exact] = source_values[index[exact, 0]]
    return target_lat, target_lon, remapped.reshape(lat2.shape)
