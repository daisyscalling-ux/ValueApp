# Wende-Radar

Stand: 11.12.2026. Entscheidung des Nutzers: **erst messen, dann bauen**, und zwar für **alle** Titel, nicht nur für Zykliker. Das Ergebnis wird eine eigene Liste „Wende“. Der Radar ist eine Beobachtungsliste, kein Kaufsignal, und hat keinen Einfluss auf den Score. Über eine spätere Score-Wirkung wird erst nach der Messung entschieden.

## Anlass

Micron stieg Anfang 2026 stark. Unser Werkzeug konnte das nicht erkennen. Bei Zyklikern und Wendefällen ist die Bewertung im Tal hoch (hohes oder negatives KGV, schwache Margen) und am Gipfel niedrig. Der Value-Score belohnt das Billige und ist damit für den Einstieg blind. Die Zyklusmitte (`zyklus_mitte_v1`) korrigiert nur den Gipfel.

## Schritt 1: Daten (`wende_daten_v3`, seit 12.12.2026)

**v1 (11.12.2026) gescheitert.** ROIC lehnte den Quartals-Endpunkt beim ersten Titel mit HTTP 402 ab; Quartale sind nicht im Tarif. *(Korrektur 20.12.2026: Quartale sind im Tarif. Die Probe vom 20.12. liefert für 71 von 71 Titeln HTTP 200. Meine Vermutung, `limit` 24 statt 20 habe die 402 ausgelöst, ist widerlegt, denn auch `limit` 24 liefert 200. Die Ursache vom 11.12. bleibt offen; siehe `ROIC_API.md`.)* Der Lauf brach wie vorgesehen nach einem Versuch ab. Der Endpunkt wird nicht erneut angefragt.

**v2 (Entscheidung des Nutzers): SEC für US-Titel.** `risk_precompute/wende_daten.py`, Workflow `wende-daten.yml` (nur manuell, `SEC_USER_AGENT`).

**v3 (11.12.2026): Kurse aus Yahoo.** Der erste v2-Lauf brach beim ersten Titel ab: Auch ROIC `stock-prices` lehnt mit HTTP 402 ab (Stufe `kurse`; 523 US-Kandidaten offen, 815 Titel ohne SEC-Zuordnung, meist Nicht-US). ROIC wird für Kurse nicht mehr angefragt. Die Tageskurse kommen jetzt aus der Yahoo-Chart-Schnittstelle. Das ist dieselbe Quelle, aus der Universum (`price_source: yfinance`) und Risikoscore ihre Kurse beziehen. Ein Abruf je Titel (6 Jahre Tageskurse), höchstens einer je Sekunde. Symbol (`NYSE:BRK.B` → `BRK-B`, nur US-Börsen), Währung und Wertpapierart (`EQUITY`) müssen zur Notierung passen, sonst wird die Reihe verworfen (`price_identity_mismatch`). Fehlende Tageskurse bleiben Lücken, nicht 0. Probe am 11.12. mit BRK-B: 1262 Tageskurse, 263 Wochen.

| Reihe | Quelle | Umfang |
|---|---|---|
| Quartale | SEC companyfacts (US-GAAP, Formulare 10-Q/10-K) | bis zu 28 Quartale: Umsatz (Konzept in Rangfolge, mitgeschrieben), Bruttogewinn, operatives Ergebnis, Nettogewinn, verwässertes EPS |
| Wochenkurse | Yahoo chart (`adjclose`, um Dividenden und Splits bereinigt) | rund 6 Jahre, letzter Kurs je ISO-Woche |

Regeln:
- **Erster Stand.** Je Quartal gilt der zuerst eingereichte Wert mit Einreichungsdatum und Accession. Spätere Änderungen zählen nicht; so sieht der Backtest, was damals bekannt war.
- **Q4 abgeleitet.** Q4 wird aus Geschäftsjahr minus drei lückenlose Einzelquartale gebildet, gekennzeichnet `q4_abgeleitet` und mit dem Einreichungsdatum des Jahresberichts. Das EPS für Q4 bleibt offen.
- **Widersprüche verworfen.** Haben die Fakten eines Quartals am selben ersten Einreichungstag zwei verschiedene Werte, wird die Periode verworfen. Ebenso werden vor Periodenende datierte Fakten verworfen.
- **Identität.** Geprüfte Identität aus `cf_risk_coverage.json`. CIK aus der SEC-Tickerliste (mehrdeutige Notierungen ausgeschlossen); sie muss zur CIK im Universum passen, sonst gilt `cikConflict`. Die CIK gehört zu `inputIdentity`.
- **Offen statt 0.** Fehlende Werte bleiben offen.
- **Herkunft und Abbruch.** Je Titel `sha256` für SEC- und Kursantwort. Fehler werden mit Stufe protokolliert (`sec` oder `kurse`); bei 401/402/403/429 bricht der Lauf ab.
- **Abstände.** SEC mindestens 0,6 s, Yahoo mindestens 1 s zwischen Anfragen. Ein ganzer Lauf über rund 520 Titel dauert damit etwa 15–20 Minuten.

**Umfang:** 517 von 1.342 Titeln haben eine CIK, darunter 109 Zykliker. Nicht-US-Titel bleiben im Backtest offen.

Tests: `test_wende_daten.py` mit 7 Fällen: erster Stand statt späterer Änderung, Q4-Ableitung und Lücke, Halbjahreswerte ausgeschlossen, Widerspruch am selben Tag, Konzept-Rangfolge, fremde CIK, fehlende Zuordnung, CIK-Konflikt, v1-Cache verworfen, Fehlerstufe mit Abbruch und Abkühlung, Wochenbildung, Ablage.

## Schritt 2: Messplan (vor Sicht der Daten festgelegt)

Damit die Regeln nicht an die Ergebnisse angepasst werden, stehen Signale, Zielgröße und Aufteilung hier **vor** dem ersten Datenabruf.

**Zeitpunkt der Kenntnis.** Ein Quartal gilt ab dem **Einreichungsdatum bei der SEC** als bekannt, genauer ab dem spätesten Einreichungsdatum seiner verwendeten Werte. Gegenprobe: Kenntnis erst eine Woche später.

**Signale je Titel und Stichtag** (Stichtage: jedes Quartalsende, Kurse zum Freitag davor):

| Kürzel | Signal | Regel |
|---|---|---|
| M | Marge dreht | **operative** Marge der letzten vier Quartale (TTM) steigt zweimal in Folge, nachdem sie zuvor gefallen war |
| T | Marge im Tal | operative TTM-Marge unter dem Mittel der verfügbaren Quartale (mindestens 12) |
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

**Änderung am Plan vom 12.12.2026, vor Sicht der Daten.** Die SEC weist kein EBITDA aus, daher gilt für M und T die operative Marge statt der EBITDA-Marge. Statt 60 Tagen Verzug gilt das echte Einreichungsdatum. Gemessen wird nur an US-Titeln. Die Basisrate („oberstes Fünftel“) bezieht sich auf das US-Universum.

**Verzerrungen, die das Ergebnis schöner machen können:**
- **Überlebende:** Gemessen wird das heutige Universum. Firmen, die nach einer vermeintlichen Wende verschwunden sind, fehlen. Treffer werden dadurch überschätzt. Das wird im Ergebnis genannt und nicht herausgerechnet.
- **Nachträglich geänderte Zahlen:** Kein Problem bei den Quartalen; sie stehen mit dem ersten Einreichungsstand. Die Kurse sind nachträglich um Dividenden und Splits bereinigt, was für Renditen gewollt ist.
- **Nur US:** Ergebnisse gelten zunächst nur für US-Titel und sind nicht ohne Weiteres auf Europa oder Japan übertragbar.
- **Keine Analystenrevisionen:** Revisionen sind vermutlich das stärkste Wendesignal, liegen aber erst seit 13.10.2026 als Tagesstände vor. Sie werden ab dann vorwärts gemessen und nicht rückwirkend geschätzt.
- **Mehrfachtests:** Bei 11 Signalen und Kombinationen ist ein Zufallstreffer wahrscheinlich. Deshalb die Prüfung im zweiten Zeitraum.

## Schritt 3: Backtest (`wende_backtest_v1`, seit 12.12.2026)

`risk_precompute/wende_backtest.py` rechnet den Messplan aus Schritt 2. Es läuft im Workflow `wende-daten.yml` direkt nach dem Datenabruf und schreibt `daten/wende/wende_backtest.json`. Solange Titel offen sind (`remainingCandidates` > 0), heißt das Ergebnis `vorlaeufig`. Fehlt die Datengrundlage oder hat sie eine andere Methode als `wende_daten_v3`, bleibt das Ergebnis `offen` mit Grund. Das Skript ändert keine Bewertung, keinen Score und keine Liste.

**Präzisierungen, festgelegt vor Sicht der Daten** (der Plan ließ sie offen):

| Punkt | Festlegung | Grund |
|---|---|---|
| G (Gewinn dreht) | **offen, nicht gemessen** | Die SEC weist Q4-EPS nicht aus. Ein Q4 durch Abzug wäre wegen wechselnder Aktienzahl falsch. Eine Ersatzgröße (z. B. TTM-Nettogewinn) wäre eine neue, nicht vorab festgelegte Regel. |
| Lückenlose Quartale | Beginn eines Quartals 1–8 Tage nach Ende des vorigen; eine Lücke beginnt die Kette neu | Geschäftsjahre mit 52/53 Wochen |
| M (Marge dreht) | TTM-Marge: m₋₁ > m₋₂ > m₋₃ und m₋₃ < m₋₄. Das Signal gilt genau beim zweiten Anstieg; ein dritter Anstieg ist keine neue Wende | Wortlaut „steigt zweimal in Folge, nachdem sie zuvor gefallen war“ |
| T (Marge im Tal) | mindestens 12 lückenlose Quartale; Vergleich mit dem Mittel aller TTM-Margen daraus | „mindestens 12“ bezieht sich auf Quartale |
| K (Kurs stark) | 40-Wochen-Schnitt mit mindestens 36 Wochenkursen; Kurs zum Stichtag höchstens 7 Tage alt | sonst offen statt geschätzt |
| B (Branche dreht) | Anteil M unter den Titeln derselben Branche, bei denen M messbar ist, mindestens 4 Titel | Titel ohne Daten zählen nicht als „keine Wende“ |
| Kombinationen | Ein falscher Teil macht die Kombination falsch, ein offener Teil (ohne falschen) lässt sie offen | Offen statt falsch |
| Starke Phase | **streng** über dem Wert, ab dem das oberste Fünftel beginnt; Gleichstand an der Grenze zählt nicht | Gleichstände würden die Trefferquote aufblähen |
| Zykliker | heutiges Playbook `cyclical` | eine historische Einteilung gibt es nicht; das ist eine weitere Verzerrung |

**Aufnahmeregel** wie geplant: Trefferquote im Entwicklungs- **und** im Prüfzeitraum über 20 %. Die Anzahl der Signale wird mitberichtet. Ob eine Mindestanzahl gelten soll, entscheidet der Nutzer nach dem Ergebnis; sie wird nicht nachträglich so gewählt, dass ein Signal besteht.

**Gegenprobe:** Das ganze Ergebnis wird ein zweites Mal mit einer Woche Verzug beim Einreichungsdatum gerechnet (`gegenprobe_eine_woche_verzug`).

**Tests:** `test_wende_backtest.py` mit 9 Fällen:
- Kenntnis ab Einreichung und mit Verzug, Lücke in der Kette
- M positiv, negativ, zu kurz, mit fehlendem Wert und bei Umsatz ≤ 0
- T erst ab 12 Quartalen; U unter 0 und ohne Beschleunigung
- Kursalter, zu kurzer Schnitt, fehlender Vorlauf
- Kombination mit offenem und falschem Teil
- Messung mit 20 erfundenen Titeln: Wende mit Kursanstieg ergibt Trefferquote 1,0 in beiden Zeiträumen und „besteht“; ohne Kurswirkung (Gleichstand) ergibt sie 0 und „besteht nicht“
- Branche unter 4 Titeln bleibt offen; nur Titel im Universum zählen; falsche Datenmethode gibt `offen`; offene Titel geben `vorlaeufig`

Laufzeit bei 520 Titeln: etwa 4 Sekunden.

## Schritt 4: Erstes Ergebnis (12.12.2026) und Entscheidung

**Lauf:** `wende_daten_v3` mit 507 US-Titeln, 13.787 Quartalen (davon 2.595 Q4 abgeleitet), 10.647 Beobachtungen. Die gemessene Basisrate liegt bei 19,9 %. 18 Titel haben keine US-GAAP-Quartale; das sind Auslandsemittenten mit 20-F wie ASML, BP und AstraZeneca. **Eigener Fehler:** v3 protokollierte sie in der Stufe `kurse` statt `sec`; behoben in v4.

**Ergebnis nach der v1-Regel** (Trefferquote in %, in Klammern die Fälle mit 52-Wochen-Vorlauf):

| Signal | Entwicklung 2021–23 | Prüfung 2024–25 | Überrendite 52 W (Median) | v1 besteht |
|---|---:|---:|---:|---|
| M | 18,1 (310) | 24,6 (244) | +0,3 | nein |
| T | 16,8 (798) | 20,6 (898) | −2,0 | nein |
| U | 18,2 (789) | 25,0 (637) | −0,2 | nein |
| K | 20,5 (2042) | 20,8 (1657) | +0,4 | ja |
| B | 34,0 (53) | 50,0 (8) | +5,3 | ja |
| M+U | 20,0 (75) | 30,4 (69) | +0,9 | nein |
| M+T | 14,3 (63) | 27,8 (97) | +1,3 | nein |
| M+U+K | 26,8 (41) | 37,5 (40) | +4,3 | ja |
| M+T+U+K | 16,7 (6) | 35,3 (17) | +3,6 | nein |

Die Gegenprobe mit einer Woche Verzug ändert die Quoten um höchstens 3 Prozentpunkte.

**Bewertung:** Formal bestehen drei Signale, belastbar ist keins.
- **K** liegt genau auf der Basisrate, sagt also nichts.
- **B** hat im Prüfzeitraum nur 8 Fälle.
- **M+U+K** ist in der Entwicklung nicht von Zufall zu unterscheiden (exakter Binomialtest p = 0,18).
- **Fast alle Signale** tragen nur 2024–25. Das passt eher zu einer einzelnen Marktphase als zu einer stabilen Regel.
- **Zykliker** haben schon ohne Signal eine Basisrate von 26 % (Entwicklung) und 29 % (Prüfung), weil sie stärker schwanken. Ihre höheren Trefferquoten sind deshalb zum Teil keine Signalwirkung.
- **Micron:** M und U kamen zum 30.06. und 30.09.2024, danach stieg der Kurs um 223 % bzw. 305 % in 52 Wochen. Ähnlich bei Western Digital und Seagate. Ein Einzelfall ist aber kein Beleg.

**Die v1-Regel war zu schwach:** Sie lässt ein Signal ohne Wirkung (K) durch und berücksichtigt weder die Fallzahl noch die höhere Basisrate der Zykliker.

**Entscheidung des Nutzers (12.12.2026):** länger messen und eine strengere Regel. Beides ist festgelegt, **bevor** die lange Historie abgerufen wird.

**Daten `wende_daten_v4`:**
- Bis zu 72 Quartale; die SEC-XBRL-Daten beginnen 2009–2011.
- 16 Jahre Tageskurse. Probe mit Micron: 4.032 Tageskurse ab Dezember 2010, 837 Wochen, 427 KB je Abruf.
- Die Entwicklung (vor 2024) deckt damit etwa 2011–2023 und mehrere Zyklen ab. Die Prüfung bleibt 2024–25, damit sie nicht nachträglich verschoben wird.
- Die Datei wächst von etwa 2,2 auf schätzungsweise 6 MB (gzip).

**Regel v2 (`wende_backtest_v2`):** Ein Signal besteht für eine Gruppe (alle Titel, Zykliker, übrige Titel), wenn **in beiden Zeiträumen** gilt:
1. mindestens 30 Fälle mit messbarem 52-Wochen-Vorlauf,
2. Trefferquote über der Basisrate **derselben Gruppe im selben Zeitraum**,
3. exakter Binomialtest (einseitig) gegen diese Basisrate mit p < 0,05.

Die v1-Regel wird als `besteht_v1` mitgeschrieben, entscheidet aber nicht mehr. Bei 10 messbaren Signalen in 3 Gruppen liegt die Wahrscheinlichkeit, dass ein wirkungsloses Signal zufällig in beiden unabhängigen Zeiträumen besteht, bei etwa 0,25 %. Über alle 30 Prüfungen sind das zusammen höchstens etwa 7 %. Das wird im Ergebnis genannt. Signale und Schwellen bleiben unverändert.

**Zusätzliche Verzerrung:** Je früher das Jahr, desto stärker wirkt der Überlebenden-Fehler, denn 2012 gab es viele heutige Titel noch nicht, und gescheiterte Firmen fehlen ganz. Die Entwicklung wird dadurch eher geschönt. Die v2-Regel verlangt deshalb auch den Prüfzeitraum.

## Schritt 5: Ergebnis mit langer Historie (12.12.2026): kein Signal belegt

**Lauf:**
- `wende_daten_v4`: 508 US-Titel, 32.112 Quartale (davon 3.693 Q4 abgeleitet). 17 Titel ohne US-GAAP-Quartale, jetzt korrekt in der Stufe `sec`.
- `wende_backtest_v2`: 30.988 Beobachtungen; Entwicklung 2011–2023, Prüfung 2024–25.
- Basisraten: alle 19,9 % und 19,9 %, Zykliker 23,2 % und 29,1 %, übrige 19,1 % und 17,5 % (jeweils Entwicklung und Prüfung).

**Regel v2: Kein Signal besteht**, in keiner Gruppe, auch nicht in der Gegenprobe mit einer Woche Verzug.

| Signal | Entwicklung: Quote / Basis (Fälle, p) | Prüfung: Quote / Basis (Fälle, p) |
|---|---|---|
| M | 19,5 / 19,9 (1021, 0,64) | 24,6 / 19,9 (244, 0,04) |
| T | 19,8 / 19,9 (3567, 0,56) | 22,0 / 19,9 (803, 0,07) |
| U | 19,4 / 19,9 (3385, 0,78) | 25,0 / 19,9 (637, 0,001) |
| K | 19,7 / 19,9 (10531, 0,75) | 20,8 / 19,9 (1658, 0,19) |
| B | 27,7 / 19,9 (170, 0,009) | 50,0 / 19,9 (8, 0,06) |
| M+U | 19,9 / 19,9 (267, 0,53) | 30,4 / 19,9 (69, 0,03) |
| M+T | 17,7 / 19,9 (316, 0,85) | 29,6 / 19,9 (98, 0,01) |
| M+U+K | 23,0 / 19,9 (161, 0,19) | 37,5 / 19,9 (40, 0,008) |
| M+T+U+K | 22,2 / 19,9 (36, 0,43) | 44,4 / 19,9 (18, 0,02) |

Zykliker allein, M: Entwicklung 24,1 / 23,2 (187, p 0,42), Prüfung 46,0 / 29,1 (50, p 0,009).

**Deutung:**
- **Einzelsignale:** Über 13 Jahre Entwicklung liegen alle Einzelsignale auf der Basisrate, und das bei Tausenden Fällen. Fehlende Fallzahl ist also nicht die Ursache; die Signale sagen dort schlicht nichts voraus.
- **2024–25:** Dass fast alles in diesem Zeitraum trägt, ist eine Marktphase (Erholung nach 2022, KI-Halbleiter), keine stabile Regel.
- **Kombinationen:** Auch die beste, M+U+K, schwankt je Jahr zwischen 13 % und 44 % und liegt in der Entwicklung nicht belastbar über der Basis (p = 0,19).
- **Branchenbreite B:** Sie besteht in der Entwicklung (27,7 %, p = 0,009). Im Prüfzeitraum ist sie mit 8 Fällen nicht prüfbar; sie gilt deshalb nach der Regel nicht als belegt. Ein Hinweis für später, kein Befund.

**Folge nach dem vorab festgelegten Plan:** Kein Signal kommt in eine Liste „Wende“. Der Radar wird nicht gebaut, und kein Score und keine Bewertung ändern sich. Datengrundlage und Backtest bleiben im Repo, der Workflow bleibt manuell.

**Was offen bleibt:**
- **Analystenrevisionen** liegen seit 13.10.2026 als Tagesstände vor. Frühestens Ende 2027 gibt es genug Vorlauf für eine Vorwärtsmessung.
- **Branchenbreite B** ließe sich mit einer längeren Prüfzeit erneut messen, frühestens Ende 2027.
- Beides würde vorab festgelegt und in derselben Strenge gemessen.
- **Micron 2024:** M und U kamen rechtzeitig. Im Durchschnitt aller Titel und Jahre ist ein solches Signal aber nicht mehr wert als Zufall. Ein gelungenes Beispiel ist kein Beleg.
