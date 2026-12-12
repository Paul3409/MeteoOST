from __future__ import annotations

import inspect
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from meteoost import __version__
from meteoost.data.dwd_icon import DWDDataError, InitialState, load_latest_icon_initial_state
from meteoost.physics.dynamics import (
    geostrophic_wind, horizontal_divergence, relative_vorticity, native_to_regular_grid,
)
from meteoost.physics.thermodynamics import (
    G, hypsometric_thickness, kelvin_to_celsius, pascal_to_hpa,
    potential_temperature, specific_humidity_from_relative_humidity, virtual_temperature,
)

st.set_page_config(page_title="MeteoOST – New Generation", page_icon="🌍", layout="wide")
st.markdown("""
<style>
:root { color-scheme: dark; }
.stApp { background: #08111f; color: #e8eef7; }
.block-container { max-width: 1500px; padding-top: 1.4rem; }
[data-testid="stMetric"] { background: #101d30; border: 1px solid #26364d; padding: 14px; border-radius: 12px; }
[data-testid="stTabs"] button { font-weight: 600; }
.muted { color: #94a3b8; }
</style>
""", unsafe_allow_html=True)

st.title("🌍 MeteoOST – New Generation")
st.caption("Europa · Nordatlantik · Nordamerika | Direkte DWD-ICON-Startwerte | Forschungsaufbau")

with st.sidebar:
    st.header("Dateninitialisierung")
    st.write("**Quelle:** DWD ICON Global")
    st.write("**Zeitstufe:** ausschließlich PT000H00M")
    st.write("**Datengebiet:** globales ICON-Gitter")
    load_clicked = st.button("Aktuelle ICON-Startwerte laden", type="primary", use_container_width=True)
    st.divider()
    st.caption("Keine Ersatzdaten. Verfügbarkeitsprüfung parallel; maximal drei Modellzyklen; GRIB-Decodierung mit begrenzter Parallelität.")

if "initial_state" not in st.session_state:
    st.session_state.initial_state = None
if load_clicked:
    st.session_state.initial_state = None
    progress = st.progress(0, text="Initialisiere DWD-Import …")
    status = st.empty()
    def update_progress(message, fraction):
        status.caption(message)
        progress.progress(min(1.0, max(0.0, fraction)), text=message)
    try:
        with st.spinner("DWD-Startdaten werden geprüft und geladen …"):
            # Keep compatibility with environments that still have an older
            # installed meteoost package without progress_callback.
            loader_parameters = inspect.signature(load_latest_icon_initial_state).parameters
            if "progress_callback" in loader_parameters:
                st.session_state.initial_state = load_latest_icon_initial_state(progress_callback=update_progress)
            else:
                update_progress("Lade ICON-Startwerte … (Fortschrittsanzeige nicht verfügbar)", 0.05)
                st.session_state.initial_state = load_latest_icon_initial_state()
        progress.progress(1.0, text="Import abgeschlossen")
        status.empty()
    except DWDDataError as exc:
        progress.empty()
        st.error(str(exc))
    except Exception as exc:
        progress.empty()
        st.error(f"Unerwarteter Importfehler: {exc}")

state: InitialState | None = st.session_state.initial_state
if state is None:
    st.info("Noch keine Modelldaten geladen. Starte links den Import der aktuellen ICON-Startwerte.")
    st.subheader("Was bereits vorgesehen ist")
    c1, c2, c3 = st.columns(3)
    c1.metric("Datenquelle", "DWD ICON Global")
    c2.metric("ICON-Forecast-Step", "000 h")
    c3.metric("MY-EPS-Prognose", "Noch nicht aktiv")
    st.warning("Der eigene Prognoseintegrator wird erst freigeschaltet, wenn Gleichungssystem, Randbedingungen, numerische Stabilität und historische Rücktests validiert sind. Es werden daher noch keine künstlichen Ensemblekurven angezeigt.")
    st.stop()

st.success(f"Konsistenter ICON-Startzustand geladen: {state.reference_time:%Y-%m-%d %H:%M} UTC · Forecast Step 0")
if state.missing_optional:
    st.warning(
        "Diese ICON-Oberflächenfelder waren für genau diesen Modelllauf nicht verfügbar "
        "und wurden nicht ersetzt: " + ", ".join(state.missing_optional)
    )
metric_cols = st.columns(4)
metric_cols[0].metric("Modelllauf", state.reference_time.strftime("%d.%m.%Y %H UTC"))
metric_cols[1].metric("Importierte Felder", len(state.fields))
metric_cols[2].metric("Vertikale Druckflächen", "10")
metric_cols[3].metric("Prognosestunden übernommen", "0")


def _nearest_value(field, latitude=51.4345, longitude=13.2218):
    dlat = field.latitude - latitude
    dlon = (field.longitude - longitude + 180) % 360 - 180
    distance = dlat * dlat + (dlon * np.cos(np.deg2rad(latitude))) ** 2
    idx = np.nanargmin(distance)
    return float(field.values[idx])


def _map(field, title: str, unit: str, transform=None):
    values = field.values if transform is None else transform(field.values)
    valid_idx = np.flatnonzero(np.isfinite(values) & np.isfinite(field.latitude) & np.isfinite(field.longitude))
    if valid_idx.size > 18000:
        valid_idx = valid_idx[np.linspace(0, valid_idx.size - 1, 18000, dtype=int)]
    fig = go.Figure(go.Scattergeo(
        lon=field.longitude[valid_idx], lat=field.latitude[valid_idx],
        mode="markers", marker={"size": 3, "color": values[valid_idx], "colorscale": "RdBu_r",
        "colorbar": {"title": unit}, "showscale": True},
        hovertemplate="%{lat:.2f}°N, %{lon:.2f}°E<br>%{marker.color:.2f} " + unit + "<extra></extra>",
    ))
    fig.update_geos(
        projection_type="natural earth", showland=True, landcolor="#16263a",
        showocean=True, oceancolor="#091827", showcountries=True,
        countrycolor="#53657c", showcoastlines=True, coastlinecolor="#70849b",
        lataxis_range=[5, 88], lonaxis_range=[-130, 50], bgcolor="#08111f",
    )
    fig.update_layout(title=title, paper_bgcolor="#08111f", plot_bgcolor="#08111f",
                      font_color="#e8eef7", height=560, margin={"l": 5, "r": 5, "t": 50, "b": 5})
    return fig


tabs = st.tabs(["Nordamerika · Atlantik · Europa", "Vertikalstruktur", "Diagnostik", "Ensemble-Konzept", "Datenprüfung"])
with tabs[0]:
    st.subheader("ICON-Startfelder")
    specs = [
        ("MSLP", "Mittlerer Meeresspiegeldruck", "hPa", lambda x: pascal_to_hpa(x)),
        ("T_850hPa", "Temperatur 850 hPa", "°C", lambda x: kelvin_to_celsius(x)),
        ("FI_500hPa", "Geopotential 500 hPa", "gpm", lambda x: x / G),
        ("U_850hPa", "U-Wind 850 hPa · West/Ost", "m/s", None),
        ("V_850hPa", "V-Wind 850 hPa · Süd/Nord", "m/s", None),
    ]
    optional_specs = [
        ("CLOUD_TOTAL", "Gesamtbewölkung", "%", None),
        ("T2M", "2-m-Temperatur", "°C", lambda x: kelvin_to_celsius(x)),
        ("U10", "U-Wind 10 m · West/Ost", "m/s", None),
        ("V10", "V-Wind 10 m · Süd/Nord", "m/s", None),
    ]
    specs.extend(item for item in optional_specs if item[0] in state.fields)
    for row in range(0, len(specs), 2):
        cols = st.columns(2)
        for col, spec in zip(cols, specs[row:row+2]):
            key, label, unit, transform = spec
            with col:
                field = state.fields[key]
                st.plotly_chart(_map(field, label, unit, transform), use_container_width=True)
                raw = _nearest_value(field)
                display = float(transform(np.array(raw))) if transform else raw
                st.caption(f"Mühlberg/Elbe (nächster ICON-Gitterpunkt): {display:.1f} {unit} · Roh-Einheit: {field.units}")

with tabs[1]:
    st.subheader("Atmosphärische Startprofile")
    levels = sorted((1000, 925, 850, 700, 600, 500, 400, 300, 250, 200), reverse=True)
    rows = []
    for level in levels:
        t = state.fields[f"T_{level}hPa"]
        rh = state.fields[f"RH_{level}hPa"]
        u = state.fields[f"U_{level}hPa"]
        v = state.fields[f"V_{level}hPa"]
        row = {
            "Druckfläche": f"{level} hPa",
            "Temperatur": kelvin_to_celsius(_nearest_value(t)),
            "Relative Feuchte": _nearest_value(rh),
            "U-Wind": _nearest_value(u),
            "V-Wind": _nearest_value(v),
        }
        rows.append(row)
    st.dataframe(rows, use_container_width=True, hide_index=True)
    st.caption("Profil am jeweils nächsten nativen ICON-Gitterpunkt zu Mühlberg/Elbe. Es wird nicht zwischen Modellzeitpunkten interpoliert.")

with tabs[2]:
    st.subheader("Meteorologische Diagnostik aus Startfeldern")
    z500 = state.fields["FI_500hPa"]
    lat_grid, lon_grid, phi_grid = native_to_regular_grid(
        z500.values, z500.latitude, z500.longitude
    )
    u850 = state.fields["U_850hPa"]
    v850 = state.fields["V_850hPa"]
    _, _, u850_grid = native_to_regular_grid(u850.values, u850.latitude, u850.longitude)
    _, _, v850_grid = native_to_regular_grid(v850.values, v850.latitude, v850.longitude)
    u_g, v_g = geostrophic_wind(phi_grid, lat_grid, lon_grid)
    div850 = horizontal_divergence(u850_grid, v850_grid, lat_grid, lon_grid)
    vort850 = relative_vorticity(u850_grid, v850_grid, lat_grid, lon_grid)
    c1, c2, c3 = st.columns(3)
    c1.metric("Geostrophischer Wind 500 hPa", f"{np.nanmedian(np.hypot(u_g, v_g)):.1f} m/s", help="Diagnose aus ∇Φ und Corioliskraft; nahe Äquator ausgeblendet.")
    c2.metric("Median Divergenz 850 hPa", f"{np.nanmedian(div850):.2e} s⁻¹")
    c3.metric("Median rel. Vorticity 850 hPa", f"{np.nanmedian(vort850):.2e} s⁻¹")
    # Remap each source field to the same diagnostic grid before combining it.
    t850_field = state.fields["T_850hPa"]
    rh850_field = state.fields["RH_850hPa"]
    t500_field = state.fields["T_500hPa"]
    rh500_field = state.fields["RH_500hPa"]
    thermo_lat, thermo_lon, t850_grid = native_to_regular_grid(
        t850_field.values, t850_field.latitude, t850_field.longitude
    )
    _, _, rh850_grid = native_to_regular_grid(
        rh850_field.values, rh850_field.latitude, rh850_field.longitude
    )
    _, _, t500_grid = native_to_regular_grid(
        t500_field.values, t500_field.latitude, t500_field.longitude
    )
    _, _, rh500_grid = native_to_regular_grid(
        rh500_field.values, rh500_field.latitude, rh500_field.longitude
    )
    theta850 = potential_temperature(t850_grid, 85000.0)
    st.metric("Median potentielle Temperatur 850 hPa", f"{np.nanmedian(theta850):.1f} K")
    # DWD ICON RELHUM is RH with respect to water; use the same saturation
    # convention at both pressure levels.
    q850 = specific_humidity_from_relative_humidity(t850_grid, rh850_grid, 85000.0)
    q500 = specific_humidity_from_relative_humidity(t500_grid, rh500_grid, 50000.0)
    tv850 = virtual_temperature(t850_grid, q850)
    tv500 = virtual_temperature(t500_grid, q500)
    tvmean = 0.5 * (tv850 + tv500)
    dz = hypsometric_thickness(tvmean, 85000.0, 50000.0)
    z500_height = z500.values / G
    st.caption("Dynamische Diagnosegrößen werden für diese Anzeige von den nativen ICON-Punkten auf ein 1°-Breiten-/Längengradgitter remappt; die Remappung ist keine zusätzliche Datenquelle.")
    st.caption(f"Median 850–500-hPa hypsometrische Schichtdicke: {np.nanmedian(dz):.0f} m. ICON-FI/g auf 500 hPa: Median {np.nanmedian(z500_height):.0f} gpm. Der Vergleich dient der Plausibilitätsdiagnostik, nicht einer Modellkorrektur.")

with tabs[3]:
    st.subheader("Ensemble – bewusst noch nicht aktiviert")
    st.write("Die vier späteren Ensemble-Hauptgrößen sind festgelegt:")
    st.markdown("- **MSLP** – mittlerer Meeresspiegeldruck\n- **Z500** – Geopotentialhöhe 500 hPa\n- **T850** – Temperatur 850 hPa\n- **T2m** – 2-m-Temperatur")
    st.warning("Noch keine Plumes sichtbar: Es existiert noch kein eigener, validierter Prognoseintegrator. Es werden weder zufällige Streuungen erzeugt noch ICON-Prognosestunden als MY-EPS-Mitglieder ausgegeben.")

with tabs[4]:
    st.subheader("Datenherkunft und Qualitätskontrolle")
    st.write({
        "Quelle": state.source,
        "Modell": "ICON Global",
        "Referenzzeit UTC": state.reference_time.isoformat(),
        "Forecast Step": state.forecast_step,
        "Anzahl Felder": len(state.fields),
        "Rasterpunkte MSLP": int(state.fields["MSLP"].values.size),
        "Verwendete spätere ICON-Leads": 0,
        "Nicht verfügbare optionale Felder": list(state.missing_optional),
    })
    st.dataframe([
        {"Feld": key, "Einheit": field.units, "Druckfläche": field.level_hpa or "—",
         "Gültige Rasterpunkte": int(np.isfinite(field.values).sum()),
         "Fehlende Rasterpunkte": int(np.isnan(field.values).sum())}
        for key, field in state.fields.items()
    ], use_container_width=True, hide_index=True)
    st.caption("DWD ICON Open Data: https://opendata.dwd.de/weather/nwp/v1/m/icon/ · Alle importierten GRIB-Nachrichten wurden auf Referenzzeit und Forecast Step 0 geprüft.")

st.divider()
st.caption(f"MeteoOST – New Generation {__version__} · Startzustandsdiagnostik, noch keine operationelle Vorhersage.")
