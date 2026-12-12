# MeteoOST – New Generation: Modellformulierung

## Zweck und Status

Dieses Dokument legt das Gleichungssystem fest, das für den späteren eigenständigen Prognosekern vorgesehen ist. Der gegenwärtige Programmstand berechnet **Diagnostik aus einem ICON-Startzustand**, integriert aber noch keine Prognosegleichungen in der Zeit.

Es werden keine ICON-Prognosestunden als spätere MY-EPS-Zustände verwendet. Die Gleichungen unten sind die hydrostatischen primitiven Gleichungen in Druckkoordinaten, wie sie in der numerischen Wettervorhersage verwendet werden. Die konkrete numerische Diskretisierung muss vor Freigabe gegen Erhaltungssätze, Referenzfälle und historische Rücktests validiert werden.

## Konventionen

- Horizontale Koordinaten: lokale Ost-West-Richtung \(x\), Nord-Süd-Richtung \(y\).
- Vertikale Koordinate: Druck \(p\), nach unten zunehmend.
- Wind: \(u\) ostwärts, \(v\) nordwärts, jeweils m s⁻¹.
- Vertikalgeschwindigkeit in Druckkoordinaten: \(\omega = Dp/Dt\), Pa s⁻¹; positive Werte bedeuten Bewegung zu höherem Druck (Absinken).
- Temperatur \(T\): K.
- Spezifische Feuchte \(q_v\): kg kg⁻¹.
- Geopotential \(\Phi=gz\): m² s⁻².
- Luftdruck \(p\): Pa.
- Zeit \(t\): s.
- \(R_d=287.05\) J kg⁻¹ K⁻¹, \(c_p=1004\) J kg⁻¹ K⁻¹, \(g=9.80665\) m s⁻², \(\kappa=R_d/c_p\).
- Coriolisparameter \(f=2\Omega\sin\varphi\), \(\Omega=7.292115\times10^{-5}\) s⁻¹.

Alle Berechnungen müssen intern SI-Einheiten verwenden. hPa, °C, kt und gpdm sind ausschließlich Anzeigeeinheiten.

## Hydrostatic primitive equations

Die horizontale Impulsgleichung lautet:

\[
\frac{D u}{D t} - f v = -\frac{\partial \Phi}{\partial x} + F_u
\]

\[
\frac{D v}{D t} + f u = -\frac{\partial \Phi}{\partial y} + F_v
\]

mit

\[
\frac{D}{D t} =
\frac{\partial}{\partial t}
+u\frac{\partial}{\partial x}
+v\frac{\partial}{\partial y}
+\omega\frac{\partial}{\partial p}.
\]

Die hydrostatische Gleichung:

\[
\frac{\partial\Phi}{\partial p}=-\frac{R_d T_v}{p}.
\]

Die Kontinuitätsgleichung in Druckkoordinaten:

\[
\frac{\partial u}{\partial x}
+\frac{\partial v}{\partial y}
+\frac{\partial\omega}{\partial p}=0.
\]

Die thermodynamische Gleichung:

\[
\frac{D T}{D t}
-\frac{\kappa T}{p}\omega
=\frac{\dot Q}{c_p}.
\]

Der Wasserdampftransport:

\[
\frac{D q_v}{D t}=S_q,
\]

wobei \(S_q\) Verdunstung, Kondensation und andere physikalisch definierte Quellen/Senken zusammenfasst. Wolkenwasser, Eis, Regen und Schnee benötigen eigene prognostische oder diagnostische Variablen und eine validierte Mikrophysik; sie dürfen nicht aus einem willkürlichen Taupunkt-Offset erzeugt werden.

Die virtuelle Temperatur wird für die hydrostatische Beziehung verwendet:

\[
T_v=T(1+0.608q_v)
\]

als Näherung für kleine spezifische Feuchte. Bei der späteren Implementierung ist zu prüfen, ob eine genauere moist-air formulation erforderlich ist.

## Diagnostische Beziehungen, die bereits implementiert sind

### Potentielle Temperatur

\[
\theta=T\left(\frac{p_0}{p}\right)^{R_d/c_p}.
\]

### Hypsometrische Schichtdicke

\[
\Delta z=\frac{R_d\overline{T_v}}{g}
\ln\left(\frac{p_\mathrm{unten}}{p_\mathrm{oben}}\right),
\quad p_\mathrm{unten}>p_\mathrm{oben}.
\]

### Geostrophischer Wind

Außerhalb der Äquatorzone:

\[
u_g=-\frac{1}{f}\frac{\partial\Phi}{\partial y},
\qquad
v_g=\frac{1}{f}\frac{\partial\Phi}{\partial x}.
\]

Das ist eine Diagnose-Näherung, kein Ersatz für die prognostische Impulsgleichung.

### Sphärische Divergenz und relative Vorticity

Für Ostwind \(u\) und Nordwind \(v\):

\[
\nabla_h\cdot\mathbf{v}
=\frac{\partial u}{\partial x}
+\frac{\partial v}{\partial y}
-\frac{v\tan\varphi}{a},
\]

\[
\zeta
=\frac{\partial v}{\partial x}
-\frac{\partial u}{\partial y}
+\frac{u\tan\varphi}{a}.
\]

Die Gitterableitungen müssen tatsächliche Meterabstände verwenden. Ein Grad Längendifferenz ist nicht überall dieselbe Entfernung.

## Warum der eigene Prognoseintegrator noch nicht aktiv ist

Die obigen Gleichungen sind ein gekoppeltes System. Sie dürfen nicht unabhängig voneinander mit getrennten Korrekturfaktoren integriert werden. Vor Aktivierung des Prognosekerns sind mindestens erforderlich:

1. Ein konsistentes dreidimensionales Anfangsfeld auf gemeinsamen Modellniveaus.
2. Eine klar definierte vertikale Diskretisierung und Ober-/Unterrandbedingungen.
3. Horizontale Randbedingungen für das Nordamerika–Nordatlantik–Europa-Gebiet. Sie dürfen keine späteren ICON-Prognosestunden verwenden. Das gewählte Randverfahren muss aus dem Modellzustand selbst und mathematisch klar spezifizierten offenen Randbedingungen funktionieren.
4. Eine numerische Methode mit kontrollierter Stabilität, z. B. geeignete semi-implizite Zeitintegration, monotone Advektion und wohldefinierte Filter/Diffusion.
5. Tests der Masse, Energie, Feuchte, hydrostatischen Konsistenz und Zeitschrittstabilität.
6. Hindcasts mit verifizierten Anfangszeiten und unabhängigen Beobachtungen/Analysen.

Ein begrenztes Gebiet ohne zeitabhängige äußere Randbedingungen wird nach hinreichend langer Zeit durch Randfehler beeinflusst. Das muss im Prognoseprodukt transparent ausgewiesen werden; die Lösung darf nicht durch heimlich eingemischte ICON-Forecast-Leads ersetzt werden.

## Quellen

- DWD ICON Model Tutorial: https://www.dwd.de/EN/ourservices/nwp_icon_tutorial/nwp_icon_tutorial.html
- ICON Model documentation: https://docs.icon-model.org/
- DWD ICON Database Reference (GRIB Parameter, level types and units): https://www.dwd.de/SharedDocs/downloads/DE/modelldokumentationen/nwv/icon_d2/icon_d2_dbbeschr_aktuell.pdf?__blob=publicationFile
- ECMWF IFS documentation (dynamical core and governing equations): https://www.ecmwf.int/en/publications/ifs-documentation
