"""Strict downloader for DWD ICON Global *initial fields only*.

Uses the current DWD Open Data v1 tree. Every data URL ends in PT000H00M.grib2;
GRIB metadata are checked again after download. No forecast-lead fallback exists.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote
import re
import tempfile

import numpy as np
import requests
from bs4 import BeautifulSoup

from meteoost.validation import require_initial_step

BASE = "https://opendata.dwd.de/weather/nwp/v1/m/icon"
FORECAST_STEP = "PT000H00M"
PRESSURE_LEVELS_HPA = (1000, 925, 850, 700, 600, 500, 400, 300, 250, 200)
OPTIONAL_FIELD_KEYS = frozenset({"CLOUD_TOTAL", "T2M", "U10", "V10"})
TIMEOUT = (15, 120)
# Project domain: western North America through the North Atlantic to Europe,
# including a five-degree boundary halo.
REGION_LON_BOUNDS = (-135.0, 50.0)
REGION_LAT_BOUNDS = (5.0, 88.0)


class DWDDataError(RuntimeError):
    """DWD source, availability, or GRIB validation failure."""


@dataclass(frozen=True)
class Field:
    name: str
    values: np.ndarray
    latitude: np.ndarray
    longitude: np.ndarray
    units: str
    level_hpa: int | None = None


@dataclass(frozen=True)
class InitialState:
    reference_time: datetime
    fields: dict[str, Field]
    source: str = "DWD ICON Global Open Data"
    forecast_step: str = FORECAST_STEP
    missing_optional: tuple[str, ...] = ()

    def field(self, name: str, level_hpa: int | None = None) -> Field:
        key = name if level_hpa is None else f"{name}_{level_hpa}hPa"
        return self.fields[key]


def _session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": "MeteoOST-NewGeneration/0.1 (DWD Open Data client)"})
    return session


def _parse_run_listing(html: str) -> list[datetime]:
    soup = BeautifulSoup(html, "html.parser")
    runs: set[datetime] = set()
    for link in soup.find_all("a", href=True):
        token = unquote(link["href"].strip("/"))
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})T(\d{2}):00", token)
        if match:
            runs.add(datetime.strptime(token, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc))
    return sorted(runs, reverse=True)


def _run_token(run: datetime) -> str:
    return quote(run.strftime("%Y-%m-%dT%H:00"), safe="")


def _field_url(param: str, run: datetime, level_type: int | None = None,
               level: int | None = None) -> str:
    parts = [BASE, "p", param]
    if level_type is not None:
        if level is None:
            raise ValueError("Level required when level type is set.")
        parts += ["lvt1", str(level_type), "lv1", str(level)]
    parts += ["r", _run_token(run), "s", FORECAST_STEP + ".grib2"]
    return "/".join(parts)


def _specifications() -> dict[str, tuple[str, int | None, int | None, int | None, int | None, int | None]]:
    """
    key -> (DWD parameter, URL level type, URL level, GRIB level type,
            GRIB level value, pressure hPa). Surface parameters such as T_2M
    are published directly below p/<parameter>/r/ without lvt1/lv1 path parts,
    but their GRIB metadata still identify the 2-m or 10-m height.
    """
    specs = {
        "MSLP": ("PMSL", None, None, 101, None, None),
        "CLOUD_TOTAL": ("CLCT", None, None, 1, None, None),
        "T2M": ("T_2M", None, None, 103, 2, None),
        "U10": ("U_10M", None, None, 103, 10, None),
        "V10": ("V_10M", None, None, 103, 10, None),
    }
    for level in PRESSURE_LEVELS_HPA:
        pressure_pa = level * 100
        for key, param in (("T", "T"), ("U", "U"), ("V", "V"), ("RH", "RELHUM")):
            specs[f"{key}_{level}hPa"] = (param, 100, pressure_pa, 100, pressure_pa, level)
    specs["FI_500hPa"] = ("FI", 100, 50000, 100, 50000, 500)
    return specs

def _read_one_grib(path: Path, expected_run: datetime, expected_param: str,
                   level_hpa: int | None, expected_level_type: int | None = None,
                   expected_level_value: int | None = None) -> Field:
    # Lazy import keeps pure formula/path tests independent from the ecCodes runtime.
    try:
        from eccodes import (
            codes_get, codes_grib_get_data, codes_grib_new_from_file, codes_release,
        )
    except ImportError as exc:
        raise DWDDataError("ecCodes fehlt. Installiere die Abhängigkeit aus requirements.txt.") from exc
    with path.open("rb") as handle:
        gid = codes_grib_new_from_file(handle)
        if gid is None:
            raise DWDDataError(f"Keine GRIB-Nachricht in {path.name}.")
        try:
            data_date = int(codes_get(gid, "dataDate"))
            data_time = int(codes_get(gid, "dataTime"))
            forecast_time = int(codes_get(gid, "forecastTime"))
            start_step = int(codes_get(gid, "startStep"))
            end_step = int(codes_get(gid, "endStep"))
            expected_date = int(expected_run.strftime("%Y%m%d"))
            expected_time = int(expected_run.strftime("%H%M"))
            if (data_date, data_time) != (expected_date, expected_time):
                raise DWDDataError(
                    f"Referenzzeitabweichung in {path.name}: GRIB={data_date} {data_time:04d}, "
                    f"erwartet={expected_date} {expected_time:04d}."
                )
            try:
                require_initial_step(start_step, end_step, forecast_time)
            except ValueError as exc:
                raise DWDDataError(f"Nicht-Startwert abgewiesen ({path.name}): {exc}") from exc
            if expected_level_type is not None:
                actual_level_type = int(codes_get(gid, "typeOfFirstFixedSurface"))
                actual_level_value = None
                if expected_level_value is not None:
                    scale = int(codes_get(gid, "scaleFactorOfFirstFixedSurface"))
                    scaled = int(codes_get(gid, "scaledValueOfFirstFixedSurface"))
                    actual_level_value = scaled * (10.0 ** (-scale))
                value_mismatch = (
                    expected_level_value is not None
                    and not np.isclose(actual_level_value, expected_level_value, rtol=0, atol=1e-6)
                )
                if actual_level_type != expected_level_type or value_mismatch:
                    raise DWDDataError(
                        f"Level-Metadatenfehler in {path.name}: type={actual_level_type}, "
                        f"value={actual_level_value}; erwartet type={expected_level_type}, "
                        f"value={expected_level_value}."
                    )
            short_name = str(codes_get(gid, "shortName")).upper()
            if short_name != expected_param.upper():
                # ecCodes may not have DWD's local short-name definitions installed.
                # In that case, verify the official GRIB2 discipline/category/number triple.
                expected_triples = {
                    "PMSL": (0, 3, 1), "CLCT": (0, 6, 1),
                    "T": (0, 0, 0), "T_2M": (0, 0, 0),
                    "U": (0, 2, 2), "U_10M": (0, 2, 2),
                    "V": (0, 2, 3), "V_10M": (0, 2, 3),
"RELHUM": (0, 1, 1),
"FI": (0, 3, 4),
                }
                actual_triple = tuple(int(codes_get(gid, key)) for key in
                                      ("discipline", "parameterCategory", "parameterNumber"))
                if actual_triple != expected_triples[expected_param.upper()]:
                    raise DWDDataError(
                        f"Parameterabweichung in {path.name}: shortName={short_name}, "
                        f"GRIB2-Triple={actual_triple}, erwartet={expected_triples[expected_param.upper()]}."
                    )
            units = str(codes_get(gid, "units"))
            lat, lon, values = codes_grib_get_data(gid)
            values = np.array(values, dtype=np.float32, copy=True)
            missing_value = float(codes_get(gid, "missingValue"))
            values[np.isclose(values, missing_value, rtol=0, atol=max(1e-12, abs(missing_value)*1e-12))] = np.nan
            values[~np.isfinite(values)] = np.nan
            if values.size == 0 or not np.isfinite(values).any():
                raise DWDDataError(f"Feld {path.name} enthält keine gültigen Werte.")
            # Native ICON fields are unstructured. ecCodes returns one coordinate per grid point.
            if len(lat) != values.size or len(lon) != values.size:
                raise DWDDataError(f"Koordinaten- und Wertanzahl stimmen in {path.name} nicht überein.")
            latitude = np.asarray(lat, dtype=np.float32)
            longitude = ((np.asarray(lon, dtype=np.float32) + 180.0) % 360.0) - 180.0
            # Keep only the project domain plus a five-degree boundary halo.
            region = (
                (longitude >= REGION_LON_BOUNDS[0]) & (longitude <= REGION_LON_BOUNDS[1])
                & (latitude >= REGION_LAT_BOUNDS[0]) & (latitude <= REGION_LAT_BOUNDS[1])
            )
            values = values[region]
            latitude = latitude[region]
            longitude = longitude[region]
            if values.size == 0 or not np.isfinite(values).any():
                raise DWDDataError(f"Feld {path.name} enthält im MeteoOST-Gebiet keine gültigen Werte.")
            if expected_param.upper() == "CLCT" and units.strip() == "1":
                values = values * 100.0
                units = "%"
            return Field(
                name=expected_param,
                values=values,
                latitude=latitude,
                longitude=longitude,
                units=units,
                level_hpa=level_hpa,
            )
        finally:
            codes_release(gid)


def _same_grid(reference: Field, candidate: Field) -> bool:
    return (
        reference.values.shape == candidate.values.shape
        and np.allclose(reference.latitude, candidate.latitude, rtol=0, atol=1e-4, equal_nan=True)
        and np.allclose(reference.longitude, candidate.longitude, rtol=0, atol=1e-4, equal_nan=True)
    )


def _validate_units(key: str, units: str) -> None:
    u = units.lower().replace(" ", "")
    accepted = {
        "MSLP": {"pa"}, "CLOUD_TOTAL": {"%", "1"},
        "T2M": {"k"}, "U10": {"ms**-1", "m/s"}, "V10": {"ms**-1", "m/s"},
        "T": {"k"}, "U": {"ms**-1", "m/s"}, "V": {"ms**-1", "m/s"},
        "RH": {"%"}, "FI": {"m**2s**-2", "m^2s^-2", "m2s-2"},
    }
    name = key.split("_")[0] if "hPa" in key else key
    options = accepted.get(name)
    if options and u not in options:
        raise DWDDataError(f"Unerwartete Einheit für {key}: '{units}', erwartet: {sorted(options)}")


def load_latest_icon_initial_state(max_runs: int = 3, max_workers: int = 10, progress_callback=None) -> InitialState:
    """Download the latest complete ICON Global f000 initial state.

    No API aggregator, forecast lead > 0, or synthetic fallback is used.
    """
    session = _session()
    listing_url = f"{BASE}/p/PMSL/r/"
    try:
        response = session.get(listing_url, timeout=TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise DWDDataError(f"DWD-Modelllaufverzeichnis nicht erreichbar: {exc}") from exc
    runs = _parse_run_listing(response.text)[:max_runs]
    if not runs:
        raise DWDDataError("DWD-Verzeichnis enthält keine erkennbaren Modelllaufzeiten.")

    specs = _specifications()
    last_error: Exception | None = None
    for run in runs:
        urls = {
            key: _field_url(param, run, url_level_type, url_level)
            for key, (param, url_level_type, url_level, _grib_level_type, _grib_level_value, _level_hpa) in specs.items()
        }
        # Do not mix cycles: every required file must belong to this exact reference time.
        try:
            def check_url(item: tuple[str, str]) -> tuple[str, int]:
                key, url = item
                try:
                    result = requests.head(
                        url, timeout=TIMEOUT, allow_redirects=True,
                        headers={"User-Agent": "MeteoOST-NewGeneration/0.1"},
                    )
                    return key, result.status_code
                except requests.RequestException:
                    return key, 599

            status_by_key = {}
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(check_url, item) for item in urls.items()]
                for index, future in enumerate(as_completed(futures), start=1):
                    key, status = future.result()
                    status_by_key[key] = status
                    if progress_callback:
                        progress_callback(f'Prüfe DWD-Dateien: {index}/{len(futures)}', 0.02 + 0.18 * index / len(futures))
            missing_required = [
                (key, status) for key, status in status_by_key.items()
                if status != 200 and key not in OPTIONAL_FIELD_KEYS
            ]
            if missing_required:
                last_error = DWDDataError(
                    f"Modelllauf {run:%Y-%m-%d %H:%M} UTC ist unvollständig; "
                    f"fehlende Pflicht-Startfelder: {', '.join(k for k, _ in missing_required[:8])}."
                )
                continue
            missing_optional = sorted(
                key for key in OPTIONAL_FIELD_KEYS if status_by_key.get(key) != 200
            )
            downloadable = [(key, url) for key, url in urls.items() if status_by_key.get(key) == 200]

            fields: dict[str, Field] = {}
            if progress_callback:
                progress_callback(f'Lade und dekodiere {len(downloadable)} ICON-Felder …', 0.22)
            with tempfile.TemporaryDirectory(prefix="meteooost_icon_") as temp_dir:
                def download_and_decode(item: tuple[str, str]) -> tuple[str, Field | None]:
                    key, url = item
                    try:
                        response = requests.get(
                            url, timeout=TIMEOUT,
                            headers={"User-Agent": "MeteoOST-NewGeneration/0.1"},
                        )
                        response.raise_for_status()
                        (param, _url_level_type, _url_level, grib_level_type, grib_level_value, level_hpa) = specs[key]
                        path = Path(temp_dir) / f"{key}.grib2"
                        path.write_bytes(response.content)
                        field = _read_one_grib(
                            path, run, param, level_hpa, grib_level_type, grib_level_value
                        )
                        _validate_units(key, field.units)
                        return key, field
                    except Exception:
                        if key in OPTIONAL_FIELD_KEYS:
                            return key, None
                        raise

                # Limit concurrency: a global ICON field is large. Decode immediately
                # rather than retaining dozens of compressed GRIB payloads in RAM.
                with ThreadPoolExecutor(max_workers=min(max_workers, 3)) as pool:
                    futures = [pool.submit(download_and_decode, item) for item in downloadable]
                    for index, future in enumerate(as_completed(futures), start=1):
                        key, field = future.result()
                        if field is None:
                            missing_optional.append(key)
                        else:
                            fields[key] = field
                        if progress_callback:
                            progress_callback(f'Lade/dekodiere ICON-Felder: {index}/{len(futures)}', 0.22 + 0.70 * index / len(futures))

            # Several official ICON initial fields can be distributed on different
            # horizontal grids (native triangular vs. regular lat/lon). Do not
            # silently force them onto the MSLP grid. Only fields with truly
            # identical coordinates share coordinate arrays; diagnostics remap
            # source fields explicitly when a common grid is needed.
            grid_references: list[Field] = []
            for key, field in list(fields.items()):
                shared = next((candidate for candidate in grid_references
                               if _same_grid(candidate, field)), None)
                if shared is None:
                    grid_references.append(field)
                else:
                    fields[key] = Field(
                        name=field.name, values=field.values,
                        latitude=shared.latitude, longitude=shared.longitude,
                        units=field.units, level_hpa=field.level_hpa,
                    )
            _validate_physical_ranges(fields)
            if progress_callback:
                progress_callback('Prüfe physikalische Plausibilität …', 0.96)
            return InitialState(
                reference_time=run, fields=fields,
                missing_optional=tuple(sorted(set(missing_optional))),
            )
        except Exception as exc:
            last_error = exc
            # A failed/incomplete current cycle is not patched with files from another cycle.
            continue
    raise DWDDataError(
        "Kein vollständiger, konsistenter ICON-Global-Startdatensatz gefunden. "
        "Es wurden keine Ersatzdaten verwendet. Letzter Fehler: " + str(last_error)
    )


def _validate_physical_ranges(fields: dict[str, Field]) -> None:
    checks = {
        "MSLP": (70_000.0, 115_000.0),
        "T2M": (180.0, 335.0),
        "CLOUD_TOTAL": (0.0, 100.0),
    }
    for key, (low, high) in checks.items():
        if key not in fields:
            continue
        arr = fields[key].values
        valid = arr[np.isfinite(arr)]
        if valid.size == 0 or np.nanpercentile(valid, 1) < low or np.nanpercentile(valid, 99) > high:
            raise DWDDataError(f"Wertebereich von {key} außerhalb der groben physikalischen Plausibilität.")
    for level in PRESSURE_LEVELS_HPA:
        t = fields[f"T_{level}hPa"].values
        rh = fields[f"RH_{level}hPa"].values
        tv, rhv = t[np.isfinite(t)], rh[np.isfinite(rh)]
        if tv.size == 0 or np.nanpercentile(tv, 1) < 150 or np.nanpercentile(tv, 99) > 340:
            raise DWDDataError(f"Temperatur auf {level} hPa ist unplausibel.")
        # Allow modest supersaturation; reject gross encoding/unit errors.
        if rhv.size == 0 or np.nanpercentile(rhv, 1) < 0 or np.nanpercentile(rhv, 99) > 120:
            raise DWDDataError(f"Relative Feuchte auf {level} hPa ist unplausibel.")
