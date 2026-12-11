# Wende-Radar

Stand: 11.12.2026. Entscheidung des Nutzers: **erst messen, dann bauen**, und zwar für **alle** Titel, nicht nur für Zykliker. Das Ergebnis wird eine eigene Liste „Wende“. Der Radar ist eine Beobachtungsliste, kein Kaufsignal, und hat keinen Einfluss auf den Score. Über eine spätere Score-Wirkung wird erst nach der Messung entschieden.

## Anlass

Micron stieg Anfang 2026 stark. Unser Werkzeug konnte das nicht erkennen. Bei Zyklikern und Wendefällen ist die Bewertung im Tal hoch (hohes oder negatives KGV, schwache Margen) und am Gipfel niedrig. Der Value-Score belohnt das Billige und ist damit für den Einstieg blind. Die Zyklusmitte (`zyklus_mitte_v1`) korrigiert nur den Gipfel.

## Schritt 1: Daten (`wende_daten_v1`)

`risk_precompute/wende_daten.py`, Workflow `wende-daten.yml` (nur manuell). Je Titel aus ROIC v3:

| Reihe | Umfang | Felder |
|---|---|---|
| Quartals-GuV | bis zu 24 Quartale, neuestes zuerst | Periodenende, Geschäftsjahr/-quartal, Währung, Umsatz, Bruttogewinn, operatives Ergebnis, EBITDA, Nettogewinn, EPS, verwässerte Aktien; Veröffentlichungsdatum, falls ROIC es liefert |
| Wochenkurse | rund 6 Jahre | letzter `adj_close` je ISO-Woche |

Prüfungen:
- Identität aus dem Universum (`inputIdentity`), nur Titel mit geprüfter Identität in `cf_risk_coverage.json`.
- Verworfen werden fremdes Symbol, umgerechnete Währung (`fx_applied`), Jahreszeilen und Zeilen ohne Periodenende.
- Widersprüchliche Zeilen zu einer Periode oder ein Währungswechsel in der Reihe führen zu einem Fehler.
- Fehlende Werte bleiben offen, nie 0.
- Je Titel wird die `sha256` der Rohantworten gespeichert.
- Erneuerung nach 30 Tagen. Fehler bekommen eine Abkühlzeit; bei 401/402/403/429 bricht der Lauf ab.
- Ablage in `daten/wende/wende_daten.json.gz` (deterministisch komprimiert).
- Aufwand: 3 bis 4 ROIC-Abrufe je Titel, rund 4.500 insgesamt, etwa 0,3 s Abstand. Voraussichtlich ein Lauf mit 55 Minuten Budget, sonst setzt der nächste fort.

Tests: `test_wende_daten.py` (6 Fälle: Identität, fremdes Symbol, fx, Konflikt, Währungswechsel, keine Null, Wochenbildung, Erneuerung, Identitätswechsel, ungültige ISIN, Duplikat, veraltete Abdeckung, Abkühlung, Abbruch bei 429, deterministische Ablage).

## Schritt 2: Messplan (vor Sicht der Daten festgelegt)

Damit die Regeln nicht an die Ergebnisse angepasst werden, stehen Signale, Zielgröße und Aufteilung hier **vor** dem ersten Datenabruf.

**Zeitpunkt der Kenntnis.** ROIC liefert kein Veröffentlichungsdatum. Ein Quartal gilt erst **60 Tage nach Periodenende** als bekannt. Gegenprobe mit 90 Tagen; ändert sich das Ergebnis deutlich, gilt der vorsichtigere Wert. Liefert ROIC doch ein Datum, wird es verwendet.

**Signale je Titel und Stichtag** (Stichtage: jedes Quartalsende, Kurse zum Freitag davor):

| Kürzel | Signal | Regel |
|---|---|---|
| M | Marge dreht | EBITDA-Marge der letzten vier Quartale (TTM) steigt zweimal in Folge, nachdem sie zuvor gefallen war |
| T | Marge im Tal | TTM-EBITDA-Marge unter dem Mittel der verfügbaren Quartale (mindestens 12) |
| U | Umsatz beschleunigt | Wachstum gegenüber dem Vorjahresquartal zweimal in Folge höher als im Quartal davor, zuletzt über 0 |
| G | Gewinn dreht | TTM-EPS steigt zweimal in Folge nach vorherigem Rückgang |
| K | Kurs stark | Kurs über dem 40-Wochen-Schnitt und 26-Wochen-Rendite über dem Median des Universums |
| B | Branche dreht | mindestens 50 % der Titel derselben Branche (mindestens 4) zeigen M |

Gemessen werden die Einzelsignale und vorab festgelegte Kombinationen: M+U, M+T, M+U+K, M+U+B, M+T+U+K.

**Zielgröße.** Rendite der folgenden 26 und 52 Wochen gegenüber dem Median des Universums zum selben Zeitpunkt. Eine „starke Phase“ ist das oberste Fünftel der 52-Wochen-Rendite.

**Kennzahlen je Signal:**
- Anzahl Signale und Titel
- Trefferquote (Anteil starker Phasen) gegenüber der Basisrate von 20 %
- mittlere und mediane Überrendite
- Anteil Fehlalarme (Überrendite unter 0)
- Ergebnis je Jahr, getrennt nach Zyklikern und übrigen Titeln

**Aufteilung.** Signale vor dem 01.01.2024 dienen der Entwicklung, Signale ab 2024 der Prüfung. Ein Signal kommt nur in den Radar, wenn es **in beiden Zeiträumen** über der Basisrate liegt. Ein Signal, das nur in der Entwicklung trägt, gilt als Zufall.

**Verzerrungen, die das Ergebnis schöner machen können:**
- **Überlebende:** Gemessen wird das heutige Universum. Firmen, die nach einer vermeintlichen Wende verschwunden sind, fehlen. Treffer werden dadurch überschätzt. Das wird im Ergebnis genannt und nicht herausgerechnet.
- **Nachträglich geänderte Zahlen:** ROIC liefert den heutigen Stand der Abschlüsse, nicht den damals veröffentlichten.
- **Keine Analystenrevisionen:** Revisionen sind vermutlich das stärkste Wendesignal, liegen aber erst seit 13.10.2026 als Tagesstände vor. Sie werden ab dann vorwärts gemessen und nicht rückwirkend geschätzt.
- **Mehrfachtests:** Bei 11 Signalen und Kombinationen ist ein Zufallstreffer wahrscheinlich. Deshalb die Prüfung im zweiten Zeitraum.
