# Überfällige Jahresabschlüsse (`annual_overdue_120d_v1`)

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

## Tests
`test_abschluss_frist.py` (2) in `fundamentals-daily`, `tests/abschluss-frist.test.mjs` (2) in `npm test`.
