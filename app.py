import streamlit as st

st.set_page_config(
    page_title="MeteoOST | Großwetterlagen",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
    .block-container {max-width: 1180px; padding-top: 1.4rem; padding-bottom: 3rem;}
    h1 {letter-spacing: -0.04em;}
    .intro {font-size: 1.05rem; color: #94a3b8;}
    div[data-testid="stMetric"] {
        background: rgba(148, 163, 184, 0.10);
        border: 1px solid rgba(148, 163, 184, 0.18);
        padding: 14px;
        border-radius: 12px;
    }
    a {text-decoration: none;}
    .model-card {
        border: 1px solid rgba(148, 163, 184, 0.25);
        border-radius: 14px;
        padding: 16px;
        margin-bottom: 12px;
    }
</style>
""", unsafe_allow_html=True)

st.title("🌍 MeteoOST")
st.markdown(
    '<p class="intro">Großwetterlagen verstehen. Entwicklungen vergleichen. Muster finden.</p>',
    unsafe_allow_html=True,
)
st.divider()

st.subheader("Unser Analysegebiet")
st.write("Europa und der Nordatlantik – mit Blick auf die großräumige atmosphärische Entwicklung.")

c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Schwerpunkt", "Europa")
with c2:
    st.metric("Hauptmodell", "ECMWF IFS")
with c3:
    st.metric("Vergleich", "GFS")

st.subheader("Unsere drei Analysegrößen")
a, b, c = st.columns(3)
with a:
    st.markdown("**MSLP**")
    st.caption("Bodendruck · Hochs, Tiefs und Druckverteilung")
with b:
    st.markdown("**Z500**")
    st.caption("Geopotential · Tröge, Rücken und Blocking")
with c:
    st.markdown("**T850**")
    st.caption("Temperatur · Luftmassen und Advektion")

st.divider()
st.subheader("Aktuelle Modelllage")
st.write(
    "ECMWF ist unser Leitmodell. GFS dient zum Gegencheck: "
    "Wir achten besonders auf Unterschiede bei Lage, Stärke und zeitlicher Entwicklung."
)

model = st.radio(
    "Modell auswählen",
    ["ECMWF IFS · Hauptmodell", "GFS · Vergleichsmodell"],
    horizontal=True,
    label_visibility="collapsed",
)
parameter = st.selectbox("Analysegröße", ["MSLP · Bodendruck", "Z500 · 500 hPa", "T850 · Temperatur 850 hPa"])
st.caption(
    "Die Modellkarten werden aktuell noch beim jeweiligen Anbieter geöffnet. "
    "Die direkte Einbindung eigener Karten aus den Modelldaten ist der nächste Entwicklungsschritt."
)

if model.startswith("ECMWF"):
    st.markdown("**ECMWF IFS – Modellkarten**")
    st.link_button("ECMWF Charts öffnen", "https://charts.ecmwf.int/")
    st.caption("Offizielle ECMWF-Karten und Vorhersageprodukte.")
else:
    st.markdown("**GFS – Modellkarten**")
    st.link_button("GFS Europa-Karten öffnen", "https://hebweather.net/europe/")
    st.caption("GFS-Karten für Europa mit auswählbaren Höhen- und Bodendruckprodukten.")

with st.expander("Weitere Kartenquellen"):
    st.markdown(
        "- [Wetterzentrale – Modellkarten](https://www.wetterzentrale.de/)\n"
        "- [ECMWF – Charts](https://charts.ecmwf.int/)\n"
        "- [GFS – Europa-Karten](https://hebweather.net/europe/)\n"
        "- [DWD – Open Data](https://opendata.dwd.de/)"
    )

st.info(
    "**Aktueller Entwicklungsstand:** MeteoOST verlinkt die Modellkarten der Anbieter. "
    "Eigene, flächige Karten und ein direkter Modellvergleich sind noch nicht integriert. "
    "Wir bauen diese Funktionen schrittweise auf und kennzeichnen Datenquelle und Modelllauf."
)

with st.expander("Projektidee und Arbeitsweise"):
    st.write(
        "MeteoOST untersucht großräumige Wetterlagen über Europa und dem Nordatlantik. "
        "Im Mittelpunkt stehen MSLP, Z500 und T850. Wir vergleichen ECMWF IFS und GFS, "
        "verfolgen die zeitliche Entwicklung und ergänzen später Ensemble- sowie historische "
        "Ähnlichkeitsanalysen. Ziel ist eine überprüfbare Verbesserung der Einschätzung "
        "großräumiger Entwicklungen – nicht eine lokale Wetter-App."
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse")
