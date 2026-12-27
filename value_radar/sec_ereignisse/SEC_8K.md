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

### Nachtrag 09.12.2026 · CEO-Erkennung v2 (ceo_wechsel_text_v2), eigener Fehler behoben

**Messung nach dem ersten Lauf mit v1:**
- 2.554 Texte gelesen, 0 Fehler.
- 400 Treffer bei 238 Titeln (730 Tage), davon 151 Titel in den letzten 365 Tagen.

**v1 war zu grob.** In einer Stichprobe von 60 Beleg-Sätzen beschrieben nur etwa 24 einen CEO-Wechsel der Firma selbst (rund 40 %). Die Fehltreffer:
- Vergütung („awards granted to the Chief Executive Officer“);
- Lebensläufe („Prior to his appointment as CEO“);
- Töchter und Regionen („CEO, North America“, „CEO of Southern California Gas“);
- Berichtslinien („reporting to the CEO“, „Advisor to the CEO“).

Dazu kam ein Fehler in der Satztrennung: Sie trennte nach „Mr.“ und schnitt den Satz ab. Weil die App-PR noch offen war, kam v1 nie in die App.

**Regeln v2** (gleich in Pipeline und App, Konstanten byte-gleich geprüft):

| Regel | Inhalt |
|---|---|
| Titel als Gegenstand | „retire/resign/step down … as CEO“, „appointed/elected/named … (as) CEO“, „succeed … as CEO“, „CEO Succession/Transition“, „Appointment/Departure of CEO“, „ceased serving as CEO“, „the Company’s CEO, will retire“ |
| Ausschluss im Satz | Vergütungswörter (award, grant, salary, bonus, incentive, severance, equity …), Lebenslauf („from 2019 to 2022“, „prior to“, „formerly“, „joined“, „where he served“), „succession planning“ |
| Tochter oder fremde Firma | Nach dem Titel folgt „, Region“, „– Region“, „of X“ mit X nicht die eigene Firma (Wörter des SEC-Firmennamens oder Kürzel), oder ein großgeschriebenes Fremdwort („CEO Americas“) |
| Satztrennung | Keine Trennung nach Mr., Inc., Corp., Initialen |
| Beleg | Der Satz, bei mehr als 300 Zeichen ein Ausschnitt ab kurz vor dem Treffer. Die App prüft den Beleg mit derselben Regel und dem SEC-Firmennamen (`identity.sec_name`). |
| „principal executive officer“ | Zählt nicht mehr: Er wird auch Finanzchefs zugewiesen. |

**Prüfung auf echten Sätzen:**
- 31 von Hand eingeordnete Sätze aus echten Meldungen (12 positiv, 19 negativ) stehen als Tests in beiden Repos.
- Python und App liefern auf 430 Sätzen dasselbe Ergebnis (0 Abweichungen).
- Auf den 400 v1-Belegen gilt v2 bei 116 (81 Titel, davon 49 in 365 Tagen). Das ist eine Untergrenze: Den Belegen fehlt der Firmenname, und sie sind nach „Mr.“ abgeschnitten.
- In einer Nachprüfung von 40 v2-Treffern waren 38 echte CEO-Wechsel. Ein Lebenslauf ist inzwischen ausgeschlossen („joined“). Ein Fall betrifft einen früheren Wechsel der eigenen Firma.

**Verzerrung:** v2 übersieht CEO-Wechsel mit ungewöhnlicher Wortwahl. Solche Meldungen bleiben Hinweis, und der Titel wirkt ruhiger. Bewusst gewählt, weil ein falscher Prüfanlass bei vielen Titeln die Stufe entwertet.

**Wirkung:** Der Methodenwechsel lädt die rund 2.560 Texte einmal neu. Bis dahin erkennt die App v1 nicht an, und der CEO-Wechsel bleibt offen. Die echten v2-Zahlen kommen nach dem nächsten Lauf.

**Tests:**
- `tests/sec-8k.test.mjs`: 14 Fälle.
- `test_sec_8k.py`: 14 Fälle.

### Messung nach dem Lauf mit v2 (09.12.2026, 20:01 UTC)

**Lauf:**
- 2.554 Texte neu gelesen, 12 aus dem Cache, 0 Fehler, 0 ausstehend.
- Alle Titel mit Meldungsliste tragen den SEC-Firmennamen.

| Kennzahl | v1 | v2 |
|---|---|---|
| CEO-Treffer (730 Tage) | 400 | 165 |
| Titel mit CEO-Wechsel (730 Tage) | 238 | 113 |
| Titel mit CEO-Wechsel (365 Tage) | 151 | 61 |
| Titel mit Prüfanlass gesamt (2.01, 5.01, CEO; 365 Tage) | – | 106 |
| Titel mit Warnsignal (4.02, 1.03; 365 Tage) | 2 | 2 |

**Treffsicherheit:** In einer Stichprobe von 60 v2-Belegen beschreiben alle 60 einen CEO-Wechsel der Firma selbst. Davon sind einige Folgemeldungen zum selben Wechsel (Angebotsschreiben, „as previously disclosed“). v1 lag bei etwa 24 von 60.

**Übersehene Wechsel:** Geprüft an 36 Titeln, deren CEO-Wechsel aus den v1-Belegen bekannt ist. Die Liste ist nicht zufällig gewählt.
- v2 erkennt 32 davon.
- 3 der 4 übrigen sind richtig offen. Ihr eigentlicher Wechsel lag vor dem Zeitraum, die Belege betrafen Vergütung oder einen Finanzchef als „principal executive officer“ (CMG, SBUX, NKE).
- 1 Wechsel ist übersehen: LEN, Co-CEO tritt zurück. Der Satz enthält „joined Lennar in 1983“ und fällt unter den Lebenslauf-Ausschluss. Dieses Risiko ist bekannt und bewusst in Kauf genommen.

### Nachtrag 12.12.2026 · CEO-Erkennung v3 (ceo_wechsel_text_v3), eigener Fehler behoben

Die Stichprobe der Textklassen fand echte CEO-Wechsel, die v2 übersah: „reinstated … as CEO“, „CEO … retire from those positions“, „successor commences service as CEO“, „commence his role as CEO“. v3 ergänzt diese Formen und verschärft zwei Ausschlüsse:
- Der Tochter-Test prüft alle großgeschriebenen Wörter nach „of“.
- Eine fremde Besitzform vor dem Titel („IPG’s CEO“) zählt nicht.

Messung auf 1.084 zwischengespeicherten Sätzen: 6 neue echte Treffer, 0 verlorene. Einzelheiten und Probelauf in `value_radar/FUEHRUNG_RECHT.md`.

## Vorgängernummer und Umbau-Prüfung (27.12.2026, P81)

- Sysco und ExxonMobil melden unter einer neuen SEC-Nummer. Für sie liest der Lauf zusätzlich die Liste der geprüften alten Nummer (`cik_vorgaenger_v1`, `fundamental_export/cik_vorgaenger.json`).
- Übernommen werden daraus nur Meldungen mit Item 2.01, getrennt im Feld `vorgaenger`. Halte-Check, CEO-Wechsel und „Führung und Recht“ lesen dieses Feld nicht und bleiben unverändert.
- `fundamentals-daily` überträgt alle 2.01-Meldungen in die Fundamentaldatei (`umbau_meldung`). Dort entscheidet `umbau_nach_abschluss_v1` über den Fair Value, siehe `BEWERTUNG_RECHENWEG.md`.
- Reihenfolge nach einer neuen Meldung: `sec-8k`, dann `fundamentals-daily`, dann der Precompute.
