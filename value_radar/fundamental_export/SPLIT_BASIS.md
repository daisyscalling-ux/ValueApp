# Aktienbasis nach Splits (`split_basis_v1`)

Stand: 13.12.2026. Code: `split_basis.py`. Tests: `test_split_basis.py` (17 Fälle, im Workflow `fundamentals-daily.yml`).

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

- Kleine Faktoren (Gratisaktien 10 %, Spin-off-Anpassungen) bleiben unbereinigt, weil die Aktienzahl sie nicht von
  Rückkäufen trennt. Betroffen sind 11 Titel mit höchstens 10 % Abweichung, u. a. Air Liquide 6,08 statt etwa 5,53.
- Bei CVNA wäre das Yahoo-EPS 1,69 vermutlich richtig. Die Aktienzahl im 10-K umfasst aber nur Klasse A, deshalb fehlt der
  Beleg. Das EPS bleibt offen, bis der nächste Abschluss nach dem Split vorliegt.
- Gibt es keine heutige Aktienzahl, bleibt das EPS bei wesentlichem Split offen. Gemessen: 0 Fälle außer QH.
