# Aktienbasis nach Splits (`split_basis_v1`)

Stand: 30.12.2026. Code: `split_basis.py`. Tests: `test_split_basis.py` (31 Fälle, im Workflow `fundamentals-daily.yml`).

## Befund

Der Kurs ist split-bereinigt, der Gewinn je Aktie des letzten Abschlusses oft nicht. Liegt der Stichtag vor dem Split,
rechnen SEC-10-K und manche Yahoo-Jahresabschlüsse noch auf der alten Aktienzahl.

- SanDisk (8:1 am 20.11.2026): EPS 73,76 $ bei Kurs 85,59 $, also KGV 1,2. Richtig ist 9,22 $ (Konsens-Vorjahr 8,86 $).
- Folgen: Das Prognose-EPS wurde verworfen („Konsens weicht mehr als Faktor 2 ab“), das KGV war um den Faktor 8 zu niedrig.

Gemessen über alle 48 Dateien mit Split nach dem Stichtag des Abschlusses:

| Befund | Anzahl | Titel |
|---|---|---|
| Unbereinigt, durch Aktienzahl und Gewinn ÷ Aktienzahl belegt | 4 | SNDK, APH, DD (Reverse-Split 1:3), Keyence (6861.T) |
| Basis unklar, EPS offen | 2 | CVNA (Aktienzahl heute 3,2 × Abschluss bei Split 5:1), QH (EPS fehlte schon) |
| Bereits bereinigt | 31 | u. a. MNST, BKNG, alle EDINET-Titel |
| Faktor unter der Schwelle (Gratisaktien, Spin-off-Anpassung) | 11 | u. a. Air Liquide 1,1, S&P Global 1,057 |

Die bereinigten Werte stimmen mit dem Vorjahres-Ist der Analysten überein: SNDK 9,22 (Konsens 8,86), APH 1,67 (1,67), DD
−5,58 (Yahoo −5,61), Keyence 367,1 (367,1).

Ursache ist eigener Code: Die Bereinigung um Splits gab es bisher nur für EDINET- und SEC-Jahre der Reihe je Aktie, nicht
für den Jahresabschluss. Keyence kam über einen gehaltenen Wert (`eps_frueherer_abruf_v1`, Abruf 01.12.) hinein. Die
Prüfung „Split nach dem Abruf“ griff dort nicht, weil Yahoo den Abschluss am 01.12. noch unbereinigt lieferte.

## Regel

- F ist das Produkt der Splitverhältnisse (neue Aktien je alte) mit Datum nach dem Stichtag.
- Nur wesentliche Splits zählen: F ≥ 1,5 oder F ≤ 1/1,5.
- Beleg ist die Aktienzahl, q = heutige Aktienzahl ÷ Aktienzahl des Abschlusses. „≈“ heißt: Abweichung höchstens Faktor 1,25.
- Für jeden Fall gilt:

| Fall | Bedingung | Folge |
|---|---|---|
| bereits bereinigt | q ≈ 1 | nichts ändern, Status vermerken |
| unbereinigt | q ≈ F und EPS ≈ Gewinn ÷ Aktienzahl | EPS ÷ F, Aktienzahl × F |
| nur Aktienzahl alt | q ≈ F und EPS ≈ Gewinn ÷ (Aktienzahl × F) | nur Aktienzahl × F |
| unklar | sonst, auch ohne heutige Aktienzahl oder Gewinn | Jahresabschluss: EPS offen mit Grund und verworfenem Wert; Reihe: unverändert |

- Jede Änderung trägt `split_basis` (Methode, Faktor, Splits, Aktienzahlen, Werte vorher). Im Jahresabschluss gibt es
  zusätzlich einen Hinweis in `issues` und `split_bereinigung` in `field_sources`.
- Die Regel läuft vor der EPS-Prüfung (`eps_plausibel_v1`) und in `schulden_nachtragen` auf allen gespeicherten Dateien.
  Sie greift also ohne neuen Abruf.
- Ein schon geprüfter Abschluss mit gleichem Stichtag wird nicht erneut bereinigt, die Regel ist idempotent. Ein neuer
  Abschluss wird neu geprüft.

### Reihe je Aktie (`per_share.jahre`)

- Die Regel gilt nur für Yahoo- und Archivjahre. SEC- und EDINET-Jahre sind beim Export schon bereinigt.
- Jahre ohne eigene Aktienzahl folgen dem nächsten späteren Jahr mit demselben Faktor. Sie sind als „Beleg aus
  Nachbarjahr“ gekennzeichnet.
- Unklare Jahre werden nicht geöffnet. Über viele Jahre ändert sich die Aktienzahl auch durch Rückkäufe und Ausgaben.
  Ohne diese Einschränkung wären 295 Jahre offen gewesen, darunter bereits bereinigte wie Novo 2022.
- Die Prüfung „EPS ≈ Gewinn ÷ Aktienzahl“ ist nötig, weil Yahoo in der Reihe oft das EPS bereinigt, die Aktienzahl aber
  nicht (DHL, Siemens Energy, Brookfield 2024). Ohne sie wäre das EPS dort ein zweites Mal geteilt worden.
- Gemessen: 10 Jahre bereinigt (SNDK 4, Keyence 4, Brookfield 2022 und 2023), 7 Jahre nur die Aktienzahl (DHL 4,
  Siemens Energy 3).

## Probelauf

Grundlage sind die Bewertungseingaben aus Lauf 49131418980 vom 13.12.2026 und derselbe App-Rechenweg. Verglichen wurde
mit und ohne Regel.

- 109 Titel weichen in irgendeinem Feld ab, die meisten nur über Vergleichsgruppen (Forward-EPS-Rundung, `score_diagnostics`).
- Fair Value, Urteil oder Verlässlichkeit ändern sich bei 2 Titeln. Dazu kommen 2 Rundungen im Cent-Bereich (6857.T, 8591.T).

| Titel | vorher | nachher |
|---|---|---|
| SNDK | KGV 1,2; Prognose verworfen (Faktor 2, Vorjahr passt nicht) | KGV 9,3; Prognose verworfen (Konsens mehr als 3 × Vorjahr); Fair Value bleibt offen (Zyklusmitte) |
| APH | KGV 22,3; PEG 2,4; Value 21,9 | KGV 44,6; PEG 0,18; Value 37,2 (Konsens 2026 2,84 $ zu 1,67 $ im Jahr 2025, echtes Wachstum) |
| DD | EPS −1,86 | EPS −5,58 (Verlust, keine KGV-Wirkung) |
| CVNA | Fair Value 82, Urteil „beobachten“ | Fair Value offen, „Daten prüfen“ (EPS 8,45 lag um den Faktor 5 zu hoch) |
| 6861.T Keyence | KGV 8; Fair Value 12.029; Streuung 5,5 | KGV 40; Fair Value 11.271; Prognose-EPS 534 jetzt geprüft; Streuung 1,3 |

## Verzerrung

- Ein unbereinigtes EPS lässt einen Titel nach einem Split um den Faktor F zu billig aussehen (SanDisk KGV 1,2 statt 9,3).
  Junge Splits betreffen oft Titel nach starken Kursanstiegen. Ohne die Regel sähen gerade diese systematisch billig aus.
- Die Regel ändert nur belegte Werte und öffnet unklare. Sie gibt keinem Titel einen neuen Vorteil.

## Grenzen

- ~~Kleine Faktoren bleiben unbereinigt.~~ Seit 14.12.2026 geregelt, siehe `split_basis_klein_v1` unten.
- Bei CVNA wäre das Yahoo-EPS 1,69 vermutlich richtig. Die Aktienzahl im 10-K umfasst aber nur Klasse A, deshalb fehlt der
  Beleg. Das EPS bleibt offen, bis der nächste Abschluss nach dem Split vorliegt.
- Gibt es keine heutige Aktienzahl, bleibt das EPS bei wesentlichem Split offen. Gemessen: 0 Fälle außer QH.

## Offenes EPS auch gegen Anbieterwerte (`split_eps_offen_v1`, 14.12.2026)

Eigener Fehler aus `split_basis_klein_v1`, gefunden beim Abgleich des Laufs vom 14.12.:

- QIA.DE hat einen offenen Befund (Faktor 0,95, Aktienzahl 0,9931).
- Die App übernahm den Jahresabschluss nicht (Bericht USD, Notierung EUR).
- Deshalb blieb das gleich alte Anbieter-EPS (2,04 $, genau der verworfene Wert) im begründeten KGV.

Die App (`fundamental-supplement.ts`, Kopie in `risk_precompute/src/lib`) entfernt jetzt bei einem offenen Befund auch das EPS anderer Quellen, mit Grund. Voraussetzungen:

- gleiche Notierung;
- Datei höchstens 7 Tage alt;
- Stichtag des Befunds = Stichtag des Abschlusses;
- kein Abschluss, der mehr als 35 Tage neuer ist.

**Probelauf** (Eingaben des Laufs vom 14.12., Uhr fest auf 19:29 UTC): nur QIA.DE, Fair Value 47,71 → 50,08. Kein Urteil und kein Composite ändern sich.

## Kleine Faktoren (`split_basis_klein_v1`, 14.12.2026, Entscheidung des Nutzers)

### Befund

Am 14.12.2026 haben 8 Dateien einen kleinen Faktor nach dem Stichtag (1/1,5 < F < 1,5). Früher waren es 11; 3 Titel haben
inzwischen einen neueren Abschluss. q ist die heutige Aktienzahl ÷ Aktienzahl des Abschlusses.

| Titel | F | q | Art |
|---|---|---|---|
| AI.PA | 1,1 | 1,099 | Gratisaktien (1 je 10), durch die Aktienzahl belegt |
| RKT.L | 0,96 | 0,968 | Zusammenlegung, durch die Aktienzahl belegt |
| FDX | 1,241 | 0,980 | Abspaltung (FedEx Freight), nur der Kurs ist bereinigt |
| CMCSA | 1,067 | 0,955 | Abspaltung, nur der Kurs ist bereinigt |
| SPGI | 1,057 | 0,950 | Abspaltung, nur der Kurs ist bereinigt |
| HON | 0,9535 | 0,494 | Abspaltung, Aktienbasis ohnehin widersprüchlich („Daten prüfen“) |
| QIA.DE | 0,95 | 0,993 | Kapitalmaßnahme, Aktienzahl kaum verändert |
| JMAT.L | 0,75 | 0,965 | Kapitalmaßnahme, Verlust |

Bei Abspaltungen enthält das EPS des Abschlusses noch das abgespaltene Geschäft. Durch F teilen wäre falsch, das alte
EPS passt aber auch nicht zum heutigen Kurs. Das Vorjahres-Ist der Analysten taugt nicht als Beleg: Es ist bereinigt
(Air Liquide 5,80 gegen 6,08 bzw. 5,53).

### Regel

| Fall | Bedingung | Folge |
|---|---|---|
| belegt | q ≈ F auf ± 2 % (`KLEIN_TOLERANZ`), q näher an F als an 1, EPS ≈ Gewinn ÷ Aktienzahl auf ± 2 % | EPS ÷ F, Aktienzahl × F |
| EPS schon bereinigt | wie belegt, aber EPS ≈ Gewinn ÷ (Aktienzahl × F) | nur Aktienzahl × F |
| sonst | auch bei q ≈ 1 | EPS offen mit Grund und verworfenem Wert, bis ein Abschluss nach dem Ereignis vorliegt |
| unter Messgenauigkeit | \|ln F\| ≤ ln 1,02 | keine Prüfung |

- Die Toleranz ist enger als bei wesentlichen Splits (± 25 %). Rückkäufe verschieben die Aktienzahl um einige Prozent im
  Jahr und würden sonst als Beleg zählen.
- q ≈ 1 heißt bei kleinem F nicht „bereits bereinigt“: Das ist an der Aktienzahl nicht von einer Abspaltung zu
  unterscheiden. Hätte die Quelle den Abschluss schon bereinigt, bliebe das EPS bis zum nächsten Abschluss trotzdem offen.
- Kennzeichnung wie bisher in `annual.split_basis`, aber mit `method: split_basis_klein_v1`, Hinweis in `issues`.
- Die Reihe je Aktie bleibt bei kleinen Faktoren unverändert.

### Probelauf

Grundlage: Bewertungseingaben aus Lauf 49255435667 (1.342 Titel). Die neue Regel lief auf die eingebetteten
Ergänzungsdateien, danach derselbe App-Rechenweg wie main. Geändert sind nur die 8 Titel, sonst nichts.

| Titel | EPS | Fair Value | Urteil |
|---|---|---|---|
| AI.PA | 6,08 → 5,53 | 87,68 unverändert | meiden |
| RKT.L | 4,87 → 5,07 | 72,81 → 59,40 | kauf → beobachten |
| CMCSA | 5,39 → offen | 61,47 → 35,34 | kauf (bleibt) |
| FDX | 18,55 → offen | 248,46 → 262,93 | meiden |
| SPGI | 14,66 → offen | 395,22 → 394,96 | meiden |
| HON, QIA.DE, JMAT.L | → offen | unverändert | unverändert |

- Bei offenem EPS fehlen das begründete KGV (30 % des Gewichts, unter der Schwelle für offenen Fair Value) und die
  Prognose („Prognose nicht prüfbar“).
- RKT.L: Mit dem höheren EPS liegt das berichtete EPS weiter über dem Vorjahres-Ist der Analysten, und die Gewinnbasis
  wechselt auf den Konsens. Das Urteil hing vorher an dieser Schwelle.
- CMCSA: Ohne EPS bleiben nur EV/EBITDA und Analystenziel. Der Upside sinkt von 133 % auf 34 %, das Urteil bleibt „kauf“.

### Verzerrung und Grenzen

- Ohne Regel sahen Titel nach Gratisaktien um F zu billig aus und Titel nach Abspaltungen zu billig, weil das EPS das
  abgegebene Geschäft enthielt. Die Regel nimmt beides weg.
- Offene Kennzahlen heben heute den Value-Score, weil er über die verbleibenden Kennzahlen neu gewichtet (CMCSA 78 → 97,
  FDX 70 → 81, SPGI dagegen 47 → 28). Composite CMCSA 62 → 67. Das ist eine Eigenschaft des Value-Scores, nicht dieser
  Regel; ein eigener OPL-Punkt.
- Die Reihe je Aktie bleibt bei kleinen Faktoren unverändert, die Wachstumsraten innerhalb der Reihe sind dadurch in sich
  stimmig.

## Reihe je Aktie nach Abspaltungen (P100, 29.12.2026)

Jahre mit belegtem Abspaltungsfaktor (`abspaltung`, `abspaltung_yahoo_v1`) überspringt `reihe()`: Der Faktor steht am Jahr, die Rohwerte bleiben, die App rechnet um. Sonst würde doppelt umgerechnet. Regel und Messung: `BEWERTUNG_RECHENWEG.md`.

## Nachprüfung nach dem Splittag (30.12.2026)

**Befund (nächtliche Datenprüfung):** Am Splittag liefert Yahoo den bereinigten Kurs, aber noch die alte Aktienzahl. Dann gilt
q ≈ 1, und die Regel vermerkte „bereits bereinigt“. Weil ein geprüfter Abschluss nicht erneut geprüft wird, blieb der
Fehler bis zum nächsten Jahresabschluss stehen. Ursache ist eigener Code. Von 32 Abschlüssen mit diesem Vermerk sind 2 falsch:

| Titel | Split | Aktien beim Befund | Aktien heute |
|---|---|---:|---:|
| Hitachi Construction (TSE:6305) | 3:1 am 29.12.2026 | 206,8 Mio. | 620,3 Mio. |
| Hermès-ADR (OTC:HESAY, nicht im Universum) | 5:1 am 14.12.2026 | 1.046 Mio. | 5.218 Mio. |

**Regel:** Springt die heutige Aktienzahl gegenüber der beim Befund gespeicherten um den Splitfaktor (± 25 % wie bisher), wird
einmal neu geprüft. Geändert wird nur mit demselben Beleg wie sonst (Aktienzahl und Gewinn ÷ Aktienzahl), sonst bleibt der
alte Befund. Fehlt der Split inzwischen in der Quelle (HESAY), gilt der gespeicherte. Kennzeichnung: `split_basis.nachpruefung`.
Schwellen und kleine Faktoren sind unverändert.

**Probelauf** (Kopie von main, 30.12., Eingaben des Precompute 52618042799): genau diese 2 Dateien ändern sich.

| Kennzahl | vorher | nachher |
|---|---|---|
| Hitachi, KBV GJ 2026 in der Tabelle | 0,42 (falsch) | 1,25 |
| Hitachi, KBV GJ 2023 bis 2025 | 0,33 / 0,42 / 0,35 (falsch) | offen mit Grund |
| Hitachi, Gewinn je Aktie „Heute“ | 401,46 ¥ (falsch) | offen |
| Hitachi, Gewinn je Aktie und KGV GJ 2026 | offen | 114,69 ¥ und 15,3 |
| HESAY, Gewinn je Aktie des Abschlusses | 4,307 € | 0,861 € |

Fair Value, Noten und Urteile: 0 von 1.342 Titeln anders. Die Zählung der Tabellenlücken steigt bei KBV (133 → 134) und „Heute“
nur Gewinn je Aktie (90 → 91), weil falsche Werte offen werden.

**Verzerrung und Grenzen**
- Ein KBV auf alter Aktienbasis lässt einen Titel nach dem Split um den Faktor zu billig aussehen. Die Nachprüfung nimmt das weg.
- Am Splittag selbst bleibt die Aktienbasis falsch, bis Yahoo die neue Aktienzahl liefert. Hitachi stand am 29.12. deshalb mit
  einem Fair Value von 5.186 ¥ bei einem Kurs von 1.767 ¥ im Universum (heute 1.733 ¥). Das löst diese Änderung nicht. Behoben mit `split_markt_v1`, siehe unten.
- Jahre der Reihe ohne Gewinn je Aktie werden weiter nicht umgerechnet; die App lässt sie jetzt offen.

## Fair Value rund um den Splittag (`split_markt_v1`, 30.12.2026, P102)

**Befund:** Yahoo stellt Kurs, Aktienzahl und Analystenziel nicht gleichzeitig um. Gemessen am Datenverlauf:

| Titel | Split | Verlauf |
|---|---|---|
| Hitachi Construction | 3:1 am 29.12. | 29.12., 00:27 UTC: Kurs neu (1.759 ¥), Aktienzahl (206,8 Mio.) und Ziel (5.970 ¥) alt; um 16:01 UTC alles neu |
| Hermès-ADR (nicht im Universum) | 5:1 am 14.12. | Kurs neu ab 13.12., Ziel ab 14.12., Aktienzahl erst am 15.12.; der Split fehlte am 13.12. in der Liste und ab 15.12. wieder |
| SanDisk, Keyence | 8:1 und 5:1 im November | alles gleichzeitig |

Hitachi stand am 29.12. mit einem Fair Value von 5.186 ¥ bei einem Kurs von 1.767 ¥ im Universum.

**Entscheidung des Nutzers (30.12.2026):** Der Fair Value bleibt offen, bis Kurs und Aktienzahl zusammenpassen.

**Regel** (`split_markt.py`, Prüfung in der App: `splitMarkt`):
- Die Pipeline speichert den letzten Stand vor dem Split (`split_markt.vorher`). Einen Split erkennt sie an der Splitliste oder daran, dass Yahoo den Kurs zur selben Kurszeit um einen Splitfaktor umrechnet.
- Es zählen nur Splitfaktoren: Vielfache von 0,5 zwischen 1,5 und 50, auch als Zusammenlegung. Abspaltungen und Gratisaktien zählen nicht; Faktor 100 wäre ein Wechsel zwischen Pfund und Pence.
- Ein Wert gilt als umgestellt, wenn sein Verhältnis zum Vorstand näher am Faktor liegt als an 1. Das Analystenziel zählt mit, weil es in den Fair Value eingeht.
- Die App rechnet das selbst nach. Sind die Werte gemischt, ist der Fair Value offen, mit Grund und Urteil „Daten prüfen“.
- Sind alle umgestellt, trägt der Block `abgeschlossen`. Nach 30 Tagen endet die Regel in jedem Fall.

**Messung:** 10 Tagesvergleiche (20. bis 30.12.) mit je 1.259 bis 1.342 Titeln: ein Treffer (Hitachi am 29.12.), kein Fehlalarm. Mit den Eingaben vom 29.12. ändert sich genau Hitachi (5.186 ¥ → offen, „meiden“ → „Daten prüfen“), mit denen vom 30.12. kein Fair Value, keine Note und kein Urteil.

**Kennung:** Sie bleibt `bewertung_19_01_2027`, weil am aktuellen Stand kein Fair Value betroffen ist. Eine neue Kennung würde die Reihe im Vorwärtstest für alle Titel neu beginnen.

**Verzerrung und Grenzen**
- Ein neuer Kurs mit alter Aktienzahl lässt einen Titel nach einem Split um den Faktor zu billig aussehen, nach einer Zusammenlegung zu teuer. Die Regel nimmt beides weg und gibt keinem Titel einen Vorteil.
- Ein Kursrutsch von über 18 % (Faktor 1,5) bis 29 % (Faktor 2) in den Tagen der Umstellung kann die Zuordnung verfälschen.
- Fehlt der Split in der Liste und ändert sich zugleich die Kurszeit, erkennt die Regel ihn nicht.
- Das 52-Wochen-Hoch kann länger alt bleiben (Hermès-ADR mindestens 4 Tage). Es sperrt nicht, das Momentum kann in dieser Zeit falsch sein.
- Die Schwellen sind gesetzt, nicht kalibriert; es gab nur vier Splits zum Nachprüfen.

**Tests:** `test_split_markt.py` (7), App `tests/split-markt.test.mjs` (4).
