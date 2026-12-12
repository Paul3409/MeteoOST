# MeteoOST – New Generation

Neuaufbau von MeteoOST als Python-/Streamlit-Anwendung. Der aktuelle Stand ist ein **direkter ICON-Startzustandsimport mit meteorologischen Diagnostiken**. Ein eigener Prognoseintegrator ist bewusst noch nicht aktiviert.

## Verbindliche Datenregeln

- Quelle ausschließlich: DWD Open Data, ICON Global.
- Importiert wird ausschließlich der Modell-Startschritt `PT000H00M`.
- Jedes GRIB-Feld wird anhand seiner Metadaten auf dieselbe Referenzzeit und Forecast Step 0 geprüft.
- Spätere ICON-Prognosestunden werden weder geladen noch als MY-EPS-Prognose ausgegeben.
- Es gibt keine synthetischen Ersatzfelder und keinen Drittanbieter-API-Fallback.
- Fehlende optionale Felder werden als fehlend angezeigt. Felder verschiedener Modellläufe werden niemals miteinander vermischt.
- ICON Global wird als Startquelle verwendet, weil das geplante Rechengebiet Nordamerika, den Nordatlantik und Europa umfasst. Der Import lädt DWD-Felder und schneidet sie nach dem Decodieren auf das Projektgebiet zu; er behauptet keinen DWD-Regional-Cutout.

Der Datensatz wird als **Modell-Startzustand** bezeichnet. Damit wird nicht behauptet, dass jedes einzelne Feld ein separat veröffentlichtes assimilatives Analyseprodukt ist.

## Importierte Felder

Pflichtbasis:
- MSLP
- Temperatur, U-Wind, V-Wind und relative Feuchte auf 1000, 925, 850, 700, 600, 500, 400, 300, 250 und 200 hPa
- Geopotential FI auf 500 hPa

Optionale Felder, sofern DWD sie für exakt denselben Modellstart bereitstellt:
- Gesamtbewölkung
- T2m
- U10m und V10m

Optionale Felder werden nicht aus älteren Läufen ergänzt. Vertikalgeschwindigkeit (OMEGA) wird in diesem Import nicht angefordert, da sie nicht Teil der hier verifizierten DWD-Open-Data-Parameterstruktur ist.

## Funktionen dieses Entwicklungsstands

- Findet den jüngsten vollständigen gemeinsamen ICON-Global-Startdatensatz.
- Prüft Modelllauf, Gültigkeitszeit, Startschritt, Druckfläche, GRIB-Parameterkennung, Einheiten und grobe physikalische Wertebereiche.
- Behält die nativen Koordinaten jedes Feldes. Unterschiedliche offizielle ICON-Gitter werden nicht fälschlich als identisch angenommen.
- Zeigt echte importierte Felder, Vertikalprofile und Datenherkunft.
- Berechnet Diagnosegrößen aus den Startfeldern: potentielle Temperatur, virtuelle Temperatur, hypsometrische Schichtdicke, geostrophischer Wind, horizontale Divergenz und relative Vorticity.
- Remapping auf ein gemeinsames 1°-Diagnosegitter erfolgt ausschließlich für die Anzeige und die feldübergreifende Diagnose. Es erzeugt keine neue Wetterinformation und keine Zeitentwicklung.

## Noch nicht enthalten

Es gibt noch keinen eigenen zeitlichen Prognoseintegrator und noch kein Ensemble. Die vier späteren Ensemble-Hauptgrößen sind festgelegt: **MSLP, Z500, T850 und T2m**. Es werden derzeit keine künstlichen Plumes oder ICON-Forecast-Leads als MY-EPS-Ergebnis angezeigt.

Der nächste wissenschaftliche Schritt ist ein hydrostatischer Primitive-Equation-Modellkern mit dokumentierten Randbedingungen, Erhaltungsprüfungen, stabiler Zeitschrittsteuerung und historischen Rücktests. Erst nach bestandenen Tests wird eine eigene Prognosefunktion aktiviert.

## Lokal starten

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Für die GRIB2-Decodierung wird ecCodes benötigt. Je nach Betriebssystem muss zusätzlich die Systembibliothek von ecCodes installiert sein.

## Tests

```bash
pytest -q
```

Die Tests prüfen Einheiten, Gleichungen, Vorzeichen, Metrik des geografischen Gitters, DWD-Pfadaufbau und die harte Zurückweisung von Vorhersageschritten ungleich null. **27 Tests bestanden** im lokalen Testlauf. Das ist keine Live-GRIB-Verifikation und kein Nachweis der Prognosegüte.

## Offizielle Referenzen

- DWD Open Data ICON: <https://opendata.dwd.de/weather/nwp/v1/m/icon/>
- DWD ICON Model Tutorial: <https://www.dwd.de/EN/ourservices/nwp_icon_tutorial/nwp_icon_tutorial.html>
- ICON Modellbeschreibung und Gleichungssystem: <https://docs.icon-model.org/>
- DWD ICON Datenbankreferenz: <https://www.dwd.de/SharedDocs/downloads/DE/modelldokumentationen/nwv/icon_d2/icon_d2_dbbeschr_aktuell.pdf?__blob=publicationFile>

Alle Rohfelder behalten ihre Einheit, Referenzzeit und Forecast-Step-Kennzeichnung. Umrechnungen geschehen nur an klar ausgewiesenen Stellen.
