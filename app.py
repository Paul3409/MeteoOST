import tempfile
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import cfgrib
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st
from ecmwf.opendata import Client

st.set_page_config(page_title="MeteoOST | Großwetterlagen", page_icon="🌍", layout="wide")
st.markdown("""
<style>
.block-container {max-width:1180px;padding-top:1.2rem;padding-bottom:3rem}
h1 {letter-spacing:-.04em}
.intro {font-size:1.02rem;color:#94a3b8}
.version-tag {font-size:.82rem;color:#94a3b8;font-weight:500;padding-top:1.15rem}
div[data-testid="stMetric"] {background:rgba(148,163,184,.10);border:1px solid rgba(148,163,184,.18);padding:12px;border-radius:12px}
</style>
""", unsafe_allow_html=True)

AREA = [-60, 40, 20, 75]

title_col, version_col = st.columns([5, 1])
with title_col:
    st.title("🌍 MeteoOST")
with version_col:
    st.markdown('<div class="version-tag">Test 11</div>', unsafe_allow_html=True)

st.markdown('<p class="intro">Großwetterlagen verstehen. Entwicklungen vergleichen. Muster finden.</p>', unsafe_allow_html=True)
st.caption("Europa & Nordatlantik · ECMWF IFS · Offizielle ECMWF Open Data")
st.divider()
st.subheader("Aktuelle ECMWF-Modelllage")
st.write("Eigene Karten aus originalen ECMWF-IFS-Daten für Europa und den Nordatlantik.")

control1, control2 = st.columns(2)
with control1:
    run_time = st.selectbox("Modelllauf (UTC)", [0, 6, 12, 18], index=2,
                            format_func=lambda hour: f"{hour:02d} UTC")
with control2:
    if run_time in (0, 12):
        step_options = list(range(0, 145, 3)) + list(range(150, 361, 6))
        resolution = "0p25"
    else:
        # The deterministic IFS 06/18 UTC Open Data runs currently extend to +90 h.
        step_options = list(range(0, 91, 3))
        resolution = "0p4"
    step = st.selectbox("Vorhersage ab Modellstart", step_options,
                        index=step_options.index(72),
                        format_func=lambda hours: f"+{hours} Stunden")

metric1, metric2, metric3 = st.columns(3)
metric1.metric("Hauptmodell", "ECMWF IFS")
metric2.metric("Modelllauf", f"{run_time:02d} UTC")
metric3.metric("Quelldaten", f"{resolution}° · GRIB2")

@st.cache_data(ttl=1800, show_spinner=False)
def load_fields(forecast_step, selected_run, selected_resolution):
    client = Client(source="ecmwf", model="ifs", resol=selected_resolution)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        files = {name: folder / f"{name}.grib2" for name in ("msl", "z500", "t850")}

        run = client.retrieve(
            time=selected_run, stream="oper", type="fc", step=forecast_step,
            param="msl", levtype="sfc", target=str(files["msl"]),
        )
        run_date = run.datetime.strftime("%Y%m%d")
        run_time = run.datetime.hour

        common = dict(date=run_date, time=run_time, stream="oper",
                      type="fc", step=forecast_step)
        client.retrieve(**common, param="z", levtype="pl", levelist=500,
                        target=str(files["z500"]))
        client.retrieve(**common, param="t", levtype="pl", levelist=850,
                        target=str(files["t850"]))

        def extract(path, short_name, level=None):
            filters = {"shortName": short_name}
            if level is not None:
                filters.update({"typeOfLevel": "isobaricInhPa", "level": level})
            ds = cfgrib.open_dataset(
                str(path), backend_kwargs={"filter_by_keys": filters, "indexpath": ""}
            )
            try:
                da = ds[short_name].squeeze(drop=True)
                da = da.assign_coords(
                    longitude=((da.longitude + 180) % 360) - 180
                ).sortby("longitude")
                lats = da.latitude.values
                da = da.sel(
                    latitude=slice(75, 20) if lats[0] > lats[-1] else slice(20, 75),
                    longitude=slice(-60, 40),
                )
                da = da.isel(latitude=slice(None, None, 2),
                              longitude=slice(None, None, 2))
                return da.latitude.values, da.longitude.values, da.values
            finally:
                ds.close()

        lat, lon, msl = extract(files["msl"], "msl")
        _, _, z500 = extract(files["z500"], "z", 500)
        _, _, t850 = extract(files["t850"], "t", 850)

        return {
            "date": run_date, "time": run_time, "step": forecast_step,
            "resolution": selected_resolution, "lat": lat, "lon": lon,
            "msl": msl / 100.0,
            "z500": z500 / 9.80665,
            "t850": t850 - 273.15,
        }


def crop_and_thin(da):
    da = da.assign_coords(
        longitude=((da.longitude + 180) % 360) - 180
    ).sortby("longitude")
    lats = da.latitude.values
    da = da.sel(
        latitude=slice(75, 20) if lats[0] > lats[-1] else slice(20, 75),
        longitude=slice(-60, 40),
    )
    return da.isel(latitude=slice(None, None, 2),
                   longitude=slice(None, None, 2))


@st.cache_data(ttl=3600, show_spinner=False)
def load_ensemble(run_date, selected_run, forecast_step, variable):
    """Retrieve all 50 perturbed IFS ENS members for one field and calculate mean/spread."""
    settings = {
        "MSLP": ("msl", "sfc", None, 1.0 / 100.0, "hPa"),
        "Z500": ("gh", "pl", 500, 1.0, "gpm"),
        "T850": ("t", "pl", 850, 1.0, "K"),
    }
    short_name, level_type, level, factor, unit = settings[variable]
    client = Client(source="ecmwf", model="ifs", resol="0p25")

    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "ensemble.grib2"
        request = dict(
            date=run_date,
            time=selected_run,
            stream="enfo",
            type="ef",
            step=forecast_step,
            param=short_name,
            levtype=level_type,
            number=list(range(1, 51)),
            target=str(target),
        )
        if level is not None:
            request["levelist"] = level
        client.retrieve(**request)

        filters = {"shortName": short_name}
        if level is not None:
            filters.update({"typeOfLevel": "isobaricInhPa", "level": level})
        ds = cfgrib.open_dataset(
            str(target), backend_kwargs={"filter_by_keys": filters, "indexpath": ""}
        )
        try:
            da = ds[short_name]
            if "number" not in da.dims:
                raise ValueError(
                    "Die geladene ECMWF-Datei enthält keine Ensemble-Mitgliedsdimension."
                )
            da = crop_and_thin(da)
            values = da.values.astype(np.float32, copy=False)
            mean = np.nanmean(values, axis=da.get_axis_num("number"))
            spread = np.nanstd(values, axis=da.get_axis_num("number"), ddof=0)
            lat = da.latitude.values
            lon = da.longitude.values

            if variable == "MSLP":
                mean = mean / 100.0
                spread = spread / 100.0
            elif variable == "T850":
                mean = mean - 273.15
                spread = spread

            return {
                "lat": lat, "lon": lon, "mean": mean, "spread": spread,
                "members": int(values.shape[da.get_axis_num("number")]),
                "unit": unit,
            }
        finally:
            ds.close()



def regional_spread_means(spread, lat, lon):
    """Area-average gridpoint standard deviation for the full domain and two sectors."""
    x, y = np.meshgrid(lon, lat)
    base = (y >= 35) & (y <= 70)
    masks = {
        "Gesamtgebiet": base & (x >= -60) & (x <= 40),
        "Nordatlantik": base & (x >= -60) & (x < -10),
        "Europa": base & (x >= -10) & (x <= 40),
    }
    result = {}
    for name, mask in masks.items():
        selected = spread[mask]
        result[name] = float(np.nanmean(selected)) if selected.size else float("nan")
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def load_spread_timeseries(run_date, selected_run, variable):
    """Retrieve six ENS lead times in one multi-step request and summarize spread."""
    lead_times = [24, 48, 72, 96, 120, 144]
    settings = {
        "MSLP": ("msl", "sfc", None, 1.0 / 100.0, "hPa"),
        "Z500": ("gh", "pl", 500, 1.0, "gpm"),
    }
    short_name, level_type, level, factor, unit = settings[variable]
    client = Client(source="ecmwf", model="ifs", resol="0p25")

    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "ensemble_timeseries.grib2"
        request = dict(
            date=run_date,
            time=selected_run,
            stream="enfo",
            type="ef",
            step=lead_times,
            param=short_name,
            levtype=level_type,
            number=list(range(1, 51)),
            target=str(target),
        )
        if level is not None:
            request["levelist"] = level

        # A list of steps lets ecmwf-opendata group the retrieval and minimize
        # HTTP requests instead of downloading six forecast times separately.
        client.retrieve(**request)

        filters = {"shortName": short_name}
        if level is not None:
            filters.update({"typeOfLevel": "isobaricInhPa", "level": level})
        ds = cfgrib.open_dataset(
            str(target), backend_kwargs={"filter_by_keys": filters, "indexpath": ""}
        )
        try:
            da = ds[short_name]
            if "number" not in da.dims or "step" not in da.dims:
                raise ValueError(
                    "Die ECMWF-Datei enthält nicht die erwarteten Dimensionen "
                    "'number' und 'step'."
                )
            da = crop_and_thin(da)
            spread_da = da.std(dim="number", skipna=True, ddof=0)
            lat = spread_da.latitude.values
            lon = spread_da.longitude.values
            x, y = np.meshgrid(lon, lat)

            series = {name: [] for name in ("Gesamtgebiet", "Nordatlantik", "Europa")}
            masks = {
                "Gesamtgebiet": (y >= 35) & (y <= 70) & (x >= -60) & (x <= 40),
                "Nordatlantik": (y >= 35) & (y <= 70) & (x >= -60) & (x < -10),
                "Europa": (y >= 35) & (y <= 70) & (x >= -10) & (x <= 40),
            }

            step_values = spread_da.step.values
            def step_to_hours(value):
                if isinstance(value, np.timedelta64):
                    return int(value / np.timedelta64(1, "h"))
                if hasattr(value, "total_seconds"):
                    return int(value.total_seconds() / 3600)
                return int(value)

            available_steps = {step_to_hours(value): value for value in step_values}
            missing = [lead for lead in lead_times if lead not in available_steps]
            if missing:
                raise ValueError(f"Fehlende ENS-Vorhersageschritte: {missing}")

            spread_fields = []
            for lead in lead_times:
                field = spread_da.sel(step=available_steps[lead]).values.astype(
                    np.float32, copy=False
                )
                if variable == "MSLP":
                    field = field / 100.0
                spread_fields.append(field)
                for name, mask in masks.items():
                    selected = field[mask]
                    series[name].append(
                        float(np.nanmean(selected)) if selected.size else float("nan")
                    )

            return {
                "steps": lead_times,
                "series": series,
                "unit": unit,
                "lat": lat,
                "lon": lon,
                "spread_fields": np.stack(spread_fields, axis=0),
            }
        finally:
            ds.close()


def make_fast_spread_map(lat, lon, values, title, unit, vmax=None):
    """Fast raster-style spread map with optional shared color scale."""
    fig = plt.figure(figsize=(9.2, 5.4), dpi=80)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.65, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.3, edgecolor="#64748b")
    grid = ax.gridlines(draw_labels=True, linewidth=.3, color="#64748b",
                        alpha=.4, linestyle="--")
    grid.top_labels = False
    grid.right_labels = False

    x, y = np.meshgrid(lon, lat)
    upper = max(float(np.nanpercentile(values, 98)), 0.01) if vmax is None else max(float(vmax), 0.01)
    mesh = ax.pcolormesh(
        x, y, values, cmap="magma", vmin=0, vmax=upper,
        shading="auto", rasterized=True, transform=ccrs.PlateCarree(),
    )
    bar = fig.colorbar(mesh, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=12, pad=10)
    fig.tight_layout()
    return fig


@st.cache_data(ttl=3600, show_spinner=False)
def load_pattern_clusters(run_date, selected_run, forecast_step):
    """Cluster 50 ENS members by combined Z500 and MSLP patterns."""
    client = Client(source="ecmwf", model="ifs", resol="0p25")
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        msl_path = folder / "ens_msl.grib2"
        z_path = folder / "ens_z500.grib2"
        common = dict(
            date=run_date, time=selected_run, stream="enfo", type="ef",
            step=forecast_step, number=list(range(1, 51)),
        )
        client.retrieve(**common, param="msl", levtype="sfc", target=str(msl_path))
        client.retrieve(**common, param="gh", levtype="pl", levelist=500, target=str(z_path))

        def read_members(path, short_name, level=None):
            filters = {"shortName": short_name}
            if level is not None:
                filters.update({"typeOfLevel": "isobaricInhPa", "level": level})
            ds = cfgrib.open_dataset(
                str(path), backend_kwargs={"filter_by_keys": filters, "indexpath": ""}
            )
            try:
                da = crop_and_thin(ds[short_name])
                if "number" not in da.dims:
                    raise ValueError(f"Ensemble-Mitgliedsdimension fehlt für {short_name}.")
                da = da.transpose("number", "latitude", "longitude")
                values = da.values.astype(np.float32, copy=True)
                units = str(da.attrs.get("units", "")).lower().replace(" ", "")
                return (
                    values,
                    da.latitude.values,
                    da.longitude.values,
                    units,
                )
            finally:
                ds.close()

        msl, lat, lon, msl_units = read_members(msl_path, "msl")
        z500, _, _, z_units = read_members(z_path, "gh", 500)
        msl = msl / 100.0

        # ECMWF geopotential is normally m2 s-2 and must be divided by g.
        # Some GRIB decoders expose geopotential height directly in metres.
        z_median = float(np.nanmedian(np.abs(z500)))
        if ("m**2s**-2" in z_units or "m^2s^-2" in z_units
                or "m2s-2" in z_units or z_median > 20000):
            z500 = z500 / 9.80665
        elif z_median < 1000:
            raise ValueError(
                "Z500-Werte liegen unerwartet niedrig. Bitte ECMWF-ENS-"
                "Parameter und GRIB-Einheiten prüfen."
            )

        # Cluster on coarser 1-degree samples to keep the mobile-friendly
        # calculation light; composites retain the full 0.5-degree fields.
        msl_sample = msl[:, ::2, ::2]
        z_sample = z500[:, ::2, ::2]
        lat_sample = lat[::2]
        weights = np.sqrt(np.clip(np.cos(np.deg2rad(lat_sample)), 0.1, 1.0))[None, :, None]

        def standardize_members(field):
            mean = np.nanmean(field, axis=0, keepdims=True)
            std = np.nanstd(field, axis=0, keepdims=True)
            anomaly = (field - mean) / np.maximum(std, 0.25 if field is msl_sample else 2.0)
            anomaly = np.nan_to_num(anomaly, nan=0.0, posinf=0.0, neginf=0.0)
            return (anomaly * weights).reshape(field.shape[0], -1)

        features = np.concatenate(
            [standardize_members(msl_sample), standardize_members(z_sample)], axis=1
        )
        # Deterministic k-means with fixed seed; labels are neutral clusters,
        # not hand-assigned meteorological regime names.
        rng = np.random.default_rng(42)
        k = 4
        centers = [features[rng.integers(features.shape[0])]]
        for _ in range(1, k):
            distances = np.min(
                np.stack([np.sum((features - center) ** 2, axis=1) for center in centers]),
                axis=0,
            )
            probabilities = distances / max(float(np.sum(distances)), 1e-12)
            centers.append(features[rng.choice(features.shape[0], p=probabilities)])
        centers = np.stack(centers).copy()
        labels = np.zeros(features.shape[0], dtype=int)
        for _ in range(30):
            distances = np.sum((features[:, None, :] - centers[None, :, :]) ** 2, axis=2)
            new_labels = np.argmin(distances, axis=1)
            if np.array_equal(new_labels, labels) and _ > 0:
                break
            labels = new_labels
            for cluster in range(k):
                members = features[labels == cluster]
                if len(members):
                    centers[cluster] = members.mean(axis=0)

        clusters = []
        for cluster in range(k):
            indices = np.where(labels == cluster)[0]
            if len(indices):
                clusters.append({
                    "label": cluster + 1,
                    "count": int(len(indices)),
                    "percent": float(len(indices) / len(labels) * 100),
                    "msl": np.nanmean(msl[indices], axis=0),
                    "z500": np.nanmean(z500[indices], axis=0),
                })
        clusters.sort(key=lambda item: item["count"], reverse=True)
        return {"lat": lat, "lon": lon, "clusters": clusters, "members": int(len(labels))}



def gridpoint_location(values, lat, lon, mask):
    """Return the coordinates of the maximum within a geographic mask."""
    masked = np.where(mask, values, np.nan)
    if not np.isfinite(masked).any():
        return "n/a"
    iy, ix = np.unravel_index(np.nanargmax(masked), masked.shape)
    return f"{lat[iy]:.0f}°N, {lon[ix]:.0f}°"


def summarize_cluster_pattern(cluster, lat, lon):
    """Create transparent, descriptive indices for comparing cluster composites."""
    z500 = cluster["z500"]
    msl = cluster["msl"]
    x, y = np.meshgrid(lon, lat)

    region = (x >= -50) & (x <= 30) & (y >= 30) & (y <= 70)
    row_means = np.nanmean(np.where(region, z500, np.nan), axis=1, keepdims=True)
    wave_anomaly = np.where(region, z500 - row_means, np.nan)
    wave_rms = float(np.sqrt(np.nanmean(wave_anomaly ** 2)))

    high_lat_trough = (x >= -50) & (x <= 30) & (y >= 50) & (y <= 75)
    midlat_ridge = (x >= -50) & (x <= 30) & (y >= 25) & (y <= 55)
    mslp_low = (x >= -50) & (x <= 30) & (y >= 35) & (y <= 75)
    mslp_high = (x >= -50) & (x <= 30) & (y >= 25) & (y <= 60)

    def minimum_location(field, mask):
        masked = np.where(mask, field, np.nan)
        if not np.isfinite(masked).any():
            return "n/a"
        iy, ix = np.unravel_index(np.nanargmin(masked), masked.shape)
        return f"{lat[iy]:.0f}°N, {lon[ix]:.0f}°"

    return {
        "Cluster": f"Cluster {cluster['label']}",
        "Mitglieder": cluster["count"],
        "Anteil": f"{cluster['percent']:.1f} %",
        "Z500-Wellenamplitude (RMS)": round(wave_rms, 1),
        "Z500-Trogzentrum": minimum_location(z500, high_lat_trough),
        "Z500-Rückenzentrum": gridpoint_location(z500, lat, lon, midlat_ridge),
        "MSLP-Tiefzentrum": minimum_location(msl, mslp_low),
        "MSLP-Hochzentrum": gridpoint_location(msl, lat, lon, mslp_high),
        "_wave_rms": wave_rms,
    }


def make_cluster_map(lat, lon, values, title, unit, kind, shared_levels=None):
    fig = plt.figure(figsize=(9.2, 5.4), dpi=85)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.65, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.3, edgecolor="#64748b")
    x, y = np.meshgrid(lon, lat)
    if kind == "z500":
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            raise ValueError("Für dieses ENS-Cluster sind keine gültigen Z500-Werte vorhanden.")
        if shared_levels is not None:
            levels = shared_levels
        else:
            vmin = float(np.nanpercentile(finite, 2))
            vmax = float(np.nanpercentile(finite, 98))
            if vmax - vmin < 30:
                center = float(np.nanmean(finite))
                vmin, vmax = center - 60, center + 60
            step_size = 60.0
            lo = np.floor(vmin / step_size) * step_size
            hi = np.ceil(vmax / step_size) * step_size
            if hi <= lo:
                hi = lo + step_size
            levels = np.arange(lo, hi + step_size, step_size)
        filled = ax.contourf(x, y, values, levels=levels, cmap="Spectral_r",
                             extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#263445",
                           linewidths=.45, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=6, fmt="%d")
    else:
        if shared_levels is not None:
            levels = shared_levels
        else:
            lo = np.floor(np.nanmin(values) / 4) * 4
            hi = np.ceil(np.nanmax(values) / 4) * 4 + 4
            levels = np.arange(lo, hi, 4)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             alpha=.3, extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#172b4d",
                           linewidths=.55, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=6, fmt="%d")
    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=12, pad=10)
    fig.tight_layout()
    return fig


def make_spread_timeseries_plot(data, variable):
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for region, values in data["series"].items():
        ax.plot(data["steps"], values, marker="o", linewidth=2, label=region)
    ax.set_xlabel("Vorhersagezeitraum (Stunden)")
    ax.set_ylabel(f"Mittlere lokale Standardabweichung ({data['unit']})")
    ax.set_title(f"ECMWF ENS · zeitliche Streuungsentwicklung · {variable}")
    ax.set_xticks(data["steps"])
    ax.grid(True, alpha=.3)
    ax.legend()
    fig.tight_layout()
    return fig

def make_map(lat, lon, values, title, unit, kind):
    fig = plt.figure(figsize=(10, 6.2))
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.75, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.35, edgecolor="#64748b")
    grid = ax.gridlines(draw_labels=True, linewidth=.35, color="#64748b",
                        alpha=.45, linestyle="--")
    grid.top_labels = False
    grid.right_labels = False
    x, y = np.meshgrid(lon, lat)

    if kind == "msl":
        lo = np.floor(np.nanmin(values) / 4) * 4
        hi = np.ceil(np.nanmax(values) / 4) * 4 + 4
        levels = np.arange(lo, hi, 4)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             alpha=.22, extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#172b4d",
                           linewidths=.9, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=8, fmt="%d")
    elif kind == "z500":
        levels = np.arange(4800, 6001, 60)
        filled = ax.contourf(x, y, values, levels=levels, cmap="Spectral_r",
                             extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#263445",
                           linewidths=.55, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=7, fmt="%d")
    else:
        levels = np.arange(-30, 33, 3)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             extend="both", transform=ccrs.PlateCarree())
        ax.contour(x, y, values, levels=levels, colors="#263445",
                   linewidths=.35, alpha=.55, transform=ccrs.PlateCarree())

    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=13, pad=12)
    fig.tight_layout()
    return fig


def make_spread_map(lat, lon, values, title, unit):
    fig = plt.figure(figsize=(10, 6.2))
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.75, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.35, edgecolor="#64748b")
    grid = ax.gridlines(draw_labels=True, linewidth=.35, color="#64748b",
                        alpha=.45, linestyle="--")
    grid.top_labels = False
    grid.right_labels = False
    x, y = np.meshgrid(lon, lat)
    upper = float(np.nanpercentile(values, 98))
    upper = max(upper, 0.01)
    levels = np.linspace(0, upper, 13)
    filled = ax.contourf(x, y, values, levels=levels, cmap="magma",
                         extend="max", transform=ccrs.PlateCarree())
    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=13, pad=12)
    fig.tight_layout()
    return fig


if st.button("ECMWF-Karten laden / aktualisieren", type="primary", use_container_width=True):
    st.cache_data.clear()

try:
    with st.spinner(f"Lade ECMWF IFS {run_time:02d} UTC · +{step} h · {resolution}° …"):
        data = load_fields(step, run_time, resolution)

    st.caption(
        f"Verfügbarer Modelllauf: {data['date']} · {data['time']:02d} UTC"
        f" | Prognose: +{step} h | Auflösung: {data['resolution']}° | ECMWF IFS"
    )
    tabs = st.tabs(["MSLP · Bodendruck", "Z500 · 500 hPa", "T850 · 850 hPa"])
    specs = [
        ("msl", "ECMWF IFS · MSLP", "hPa", "msl",
         "Mittlerer Meeresspiegeldruck. Isobarenabstand 4 hPa."),
        ("z500", "ECMWF IFS · Geopotential 500 hPa", "Geopotentialhöhe (gpm)",
         "z500", "Geopotentialhöhe auf 500 hPa."),
        ("t850", "ECMWF IFS · Temperatur 850 hPa", "°C", "t850",
         "Temperatur auf 850 hPa in °C."),
    ]
    for tab, (key, title, unit, kind, note) in zip(tabs, specs):
        with tab:
            fig = make_map(data["lat"], data["lon"], data[key],
                           f"{title} · +{step} h", unit, kind)
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption(note)
    st.success("ECMWF-Modellfelder erfolgreich geladen.")

    st.divider()
    st.subheader("ECMWF ENS · Ensemble-Analyse")
    st.write(
        "Die 50 perturbed members zeigen, wie stark sich die möglichen "
        "Großwetterlagen-Entwicklungen unterscheiden. Die Berechnung erfolgt "
        "auf Basis der originalen ECMWF-ENS-Daten."
    )
    ens_variable = st.selectbox("Ensemble-Parameter", ["MSLP", "Z500", "T850"])
    show_ensemble = st.toggle("Ensemble-Daten laden (50 Mitglieder)", value=False)

    if show_ensemble:
        with st.spinner(f"Lade 50 ECMWF-ENS-Mitglieder für {ens_variable} · +{step} h …"):
            ens = load_ensemble(data["date"], run_time, step, ens_variable)

        st.caption(
            f"ECMWF IFS ENS · {data['date']} · {run_time:02d} UTC · +{step} h "
            f"| {ens['members']} perturbed members · 0,25° Quelldaten"
        )
        ens_tabs = st.tabs(["Ensemble-Mittel", "Ensemble-Streuung"])
        kind_map = {"MSLP": "msl", "Z500": "z500", "T850": "t850"}
        unit_map = {"MSLP": "hPa", "Z500": "gpm", "T850": "°C"}
        labels = {"MSLP": "Mittlerer Meeresspiegeldruck",
                  "Z500": "Geopotentialhöhe 500 hPa",
                  "T850": "Temperatur 850 hPa"}
        with ens_tabs[0]:
            fig = make_map(
                ens["lat"], ens["lon"], ens["mean"],
                f"ECMWF ENS · {labels[ens_variable]} · Mittel +{step} h",
                unit_map[ens_variable], kind_map[ens_variable],
            )
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption("Arithmetisches Mittel der 50 perturbed members. Der deterministische Lauf ist nicht zusätzlich eingerechnet.")
        with ens_tabs[1]:
            fig = make_spread_map(
                ens["lat"], ens["lon"], ens["spread"],
                f"ECMWF ENS · Standardabweichung · +{step} h",
                unit_map[ens_variable],
            )
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption("Standardabweichung der 50 perturbed members. Größere Werte bedeuten stärkere Unterschiede zwischen den Ensemble-Lösungen.")

    st.divider()
    st.subheader("Zeitliche ENS-Entwicklung · MSLP und Z500")
    st.write(
        "Diese Analyse verfolgt, wie sich die mittlere lokale Ensemble-Streuung "
        "mit zunehmender Vorhersagedauer verändert. Verglichen werden das gesamte "
        "Analysegebiet, der Nordatlantik und Europa."
    )
    timeline_variable = st.selectbox(
        "Parameter für die zeitliche Analyse",
        ["Z500", "MSLP"],
        key="timeline_variable",
    )
    show_timeline = st.toggle(
        "Zeitliche Streuungsentwicklung berechnen",
        value=False,
        key="show_timeline",
    )
    if show_timeline:
        if run_time not in (0, 12):
            st.warning(
                "Die ECMWF-ENS-Zeitreihe ist hier auf die 00- und 12-UTC-Zyklen "
                "beschränkt. Bitte oben einen dieser Modellläufe auswählen."
            )
        else:
            st.caption(
                "Es werden sechs Vorhersagezeitpunkte (+24 bis +144 h) geladen. "
                "Jeder Zeitpunkt verwendet bis zu 50 originale ECMWF-ENS-Mitglieder."
            )
            with st.spinner(
                f"Berechne ENS-Streuung für {timeline_variable} von +24 bis +144 h … (Sammelabruf)"
            ):
                timeline = load_spread_timeseries(
                    data["date"], run_time, timeline_variable
                )
            fig = make_spread_timeseries_plot(timeline, timeline_variable)
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption(
                "Dargestellt ist je Region der räumliche Mittelwert der lokalen "
                "Standardabweichung aller Ensemble-Mitglieder. Das ist ein Maß "
                "für die typische lokale Streuung, nicht für die räumliche "
                "Verlagerung ganzer Wetterlagen."
            )

            st.divider()
            st.markdown("**Räumliche Verteilung der Ensemble-Streuung**")
            st.caption(
                "Die Karten zeigen, wo die Ensemble-Mitglieder auseinanderliegen. "
                "Die Daten für alle sechs Zeitpunkte sind bereits gemeinsam geladen; "
                "hier wird jeweils nur die ausgewählte Karte gezeichnet."
            )
            map_step = st.select_slider(
                "Kartenzeitpunkt",
                options=timeline["steps"],
                value=72,
                format_func=lambda hours: f"+{hours} h",
                key="timeline_map_step",
            )
            map_index = timeline["steps"].index(map_step)
            shared_vmax = max(
                float(np.nanpercentile(timeline["spread_fields"], 98)),
                0.01,
            )
            fig = make_fast_spread_map(
                timeline["lat"],
                timeline["lon"],
                timeline["spread_fields"][map_index],
                f"ECMWF ENS · {timeline_variable} · Streuung +{map_step} h",
                timeline["unit"],
                vmax=shared_vmax,
            )
            st.pyplot(fig, use_container_width=True, dpi=80)
            plt.close(fig)

            st.caption(
                f"Gemeinsame Farbskala für alle sechs Zeitpunkte: 0 bis "
                f"{shared_vmax:.2f} {timeline['unit']} (98. Perzentil über alle Karten)."
            )

    st.divider()
    st.subheader("Großwetterlagen-Cluster · ECMWF ENS")
    st.write(
        "Die 50 Ensemble-Mitglieder werden anhand ihrer kombinierten MSLP- und "
        "Z500-Muster in vier mathematische Gruppen eingeteilt. Für jede Gruppe "
        "zeigen wir den mittleren Bodendruck und das mittlere Geopotential."
    )
    st.caption(
        "Die Gruppen werden datengetrieben und neutral als Cluster 1–4 bezeichnet. "
        "Sie sind noch keine automatisch erkannten Blocking- oder Trog-Kategorien."
    )
    run_clusters = st.toggle(
        "ENS-Großwetterlagen gruppieren (50 Mitglieder)",
        value=False,
        key="run_pattern_clusters",
    )
    if run_clusters:
        if run_time not in (0, 12):
            st.warning("Die Clusteranalyse ist zunächst für die 00- und 12-UTC-Läufe verfügbar.")
        else:
            with st.spinner(
                f"Analysiere 50 ENS-Mitglieder für MSLP und Z500 bei +{step} h …"
            ):
                pattern_data = load_pattern_clusters(data["date"], run_time, step)
            st.caption(
                f"ECMWF ENS · {data['date']} · {run_time:02d} UTC · +{step} h "
                f"| {pattern_data['members']} Mitglieder · vier Cluster"
            )
            cluster_summaries = [
                summarize_cluster_pattern(item, pattern_data["lat"], pattern_data["lon"])
                for item in pattern_data["clusters"]
            ]
            st.markdown("**Ensemble-Verteilung und Mustervergleich**")
            overview_rows = [
                {key: value for key, value in row.items() if not key.startswith("_")}
                for row in cluster_summaries
            ]
            st.dataframe(overview_rows, use_container_width=True, hide_index=True)
            strongest_wave = max(cluster_summaries, key=lambda row: row["_wave_rms"])
            weakest_wave = min(cluster_summaries, key=lambda row: row["_wave_rms"])
            st.info(
                f"Im Analysegebiet zeigt {strongest_wave['Cluster']} die größte "
                f"longitudinale Z500-Wellenamplitude (RMS {strongest_wave['_wave_rms']:.1f} gpm). "
                f"{weakest_wave['Cluster']} weist die geringste Amplitude auf "
                f"({weakest_wave['_wave_rms']:.1f} gpm). Das ist ein geometrischer "
                "Musterindikator, keine formale Wetterlagen- oder Blocking-Klassifikation."
            )

            all_z = np.concatenate([
                item["z500"][np.isfinite(item["z500"])]
                for item in pattern_data["clusters"]
            ])
            z_lo = np.floor(np.nanpercentile(all_z, 2) / 60.0) * 60.0
            z_hi = np.ceil(np.nanpercentile(all_z, 98) / 60.0) * 60.0
            if z_hi <= z_lo:
                z_hi = z_lo + 60.0
            shared_z_levels = np.arange(z_lo, z_hi + 60.0, 60.0)

            all_msl = np.concatenate([
                item["msl"][np.isfinite(item["msl"])]
                for item in pattern_data["clusters"]
            ])
            msl_lo = np.floor(np.nanpercentile(all_msl, 2) / 4.0) * 4.0
            msl_hi = np.ceil(np.nanpercentile(all_msl, 98) / 4.0) * 4.0
            if msl_hi <= msl_lo:
                msl_hi = msl_lo + 4.0
            shared_msl_levels = np.arange(msl_lo, msl_hi + 4.0, 4.0)

            options = [
                f"Cluster {item['label']} · {item['count']} Mitglieder ({item['percent']:.0f}%)"
                for item in pattern_data["clusters"]
            ]
            selected_cluster = st.selectbox(
                "Szenario-Gruppe", options, key="selected_pattern_cluster"
            )
            selected_index = options.index(selected_cluster)
            cluster = pattern_data["clusters"][selected_index]
            c1, c2 = st.columns(2)
            c1.metric("Mitglieder in dieser Gruppe", f"{cluster['count']} / 50")
            c2.metric("Anteil am Ensemble", f"{cluster['percent']:.1f}%")
            cluster_tabs = st.tabs(["Z500 · Höhenmuster", "MSLP · Bodendruckmuster"])
            with cluster_tabs[0]:
                fig = make_cluster_map(
                    pattern_data["lat"], pattern_data["lon"], cluster["z500"],
                    f"ENS Cluster {cluster['label']} · Z500-Mittel · +{step} h",
                    "gpm", "z500", shared_levels=shared_z_levels,
                )
                st.pyplot(fig, use_container_width=True, dpi=85)
                plt.close(fig)
            with cluster_tabs[1]:
                fig = make_cluster_map(
                    pattern_data["lat"], pattern_data["lon"], cluster["msl"],
                    f"ENS Cluster {cluster['label']} · MSLP-Mittel · +{step} h",
                    "hPa", "msl", shared_levels=shared_msl_levels,
                )
                st.pyplot(fig, use_container_width=True, dpi=85)
                plt.close(fig)
            z_values = cluster["z500"]
            st.caption(
                f"Z500-Wertebereich dieses Clusters: {np.nanmin(z_values):.0f} bis "
                f"{np.nanmax(z_values):.0f} gpm. Die Höhenkarte verwendet automatisch "
                "passende Konturintervalle. Die Cluster zeigen Ähnlichkeiten der "
                "großräumigen Druck- und Höhenmuster zum ausgewählten Vorhersagezeitpunkt. "
                "Die Mitgliedszahlen sind keine Wahrscheinlichkeiten für objektiv "
                "definierte Wetterlagentypen."
            )
except Exception as exc:
    st.error(
        "Die angeforderte ECMWF-Kombination aus Modelllauf und Vorhersageschritt "
        "konnte nicht geladen werden. Möglicherweise ist dieser Lauf noch nicht "
        "veröffentlicht oder der Schritt nicht verfügbar."
    )
    st.code(str(exc))
    st.info("Es gibt keinen Fallback auf Open-Meteo oder andere Wetterdaten-Aggregatoren.")

with st.expander("Datenquelle und Methode"):
    st.write(
        "Deterministische Quelle: ECMWF IFS, Stream oper, type fc. Ensemble-Quelle: "
        "ECMWF IFS ENS, Stream enfo, type ef, Mitglieder 1–50. Für ENS wird Z500 als "
        "Geopotentialhöhe gh (gpm) angefordert; MSLP wird von Pa in hPa und T850 von "
        "Kelvin in °C umgerechnet. Die Felder werden auf 0,5° ausgedünnt und auf "
        "Europa/Nordatlantik begrenzt. Ensemble-Streuung ist die Standardabweichung "
        "der 50 perturbed members; das operationelle deterministische Modell ist "
        "nicht Teil dieser Berechnung. Für alle sechs Streuungskarten wird eine gemeinsame "
        "Farbskala bis zum 98. Perzentil des gesamten Zeitraums verwendet. Die "
        "Clusteranalyse gruppiert ENS-Mitglieder anhand standardisierter MSLP- und "
        "Z500-Felder mit k-means (vier neutrale Cluster); die Musterkarten zeigen "
        "die jeweiligen Cluster-Mittel. Die zeitliche Streuungsanalyse berechnet "
        "für +24, +48, +72, +96, +120 und +144 Stunden den räumlichen Mittelwert "
        "der lokalen Standardabweichung für das Gesamtgebiet, den Nordatlantik "
        "und Europa (35–70°N)."
    )
    st.markdown(
        "[ECMWF Open Data – technische Dokumentation](https://confluence.ecmwf.int/pages/viewpage.action?pageId=738043119)"
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse · Datenquelle: ECMWF")

    fig = plt.figure(figsize=(9.2, 5.4), dpi=85)
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.65, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.3, edgecolor="#64748b")
    x, y = np.meshgrid(lon, lat)
    if kind == "z500":
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            raise ValueError("Für dieses ENS-Cluster sind keine gültigen Z500-Werte vorhanden.")
        vmin = float(np.nanpercentile(finite, 2))
        vmax = float(np.nanpercentile(finite, 98))
        if vmax - vmin < 30:
            center = float(np.nanmean(finite))
            vmin, vmax = center - 60, center + 60
        step_size = 60.0
        lo = np.floor(vmin / step_size) * step_size
        hi = np.ceil(vmax / step_size) * step_size
        if hi <= lo:
            hi = lo + step_size
        levels = np.arange(lo, hi + step_size, step_size)
        filled = ax.contourf(x, y, values, levels=levels, cmap="Spectral_r",
                             extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#263445",
                           linewidths=.45, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=6, fmt="%d")
    else:
        lo = np.floor(np.nanmin(values) / 4) * 4
        hi = np.ceil(np.nanmax(values) / 4) * 4 + 4
        levels = np.arange(lo, hi, 4)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             alpha=.3, extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#172b4d",
                           linewidths=.55, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=6, fmt="%d")
    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=12, pad=10)
    fig.tight_layout()
    return fig


def make_spread_timeseries_plot(data, variable):
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    for region, values in data["series"].items():
        ax.plot(data["steps"], values, marker="o", linewidth=2, label=region)
    ax.set_xlabel("Vorhersagezeitraum (Stunden)")
    ax.set_ylabel(f"Mittlere lokale Standardabweichung ({data['unit']})")
    ax.set_title(f"ECMWF ENS · zeitliche Streuungsentwicklung · {variable}")
    ax.set_xticks(data["steps"])
    ax.grid(True, alpha=.3)
    ax.legend()
    fig.tight_layout()
    return fig

def make_map(lat, lon, values, title, unit, kind):
    fig = plt.figure(figsize=(10, 6.2))
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.75, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.35, edgecolor="#64748b")
    grid = ax.gridlines(draw_labels=True, linewidth=.35, color="#64748b",
                        alpha=.45, linestyle="--")
    grid.top_labels = False
    grid.right_labels = False
    x, y = np.meshgrid(lon, lat)

    if kind == "msl":
        lo = np.floor(np.nanmin(values) / 4) * 4
        hi = np.ceil(np.nanmax(values) / 4) * 4 + 4
        levels = np.arange(lo, hi, 4)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             alpha=.22, extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#172b4d",
                           linewidths=.9, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=8, fmt="%d")
    elif kind == "z500":
        levels = np.arange(4800, 6001, 60)
        filled = ax.contourf(x, y, values, levels=levels, cmap="Spectral_r",
                             extend="both", transform=ccrs.PlateCarree())
        lines = ax.contour(x, y, values, levels=levels, colors="#263445",
                           linewidths=.55, transform=ccrs.PlateCarree())
        ax.clabel(lines, inline=True, fontsize=7, fmt="%d")
    else:
        levels = np.arange(-30, 33, 3)
        filled = ax.contourf(x, y, values, levels=levels, cmap="coolwarm",
                             extend="both", transform=ccrs.PlateCarree())
        ax.contour(x, y, values, levels=levels, colors="#263445",
                   linewidths=.35, alpha=.55, transform=ccrs.PlateCarree())

    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=13, pad=12)
    fig.tight_layout()
    return fig


def make_spread_map(lat, lon, values, title, unit):
    fig = plt.figure(figsize=(10, 6.2))
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.75, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.35, edgecolor="#64748b")
    grid = ax.gridlines(draw_labels=True, linewidth=.35, color="#64748b",
                        alpha=.45, linestyle="--")
    grid.top_labels = False
    grid.right_labels = False
    x, y = np.meshgrid(lon, lat)
    upper = float(np.nanpercentile(values, 98))
    upper = max(upper, 0.01)
    levels = np.linspace(0, upper, 13)
    filled = ax.contourf(x, y, values, levels=levels, cmap="magma",
                         extend="max", transform=ccrs.PlateCarree())
    bar = fig.colorbar(filled, ax=ax, orientation="horizontal", pad=.08, shrink=.82)
    bar.set_label(unit)
    ax.set_title(title, fontsize=13, pad=12)
    fig.tight_layout()
    return fig


if st.button("ECMWF-Karten laden / aktualisieren", type="primary", use_container_width=True):
    st.cache_data.clear()

try:
    with st.spinner(f"Lade ECMWF IFS {run_time:02d} UTC · +{step} h · {resolution}° …"):
        data = load_fields(step, run_time, resolution)

    st.caption(
        f"Verfügbarer Modelllauf: {data['date']} · {data['time']:02d} UTC"
        f" | Prognose: +{step} h | Auflösung: {data['resolution']}° | ECMWF IFS"
    )
    tabs = st.tabs(["MSLP · Bodendruck", "Z500 · 500 hPa", "T850 · 850 hPa"])
    specs = [
        ("msl", "ECMWF IFS · MSLP", "hPa", "msl",
         "Mittlerer Meeresspiegeldruck. Isobarenabstand 4 hPa."),
        ("z500", "ECMWF IFS · Geopotential 500 hPa", "Geopotentialhöhe (gpm)",
         "z500", "Geopotentialhöhe auf 500 hPa."),
        ("t850", "ECMWF IFS · Temperatur 850 hPa", "°C", "t850",
         "Temperatur auf 850 hPa in °C."),
    ]
    for tab, (key, title, unit, kind, note) in zip(tabs, specs):
        with tab:
            fig = make_map(data["lat"], data["lon"], data[key],
                           f"{title} · +{step} h", unit, kind)
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption(note)
    st.success("ECMWF-Modellfelder erfolgreich geladen.")

    st.divider()
    st.subheader("ECMWF ENS · Ensemble-Analyse")
    st.write(
        "Die 50 perturbed members zeigen, wie stark sich die möglichen "
        "Großwetterlagen-Entwicklungen unterscheiden. Die Berechnung erfolgt "
        "auf Basis der originalen ECMWF-ENS-Daten."
    )
    ens_variable = st.selectbox("Ensemble-Parameter", ["MSLP", "Z500", "T850"])
    show_ensemble = st.toggle("Ensemble-Daten laden (50 Mitglieder)", value=False)

    if show_ensemble:
        with st.spinner(f"Lade 50 ECMWF-ENS-Mitglieder für {ens_variable} · +{step} h …"):
            ens = load_ensemble(data["date"], run_time, step, ens_variable)

        st.caption(
            f"ECMWF IFS ENS · {data['date']} · {run_time:02d} UTC · +{step} h "
            f"| {ens['members']} perturbed members · 0,25° Quelldaten"
        )
        ens_tabs = st.tabs(["Ensemble-Mittel", "Ensemble-Streuung"])
        kind_map = {"MSLP": "msl", "Z500": "z500", "T850": "t850"}
        unit_map = {"MSLP": "hPa", "Z500": "gpm", "T850": "°C"}
        labels = {"MSLP": "Mittlerer Meeresspiegeldruck",
                  "Z500": "Geopotentialhöhe 500 hPa",
                  "T850": "Temperatur 850 hPa"}
        with ens_tabs[0]:
            fig = make_map(
                ens["lat"], ens["lon"], ens["mean"],
                f"ECMWF ENS · {labels[ens_variable]} · Mittel +{step} h",
                unit_map[ens_variable], kind_map[ens_variable],
            )
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption("Arithmetisches Mittel der 50 perturbed members. Der deterministische Lauf ist nicht zusätzlich eingerechnet.")
        with ens_tabs[1]:
            fig = make_spread_map(
                ens["lat"], ens["lon"], ens["spread"],
                f"ECMWF ENS · Standardabweichung · +{step} h",
                unit_map[ens_variable],
            )
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption("Standardabweichung der 50 perturbed members. Größere Werte bedeuten stärkere Unterschiede zwischen den Ensemble-Lösungen.")

    st.divider()
    st.subheader("Zeitliche ENS-Entwicklung · MSLP und Z500")
    st.write(
        "Diese Analyse verfolgt, wie sich die mittlere lokale Ensemble-Streuung "
        "mit zunehmender Vorhersagedauer verändert. Verglichen werden das gesamte "
        "Analysegebiet, der Nordatlantik und Europa."
    )
    timeline_variable = st.selectbox(
        "Parameter für die zeitliche Analyse",
        ["Z500", "MSLP"],
        key="timeline_variable",
    )
    show_timeline = st.toggle(
        "Zeitliche Streuungsentwicklung berechnen",
        value=False,
        key="show_timeline",
    )
    if show_timeline:
        if run_time not in (0, 12):
            st.warning(
                "Die ECMWF-ENS-Zeitreihe ist hier auf die 00- und 12-UTC-Zyklen "
                "beschränkt. Bitte oben einen dieser Modellläufe auswählen."
            )
        else:
            st.caption(
                "Es werden sechs Vorhersagezeitpunkte (+24 bis +144 h) geladen. "
                "Jeder Zeitpunkt verwendet bis zu 50 originale ECMWF-ENS-Mitglieder."
            )
            with st.spinner(
                f"Berechne ENS-Streuung für {timeline_variable} von +24 bis +144 h … (Sammelabruf)"
            ):
                timeline = load_spread_timeseries(
                    data["date"], run_time, timeline_variable
                )
            fig = make_spread_timeseries_plot(timeline, timeline_variable)
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption(
                "Dargestellt ist je Region der räumliche Mittelwert der lokalen "
                "Standardabweichung aller Ensemble-Mitglieder. Das ist ein Maß "
                "für die typische lokale Streuung, nicht für die räumliche "
                "Verlagerung ganzer Wetterlagen."
            )

            st.divider()
            st.markdown("**Räumliche Verteilung der Ensemble-Streuung**")
            st.caption(
                "Die Karten zeigen, wo die Ensemble-Mitglieder auseinanderliegen. "
                "Die Daten für alle sechs Zeitpunkte sind bereits gemeinsam geladen; "
                "hier wird jeweils nur die ausgewählte Karte gezeichnet."
            )
            map_step = st.select_slider(
                "Kartenzeitpunkt",
                options=timeline["steps"],
                value=72,
                format_func=lambda hours: f"+{hours} h",
                key="timeline_map_step",
            )
            map_index = timeline["steps"].index(map_step)
            shared_vmax = max(
                float(np.nanpercentile(timeline["spread_fields"], 98)),
                0.01,
            )
            fig = make_fast_spread_map(
                timeline["lat"],
                timeline["lon"],
                timeline["spread_fields"][map_index],
                f"ECMWF ENS · {timeline_variable} · Streuung +{map_step} h",
                timeline["unit"],
                vmax=shared_vmax,
            )
            st.pyplot(fig, use_container_width=True, dpi=80)
            plt.close(fig)

            st.caption(
                f"Gemeinsame Farbskala für alle sechs Zeitpunkte: 0 bis "
                f"{shared_vmax:.2f} {timeline['unit']} (98. Perzentil über alle Karten)."
            )

    st.divider()
    st.subheader("Großwetterlagen-Cluster · ECMWF ENS")
    st.write(
        "Die 50 Ensemble-Mitglieder werden anhand ihrer kombinierten MSLP- und "
        "Z500-Muster in vier mathematische Gruppen eingeteilt. Für jede Gruppe "
        "zeigen wir den mittleren Bodendruck und das mittlere Geopotential."
    )
    st.caption(
        "Die Gruppen werden datengetrieben und neutral als Cluster 1–4 bezeichnet. "
        "Sie sind noch keine automatisch erkannten Blocking- oder Trog-Kategorien."
    )
    run_clusters = st.toggle(
        "ENS-Großwetterlagen gruppieren (50 Mitglieder)",
        value=False,
        key="run_pattern_clusters",
    )
    if run_clusters:
        if run_time not in (0, 12):
            st.warning("Die Clusteranalyse ist zunächst für die 00- und 12-UTC-Läufe verfügbar.")
        else:
            with st.spinner(
                f"Analysiere 50 ENS-Mitglieder für MSLP und Z500 bei +{step} h …"
            ):
                pattern_data = load_pattern_clusters(data["date"], run_time, step)
            st.caption(
                f"ECMWF ENS · {data['date']} · {run_time:02d} UTC · +{step} h "
                f"| {pattern_data['members']} Mitglieder · vier Cluster"
            )
            options = [
                f"Cluster {item['label']} · {item['count']} Mitglieder ({item['percent']:.0f}%)"
                for item in pattern_data["clusters"]
            ]
            selected_cluster = st.selectbox(
                "Szenario-Gruppe", options, key="selected_pattern_cluster"
            )
            selected_index = options.index(selected_cluster)
            cluster = pattern_data["clusters"][selected_index]
            c1, c2 = st.columns(2)
            c1.metric("Mitglieder in dieser Gruppe", f"{cluster['count']} / 50")
            c2.metric("Anteil am Ensemble", f"{cluster['percent']:.1f}%")
            cluster_tabs = st.tabs(["Z500 · Höhenmuster", "MSLP · Bodendruckmuster"])
            with cluster_tabs[0]:
                fig = make_cluster_map(
                    pattern_data["lat"], pattern_data["lon"], cluster["z500"],
                    f"ENS Cluster {cluster['label']} · Z500-Mittel · +{step} h",
                    "gpm", "z500",
                )
                st.pyplot(fig, use_container_width=True, dpi=85)
                plt.close(fig)
            with cluster_tabs[1]:
                fig = make_cluster_map(
                    pattern_data["lat"], pattern_data["lon"], cluster["msl"],
                    f"ENS Cluster {cluster['label']} · MSLP-Mittel · +{step} h",
                    "hPa", "msl",
                )
                st.pyplot(fig, use_container_width=True, dpi=85)
                plt.close(fig)
            z_values = cluster["z500"]
            st.caption(
                f"Z500-Wertebereich dieses Clusters: {np.nanmin(z_values):.0f} bis "
                f"{np.nanmax(z_values):.0f} gpm. Die Höhenkarte verwendet automatisch "
                "passende Konturintervalle. Die Cluster zeigen Ähnlichkeiten der "
                "großräumigen Druck- und Höhenmuster zum ausgewählten Vorhersagezeitpunkt. "
                "Die Mitgliedszahlen sind keine Wahrscheinlichkeiten für objektiv "
                "definierte Wetterlagentypen."
            )
except Exception as exc:
    st.error(
        "Die angeforderte ECMWF-Kombination aus Modelllauf und Vorhersageschritt "
        "konnte nicht geladen werden. Möglicherweise ist dieser Lauf noch nicht "
        "veröffentlicht oder der Schritt nicht verfügbar."
    )
    st.code(str(exc))
    st.info("Es gibt keinen Fallback auf Open-Meteo oder andere Wetterdaten-Aggregatoren.")

with st.expander("Datenquelle und Methode"):
    st.write(
        "Deterministische Quelle: ECMWF IFS, Stream oper, type fc. Ensemble-Quelle: "
        "ECMWF IFS ENS, Stream enfo, type ef, Mitglieder 1–50. Für ENS wird Z500 als "
        "Geopotentialhöhe gh (gpm) angefordert; MSLP wird von Pa in hPa und T850 von "
        "Kelvin in °C umgerechnet. Die Felder werden auf 0,5° ausgedünnt und auf "
        "Europa/Nordatlantik begrenzt. Ensemble-Streuung ist die Standardabweichung "
        "der 50 perturbed members; das operationelle deterministische Modell ist "
        "nicht Teil dieser Berechnung. Für alle sechs Streuungskarten wird eine gemeinsame "
        "Farbskala bis zum 98. Perzentil des gesamten Zeitraums verwendet. Die "
        "Clusteranalyse gruppiert ENS-Mitglieder anhand standardisierter MSLP- und "
        "Z500-Felder mit k-means (vier neutrale Cluster); die Musterkarten zeigen "
        "die jeweiligen Cluster-Mittel. Die zeitliche Streuungsanalyse berechnet "
        "für +24, +48, +72, +96, +120 und +144 Stunden den räumlichen Mittelwert "
        "der lokalen Standardabweichung für das Gesamtgebiet, den Nordatlantik "
        "und Europa (35–70°N)."
    )
    st.markdown(
        "[ECMWF Open Data – technische Dokumentation](https://confluence.ecmwf.int/pages/viewpage.action?pageId=738043119)"
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse · Datenquelle: ECMWF")
