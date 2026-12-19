# Überfällige Jahresabschlüsse (`annual_overdue_120d_v3`)

Stand: 30.11.2026, Wunsch des Nutzers. Reine Prüfung und Hinweis, `scoreContribution: 0`.

## Wie ein neuer Abschluss hineinkommt
`fundamentals-daily` fragt jeden Morgen (6:37 UTC) alle Universumstitel ab.

- **Quellen:** Yahoo liefert Jahres-GuV, Bilanz und Cashflow. Bei US-Firmen kommen die SEC-Daten (10-K) dazu; sie ersetzen
  Yahoo, sobald sie mindestens so neu sind. Vor den strukturierten SEC-Daten gelten geprüfte Mitteilungen der Emittenten
  (`reviewed/`).
- **Kein Rückschritt:** Ein älterer oder fehlender Abschluss überschreibt nie einen neueren (`preserve_annual`).
- **Lieferstatus:** `annualSupply` im Index hält fest, ob der Abschluss vorhanden und frisch ist. Bisher fehlte aber eine
  Prüfung, ob nach dem Ende eines Geschäftsjahres auch tatsächlich ein neuer Abschluss gekommen ist.

## Regel
- **Zuletzt beendetes Geschäftsjahr:** Ende des laufenden Geschäftsjahres laut Konsens (`estimates`, 0y) minus ein Jahr.
- **Status:**

  | Status | Bedingung |
  |---|---|
  | `aktuell` | Abschluss höchstens 20 Tage vor diesem Stichtag (52/53-Wochen-Jahre) oder neuer |
  | `frist_laeuft` | sonst, solange das Geschäftsjahr höchstens 120 Tage zurückliegt |
  | `ueberfaellig` | sonst, wenn das Geschäftsjahr länger als 120 Tage zurückliegt |
  | `offen` mit Grund | kein Abschluss, kein Konsens, Konsens älter als 30 Tage oder widersprüchliche Stichtage |

- **Begründung der 120 Tage:** Die SEC verlangt den 10-K nach 60 bis 90 Tagen, in der EU und in Japan sind 90 bis 120 Tage
  üblich. Kürzer würde europäische Firmen fälschlich melden.
- **Grenze:** Das Geschäftsjahresende kommt aus dem Konsens. Ohne Konsens (Nebenwerte) bleibt der Status offen.

## Wo es erscheint
- **Pipeline:** `coverage.json` enthält `annual_overdue` (Titel mit Stichtagen und Tagen) und `annual_due` (Anzahl in der
  Frist). Im Lauf-Log steht eine Warnung, sobald ein Titel überfällig ist; der Lauf scheitert daran nicht.
- **App:** `src/lib/abschluss-frist.ts` rechnet beim Lesen mit denselben Konstanten neu und übernimmt keine Markierung. Die
  Einzelanalyse zeigt unter „Berechnung und Datenqualität“:
  - bei `ueberfaellig` den Hinweis „Jahresabschluss überfällig: Das Geschäftsjahr endete am … (vor … Tagen) …“, gelb;
  - bei `frist_laeuft` „Abschluss wird bis etwa … erwartet“.

## Messung (30.11.2026, Universum)

| Status | Titel |
|---|---|
| aktuell | 1.312 |
| Frist läuft (zum Beispiel Agilent, Applied Materials, Deere, Compass) | 15 |
| überfällig | 0 |
| offen: Abschluss fehlt | 8 |
| offen: Geschäftsjahresende unbekannt | 4 |
| keine Datei | 1 |

## v2: verworfener Jahresblock (19.12.2026, OPL P14, Entscheidung des Nutzers)

**Fehler in v1:**
- Yahoo-Blöcke werden verworfen, wenn die jüngste Tabelle älter als 460 Tage ist oder der Umsatz fehlt (`annual_diagnostics`).
- Fehlte dann auch ein gehaltener Block, meldete v1 nur „Jahresabschluss fehlt“.
- Ein überfälliger Abschluss liegt aber mindestens 365 + 120 = 485 Tage hinter dem alten Stichtag. v1 konnte ihn in diesen Fällen also nie erkennen.
- Die Meldung „0 überfällig“ (OPL P14, 15.12.) war darum unvollständig.

**Regel v2:**

| Fall | Stichtag | Kennzeichnung | Status |
|---|---|---|---|
| gültiger Jahresblock | `annual.end` | `abschluss_quelle: block` (App `abschlussQuelle`) | wie v1 |
| kein Block, Diagnose `statement_outdated_or_incomplete` ohne gewählten Block, Stichtag gültig und nicht in der Zukunft | `annual_diagnostics.latest_income_table_end` | `abschluss_quelle: diagnose` | `frist_laeuft` oder `ueberfaellig` wie v1 |
| derselbe Fall, Stichtag passt zum letzten Geschäftsjahr | dieser Stichtag | `diagnose` | `offen`: „Jahresabschluss der Quelle unvollständig“, **nicht** `aktuell` |
| jede andere Diagnose (`provider_table_empty`, `partial`, fehlend, widersprüchlich) | – | – | `offen`: „Jahresabschluss fehlt“ |

**Verzerrung:**
- Der Stichtag der Diagnose wird nur genutzt, um Verzug zu erkennen, nie, um einen Titel als aktuell auszuweisen.
- Ein verworfener Block mit passendem Jahr hieße sonst „aktuell“, obwohl die Bewertung ohne Jahresabschluss rechnet.

**App:**
- `roic.ts` reicht `annual_diagnostics` in `_je_aktie_quelle` durch (Kopie in der Pipeline identisch).
- Die Einzelanalyse nennt bei `diagnose` den verworfenen Block und dass die Bewertung ohne Jahresabschluss rechnet. Den Fall „Quelle unvollständig“ zeigt sie gelb.

**Grenze:**
- Bei einer Umstellung des Geschäftsjahres steht im Konsens schon das neue Ende. Vermutlich ist das bei FERG (Quelle zuletzt Juli) und LSE:IGG (Quelle zuletzt Mai) so; der Konsens nennt jeweils Dezember. Extern geprüft ist das nicht.
- Diese Titel erscheinen als überfällig, solange die Quelle den Übergangsabschluss nicht liefert.
- Das ist ein echter Datenrückstand in unserer Quelle, aber nicht unbedingt ein Versäumnis der Firma.

**Messung 19.12.2026** (1.753 Dateien auf main, v1 gegen v2):

| Status | v1 | v2 |
|---|---|---|
| aktuell | 1.613 | 1.613 |
| Frist läuft | 22 | 25 (+ Fast Retailing TSE:9983, OTC:FRCOF, OTC:FRCOY; der Yuho liegt laut EDINET seit 27.11. vor) |
| überfällig | 0 | 4 (NYSE:FERG, NYSE:SKYD, LSE:IGG, OCTV-SDB.ST) |
| offen | 118 | 111 |

- Unter den offenen Fällen in v2 sind 5 mit „Quelle unvollständig“: EURONEXT:EXO, MIL:TRN, NYSE:RKT, OSL:SB1NO, STO:TREL_B. In v1 hießen sie „Jahresabschluss fehlt“.
- Die übrigen offenen Fälle:
  - 91 ohne Konsens, davon 3 mit dem Stichtag aus der Diagnose (ASX:MBK, COLO-B.CO, TREL-B.ST);
  - 12 ohne Abschluss;
  - 3 mit unbekanntem Geschäftsjahresende.

**Prüfung nach dem Lauf** (`fundamentals-daily`, `coverage.json` vom 19.12.2026, 13:32 UTC):
- Überfällig: 4, wie im Probelauf.
- Frist läuft: 26 statt 25. Der Unterschied ist NYSE:CCL: Der Konsens sprang am 19.12. um 12:43 UTC auf das Geschäftsjahr 2027 um, das Geschäftsjahr 2026 endete am 30.11. Das ist ein normaler Jahreswechsel und keine Wirkung von v2.

## v3: umgestelltes Geschäftsjahr (19.12.2026, OPL P14, Entscheidung des Nutzers)

**Anlass: FERG.**
- Ferguson hat das Geschäftsjahr von Juli auf Dezember umgestellt. Die Quartale in den Daten wechseln nach dem 31.10.2025 auf Kalenderquartale (31.03., 30.06.).
- Yahoo, ROIC und die SEC-Regel (volles Jahr von 330 bis 400 Tagen) kennen als letztes volles Jahr den 31.07.2025.
- Ein volles Jahr zum 31.12.2025 gibt es nicht, nur einen Übergang von 5 Monaten. Der erste volle Abschluss ist der zum 31.12.2026; der 10-K kommt etwa im Februar oder März 2027.
- v2 meldete „überfällig“. Das war irreführend; ein Fehler im eigenen Code lag nicht vor.

**Regel v3:** Weicht der Stichtag des letzten Abschlusses um mehr als 20 Tage (`ABSCHLUSS_GJ_TOLERANZ_TAGE`, unabhängig vom Jahr, `tagesabstand_im_jahr`) vom Geschäftsjahresende des Konsenses ab, gilt:
- Status `offen` mit dem Grund „Geschäftsjahr vermutlich umgestellt (bisher TT.MM., Konsens TT.MM.)“.
- Der Fall gilt nie als aktuell und nie als überfällig.
- Das gilt für gültige Blöcke und für den Stichtag aus der Diagnose.

**Verzerrung:**
- Eine Firma, die umstellt und zugleich wirklich in Verzug ist, erscheint als offen statt als überfällig.
- Sie bleibt aber sichtbar und wird nie geschönt. Im Text steht, dass sich ein Verzug nicht beurteilen lässt.
- Ein späteres Ende mit falscher Monatsangabe im Konsens würde ebenso offen. Das ist gewollt: Ein widersprüchlicher Stichtag ist kein Beleg für Verzug.

**Messung 19.12.2026** (1.753 Dateien, v2 gegen v3, gleiche Daten):

| Status | v2 | v3 |
|---|---|---|
| aktuell | 1.611 | 1.611 |
| Frist läuft | 26 | 26 |
| überfällig | 4 | 2 (NYSE:SKYD, OCTV-SDB.ST) |
| offen | 112 | 114 (+ FERG 31.07. → 31.12., LSE:IGG 31.05. → 31.12.) |

Sonst ändert sich kein Titel.

**Grenzen:**
- Bei IGG ist die Umstellung schwächer belegt: Der Konsens nennt Dezember, und für das laufende Jahr gibt es keinen Vorjahres-EPS. Quartalsdaten fehlen.
- Extern geprüft ist keiner der beiden Fälle (keine Anfragen an sec.gov aus dem Container).

## Befunde zu den verbleibenden Überfälligen (19.12.2026)

Gemeldet sind nach v3 noch 2 Titel. Beide bleiben ohne Codeänderung; das ist die Entscheidung des Nutzers für SKYD.

| Titel | Befund | Bewertung | Nachprüfen |
|---|---|---|---|
| NYSE:SKYD (Skydance, ISIN US69932A2042, CIK 2041610) | Der 10-K für 2025 ging am 25.02.2026 ein (Accession 0002041610-26-000011). Volle Jahre enthält er laut unserer SEC-Reihe (`daten/sec_jahre`) nur für 2023 und 2024. 2025 ist nach der Fusion im August 2025 vermutlich in einen Vorgänger- und einen Nachfolgerzeitraum geteilt; die Regel für ein volles Jahr (330 bis 400 Tage) greift deshalb nicht. Extern nicht geprüft, keine Anfragen an sec.gov aus dem Container. | Kein Verzug der Firma, aber auch kein volles Jahr 2025 in unseren Quellen. Die Meldung „überfällig“ bleibt, bis der 10-K für 2026 kommt (etwa Februar 2027). | März 2027 |
| OCTV-SDB.ST (Octave Intelligence plc, SEK-Notierung, Berichte in USD) | Quartale bis 30.09.2026 liegen vor, der Jahresabschluss 2025 fehlt bei Yahoo. Keine weitere Notierung im Universum, keine ROIC- oder SEC-Daten. | Echte Lücke in unserer Quelle. „Überfällig“ ist richtig. | mit jedem Lauf |

## Tests
- `test_abschluss_frist.py`: 11 Tests (v2 5, v3 4) in `fundamentals-daily`.
- `tests/abschluss-frist.test.mjs`: 7 Tests (v2 3, v3 2) in `npm test`.
