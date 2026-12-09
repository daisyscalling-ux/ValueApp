# 09.12.2026 · SEC-Meldungen 8-K im Halte-Check (sec_8k_items_v1, Wunsch des Nutzers)

**Anlass.** Buffett prüft eine Position neu, wenn sich Führung oder Strategie ändern. US-Firmen melden solche Ereignisse der SEC im Formular 8-K mit festen Item-Nummern. Das ist eine Angabe der Firma selbst, keine KI-Einstufung.

**Pipeline** (`value_radar/sec_ereignisse/sec_8k.py`, Workflow `sec-8k`, täglich): Für jeden Titel des Universums mit CIK (517 von 1.342) wird die Meldungsliste `data.sec.gov/submissions` abgerufen.
- Der Abruf nutzt den `SEC_USER_AGENT` und höchstens 5 Abrufe je Sekunde.
- Übernommen werden 8-K und 8-K/A der letzten 730 Tage mit diesen Items:

| Item | Bedeutung |
|---|---|
| 1.03 | Insolvenz oder Zwangsverwaltung |
| 2.01 | Übernahme oder Verkauf bedeutender Vermögenswerte abgeschlossen |
| 2.05 | Kosten für Ausstieg oder Umbau (Restrukturierung) |
| 2.06 | Wesentliche Wertminderung |
| 3.01 | Hinweis auf Delisting oder Verstoß gegen Börsenregeln |
| 4.01 | Wechsel des Abschlussprüfers |
| 4.02 | Frühere Abschlüsse nicht mehr verlässlich (Korrektur) |
| 5.01 | Wechsel der Kontrolle über die Firma |
| 5.02 | Wechsel in Vorstand oder Aufsichtsrat, oder Vergütung der Führung |

- **Identität:** Das Kürzel der Notierung muss in der Kürzelliste derselben CIK stehen, sonst wird der Titel verworfen.
- **Ausländische Emittenten** (20-F/6-K) bleiben offen, weil sie keine 8-K melden.
- **Kurze Meldungsliste:** Reicht sie nicht 730 Tage zurück, steht der Beginn in `erfasstAb`.
- Jede Meldung trägt Zugangsnummer und Link zum Original.
- **Messung:** Das Ergebnis zählt Meldungen und Titel je Item (`messung`).

**App:**
- Die App prüft beim Lesen erneut: Schema, Methode, scoreContribution 0, Alter ≤ 72 h und eine Item-Liste, die mit der App übereinstimmt.
- Weiter geprüft werden die Identität und jede Meldung: Formular, Datum, Zugangsnummer, Items und ein Link nur ins SEC-Archiv derselben CIK.
- Der Halte-Check zeigt Meldungen seit dem Kaufdatum mit Link zum Original, ohne Kaufdatum aus den letzten 365 Tagen.

**Vorerst nur Hinweis.** Lokal ist keine Messung möglich, weil SEC-Abrufe den User-Agent aus dem Workflow brauchen. Nach dem ersten Lauf stehen die Häufigkeiten je Item fest. Erst dann entscheidet der Nutzer, welche Items die Stufe beeinflussen.
- **Vorschlag:** 4.02 und 1.03 als Warnsignal; 2.01, 5.01 und ein Wechsel an der Spitze als Prüfanlass.
- **5.02 ist breit:** Darunter fallen auch Vergütungspläne und einzelne Aufsichtsräte. Ein Wechsel an der Spitze ließe sich nur aus dem Meldungstext erkennen.

**Grenzen.** Nur US-Emittenten. Die Items sind die Angaben der Firma, der Text wird nicht ausgelegt.

Tests: `tests/sec-8k.test.mjs` (7 Fälle) und `value_radar/sec_ereignisse/test_sec_8k.py` (7 Fälle).

