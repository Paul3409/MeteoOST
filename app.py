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
    st.metric("Datenbasis", "ECMWF Open Data")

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
st.subheader("Datenbasis: offizielles ECMWF")
st.write(
    "Wir beziehen die Modelldaten direkt aus dem offiziellen ECMWF-Open-Data-Angebot. "
    "Keine Open-Meteo-API und kein zwischengeschalteter Wetterdaten-Aggregator."
)
st.link_button("ECMWF Open Data öffnen", "https://www.ecmwf.int/en/forecasts/datasets/open-data")
st.link_button(
    "Technische Dokumentation: Datenabruf und GRIB2",
    "https://confluence.ecmwf.int/display/DAC/ECMWF+open+data%3A+real-time+forecasts+from+IFS+and+AIFS",
)

st.subheader("Aktuelle Modelllage")
st.write(
    "ECMWF IFS ist unser Ausgangspunkt. Zunächst konzentrieren wir uns auf "
    "MSLP, Z500 und T850. Ensemble-Daten und ein Vergleich mit weiteren Modellen "
    "kommen anschließend hinzu."
)

st.info(
    "**Aktueller Entwicklungsstand:** Die Seite zeigt noch keine selbst gerenderten "
    "ECMWF-Karten. Im nächsten Schritt binden wir die offiziellen GRIB2-Dateien ein, "
    "lesen die benötigten Felder aus und erzeugen daraus eigene Karten für Europa "
    "und den Nordatlantik."
)

with st.expander("Wichtige Hinweise zu den offenen ECMWF-Daten"):
    st.write(
        "ECMWF stellt einen Teil der Echtzeit-Prognosedaten von IFS und AIFS kostenlos "
        "als Open Data bereit. Die Daten liegen im GRIB2-Format vor. Das Open-Data-Angebot "
        "ist ein begrenzter Datenausschnitt und kein vollständiges Archiv: Es umfasst nur "
        "die jüngsten Modellläufe. ECMWF begrenzt außerdem die gleichzeitigen Zugriffe "
        "zum Schutz des Betriebs. Für einen zuverlässigen Abruf prüfen wir deshalb auch "
        "die von ECMWF dokumentierten Cloud-Spiegel."
    )

with st.expander("Projektidee und Arbeitsweise"):
    st.write(
        "MeteoOST untersucht großräumige Wetterlagen über Europa und dem Nordatlantik. "
        "Im Mittelpunkt stehen MSLP, Z500 und T850. Wir verfolgen die zeitliche Entwicklung "
        "der Felder, vergleichen später Modellläufe und Ensembles und prüfen historische "
        "Ähnlichkeiten mit unabhängigen Daten."
    )

st.caption("MeteoOST · Experimentelle Großwetterlagenanalyse · Datenquelle: ECMWF")
