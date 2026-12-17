# Signalvergleich (signal_comparison_v1)

Stand: 29.11.2026. Reine Messung: `scoreContribution: 0`, keine Wirkung auf Fair Value, Urteil oder App.

## Frage und Entscheidung

Ergeben die heutigen Fair-Value-Berechnungen eine bessere Reihenfolge der Aktien als einfache Alternativen? Der Rückblick
2008–2025 (rund 9.500 Firmenjahre) zeigte als bestes einfaches Signal die Gewinnrendite (Rangkorrelation +0,08, bestes
Fünftel +9,9 % gegen schlechtestes +3,8 % Überrendite im Jahr). Ein Rückblick kann aber den heutigen Fair Value nicht
nachbilden. Entscheidung des Nutzers vom 29.11.2026: **erst messen, dann entscheiden.** Ab jetzt werden die Signale jeden Tag
festgehalten und gegen die späteren Kurse geprüft. Bericht je Quartal. Fair Value und Urteil bleiben bis zum Ergebnis
unverändert.

## Verglichene Signale

| Signal | Bedeutung | Offen, wenn |
|---|---|---|
| `fv_abstand` | Fair Value ÷ Kurs − 1 | kein positiver Fair Value |
| `ep_rang` | Perzentil der Gewinnrendite (Gewinn je Aktie ÷ Kurs) im eigenen Sektor am Stichtag; Verluste zählen als niedrigste Gewinnrendite | kein Gewinn je Aktie oder Sektor unter 10 Titeln |
| `composite` | Composite-Score des Scanners | außerhalb 0–100 |
| `quantum` | Quantum-Score des Scanners | außerhalb 0–100 |
| `analyst_abstand` | Analystenziel (`target_mean`) ÷ Kurs − 1, seit 13.12.2026 | kein positives Ziel, oder Ziel unter dem 0,3- bzw. über dem 3,5-fachen Kurs (wie das 12M-Ziel; außerhalb meist Währungs- oder Aktienbasisfehler) |
| `analyst_abstand_relativ` | ln(Ziel ÷ Kurs) minus Median von ln(Ziel ÷ Kurs) im eigenen Sektor am selben Stichtag, seit 13.12.2026; bei der Auswertung aus `analyst_abstand` und Sektor berechnet, nicht gespeichert | `analyst_abstand` offen, kein Sektor, oder Sektor mit weniger als 10 Werten |

Urteil (`kauf_urteil`) und Verlässlichkeit (`fv_confidence`) werden mitgespeichert, um später nach ihnen zu trennen.

## Ablauf

1. **Tagesstand** (`signalvergleich.py stand`, im Workflow `fv-verlauf` nach jedem precompute-3tage und täglich um 9:47 UTC):
   eine Datei je Kalendertag unter `value_radar/daten/signal_staende/JJJJ-MM-TT.json.gz` (gzip, rund 47 KB je Tag, etwa
   17 MB im Jahr). Ein bestehender Tag wird nie überschrieben. Die Kursart wird mit `forward_test.kursart` neu geprüft und
   nicht ungeprüft übernommen.
2. **Auswertung** (`signalvergleich.py`): Für jeden Stand t0 und Horizont 1M/3M/6M/12M (30/91/182/365 Tage) wird der
   Stand gesucht, der dem Horizont am nächsten liegt, höchstens 10 Tage daneben. Die Rendite rechnet `forward_test.rendite`:
   - nur Schlusskurse;
   - gleiche Währung und ISIN;
   - split-bereinigt;
   - ein Kurssprung außerhalb −50 % bis +100 % ohne Splitnachweis bleibt offen.

   Die Überrendite ist die Rendite minus Median der Region (Regionen wie im Vorwärtstest, mindestens 20 Titel). Je Signal
   werden berechnet:
   - die Rangkorrelation (Spearman) mit der Überrendite;
   - die mittlere Überrendite des oberen und des unteren Fünftels.

   Das Ergebnis steht in `value_radar/daten/cf_signalvergleich.json`. Es wird nur geschrieben, wenn sich der Inhalt ändert.

## Schwellen

| Konstante | Wert | Begründung |
|---|---|---|
| `TOLERANZ_TAGE` | 10 | Wochenenden und Lücken im Lauf; mehr würde Horizonte vermischen |
| `MIN_REGION` | 20 | wie im Vorwärtstest; ein Median aus wenigen Titeln ist kein Markt |
| `MIN_SEKTOR` | 10 | Rang aus weniger Titeln ist zu grob |
| `MIN_PAARE` | 200 | darunter „zu wenige Daten“, keine Kennzahl |
| `MIN_ZEITRAEUME` | 4 | darunter `vorlaeufig: true`; ein einziger Marktzeitraum kann jedes Ergebnis erklären |

## Nachtrag aus der Git-Historie

Am 29.11.2026 wurden 45 Tagesstände aus der Historie von `cf_universum.json` nachgetragen (13.10. bis 29.11.2026; je Tag der
letzte Stand). Ältere Stände haben keine Notierungskennung und werden nicht geschrieben. Erst ab dem 21.11.2026 gibt es eine
nachgeprüfte Kursart. Die Stände davor zählen deshalb nicht im Hauptergebnis (`horizonte`). Sie erscheinen nur im
gekennzeichneten Nebenblock `horizonte_kursart_ungeprueft` (`kursart_ungeprueft: true`), weil der Kurs dort auch ein Tageskurs
sein kann.

## Erster Messstand (29.11.2026)

| Block | 1M | 3M | 6M | 12M |
|---|---|---|---|---|
| Hauptergebnis (geprüfte Schlusskurse) | 0 Paare | 0 | 0 | 0 |
| Kursart ungeprüft | 25.250 Paare aus 25 Starttagen, **1 unabhängiger Zeitraum** | 0 | 0 | 0 |

Vorläufige Werte für 1M mit ungeprüfter Kursart, nur ein Monat (Mitte Oktober bis Ende November 2026):

| Signal | Rangkorrelation | oberes Fünftel | unteres Fünftel |
|---|---|---|---|
| Gewinnrendite-Rang im Sektor | +0,12 | +0,7 % | −3,3 % |
| Fair-Value-Abstand | +0,05 | −0,9 % | −3,3 % |
| Quantum | −0,04 | −0,8 % | 0,0 % |
| Composite | −0,11 | −2,8 % | −0,1 % |

Das ist **kein Ergebnis**. Alle Paare stammen aus einem einzigen Marktmonat, die täglichen Starts überlappen fast vollständig.
Die Richtung passt zum Rückblick 2008–2025, aber ein Monat kann ebenso gut eine Sektor- oder Stilbewegung sein.

## Trennung nach Fair-Value-Regeln (29.11.2026)

Das Signal `fv_abstand_neue_regeln` zählt nur Stände ab den neuen Fair-Value-Regeln (`fv_stetig_v1`, `methoden_ausreisser_v1`, gemergt am 29.11.2026 um 14:45 UTC). `fv_abstand` enthält alte und neue Regeln. Details stehen in `VORWAERTSTEST.md`.

Seit 17.12.2026 ersetzt durch die Trennung je Regelstand (`fv_regelstand_getrennt_v1`, siehe unten).

## Trennung je Regelstand (17.12.2026, `fv_regelstand_getrennt_v1`, P34)

**Anlass.** `fv_abstand_neue_regeln` fasste alle Stände seit dem 29.11. zusammen. Dazu gehörte auch der Mischstand vom 30.11. bis 14.12.: Unter der Kennung `stetig_ausreisser_v1` landeten 32 Fair-Value-Änderungen ohne neue Kennung. Von Tag zu Tag sprangen dort einzelne Male 26–36 % der Titel um mehr als 10 Prozentpunkte, an normalen Tagen nur 1–2 %:

| Wechsel | Titel mit Sprung > 10 %-Pkt. |
|---|---:|
| 01.12. → 02.12. | 26,2 % |
| 02.12. → 04.12. | 27,4 % |
| 13.12. → 14.12. | 35,7 % |
| 14.12. → 15.12. (Kennung `bewertung_14_12_2026`) | 16,4 % |
| 16.12. → 17.12. | 2,2 % |

**Messung 17.12.** 62 Stände:

| Regelstand | Stände | Zeitraum |
|---|---:|---|
| `vor_29_11_2026` | 45 | 13.10.–29.11. |
| `stetig_ausreisser_v1` | 14 | 30.11.–14.12. |
| `bewertung_14_12_2026` | 1 | 15.12. |
| `bewertung_15_12_2026` | 2 | 16.–17.12. |

Heute ist noch kein Paar betroffen: Alle 6.939 1M-Paare starten vor dem 29.11. Die ersten Paare mit späterem Regelstand entstehen ab dem 20.12. (30.11. plus 30 − 10 Tage). Bis Anfang Januar wären sie nur aus dem Mischstand gekommen.

**Regel (Entscheidung des Nutzers „je Regelstand“).**

| Signal | Inhalt |
|---|---|
| `fv_abstand` | alle Stände, gekennzeichnet `gemischt` |
| `fv_abstand_aktuelle_regeln` | nur Startstände mit dem neuesten Regelstand (letzter Eintrag in `forward_test.FV_REGELN`) |
| `fv_abstand_je_regelstand` | je Regelstand des Startstands eigene Gruppe mit Paarzahl, Rangkorrelation, Fünfteln und derselben Mindestgrenze von 200 Paaren. Gekennzeichnet sind `mischstand` (`stetig_ausreisser_v1`) und `aktuell`. Unbekannte Kennungen bilden `unbekannte_regeln`. |

Maßgeblich ist die gespeicherte Kennung des Stands, sonst die Uhrzeit. Eigener Fehler, mit behoben: Der Tagesstand setzte seine Kennung nach der Uhrzeit statt nach den Zeilen. Er nutzt jetzt `regel_von_zeilen` wie der Vorwärtstest und speichert `fv_regeln_quelle`; gemischte Kennungen ergeben `unbekannt`. Bisher ohne Wirkung, alle 62 Stände stimmen überein.

**Probelauf** (Kopie von main, 17.12.): alle Zahlen gleich. `fv_abstand` 1M n = 6.879, Rangkorrelation −0,0136. Neu ist nur die Gruppe `vor_29_11_2026` mit denselben Werten. `fv_abstand_aktuelle_regeln` hat n = 0.

**Folge.**
- Ab dem 20.12. erscheint `stetig_ausreisser_v1` als eigene, gekennzeichnete Gruppe.
- Für `bewertung_15_12_2026` entstehen erste 1M-Paare ab dem 05.01.2027; die 200 Paare sind mit dem ersten Start erreicht.
- Jeder neue Regelstand beginnt eine eigene Gruppe. Die alten Gruppen laufen weiter und werden nicht verworfen.

**Grenzen.**
- Viele kleine Gruppen haben wenige unabhängige Zeiträume. Maßgeblich bleibt `unabhaengige_zeitraeume` je Horizont, und das gilt für alle Gruppen gemeinsam.
- Die App liest `cf_signalvergleich.json` nicht. Die Änderung betrifft nur die Pipeline.
- `long_short.py` setzt `fv_regeln` noch nach der Uhrzeit. Das ist ein eigener Punkt, ohne Einfluss auf diese Auswertung.

**Tests:** 4 neu, 1 ersetzt, 24 grün.

## Grenzen

- Überlappende Zeiträume, und derselbe Titel steht in vielen Paaren. Deshalb gibt es keinen Signifikanztest; maßgeblich ist
  `unabhaengige_zeitraeume`.
- Titel, die später nicht mehr im Universum stehen, fallen heraus (mögliche Überlebensverzerrung zugunsten aller Signale).
- Dividenden sind nicht enthalten. Das benachteiligt Titel mit hoher Ausschüttung leicht, darunter oft solche mit hoher
  Gewinnrendite.
- Ändert sich die Fair-Value-Methode, misst der Vergleich eine Mischung. Bei Bedarf später nach `scanner_method` trennen.

## Zeitplan

- **Ende Dezember 2026:** erste 1M-Werte mit geprüften Schlusskursen.
- **Ende Februar 2027:** erster Quartalsbericht (3M, dann etwa 3 unabhängige 1M-Zeiträume).
- **Frühestens Ende 2027:** Entscheidung über eine Änderung am Fair Value, und nur bei klarem Abstand über mehrere unabhängige
  Zeiträume.

## Value-Trap-Verdacht im Tagesstand (03.12.2026)
- Jeder Tagesstand speichert aus der Universumszeile `value_trap_pruefung` (Methode `value_trap_signale_v1`, valueapp-cf `VALUE-TRAP.md`) die Felder `vt_verdacht`, `vt_billig` und `vt_n`.
- Gelesen werden nur gültige Zeilen: Methode, `scoreContribution` 0, ganzzahlige Anzahl. Sonst steht dort `null`.
- `_value_trap_messung` vergleicht je Horizont die Überrendite gegen den Median der Region: billige Titel mit Verdacht gegen billige Titel ohne Verdacht. Je Gruppe mindestens 10 Werte (`VT_MIN_GRUPPE`), sonst mit Grund offen.
- Ergebnis unter `horizonte.<Zeitraum>.value_trap`.
- Erste Monatswerte etwa ab dem 03.01.2027. Erst danach entscheidet der Nutzer über eine Wirkung aufs Urteil.

## 13.12.2026 · Analystenziel als eigenes Signal (Entscheidung des Nutzers „erst messen“)

**Anlass:** Vorschlag, das Analystenziel bei nur „mittel“ oder „niedrig“ verlässlichem Fair Value höher zu gewichten, weil Analysten bessere Daten und Werkzeuge haben.

**Messung vom 13.12.** (1.314 Titel mit Fair Value):
- Analystenziel ÷ Kurs im Median: 1,14 bei hoher, 1,17 bei mittlerer, 1,15 bei niedriger Verlässlichkeit. Bei 86–91 % der Titel liegt das Ziel über dem Kurs.
- Die Ziele sind also über alle Stufen gleich optimistisch und nicht gerade dort besser, wo unsere Modelle unsicher sind.
- Probe mit Analystengewicht 30 % (mittel) bzw. 45 % (niedrig) statt 15 %:
  - Fair Value im Median +2,7 % bzw. +12,7 %;
  - am stärksten Western Digital und Seagate (+124 %), Speicherzykliker am Gipfel wie SanDisk.
- Das Analystenziel zählt bereits im Fair Value (15 %), als Anker für die Methodenzahl, im 12M-Ziel (20–40 %) und in der Kursattraktivität (Empfehlungen, 15 %).

**Regel:** Keine Gewichtsänderung. Ab dem Tagesstand vom 14.12.2026 läuft `analyst_abstand` als eigenes Signal mit.
- Ältere Stände haben das Feld nicht und zählen nicht. Bestehende Tage werden nie überschrieben.
- Erste vorläufige Werte frühestens Mitte Januar 2027 (1M), belastbarer ab März bzw. Juni 2027 (3M, 6M).
- Danach entscheidet der Nutzer über die Gewichtung, mit dem Vergleich zu `fv_abstand`.

**Verzerrung (Grundsatz 8):** Eine höhere Gewichtung ohne Messung hebt unsichere Bewertungen systematisch an, am stärksten bei Zyklikern am Gipfel und bei Titeln mit veralteten Zielen nach Kursrückgängen (27.11.: 83 von 100 Zielen über +60 % bei Titeln mehr als 40 % unter dem 52-Wochen-Hoch).

## 13.12.2026 · Analystenziel relativ zum Sektor (Entscheidung des Nutzers „Stufe 4“)

**Anlass:** In der Recherche zu Sell-Side-Kurszielen (valueapp-cf `ANALYSTENZIEL.md`) zeigte sich zweierlei. Analystenziele sind im
Mittel 24–28 % zu optimistisch (Brav/Lehavy 2003, Bradshaw u. a. 2013). Informativ ist der Abstand innerhalb der Branche, kaum
das absolute Niveau (Da/Schaumburg 2011, Journal of Financial Markets).

**Messung vom 13.12.:**
- `analyst_abstand` liegt bei 1.333 von 1.340 Titeln vor. `analyst_abstand_relativ` ist für 1.329 Titel berechenbar: Sektoren mit
  mindestens 10 Werten.
- Der Median von Ziel ÷ Kurs − 1 unterscheidet sich je Sektor deutlich. Eine absolute Rangfolge bevorzugt deshalb ganze Branchen.

| Sektor | Titel | Median Ziel ÷ Kurs − 1 |
|---|---|---|
| Electronic technology | 114 | +31,4 % |
| Non-energy minerals | 39 | +28,0 % |
| Producer manufacturing | 122 | +25,4 % |
| Finance | 272 | +16,3 % |
| Health technology | 94 | +11,6 % |
| Retail trade | 58 | +8,7 % |
| Consumer non-durables | 76 | +8,3 % |

**Regel:** `analyst_abstand_relativ` = ln(1 + analyst_abstand) − Median davon im Sektor am selben Stichtag.
- Das Signal wird bei der Auswertung berechnet. Es gilt damit für alle Stände, die `analyst_abstand` tragen (ab 14.12.2026), ohne
  neues Feld und ohne Nachberechnung alter Tage.
- Eine eigene Optimismusbereinigung (Ziel ÷ Kurs ÷ Branchenmedian) hätte dieselbe Rangfolge im Sektor. Sie wird nicht getrennt
  gemessen.
- Nur Messung (`scoreContribution` 0). Erste vorläufige Werte frühestens Mitte Januar 2027 (1M).
- Danach entscheidet der Nutzer, ob das Signal in die Kursattraktivität oder ins 12M-Ziel eingeht, im Vergleich zu
  `analyst_abstand` und `fv_abstand`.

**Verzerrung (Grundsatz 8):**
- Das absolute Signal lässt optimistisch besprochene Branchen wie Elektronik und Rohstoffe systematisch besser aussehen. Das
  relative Signal nimmt den Branchenoptimismus heraus.
- Den Größeneffekt nimmt es nicht heraus: Nebenwerte haben höhere Aufschläge (Brav/Lehavy: +39 % unter 10 $ gegen +19 % über
  40 $). Eine Bereinigung je Größenklasse ist offen und folgt nur, wenn die Messung einen Größeneffekt zeigt.

**Tests:** `test_signalvergleich.py`, Klasse `AnalystRelativ` mit 3 Fällen:
- Sektormedian und Mindestzahl;
- Optimismus des Sektors fällt heraus;
- Auswertung.
