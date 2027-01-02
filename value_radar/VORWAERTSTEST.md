# Vorwärtstest Fair Value gegen 12M-Ziel

Stand 19.11.2026, Methode `fv_vs_target_forward_v2` (seit dem Abend des 19.11.; vorher v1) (`value_radar/forward_test/forward_test.py`, Workflow `forward-test.yml`).

## Frage

Wenn Fair Value und 12-Monats-Ziel in entgegengesetzte Richtungen zeigen (Beispiel: Fair Value −14 %, Ziel +12 %), welches Modell hatte recht? Das ist ein Vorwärtstest: Es werden nur Prognosen gewertet, die vor der Kursbewegung gespeichert waren. Rückwirkend gerechnete Werte werden nicht gewertet.

## v2: nur Schlusskurse (19.11.2026, Entscheidung des Nutzers)

v1 speicherte den Kurs des Exports ohne Zeitangabe. Am 19.11. lief der Export einmal vor US-Eröffnung (13:04 UTC: US-Schluss vom 18.11., Europa im Handel) und einmal während der US-Sitzung (17:44 UTC: US-Handelskurse). Everpure stand so ohne echte Bewegung zwischen beiden Läufen bei +10,9 %. Deshalb:

- **Kurszeitpunkt im Export** (`value_radar/kurszeit.py`, Methode `exchange_close_v1`):
  - Jede Kursquelle gibt ihren Zeitstempel mit: yfinance `regularMarketTime`, Finnhub `t`, Tiingo und ROIC das Datum des Tagesbalkens, FMP keinen.
  - Dazu kommt der Abrufzeitpunkt (`price_fetched_at`).
  - Die Zeile trägt `price_source`, `price_time`, `price_date`, `price_kind` (`schluss` / `handel` / `unbekannt`), `price_day` (Handelstag, Ortszeit der Börse) und `price_kind_reason`.
- **Regel:**
  - Ein Kurs ist der Schlusskurs seines Handelstags, wenn er mindestens 15 Minuten nach Börsenschluss abgerufen wurde oder von einem früheren Kalendertag stammt als der Abruf.
  - Schlusszeiten je Börse sind als Konstante `BOERSEN` hinterlegt, mit Zeitzone, also auch mit Sommerzeit.
  - Ohne Zeitangabe oder bei unbekannter Börse bleibt die Art offen.
  - Ein Tagesbalken ohne Uhrzeit, der während der Sitzung abgerufen wurde, gilt als „unbekannt“, weil er unvollständig sein kann.
- **Precompute nach US-Schluss:**
  - Der Lauf startet täglich um 21:23 UTC statt 01:17 UTC. Dann sind New York (Schluss Winter 21:00, Sommer 20:00 UTC), Europa und Tokio geschlossen.
  - Titel, die nach 00:00 UTC abgerufen werden (Eröffnung Tokio), tragen bei Tokio `handel` und fallen an diesem Tag aus dem Vorwärtstest.
  - Ihre Zahl steht je Stand in `gegenlaeufig_ohne_schlusskurs`.
- **Vorwärtstest v2:**
  - Ein Eintrag zählt nur mit nachgeprüftem Schlusskurs. Die Kursart wird beim Ablegen aus den Rohfeldern neu bestimmt und mit der Angabe des Exports abgeglichen; bei Widerspruch fällt der Eintrag weg.
  - Ein Stand ohne Eintrag wird nicht gespeichert.
  - Bei der Wertung muss auch der spätere Kurs ein Schlusskurs sein, sonst bleibt der Titel offen („Kein Schlusskurs“).
- **Kohorte:**
  - „aktuell“ sind nur Stände mit Schema 2.
  - Alle v1-Stände, auch der vom 19.11., zählen als „vorversion“ (`kohorte_von`).
  - Die Messung der aktuellen Methode beginnt mit dem ersten Lauf nach US-Schluss. Startpunkt ist dann der Schlusskurs, alle Titel beginnen bei 0 %.
- **Rekonstruktion:** Der Befehl `rekonstruieren` entfällt. Die v1-Stände vom 13.–19.11. wurden am 19.11. einmalig aus der Git-Historie erzeugt (Commit und sha256 je Datei) und bleiben unverändert.

## Regeln (Entscheidungen des Nutzers, 19.11.2026)

| Regel | Wert | Konstante |
|---|---|---|
| Auswahl | FV und Ziel gegenläufig, je mindestens 5 % vom Kurs | `MIN_ABSTAND = 0.05` |
| Zeiträume | 1, 3, 6, 12 Monate (30/91/182/365 Tage) | `HORIZONTE` |
| Späterer Stand | erster Stand ab dem Zieldatum, höchstens 10 Tage danach | `TOLERANZ_TAGE = 10` |
| Kurs | split-bereinigt mit den Splits der Ergänzungsdatei derselben Notierung (`splits`, Datum im Zeitraum) | `splitfaktor` |
| Marktabgleich | Rendite relativ zum Median aller Titel der Region (USA, Japan, Großbritannien, Europa ohne GB, sonstige), mindestens 20 Titel | `MIN_REGION = 20` |
| Wertung | marktbereinigt > +2 %: Recht hat das Modell, das nach oben zeigte; < −2 %: das andere; dazwischen unentschieden | `UNENTSCHIEDEN = 0.02` |
| Stände | ein Stand je Kalendertag, vorhandene werden nie überschrieben | `speichern` |

## Offen statt falsch

Ein Eintrag wird für einen Zeitraum nicht gewertet und mit Grund gezählt bei:

- **kein späterer Kurs**: Titel aus dem Universum gefallen (Übernahme, Delisting, Indexwechsel);
- **Währung verschieden** oder **ISIN verschieden**: Identitätsbruch der Notierung;
- **Kurssprung ohne Splitnachweis**: Kursänderung unter −50 % oder über +100 % ohne Split in der Ergänzungsdatei (möglicher fehlender Split; ein echter Absturz bleibt so ebenfalls offen und wird gezählt);
- **Region mit weniger als 20 Titeln**: kein belastbarer Marktabgleich.

Fehlt für einen fälligen Zeitraum ein Stand innerhalb von 10 Tagen nach dem Zieldatum, steht das unter `ohne_passenden_spaeteren_stand`.

## Kohorten und Methode

- `aktuell`: Stände mit Schema 2 (geprüfte Schlusskurse), ab dem ersten Lauf nach US-Schluss, laufend vom Workflow abgelegt (nach jedem precompute und täglich 09:41 UTC als Rückfall).
- `vorversion`: alle Stände mit Schema 1 (13. bis 19.11.2026), aus der Git-Historie von `cf_universum.json` rekonstruiert (je Kalendertag der letzte Commit, Commit und sha256 in `quelle`). Ein 12M-Ziel (`target_12m`) steht erst seit dem 13.11.2026 im Universum. Davor gab es nur `target_mean` (Analystenziel); das ist ein anderes Modell und wird nicht ersatzweise verwendet. Die 34 Stände vom 28.09. bis 12.11. haben deshalb keine Einträge und werden nicht gespeichert.
- Kohorten werden nie zusammengezählt. Zusätzlich trägt jeder Eintrag einen Methoden-Fingerabdruck (Scanner-Methode, `value_inputs`-Version, Vorhandensein von `eps_basis`, `terminal_growth`, `risk_free`, `roic_history_status`); die Auswertung zählt je Fingerabdruck (`nach_methode`). Der Fingerabdruck erkennt nur Regeln, die ein eigenes Feld schreiben; reine Rechenänderungen ohne neues Feld trennt er nicht.

## Dateien

- `daten/forward_test/staende/<Datum>T<Zeit>.json`: Einträge (Notierung, ISIN, Währung, Region, Kurs, FV, Ziel, beide Abstände, welches Modell nach oben zeigte, `fv_reliable`, `kauf_urteil`, `playbook`, Fingerabdruck) und kompakte Kurse aller Titel (`kurse_felder`: Kurs, Währung, ISIN, Region). Etwa 170 KB je Stand, gepackt rund 35 KB.
- `daten/forward_test/index.json`: Liste der Stände (Datei, Stand, Kohorte, Anzahl, sha256), die Regeln und die Splits seit dem ältesten Stand aus den Ergänzungsdateien. Die App liest ihn für den Tab „Vorwärtstest“.
- `daten/forward_test/ergebnis.json`: je Kohorte und Zeitraum Anzahl Wertungen, verschiedene Titel, FV recht, Ziel recht, unentschieden, Anteil FV unter den entschiedenen, Median marktbereinigt, Aufteilung danach, welches Modell nach oben zeigte, offene Gründe.

## Anzeige in der App (Tab „Vorwärtstest“)

Seit 19.11.2026 zeigt die App jeden gespeicherten Stand gegen den heutigen Kurs. Als „heute“ gilt der Kurs aus dem letzten Universum-Export, nicht ein Echtzeitkurs: Für 316 Titel gibt es keine Sammelquelle mit Echtzeitkursen, die fair nutzbar wäre.

Seit v2 zeigt der Tab:

- die Spalten „Schluss 19.11.“, „FV 19.11.“ und „Ziel 19.11.“, also den Handelstag des Startkurses;
- bei jedem heutigen Kurs die nachgeprüfte Art („Schluss 20.11.“, „Handel 20.11.“, „Zeit unbekannt“);
- in der Statuszeile die Verteilung dieser Arten.

Die App bestimmt die Kursart mit derselben Regel selbst (`priceKind`, `rowPriceKind` in `src/lib/forward-test.ts`). Ein Startkurs, der nicht nachgeprüft ein Schlusskurs ist, wird nicht gezeigt.

Die App rechnet beim Lesen selbst nach (`src/lib/forward-test.ts`). Sie prüft:

- dass Regeln und Methode gleich sind wie in der Pipeline (sonst wird nicht gerechnet);
- die sha256 jedes Stands gegen den Index;
- die Gegenläufigkeit jedes Eintrags;
- Währung und ISIN;
- das Alter des heutigen Kurses (höchstens 7 Tage);
- Splits und Kurssprünge.

Das Ergebnis ist ausdrücklich ein Zwischenstand, keine Wertung. Gewertet wird nur nach den festen Zeiträumen.

Probe am 19.11. (Stände 13.–18.11. gegen die Kurse vom 19.11.): App und Pipeline zählen identisch. Beispiel Stand 13.11.: FV führt 127, Ziel führt 148, unentschieden 342, offen 1 (Keyence: Kurs 73.610 → 14.690 JPY ohne Splitnachweis in der Ergänzungsdatei).

## Grenzen und Verzerrungen

- **Keine unabhängigen Beobachtungen.** Derselbe Titel steht oft an vielen Tagen in der Auswahl, die Wertungen überlappen. Deshalb weist die Auswertung neben `n` die Zahl verschiedener Titel aus; Anteile sind keine Trefferquote mit Konfidenzintervall.
- **Einseitige Auswahl.** Am 19.11. zeigen 294 von 316 Einträgen FV nach unten und Ziel nach oben. Das Ergebnis sagt also vor allem, ob das Ziel bei Titeln über dem Fair Value recht behält. Für den umgekehrten Fall ist die Stichprobe klein (22). Die Aufteilung `nach_oben_zeigte` hält beide Fälle getrennt.
- **Momentum im Ziel.** Das 12M-Ziel enthält Analysten- und Trendanteile, der Fair Value nicht. Ein Ergebnis für das Ziel kann deshalb auch Momentum messen, nicht nur die Bewertung.
- **Ausscheider.** Übernahmen (meist Kursanstieg) und Delistings (meist Absturz) fallen als „kein späterer Kurs“ heraus. Ihre Zahl steht in `offen`.
- **Marktabgleich gleichgewichtet.** Der Median der Region ist kein Index; Sektor- und Größeneffekte sind nicht herausgerechnet.
- **Dividenden** sind nicht enthalten (Kursrendite). Bei Titeln mit hoher Ausschüttung benachteiligt das leicht das Modell, das nach oben zeigte.
- Kein Ergebnis ist eine Kauf- oder Verkaufsempfehlung.

## Messstand 19.11.2026

| Stand | Kohorte | Einträge | Ziel oben / FV oben |
|---|---|---:|---|
| 13.11. | vorversion | 618 | 553 / 65 |
| 14.11. | vorversion | 603 | 549 / 54 |
| 15.11. | vorversion | 605 | 551 / 54 |
| 16.11. | vorversion | 647 | 602 / 45 |
| 17.11. | vorversion | 310 | 288 / 22 |
| 18.11. | vorversion | 315 | 292 / 23 |
| 19.11. | aktuell | 316 | 294 / 22 |

Erste Wertung: Vorversion 1 Monat ab etwa 13.12.2026, aktuell ab etwa 19.12.2026. Die 12-Monats-Wertung beginnt im November 2027.

## 29.11.2026 · Trennung nach Fair-Value-Regeln
Am 29.11.2026 um 14:45 UTC wurden zwei neue Fair-Value-Regeln gemergt: `fv_stetig_v1` (stetige Gewichtung) und
`methoden_ausreisser_v1` (Ausreißer-Regeln). Der Fingerabdruck erkannte das nicht, weil die Universumszeile keine eigene
Versionskennung für diese Regeln trägt. Alte und neue Fair Values wären deshalb in derselben Kohorte gelandet.

- **`fv_regeln(stand)`:** bestimmt den Regelstand aus der Zeit des Universumsstands. Vor 14:46 UTC gilt `vor_29_11_2026`,
  danach `stetig_ausreisser_v1`. Die Liste `FV_REGELN` wird bei jeder künftigen Regeländerung um einen Eintrag ergänzt. Ein
  Stand ohne gültige Zeit zählt nie zu den neuen Regeln.
- **Kohorte:** Stände der Kohorte „aktuell“ mit alten Regeln heißen beim Lesen `aktuell_vor_29_11_2026`. Sie werden weiter
  ausgewertet, aber nie mit den neuen gemischt. Nichts wird verworfen, ein Neustart ist nicht nötig.
- **Fingerabdruck:** enthält jetzt `fv_regeln`.
- **Signalvergleich:** Das zusätzliche Signal `fv_abstand_neue_regeln` zählt nur Stände mit den neuen Regeln.
- **Grenze:** Die Zuordnung hängt an der Zeit, nicht an einer Kennung in der Zeile. Das ist richtig, solange der Scanner
  immer mit main rechnet, was im Workflow `precompute-3tage` der Fall ist.
- **Folge:** Erste 1M-Werte mit den neuen Regeln gibt es frühestens Ende Dezember 2026. Die alte Reihe
  (19.11.–29.11., 11 Stände) läuft parallel aus.
- **Tests:** 3 neue im Vorwärtstest (22 grün), 2 neue im Signalvergleich (12 grün).

## 30.11.2026 · Gleichläufig: behält das Gesamtkonstrukt recht? (Wunsch des Nutzers)
Bisher misst der Vorwärtstest nur gegenläufige Titel: Fair Value und 12M-Ziel zeigen in entgegengesetzte Richtungen. Neu
kommen die gleichläufigen hinzu. Dort zeigen beide Modelle in dieselbe Richtung, je mindestens 5 % vom Kurs (`beide_oben`
oder `beide_unten`). Damit wird geprüft, ob das ganze Konstrukt aus Bewertung und Analyse recht behält, wenn es sich einig ist.

| Regel | Wert | Begründung |
|---|---|---|
| Auswahl | FV und Ziel beide ≥ +5 % oder beide ≤ −5 % vom Kurs | gleicher Mindestabstand wie gegenläufig; knapp am Kurs ist keine Aussage |
| Kurs | nur geprüfte Schlusskurse (wie gegenläufig) | Tageskurse während des Handels verzerren |
| recht | `beide_oben` und marktbereinigt > +2 %, oder `beide_unten` und < −2 % | Markt heraus: Median der Region (mindestens 20 Titel) |
| nicht recht | umgekehrt, jenseits von ±2 % | |
| unentschieden | marktbereinigt innerhalb von ±2 % | wie gegenläufig |
| Kennzahl | Anteil recht an den entschiedenen und Abstand der Mediane `beide_oben` − `beide_unten` in Prozentpunkten | Der Abstand ist robuster als die Zählung: Er misst, ob die Einigkeit die Kurse sortiert. |

**Daten:**
- Jeder Stand erhält `gleichlaeufig` und `gleichlaeufig_ohne_schlusskurs`.
- `ergebnis.json` erhält `gleichlaeufig_ergebnisse` je Gruppe und Zeitraum.
- Der Index erhält die Anzahl je Stand.

**Nachtrag:** `forward_test.py nachtragen` füllt Stände ohne das Feld aus der Git-Historie von `cf_universum.json`. Zuordnung
über denselben Universumsstand. Commit und Prüfsumme stehen in `gleichlaeufig_nachgetragen`. Die gegenläufigen Einträge
bleiben unverändert. Der Workflow ruft den Nachtrag täglich vor der Auswertung auf; er ist idempotent.

**Probelauf auf einer Datenkopie (30.11.):**
- Die 9 Stände vom 21.11. bis 29.11. erhalten 413 bis 549 gleichläufige Titel.
- Der Stand vom 30.11. erhält 428.
- Die Vorversion vor dem 21.11. hat keine geprüften Schlusskurse und erhält deshalb 0.

**Erster Zwischenstand (nur zur Einordnung, keine Wertung):**
- Basis: Stand 21.11. (alte Fair-Value-Regeln) gegen die Kurse vom 30.11., also 9 Tage.
- Ergebnis: recht 187, nicht recht 102, unentschieden 257, offen 3.
- Median marktbereinigt: „beide oben“ +0,8 %, „beide unten“ −0,7 %, Abstand +1,5 Prozentpunkte.

**Fehler mitbehoben (App):**
- Seit der Trennung nach Fair-Value-Regeln (#325) fielen die 9 Stände mit der Gruppe `aktuell_vor_29_11_2026` aus der
  Auswahl der App.
- Der Worker erwartete für die feste Wertung noch die Methode v1, die Pipeline schreibt seit dem 19.11. v2. Die feste Wertung
  wäre deshalb nie erschienen.

**Grenzen:**
- Viele Überschneidungen: Derselbe Titel steht an vielen Tagen in der Auswahl.
- „Beide oben“ ist rund dreimal so häufig wie „beide unten“. Ein Sektortrend kann deshalb wirken, der Gesamtmarkt nicht, weil
  marktbereinigt gewertet wird.
- Dividenden sind nicht enthalten.

**Tests:** 4 neue (26 grün).

## 14.12.2026 · Neuer Schnitt und Regelkennung je Zeile (Entscheidung des Nutzers)
Zwischen dem 29.11. und dem 14.12.2026 kamen 32 Commits an die Bewertungsdateien (`valuation.ts`, `scanner-evaluation.ts`,
`fundamental-supplement.ts`, `scoring.ts`), unter anderem Zyklusmitte, Korrektur-Schutz, KBV-Ausfall und offenes Split-EPS.
`FV_REGELN` wurde dabei nicht ergänzt. Die Reihe „aktuell“ seit dem 29.11. mischt deshalb mehrere Regelstände. Entscheidung:
Schnitt heute plus Kennung in der Zeile (`fv_regeln_kennung_v1`), kein Neustart, nichts wird verworfen.

- **Schnitt:** `FV_REGELN` erhält `('2026-12-14T20:24:00+00:00', 'bewertung_14_12_2026')`, nach dem letzten Merge des Tages.
- **Kennung je Zeile:** Die App schreibt `fv_regeln` (Konstante `FV_REGELN_VERSION` in `valuation.ts`) in jede bewertete
  Zeile. `ts_bewertung.py` übernimmt das Feld. Der Schnappschuss liest die Kennung aus den Zeilen und speichert sie im Stand
  (`fv_regeln`, `fv_regeln_quelle`: `zeile` oder `zeit`). Ohne Kennung (alle Stände bis 14.12.) gilt die Zeit wie bisher.
- **Kohorten:** Nur der neueste Regelstand heißt `aktuell`. Jeder abgelöste heißt nach dem Tag seiner Ablösung:
  `aktuell_vor_29_11_2026` (19.11.–29.11.) und neu `aktuell_vor_14_12_2026` (30.11.–14.12., gemischter Stand). Mehrere oder
  unbekannte Kennungen in einem Stand ergeben `aktuell_unbekannte_regeln`. Die App blendet diese Kohorte in der Standliste
  aus, weil sie nicht zum Muster passt. Ein Stand mischt nie zwei Kennungen.
- **Pflege:** Ändert sich der Fair Value, wird `FV_REGELN_VERSION` in der App erhöht und `FV_REGELN` hier ergänzt. Ein Test
  prüft, dass die Kopie in `risk_precompute/src/lib/valuation.ts` und der letzte Eintrag in `FV_REGELN` gleich sind.
- **Probelauf (Kopie von main, 30 Stände):** Im Index wechseln 14 Stände von `aktuell` nach `aktuell_vor_14_12_2026`.
  `vorversion` (7) und `aktuell_vor_29_11_2026` (9) bleiben gleich. Die feste Wertung ist unverändert (nur `vorversion` 1M,
  n=614), weil noch kein 1M-Zeitraum der späteren Reihen fällig ist.
- **Folge:** Erste 1M-Werte der neuen Reihe frühestens Mitte Januar 2027. Die Reihe 30.11.–14.12. läuft gekennzeichnet aus.
  Sie zeigt einen Mischstand und eignet sich nicht, um eine einzelne Regel zu beurteilen.
- **Grenzen:** Die Kennung ist eine Hand-Version, kein Hash des Codes. Wird eine Fair-Value-Änderung ohne neue Version
  gemergt, mischt die Reihe wieder. Der Test erzwingt nur Gleichheit zwischen App und Pipeline, nicht die Erhöhung.
- **Offen:** Der Signalvergleich (`signalvergleich.py`) zählt für `fv_abstand_neue_regeln` weiter alle Stände nach dem
  29.11. zusammen, also auch beide Reihen. Die Anpassung (nur neuester Regelstand) ist klein, aber eine eigene Methodenfrage.
  Erledigt am 17.12.2026: Trennung je Regelstand (`fv_regelstand_getrennt_v1`, `signalvergleich/SIGNALVERGLEICH.md`).

**Tests:** 6 neue, 2 angepasst (32 grün).

## 15.12.2026 · Regelkennung bewertung_15_12_2026
Die Ableitung des Quartals-EPS (`quartal_eps_aus_gewinn_v1`) ändert Prognosen und einen Fair Value (Vonovia). Deshalb neue Kennung `bewertung_15_12_2026` und neuer Eintrag in `FV_REGELN`. Die Zeit (15.12. 10:00 UTC) gilt nur für Stände ohne Kennung. Danach entscheidet die Kennung in den Zeilen. Der Stand vom 15.12. 00:00 heißt damit `aktuell_vor_15_12_2026`, eine Reihe mit 1 bis 2 Ständen. Ein Lauf mit dem alten Code nach der Zeit bleibt über seine Zeilenkennung in seiner Reihe. Tests: 32 grün (3 angepasst).

## 20.12.2026 · Erste Auswertung (P18) und nachgeholter Schnitt (bewertung_20_12_2026, gemischt_kohorten_v1, Entscheidung des Nutzers)

**Erste feste Wertung:**
- Fällig ist bisher nur die Vorversion, Zeitraum 1 Monat.
- Basis sind die Stände vom 13. bis 19.11. Sie haben die Regeln vor dem 29.11. und keine geprüften Schlusskurse.

| | Wertungen | Titel | Fair Value recht | Ziel recht | unentschieden | offen |
|---|---:|---:|---:|---:|---:|---:|
| Vorversion 1M | 3.044 | 844 | 1.032 | 1.272 | 740 | 370 (357 ohne Schlusskurs) |

**Jeder Titel nur einmal** (sein erster Stand, 844 Titel), marktbereinigt gegen den Median der Region:

| Richtung | Titel | Median | Anteil gestiegen (entschieden) |
|---|---:|---:|---:|
| Ziel oben, Fair Value unten | 733 | +0,36 % | 52,6 % |
| Fair Value oben, Ziel unten | 111 | −0,48 % | 50,0 % |

**Je Startstand:**
- Ziel oben: Median zwischen +0,13 % und +2,43 %.
- Fair Value oben (14 bis 65 Titel je Stand): Median zwischen −2,79 % und +1,36 %.

**Einordnung:**
- Ein Monat und ein Marktumfeld (Mitte November bis Mitte Dezember) reichen nicht.
- Die Werte liegen nahe an 50 %. Ein Vorteil eines der Modelle ist nicht belegt.
- Die Auswahl ist einseitig: 87 % der Titel haben das Ziel oben.
- Das Ziel enthält Momentum.
- Die Vorversion rechnet mit alten Regeln. Für die heutige Methode sagt das Ergebnis nichts.

**Nächste Wertungen:**
- `aktuell_vor_29_11_2026` (geprüfte Schlusskurse, erster Stand 21.11.): 1 Monat fällig vom 21.12. bis 29.12., gleichläufig ebenso.
- `aktuell_vor_14_12_2026` (gemischt): ab 30.12.
- Ein Ergebnis der heutigen Regeln gibt es frühestens um den 20.01.2027.

**Eigenes Versäumnis:**
- Seit dem 15.12. wurden drei Änderungen am Fair Value ohne neue Kennung gemergt:
  - `stichtag_5253_v1` (16.12., 96 Fair Values im Probelauf);
  - `yahoo_abschluss_bestaetigt_v1` (17.12.);
  - `korrektur_schutz_kbv_ausfall_v2` (19.12., MU).
- Die Reihe „aktuell“ (5 Stände, 16. bis 20.12.) mischte deshalb Regelstände.
- Dasselbe war schon bis zum 14.12. passiert.

**Korrektur:**
- **Schnitt:** Neue Kennung `bewertung_20_12_2026`, in der App `FV_REGELN_VERSION` und hier in `FV_REGELN`. Die 5 Stände heißen jetzt `aktuell_vor_20_12_2026`. Nichts wird verworfen.
- **Kennzeichnung:** `GEMISCHTE_KOHORTEN` nennt beide gemischten Reihen mit Grund. Der Index trägt sie als `gemischte_kohorten` (nur Reihen mit Ständen), das Ergebnis je Zeile als `gemischt`. Die App prüft den Grund beim Lesen (10 bis 400 Zeichen, nur abgelöste Reihen) und zeigt „gemischte Fair-Value-Regeln“ samt Grund. Im Signalvergleich ist `bewertung_15_12_2026` als Mischstand gekennzeichnet.
- **Schutztest (App, `fv_regeln_pruefsumme_v1`):**
  - `tests/fv-regeln-pruefsumme.json` hält die Prüfsumme der 39 Dateien, die der Scanner bündelt, zusammen mit der Kennung.
  - Ändert sich eine Datei, schlägt `npm test` fehl, bis jemand entscheidet: `npm run fv-pruefsumme -- --neue-version bewertung_TT_MM_JJJJ "Grund"` oder `-- --ohne-wirkung "Grund"`.

**Probelauf** (Kopie von main, 36 Stände):
- Im Index wechseln genau die 5 Stände vom 16. bis 20.12. von `aktuell` zu `aktuell_vor_20_12_2026`.
- Die feste Wertung ist unverändert (Vorversion 1M, 3.044).
- Ab dem nächsten Lauf tragen die Zeilen `bewertung_20_12_2026` und bilden die Reihe `aktuell`.

**Grenzen:**
- Die Prüfsumme erkennt Code-Änderungen, nicht ihre Wirkung. Ob eine Änderung den Fair Value bewegt, bleibt eine Entscheidung mit Probelauf.
- Dateien der Pipeline außerhalb der Kopien (z. B. `ts_bewertung.py`, Datenexporte) deckt sie nicht ab.
- Datenänderungen (neue Eingaben) sind gewollt und trennen keine Reihe.

**Tests:**
- Vorwärtstest 33, davon 1 neu und 3 angepasst.
- Signalvergleich 25, davon 1 neu.
- App: 7 im Schutztest und 1 im Vorwärtstest neu.

## 30.12.2026 · Zweite Auswertung (P18): `aktuell_vor_29_11_2026`, 1 Monat

**Basis:**
- 9 Stände vom 21. bis 29.11., Endkurse vom 21. bis 29.12. Erste Reihe mit geprüften Schlusskursen; alle Stände sind gewertet.
- Offen: gegenläufig 152 (143 ohne Schlusskurs), gleichläufig 476 (446 ohne Schlusskurs).

| Reihe | Wertungen | Titel | Fair Value recht | Ziel recht | unentschieden |
|---|---:|---:|---:|---:|---:|
| Gegenläufig, diese Reihe | 2.297 | 386 | 629 | 1.185 | 483 |
| Gegenläufig, Vorversion | 3.046 | 845 | 1.033 | 1.274 | 739 |

Gleichläufig: 3.844 Wertungen, 639 Titel, 1.677 recht, 1.173 nicht recht, 994 unentschieden (58,8 % recht).

**Jeder Titel nur einmal** (sein erster Stand), gegen den Median der Region und zusätzlich gegen den Median der Branche:

| Richtung | Titel | Median Region | gestiegen | Median Branche | gestiegen | Vorversion (Region) |
|---|---:|---:|---:|---:|---:|---:|
| Ziel oben, Fair Value unten | 370 | +1,86 % | 61,9 % | +0,59 % | 55,1 % | +0,41 %, 52,6 % |
| Fair Value oben, Ziel unten | 17 | −2,31 % | 31,2 % | −0,28 % | 36,4 % | −0,55 %, 50,0 % |
| Beide oben | 518 | +1,26 % | 59,7 % | +1,13 % | 61,7 % | nicht gemessen |
| Beide unten | 121 | −1,61 % | 32,1 % | −0,11 % | 46,2 % | nicht gemessen |

„Gestiegen“ zählt nur Titel jenseits von ±2 %. Ein Titel kann in beiden gegenläufigen Richtungen vorkommen.

**Einordnung:**
- Widersprechen sich beide Modelle, lag das 12M-Ziel öfter richtig als in der Vorversion.
- Rund zwei Drittel davon sind Branche: Die 63 Titel aus „Electronic technology“ lagen im Median 11,0 % vor ihrer Region, die 68 Finanzwerte 1,9 % dahinter. Das Ziel enthält Trend und Analysten, der Fair Value nicht.
- Sind sich beide nach oben einig, bleibt der Vorsprung auch nach Abzug der Branche (+1,13 %). „Beide unten“ verliert ihn fast ganz.
- Für „Fair Value oben, Ziel unten“ sind 17 Titel zu wenig.

**Grenzen:**
- Ein Monat und ein Marktumfeld. Die 9 Startstände liegen innerhalb von 8 Tagen und überlappen fast vollständig, es ist praktisch eine einzige Beobachtung des Marktes. Keine Signifikanz behauptet.
- Die Reihe hat die Fair-Value-Regeln vor dem 29.11. Über die heutigen Regeln sagt sie nichts.
- Die Branche stammt aus dem heutigen Universum; Branchenmedian ab 20 Titeln, 24 Titel ohne Vergleich.
- Keine Änderung an Gewichten oder Regeln daraus. Nächster sinnvoller Blick: 3 Monate, für diese Reihe ab 20.02.2027.

## Neue Kennung bewertung_21_12_2026 (20.12.2026, P41)

`roic_quartal_eps_v1` (ROIC füllt genau ein fehlendes Quartal der Konsensbasis) ändert Prognosen. Im Probelauf änderte sich kein Fair Value. Weil der Fair Value die Prognose liest, gilt trotzdem eine neue Kennung, ausgelöst durch die Prüfsummen-Sperre `fv_regeln_pruefsumme_v1`. Der Eintrag in `FV_REGELN` hat die Zeit 21.12. 00:00 UTC; sie gilt nur für Stände ohne Kennung. Die Reihe der Kennung `bewertung_20_12_2026` heißt damit `aktuell_vor_21_12_2026`. Tests: 33 grün (3 angepasst, 1 Fall ergänzt).

## Neue Kennung bewertung_22_12_2026 (22.12.2026, P47)

Vertauschte Geschäftsjahre in Japan (`jahrestausch_edinet_v1`). Der Fair Value ändert sich bei 3 Titeln (7011, 8697, 8630), sonst bei keinem.

## Neue Kennung bewertung_23_12_2026 (22.12.2026, P36)

ROIC-Abschluss für Geschäftsjahre, die Yahoo nicht liefert (`roic_abschluss_v1`). Im Probelauf ändert sich der Fair Value bei 8 der 9 übernommenen Titel, größte Änderung easyJet −15 %.

## Neue Kennung bewertung_24_12_2026 (23.12.2026, P49)

Höchstens eine eigene Methode im Fair Value ergibt Verlässlichkeit „niedrig“ (`fv_eigene_methoden_v1`). Fair Value, Urteil und 12M-Ziel bleiben gleich. Verlässlichkeit und Quantum-Score ändern sich, deshalb beginnt eine neue Reihe.

## Neue Kennung bewertung_25_12_2026 (23.12.2026, P48)

Die Unternehmensphase hängt nicht mehr von der Datenquelle ab (`phase_reihe_v1`), und „Rückgang“ hebt den Fair Value nie an (`rueckgang_schutz_v1`). Im Probelauf ändern sich 65 Fair Values und 8 Urteile, deshalb beginnt eine neue Reihe.

## Neue Kennung bewertung_26_12_2026 (23.12.2026, P50)

Verkaufte Sparten: „Rückgang“ nur noch, wenn auch der fortgeführte Gewinn fällt (`rueckgang_fortgefuehrt_v1`), und EBITDA offen bei nachgewiesener Abschreibung auf eine aufgegebene Sparte (`ebitda_sparte_v1`). Im Probelauf ändern sich 3 Fair Values und 1 Urteil (DSFIR.AS → „Daten prüfen“).

## Neue Kennung bewertung_27_12_2026 (23.12.2026, P51)

Einmalgewinne werden auch am bereinigten Ist desselben Geschäftsjahres erkannt (`sondereffekt_vorjahr_v1`). Im Probelauf ändern sich 8 Fair Values und 3 Urteile.

## Neue Kennung bewertung_28_12_2026 (23.12.2026, P54 Paket 4)

Bruttomargen über 100 % bleiben offen (`bruttomarge_pruefung_v1`). Im Probelauf mit den Eingaben vom 23.12., 13:05 UTC, ändert sich 1 Fair Value (EVO.ST 1.520,93 → 1.327,68) und kein Urteil.

## Neue Kennung bewertung_29_12_2026 (23.12.2026, P57)

Buchwert je Aktie über alle Gattungen (`buchwert_gattungen_v1`), ROIC-Beträge bleiben bei Währungsumrechnung erhalten, Aktienbasis für den behaltenen Abschluss nachgetragen. Im Probelauf ändern sich 92 Fair Values und 10 Urteile, deshalb beginnt eine neue Reihe. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_30_12_2026 (23.12.2026, P58)

EBITDA einheitlich von ROIC (`ebitda_roic_v1`). Im Probelauf ändern sich 641 Fair Values und 18 Urteile, deshalb beginnt eine neue Reihe. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_31_12_2026 (23.12.2026, P59)

Trägt keine eigene Methode, bleibt der Fair Value offen (`fv_nur_analyst_v1`). Im Probelauf verlieren 43 Titel ihren Fair Value und damit ihr Urteil, alle anderen bleiben unverändert. Wegen der anderen Zusammensetzung beginnt eine neue Reihe. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_01_01_2027 (24.12.2026, P60)

Bei 296 von 1.342 Titeln beruht der Fair Value auf den letzten vier Quartalen statt auf dem Jahresabschluss (`vier_quartale_v1`). Im Probelauf ändern sich 86 Fair Values um mehr als 10 % (75 höher, 11 tiefer). Deshalb beginnt eine neue Reihe. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_02_01_2027 (24.12.2026, P64)

Fehlerkorrektur: Der Scanner rechnet mit dem neueren Kurs der Zeile (`kurszeit_zeile_v1`). 39 Fair Values ändern sich um mehr als 1 %, 3 um mehr als 5 %. Unter `bewertung_01_01_2027` (P60) entsteht keine Reihe, wenn beide Änderungen vor dem nächsten Precompute gemergt sind.

## Neue Kennung bewertung_03_01_2027 (24.12.2026, P65)

Fehlerkorrektur beim risikolosen Zins (`zins_letzter_wert_v1`). Der Stand vom 24.12., 04:15 UTC (`bewertung_02_01_2027`) rechnete bei 302 EUR- und 113 GBP-Titeln mit dem US-Ersatzzins und bildet eine eigene Reihe.

## Neue Kennung bewertung_04_01_2027 (25.12.2026, P71)

EBITDA operativ gerechnet (`ebitda_operativ_v1`), wenn die Quelle einen Wert unter dem operativen Ergebnis liefert. 156 Fair Values ändern sich, 22 um mehr als 5 %, dazu 8 Urteile. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_05_01_2027 (25.12.2026, P75)

Frühere Jahre der Zyklusreihe operativ gerechnet, Abschreibungsanteil aus dem letzten Abschluss bei fehlendem EBIT. 8 Fair Values und 3 Urteile ändern sich. Unter `bewertung_04_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_06_01_2027 (26.12.2026, P79)

Fehlerkorrektur: 42 gehaltene Yahoo-Abschlüsse gelten wieder. Im Probelauf ändern sich 39 ihrer Fair Values, 7 davon um mindestens 10 %, und 2 Urteile. Begründung: `fundamental_export/YAHOO_ABSCHLUSS.md`.

## Neue Kennung bewertung_07_01_2027 (26.12.2026, P79)

Fair Value offen bei mehr als 25 % neuen Aktien nach dem Bilanzstichtag (`neue_aktien_nach_abschluss_v1`). 11 Fair Values entfallen, 12 ändern sich über Vergleichsgruppen. Unter `bewertung_06_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_08_01_2027 (26.12.2026, P79)

Investec mit Buchwert je Aktie laut Geschäftsbericht (`buchwert_geschaeftsbericht_v1`), 1 Fair Value geändert. Die Reihe `bewertung_07_01_2027` bleibt entsprechend kurz. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_09_01_2027 (27.12.2026, P82)

Buchwert-Methode der Finanzwerte mit dem Gewinn der Stammaktionäre (`gewinn_stammaktionaere_v1`), 52 Fair Values um im Mittel 1,7 % niedriger. Unter `bewertung_08_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_10_01_2027 (27.12.2026, P80)

Aktienzahl aller Gattungen ab 5 % Abstand mit Beleg (`alle_gattungen_v2`), 27 Fair Values um im Median 5,4 % niedriger. Unter `bewertung_09_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_11_01_2027 (27.12.2026, P84)

Porsche SE mit gemeldetem Substanzwert statt EV/EBITDA, Ertragswert und Buchwert (`substanzwert_bericht_v1`); ein Fair Value ändert sich (56,16 auf 39,49 €). Unter `bewertung_10_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_12_01_2027 (27.12.2026, P81)

Fair Value offen nach großem Kauf oder Verkauf mit anderem Umsatzwachstum (`umbau_nach_abschluss_v1`); 10 Fair Values fallen weg, kein anderer ändert sich. Unter `bewertung_11_01_2027` entsteht nur dann eine Reihe, wenn vor dem Merge ein Precompute lief. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_13_01_2027 (27.12.2026, P86)

Marktdaten der Ergänzungsdatei gelten 7 statt 4 Tage ab Kurszeit (`marktdaten_frist_v2`); 149 Fair Values ändern sich gegenüber dem Lauf vom 27.12. Dessen Stand unter `bewertung_12_01_2027` enthält die abgelaufenen Marktdaten. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_14_01_2027 (28.12.2026, P89 und P90)

Nach dem Geschäftsjahresende zählt bis zu 120 Tage die Schätzung für das Folgejahr (`konsens_uebergang_v1`), der Pfund-Zins gilt 14 statt 10 Tage. 78 Fair Values ändern sich gegenüber dem Lauf vom 28.12. Begründung: `BEWERTUNG_RECHENWEG.md`.

## PEG mit Wachstum pro Jahr (28.12.2026, P92)

Keine neue Kennung, weil sich kein Fair Value ändert. Der Fingerabdruck der Zeile führt die Rechenart als `peg` (`peg_pro_jahr_v1`). 4 Urteile und 302 Gesamtnoten ändern sich. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_15_01_2027 (28.12.2026, P79)

Octave ohne Fair Value, weil die gemeldeten Quartale das EPS des Anbieters widerlegen (`eps_ohne_abschluss_v1`); kein anderer Fair Value ändert sich. Unter `bewertung_14_01_2027` stehen deshalb nur die Läufe zwischen den Merges. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_16_01_2027 (28.12.2026, P91)

7 japanische Titel mit Cash-Conversion aus EDINET, 7 Fair Values und 2 Urteile ändern sich (`cash_edinet_v1`). Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_17_01_2027 (28.12.2026, P82)

Buchwert, KBV und Eigenkapitalrendite der Finanzwerte ohne Vorzugsaktien und Nachranganleihen (`stammkapital_v1`). 61 Titel tragen die Kennzeichnung, 43 Fair Values und 2 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_18_01_2027 (29.12.2026, P97)

Jahresumsatz aus ROIC bei 8 US-Titeln, deren SEC-Umsatz nur ein Teil ist oder anders abgegrenzt (`umsatz_roic_jahr_v1`). 3 Fair Values ändern sich, kein Urteil. Begründung und Zahlen: `fundamental_export/UMSATZ_ROIC.md`.

## Neue Kennung bewertung_19_01_2027 (30.12.2026, P103)

Eigenkapital aus der Yahoo-Jahresreihe bei 25 US-Titeln (`eigenkapital_jahresreihe_v1`) und Gewinn je Aktie bei CaixaBank (`eps_jahresreihe_v1`). 5 Fair Values und 3 Urteile ändern sich. Begründung und Zahlen: `fundamental_export/JAHRESREIHE_ERSATZ.md`.

## Neue Kennung bewertung_20_01_2027 (30.12.2026, P95)

Cash-Conversion aus der Yahoo-Reihe, wenn die Investitionen von ROIC stark abweichen (`capex_abgleich_v1`). 9 Fair Values und 3 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_21_01_2027 (30.12.2026, P105)

Gewinn, Gewinn je Aktie und Eigenkapitalrendite von 110 Finanzwerten aus den letzten vier Quartalen (`vier_quartale_finanz_v1`). 107 Fair Values und 10 Urteile ändern sich, überwiegend nach oben. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_22_01_2027 (30.12.2026, P106)

Fehlendes ältestes Jahr der Zyklusreihe aus dem Originalbericht (`jahr_bericht_v1`). Nur SanDisk: Fair Value offen → 54,31 $, Urteil „Daten prüfen“ → „meiden“. Begründung und Zahlen: `fundamental_export/JAHR_BERICHT.md`.

## Neue Kennung bewertung_23_01_2027 (30.12.2026, P107)

Freier Cashflow vor Zinsen mit den Investitionen aus Yahoo, wenn ROIC sie nicht oder falsch abzieht (`fcff_abgleich_v1`). 2 Fair Values, 2 Urteile und 67 Gesamtnoten ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_24_01_2027 (31.12.2026, P112)

Beim Wachstum zählt das kleinere aus Dreijahresumsatz und Umsatzkonsens (`wachstum_erwartung_v1`). 197 Fair Values sinken, keiner steigt, 23 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_25_01_2027 (31.12.2026, P118)

Gesamtschulden laut Konzernbilanz bei sechs Titeln, deren Anbieterwert nur Leasing enthält (`schulden_bericht_v1`). 14 Fair Values und 2 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Strengeres Urteil „kauf“ ohne neue Kennung (31.12.2026, P121)

Seit `kauf_analystenziel_v1` verlangt „kauf“ zusätzlich ein Analystenziel von mindestens 10 % über dem Kurs. Der Fair Value ändert sich nicht, deshalb bleibt die Kennung `bewertung_25_01_2027`. Auswertungen nach `kauf_urteil` dürfen Stände davor und danach nicht mischen. Ob die Hürde schon galt, zeigt das Feld `kauf_analystenziel` in der Universumszeile. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_26_01_2027 (31.12.2026, P123)

Einmalgewinne in den letzten vier Quartalen werden begrenzt (`einmalgewinn_quartal_v1`). 26 Fair Values sinken, keiner steigt, 5 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_27_01_2027 (31.12.2026, P124)

Das erwartete Umsatzwachstum zählt Jahr für Jahr, wenn das zweite Jahr bremst (`wachstum_pfad_v1`). 84 Fair Values sinken, keiner steigt, 2 Urteile ändern sich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_28_01_2027 (31.12.2026, P116)

Der Fair Value bleibt offen, wenn die eigenen Methoden weniger als ein Drittel des Gewichts tragen (`fv_mindestgewicht_v1`). 12 Titel betroffen, alle übrigen Fair Values unverändert. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_29_01_2027 (31.12.2026, P109)

Freier Cashflow vor Zinsen bei Verlust oder Steuerertrag aus den Bestandteilen (`fcff_abgeleitet_v1`). 16 Fair Values und 4 Urteile ändern sich, Noten in beide Richtungen. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_30_01_2027 (01.01.2027, P123)

Belegte Einmalgewinne im Jahresabschluss zählen nicht mehr voll (`einmalgewinn_jahr_v1`). 8 Fair Values sinken, 3 Urteile ändern sich, alle übrigen Fair Values bleiben gleich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_31_01_2027 (01.01.2027, P120)

Die Umsatzerwartung der Analysten zählt auch bei Yen-Abschlüssen (`umsatzbasis_abschluss_v1`). 46 Fair Values sinken, 3 Urteile ändern sich, alle übrigen Fair Values bleiben gleich. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_01_02_2027 (01.01.2027, P109)

Investitionen aus dem Geschäftsbericht, wenn beide Anbieter einen Teil auslassen (`capex_bericht_v1`). Nur NextEra: Fair Value 54,65 → 53,90 $, Urteil unverändert. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_02_02_2027 (01.01.2027, P90)

Der Pfund-Zins gilt 30 statt 14 Tage. 78 Fair Values britischer Titel ändern sich (Median −2,9 %), drei Urteile. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_03_02_2027 (01.01.2027, P109)

Eigenkapital aus dem Geschäftsbericht. Ein Fair Value ändert sich (Münchener Rück 540 → 678 €), kein Urteil. Begründung: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_04_02_2027 (02.01.2027, P136)

Der Yen-Zins gilt 14 statt 7 Tage. 172 Fair Values japanischer Titel ändern sich (Median +8,3 %), neun Urteile. Begründung und Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_05_02_2027 (02.01.2027, P132)

Länderaufschlag China (`laenderaufschlag_china_v1`) für die 50 neuen Hongkonger Titel und PDD. Bei den bisherigen Titeln ändert die Regel nur das Urteil von PDD (kauf → beobachten); als Vergleichsfirmen verschieben die neuen 30 Fair Values und drei weitere Urteile. Neue Region „Hongkong“ statt „sonstige“, damit sich der Urteilsdeckel auswerten lässt (Marktabgleich ab 20 Titeln). Zahlen: `UNIVERSUM.md`.

## Neue Kennung bewertung_06_02_2027 (02.01.2027, P137)

Vergleichsfirmen zählen mit denselben Kennzahlen wie in ihrer eigenen Bewertung (`zeile_wie_bewertung_v1`). 16 Fair Values ändern sich um höchstens 1,5 %, 311 Gesamtnoten und 15 Urteile. Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_07_02_2027 (02.01.2027, P135)

Aktienzahl vom Bilanzstichtag, wenn der Abschluss fehlt oder die Gesamtzahl widerlegt ist (`alle_gattungen_v3`, `gesamtzahl_stichtag_v1`). 3 Fair Values ändern sich (Fox A, Kesko B, Trelleborg B), kein Urteil. Zahlen: `BEWERTUNG_RECHENWEG.md`.

## Neue Kennung bewertung_08_02_2027 (02.01.2027, P109)

Abschlüsse der früheren Notierung nach einem Börsenwechsel (`boersenwechsel_v1`). 2 Fair Values kommen dazu (General Motors, Kraft Heinz), beide „meiden“. Zahlen: `BEWERTUNG_RECHENWEG.md`.
