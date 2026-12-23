# Größere Änderungen im Universum (Startseite, seit 25.11.2026)

**Anlass:** Analog Devices zeigte in der Einzelanalyse einen Fair Value von 504 $, im Scanner noch 182 $. Der Grund war der neue Jahresabschluss vom 24.11. Der Nutzer wünscht eine Startseite, die solche größeren Änderungen mit Grund und Quelle listet.

**Ablauf:** Workflow `aenderungen` nach jedem `precompute-3tage`, Skript `aenderungen.py`, Methode `universe_changes_v1`.
- Es vergleicht die Universumszeilen mit dem zuletzt gespeicherten Stand (`daten/aenderungen/stand.json`). Daraus schreibt es `daten/cf_aenderungen.json` mit den Einträgen der letzten 7 Tage.
- Gleiche Notierung ist Pflicht (ISIN und Währung gleich), sonst gibt es keinen Vergleich.
- Ist der Universumsstand unverändert, passiert nichts.

**Schwellen (Entscheidung des Nutzers):** Ein Titel kommt auf die Liste bei

| Kennzahl | Schwelle |
|---|---|
| Fair Value | ±10 % |
| 12M-Ziel | ±10 % |
| Composite | ±10 Punkte |
| Quantum | ±10 Punkte |
| Fair Value oder Ziel | Wechsel zwischen Wert und offen |

Eine Kursbewegung allein löst keinen Eintrag aus.

**Grund (automatisch, Entscheidung des Nutzers; mehrere möglich, nie geraten):**

| Grund | Erkennung | Quelle |
|---|---|---|
| neuer_abschluss | Stichtag des Jahresabschlusses geändert | Bericht (SEC/Yahoo) mit Veröffentlichung und Accession, nur bei passendem Stichtag und https |
| neuer_konsens | Prognose-EPS ±5 %, Status/Methode geändert, oder Analystenziel ±5 % | Yahoo Analysten |
| phase / modell | Unternehmensphase oder Bewertungsmodell gewechselt | – |
| methode | Fingerabdruck der App-Kopien (Rechenweg) geändert | Vergleich der Commits auf GitHub |
| daten | Gewinn oder Buchwert je Aktie ±5 % ohne neuen Abschluss, oder Aktienbasis geändert | – |
| kernmethoden / methodenwert | andere Methoden im Kern des Fair Value (Plausibilitäts- und Median-Filter), sonst eine Methode ±10 % | – |
| ziel_teil | Teil des 12M-Ziels ±10 % (fundamental, Analysten, Momentum) | – |
| kategorie | Teilscores ±10 Punkte (bei Composite/Quantum) | – |
| kurs | Kurs ±10 % | – |
| schutzregel (seit 19.12.2026) | Schutzregel der Korrekturen (Zykliker, Finanzwerte) oder Zyklusmitte-Schutz greift neu oder entfällt; Anteil der Ausnahme bei ausgefallenem Buchwert ±10 Pp. | – |
| unbekannt | keine Regel passt: „Grund nicht erkannt“ | – |

**Probelauf:** Stände von main nacheinander verglichen, 23. → 24. → 25.11.2026.
- 24.11.: 55 Titel, 2 ohne erkannten Grund. Diesen Tag prägten die Methodenänderungen (Phase, Leasing); im Probelauf war der Fingerabdruck gleich, im echten Lauf erscheint „methode“.
- 25.11.: 37 Titel, 1 ohne erkannten Grund.
- Häufigste Gründe: wechselnde Kernmethoden (14), Teil des 12M-Ziels (15), neuer Konsens (7).
- Dateigröße nach 2 Tagen 40 KB.
- In der ersten Fassung (nur Abschluss, Konsens, Phase, Methode, Kurs) blieben 24 von 37 Einträgen ohne Grund. Danach kamen Kernmethoden, Datenkorrektur, Teile des Ziels und Teilscores dazu.

**Grenzen:**
- Nur Kontext: `scoreContribution` 0, kein Kauf- oder Verkaufssignal.
- Der Grund beschreibt, welche Eingänge sich bewegt haben. Ob eine Änderung inhaltlich gerechtfertigt ist, prüft die Liste nicht.
- Der erste Lauf legt nur den Stand an.

**Tests:** `test_aenderungen.py` prüft:
- Schwellen genau an der Grenze und den Wechsel offen ↔ Wert;
- neuer Abschluss mit Quelle (ADI-Fall), dabei keine Datenkorrektur gemeldet;
- unveränderter Stand und das Fenster von 7 Tagen;
- andere ISIN;
- Methode mit Vergleichslink, Kernmethoden, Kurs, „unbekannt“;
- Datenkorrektur;
- Quelle nur bei passendem Stichtag und https;
- fehlendes Universum.

## 19.12.2026 · Grund „Schutzregel“

**Anlass:** Micron stand am 19.12. mit „Grund nicht erkannt“ in der Liste (Fair Value 658,81 → 503,99). Ursache war die Schutzregel der Zykliker-Korrekturen, die wieder griff; solche Wechsel verglich die Liste nicht.

**Regel:** Der Stand speichert je Titel `schutz` aus `fv_korrektur_schutz` (geschützt, Anteil und Faktor der Ausnahme, Vergleichswert, Finanzwert ja/nein) und `fv_zyklus_mitte` (geschützt, Vergleichswert). Grund `schutzregel`, wenn
- die Schutzregel neu greift (mit Hinweis, falls vorher die Ausnahme bei ausgefallenem Buchwert galt) oder entfällt;
- der Anteil der Ausnahme sich um mindestens `SCHUTZ_ANTEIL_DIFF = 0,10` ändert;
- der Zyklusmitte-Schutz neu greift oder entfällt.

Ein Stand ohne diese Felder (vor dem 19.12.) ergibt keinen solchen Grund; der erste Lauf danach meldet ihn also noch nicht. Die App (`src/lib/aenderungen.ts`) nimmt die Art `schutzregel` an und nennt sie „Schutzregel“.

**Probelauf** (Universum 18.12. 02:50 → 19.12. 00:15, 158 Einträge): „Grund nicht erkannt“ 4 → 2 (MU und AAL jetzt erklärt; AMD und CRWV bleiben offen). 24 Einträge tragen den neuen Grund, 22 davon zusätzlich zu einem anderen.

**Tests:** `test_schutzregel_als_grund` (Micron-Fall, Wegfall mit Teilanteil, Anteil unter und über der Schwelle, Finanzwert, Zyklusmitte in beide Richtungen, alter Stand ohne Felder, ungültige Felder).

**Nachprüfung 21.12.2026:** 7 Stände (19.12. 21:01 bis 21.12. 04:08 UTC), 2 echte Wechsel: VMRK (Finanzwert-Korrekturschutz entfällt, Fair Value 40,75 → 40,77) und CRWD (Zyklusmitte-Schutz entfällt, 256,42 → 256,73). Beide liegen unter der Schwelle von 10 % und erscheinen daher nicht in der Liste, richtig so. Die Grundtexte aus den echten Ständen stimmen. Details in `BEWERTUNG_RECHENWEG.md`, Abschnitt Schutzregel v2.

## Stand des letzten Laufs je Eintrag (aktueller_stand_v1, 24.12.2026, P64)

Ein Eintrag zeigt Werte und Urteil seines Tages. Am 23.12. wichen 42 von 430 Einträgen im Urteil und 161 im Fair Value (über 1 %) vom letzten Lauf ab. Jeder Eintrag trägt deshalb `aktuell` (Stand, Kurs, Fair Value, Urteil). Die App zeigt es nur bei einer Abweichung. Fehlt der Titel im Lauf oder weicht die Währung ab, bleibt das Feld weg.
