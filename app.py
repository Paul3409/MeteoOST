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
    st.markdown('<div class="version-tag">Test 3</div>', unsafe_allow_html=True)

st.markdown('<p class="intro">Großwetterlagen verstehen. Entwicklungen vergleichen. Muster finden.</p>', unsafe_allow_html=True)
st.caption("Europa & Nordatlantik · ECMWF IFS · Offizielle ECMWF Open Data")
st.divider()
st.subheader("Aktuelle ECMWF-Modelllage")
st.write("Eigene Karten aus originalen ECMWF-IFS-Daten für Europa und den Nordatlantik.")

control1, control2 = st.columns(2)
with control1:
    run_time = st.selectbox(
        "Modelllauf (UTC)",
        options=[0, 6, 12, 18],
        index=2,
        format_func=lambda hour: f"{hour:02d} UTC",
    )
with control2:
    if run_time in (0, 12):
        step_options = list(range(0, 145, 3)) + list(range(150, 361, 6))
        resolution = "0p25"
    else:
        step_options = list(range(0, 145, 3))
        resolution = "0p4"
    step = st.selectbox(
        "Vorhersage ab Modellstart",
        options=step_options,
        index=step_options.index(72),
        format_func=lambda hours: f"+{hours} Stunden",
    )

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
            date="latest",
            time=selected_run,
            stream="oper",
            type="fc",
            step=forecast_step,
            param="msl",
            levtype="sfc",
            target=str(files["msl"]),
        )
        run_date = run.datetime.strftime("%Y%m%d")
        run_time = run.datetime.hour
        common = dict(
            date=run_date,
            time=run_time,
            stream="oper",
            type="fc",
            step=forecast_step,
        )
        client.retrieve(**common, param="z", levtype="pl", levelist=500, target=str(files["z500"]))
        client.retrieve(**common, param="t", levtype="pl", levelist=850, target=str(files["t850"]))

        def extract(path, short_name, level=None):
            filters = {"shortName": short_name}
            if level is not None:
                filters.update({"typeOfLevel": "isobaricInhPa", "level": level})
            ds = cfgrib.open_dataset(
                str(path),
                backend_kwargs={"filter_by_keys": filters, "indexpath": ""},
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
                da = da.isel(
                    latitude=slice(None, None, 2),
                    longitude=slice(None, None, 2),
                )
                return da.latitude.values, da.longitude.values, da.values
            finally:
                ds.close()

        lat, lon, msl = extract(files["msl"], "msl")
        _, _, z500 = extract(files["z500"], "z", 500)
        _, _, t850 = extract(files["t850"], "t", 850)

        return {
            "date": run_date,
            "time": run_time,
            "step": forecast_step,
            "resolution": selected_resolution,
            "lat": lat,
            "lon": lon,
            "msl": msl / 100.0,
            "z500": z500 / 9.80665,
            "t850": t850 - 273.15,
        }


def make_map(lat, lon, values, title, unit, kind):
    fig = plt.figure(figsize=(10, 6.2))
    ax = fig.add_subplot(1, 1, 1, projection=ccrs.PlateCarree())
    ax.set_extent(AREA, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND, facecolor="#e8edf2", zorder=0)
    ax.add_feature(cfeature.OCEAN, facecolor="#f8fafc", zorder=0)
    ax.coastlines(resolution="110m", linewidth=.75, color="#263445")
    ax.add_feature(cfeature.BORDERS, linewidth=.35, edgecolor="#64748b")
    grid = ax.gridlines(
        draw_labels=True,
        linewidth=.35,
        color="#64748b",
        alpha=.45,
        linestyle="--",
    )
    grid.top_labels = False
    grid.right_labels = False
    x, y = np.meshgrid(lon, lat)

    if kind == "msl":
        lo = np.floor(np.nanmin(values) / 4) * 4
        hi = np.ceil(np.nanmax(values) / 4) * 4 + 4
        levels = np.arange(lo, hi, 4)
        filled = ax.contourf(
            x, y, values, levels=levels, cmap="coolwarm", alpha=.22,
            extend="both", transform=ccrs.PlateCarree(),
        )
        lines = ax.contour(
            x, y, values, levels=levels, colors="#172b4d", linewidths=.9,
            transform=ccrs.PlateCarree(),
        )
        ax.clabel(lines, inline=True, fontsize=8, fmt="%d")
    elif kind == "z500":
        levels = np.arange(4800, 6001, 60)
        filled = ax.contourf(
            x, y, values, levels=levels, cmap="Spectral_r", extend="both",
            transform=ccrs.PlateCarree(),
        )
        lines = ax.contour(
            x, y, values, levels=levels, colors="#263445", linewidths=.55,
            transform=ccrs.PlateCarree(),
        )
        ax.clabel(lines, inline=True, fontsize=7, fmt="%d")
    else:
        levels = np.arange(-30, 33, 3)
        filled = ax.contourf(
            x, y, values, levels=levels, cmap="coolwarm", extend="both",
            transform=ccrs.PlateCarree(),
        )
        ax.contour(
            x, y, values, levels=levels, colors="#263445", linewidths=.35,
            alpha=.55, transform=ccrs.PlateCarree(),
        )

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
        ("msl", "ECMWF IFS · MSLP", "hPa", "msl", "Mittlerer Meeresspiegeldruck. Isobarenabstand 4 hPa."),
        ("z500", "ECMWF IFS · Geopotential 500 hPa", "Geopotentialhöhe (gpm)", "z500", "Geopotentialhöhe auf 500 hPa."),
        ("t850", "ECMWF IFS · Temperatur 850 hPa", "°C", "t850", "Temperatur auf 850 hPa in °C."),
    ]
    for tab, (key, title, unit, kind, note) in zip(tabs, specs):
        with tab:
            fig = make_map(
                data["lat"], data["lon"], data[key],
                f"{title} · +{step} h", unit, kind,
            )
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
            st.caption(note)
    st.success("ECMWF-Modellfelder erfolgreich geladen.")
except Exception as exc:
    st.error(
        "Der gewählte ECMWF-Modelllauf oder Vorhersageschritt ist möglicherweise "
        "noch nicht veröffentlicht oder nicht im Open-Data-Ausschnitt verfügbar."
    )
    st.code(str(exc))
    st.info(
        "Bitte einen anderen Modelllauf oder Vorhersageschritt probieren. "
        "Es gibt keinen Fallback auf Open-Meteo oder andere Wetterdaten-Aggregatoren."
    )

with st.expander("Datenquelle und Methode"):
    st.write(
        "Quelle: ECMWF Open Data, IFS, Stream oper. Die 00- und 12-UTC-Läufe werden "
        "mit 0,25° angefragt; für 06 und 18 UTC wird 0,4° verwendet. MSLP (sfc), "
        "Geopotential (500 hPa) und Temperatur (850 hPa) werden als GRIB2 geladen. "
        "Die Darstellung wird auf 0,5° ausgedünnt und auf Europa/Nordatlantik begrenzt. "
        "Umrechnungen: MSLP Pa → hPa, Geopotential m²/s² → geopotentielle Meter, "
        "Temperatur K → °C. Die Verfügbarkeit einzelner Schritte hängt vom "
        "veröffentlichten ECMWF-Lauf ab."
    )
    st.markdown(
        "[ECMWF Open Data – technische Dokumentation]"
        "(https://confluence.ecmwf.int/spaces/DAC/pages/272310539/ECMWF+open+data+real-time+forecasts+from+IFS+and+AIFS)"
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse · Datenquelle: ECMWF")
