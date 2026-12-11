import streamlit as st

st.set_page_config(
    page_title="MeteoOST | Großwetterlagen",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
    .block-container {max-width: 1180px; padding-top: 1.5rem; padding-bottom: 3rem;}
    h1 {letter-spacing: -0.04em;}
    .intro {font-size: 1.05rem; color: #64748b;}
    div[data-testid="stMetric"] {background: #f1f5f9; padding: 14px; border-radius: 12px;}
    a {text-decoration: none;}
</style>
""", unsafe_allow_html=True)

st.title("🌍 MeteoOST")
st.markdown('<p class="intro">Großwetterlagen verstehen. Entwicklungen vergleichen. Muster finden.</p>', unsafe_allow_html=True)
st.divider()

st.subheader("Unser Analysegebiet")
st.write("Europa und der Nordatlantik – mit Blick auf die großräumige atmosphärische Entwicklung.")

c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Schwerpunkt", "Europa")
with c2:
    st.metric("Zeitskala", "Großwetterlagen")
with c3:
    st.metric("Rasterziel", "ca. 50–200 km")

st.subheader("Meteorologische Größen")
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
st.subheader("Modellkarten öffnen")
st.write("Bis die direkte Datenverarbeitung integriert ist, nutzen wir diese etablierten Kartenportale als Arbeitsgrundlage.")

st.markdown("""
- [Wetterzentrale – Modellkarten](https://www.wetterzentrale.de/)
- [ECMWF – Charts](https://charts.ecmwf.int/)
- [DWD – Open Data](https://opendata.dwd.de/)
""")

st.info(
    "**MeteoOST befindet sich im Aufbau.** "
    "Die nächste Entwicklungsstufe ist die direkte Einbindung von Modell- und Ensemble-Daten "
    "für MSLP, Z500 und T850. Diese Seite erstellt aktuell noch keine eigenen Vorhersagen."
)

with st.expander("Projektidee und Arbeitsweise"):
    st.write(
        "MeteoOST untersucht großräumige Wetterlagen über Europa und dem Nordatlantik. "
        "Wir vergleichen Modellläufe und Ensembles, verfolgen die zeitliche Entwicklung "
        "von MSLP, Z500 und T850 und prüfen später, ob historische Ähnlichkeiten einen "
        "messbaren zusätzlichen Vorhersagewert liefern."
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse")
