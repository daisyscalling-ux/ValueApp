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

**Bis 09.12.2026 nur Hinweis** (Wirkung seit halte_check_v3, siehe unten). Lokal ist keine Messung möglich, weil SEC-Abrufe den User-Agent aus dem Workflow brauchen. Nach dem ersten Lauf stehen die Häufigkeiten je Item fest. Erst dann entscheidet der Nutzer, welche Items die Stufe beeinflussen.
- **Vorschlag:** 4.02 und 1.03 als Warnsignal; 2.01, 5.01 und ein Wechsel an der Spitze als Prüfanlass.
- **5.02 ist breit:** Darunter fallen auch Vergütungspläne und einzelne Aufsichtsräte. Ein Wechsel an der Spitze ließe sich nur aus dem Meldungstext erkennen.

**Grenzen.** Nur US-Emittenten. Die Items sind die Angaben der Firma, der Text wird nicht ausgelegt.

Tests: `tests/sec-8k.test.mjs` (7 Fälle) und `value_radar/sec_ereignisse/test_sec_8k.py` (7 Fälle).


## 09.12.2026 · SEC-Meldungen wirken auf die Stufe (halte_check_v3, ceo_wechsel_text_v1, Entscheidung des Nutzers)

**Regeln:**

| Item | Wirkung | Begründung |
|---|---|---|
| 4.02 Frühere Abschlüsse nicht verlässlich | Warnsignal (je Item-Art einmal) | Die Zahlengrundlage selbst war falsch. |
| 1.03 Insolvenz | Warnsignal (je Item-Art einmal) | Der Bestand der Firma ist betroffen. |
| 2.01 Übernahme oder Verkauf abgeschlossen | Prüfanlass: Stufe mindestens „Prüfen“ | Das Geschäft hat sich geändert, nicht zwingend zum Schlechteren. |
| 5.01 Kontrollwechsel | Prüfanlass | Neue Eigentümer können die Strategie ändern. |
| 5.02 mit erkanntem CEO-Wechsel | Prüfanlass | Neue Führung (Buffetts Frage nach dem Management). |
| 5.02 ohne erkannten CEO-Wechsel, 2.05, 2.06, 3.01, 4.01 | Hinweis | Zu breit oder zu häufig für eine Wirkung. |

**Ein Prüfanlass ist kein Warnsignal.** Er hebt „Halten“ auf „Prüfen“. Er zählt nicht zu den zwei Warnsignalen, die bei „meiden“ zu „Verkauf erwägen“ führen.

**Erkennung des CEO-Wechsels (Pipeline, `ceo_wechsel_text_v1`):**
- Die Pipeline liest den Text jeder 5.02-Meldung einmal und speichert das Ergebnis in `daten/sec_8k_texte.json`. Höchstens 3.000 Texte werden je Lauf geladen. Ein Fehler wird nicht gespeichert, damit der nächste Lauf es erneut versucht.
- Gesucht wird im Abschnitt Item 5.02 bis zum nächsten Item. Ein Satz muss ein CEO-Muster („chief executive officer“, „principal executive officer“, „CEO“) und ein Wechselwort enthalten (resign, retire, step down, appoint, successor, interim, elected …).
- Der Fund-Satz (≤ 300 Zeichen) wird als Beleg mitgeführt.

**Prüfung in der App:**
- `ceo=true` wird nur übernommen, wenn alle Bedingungen erfüllt sind:
  - Textmethode und beide Suchmuster sind mit der App identisch;
  - die Meldung trägt Item 5.02;
  - der Beleg-Satz enthält beide Muster selbst.
- Sonst bleibt der CEO-Wechsel offen, und die Zeile nennt das.
- Der Beleg-Satz wird angezeigt („aus dem Meldungstext erkannt, Suchregel“).

**Probelauf (cf_sec_8k.json vom 09.12.2026, 517 Titel, letzte 365 Tage, ohne Kaufdatum):**
- 457 Titel haben mindestens eine Meldung.
- Warnsignal bei 2 Titeln: NASDAQ:ECHO (1.03 am 03.08.2026) und NASDAQ:MPWR (4.02 am 27.02.2026).
- Prüfanlass durch 2.01 oder 5.01 bei 51 Titeln (52 Meldungen 2.01, 5 Meldungen 5.01), davon 50 ohne Warnsignal.
- 5.02 bei 450 Titeln (1.281 Meldungen). Der Anteil mit CEO-Wechsel ist erst nach dem ersten Lauf mit Texterkennung messbar.
- Wirksam wird das nur für Positionen im Portfolio, und dort ab dem Kaufdatum.

**Grenzen und Verzerrung:**
- Nur US-Emittenten melden 8-K. Titel aus Europa und Asien sowie ausländische Emittenten können dadurch nicht in „Prüfen“ fallen und sehen systematisch ruhiger aus. Die Zeile nennt deshalb immer, warum die SEC-Liste fehlt.
- Die Erkennung ist eine Suchregel, keine Auslegung:
  - Sie kann einen CEO-Wechsel übersehen, etwa bei anderer Wortwahl oder einem Text als Anlage. Dann bleibt die Meldung Hinweis.
  - Sie kann einen Satz falsch treffen, etwa „steht dem CEO als Nachfolger zur Seite“.
- Die Trefferquote wird nach dem ersten Lauf an den gespeicherten Beleg-Sätzen geprüft.
- 2.01 meldet auch geplante, gute Übernahmen. Deshalb gilt es als Prüfanlass, nicht als Warnsignal.

**Tests:**
- `tests/sec-8k.test.mjs`: 12 Fälle (+5).
- `value_radar/sec_ereignisse/test_sec_8k.py`: 10 Fälle (+3).
