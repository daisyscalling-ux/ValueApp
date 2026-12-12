# Führung und Recht

Stand 12.12.2026. Methode `fuehrung_recht_v1`. Code: `sec_ereignisse/fuehrung_recht.py`, Tests `sec_ereignisse/test_fuehrung_recht.py`. Datei `daten/cf_fuehrung_recht.json`, Workflow `sec-8k` (täglich, nach den SEC-Meldungen). Die App liest die Datei über `/api/fuehrung-recht/<Notierung>`, prüft sie erneut (`src/lib/fuehrung-recht.ts`) und rechnet daraus einen Zuschlag im Risikoscore (Konstrukt 0.10, Abschnitt in `valueapp-cf/RISIKOSCORE.md`).

## Ziel und Entscheidungen

Ziel ist, Ereignisse zu Führung, Abschluss und Recht für alle Unternehmen im Risikoscore zu berücksichtigen, und zwar nur aus Primärquellen. Medienberichte und die KI-Vorprüfung der Schlagzeilen zählen nicht; sie bleiben bei `scoreContribution: 0`.

Entscheidungen des Nutzers vom 12.12.2026:
- **Modell:** Aufschlag je Art.
- **Kalibrierung:** sofort mit fester Skala. Die Datei ist als „nicht kalibriert“ gekennzeichnet (`kalibriert: false`); die Messung an früheren Fällen folgt.
- **Umfang:** zuerst USA, danach Japan und UK prüfen.

## Messung vorher (12.12.2026)

- **Universum:** 1.342 Titel. USA 528 (510 davon mit SEC-Meldungen), Japan 225, UK 115, EU, Schweiz und Nordics 474.
- **Bestätigte Ereignisse:** universumweit 0 (manuelle Prüfung, `reviewedRisk`). Der bisherige Zuschlag wirkt damit nirgends.
- **KI-Vorprüfung:** 195 negative Ereignisse und 269 Anwaltswerbungen, alle mit `scoreContribution: 0`.
- **8-K über zwei Jahre:**

  | Item | Titel |
  |---|---:|
  | 4.02 (Bilanzkorrektur) | 2 |
  | 4.01 (Prüferwechsel) | 14 |
  | 3.01 (Delisting-Hinweis) | 13 |
  | 1.03 (Insolvenz) | 1 |
  | CEO-Wechsel mit Textbeleg | 114 |

- **Verspätete Pflichtmeldungen:** NT 10-K und NT 10-Q wurden bisher nicht erfasst. `sec_8k.py` führt sie jetzt als `fristMeldungen` (730 Tage), ohne neue Methode, weil die bisherigen Felder gleich bleiben.

## Skala

| Art | Quelle | Punkte | zählt (Tage) |
|---|---|---:|---:|
| Bilanzkorrektur | 8-K Item 4.02 | 10 | 730 |
| Insolvenz | 8-K Item 1.03 | 10 | 730 |
| Jahresbericht verspätet | NT 10-K | 8 | 365 |
| Quartalsbericht verspätet | NT 10-Q | 6 | 365 |
| Prüferwechsel | 8-K Item 4.01 | 3 | 365 |
| CEO-Wechsel | 8-K Item 5.02 mit Textbeleg | 3 | 365 |
| Delisting-Hinweis | 8-K Item 3.01 | 0 (nur Hinweis) | 365 |

**Regeln:**
- Je Art zählt nur das jüngste Ereignis. Ein Ereignis zählt bis einschließlich Datum plus Ablauf.
- Die Summe ist bei 25 gedeckelt. In der App gilt zusammen mit bestätigten Ereignissen ein gemeinsamer Deckel von 25.
- **Begründung:** Bilanzkorrektur und Insolvenz stellen Zahlen oder Fortbestand in Frage. Eine verspätete Pflichtmeldung deutet oft auf Probleme in der Prüfung hin. Prüfer- und CEO-Wechsel sind häufig planmäßig und bekommen daher wenig.
- **3.01 mit 0 Punkten:** Im Probelauf trugen 6 Titel ein Item 3.01, darunter Hilton, Fifth Third, Carnival, GM und Kraft Heinz. Das spricht eher für einen freiwilligen Börsenwechsel als für einen Regelverstoß (GM notiert inzwischen an der NASDAQ). Den Text prüft erst Phase 2.

## Prüfungen

**Pipeline:**
- **Quelle:** Schema 1, Methode `sec_8k_items_v1`, Textmethode `ceo_wechsel_text_v2`, Alter ≤ 72 h. Passt die Quelle nicht, bleiben die Titel mit CIK offen, mit Grund.
- **Identität:** Notierung, ISIN, Währung und CIK müssen zur Universumszeile passen, sonst wird der Datensatz verworfen.
- **Je Meldung:** Datum nicht in der Zukunft, gültige Zugangsnummer, Link nur ins SEC-Archiv derselben CIK, Formular 8-K oder 8-K/A (bei Fristmeldungen NT 10-K, NT 10-Q).
- **CEO-Wechsel:** zählt nur mit `ceo: true` und Beleg-Satz. `ceo: null` wird als „Text offen“ gezählt.

**App:**
- Die App prüft alles erneut: Schema, Methode, Kennzeichnung, Alter, Punktetabelle und Deckel (müssen identisch sein), Quelle mit Prüfsumme, Identität und jedes Ereignis.
- Den CEO-Beleg prüft sie mit der eigenen Regel `ceoSatz` und dem SEC-Firmennamen (`identity.sec_name`) neu.
- Die Punkte rechnet sie mit ihrer eigenen Tabelle nach.

## Probelauf 12.12.2026

Daten von main (SEC-Stand 12.12.2026 06:07 UTC):

| Größe | Anzahl |
|---|---:|
| Titel | 1.340 |
| mit Quelle | 510 |
| offen: keine Primärquelle | 823 |
| offen: ausländischer Emittent (20-F) | 4 |
| offen: Identität verworfen | 3 |
| mit Punkten | 74 |

- **Punkteverteilung:** 0 Punkte bei 436 Titeln, 3 Punkte bei 71, 10 Punkte bei 3 (Axon und Monolithic Power wegen Bilanzkorrektur, EchoStar wegen Insolvenz).
- **Je Art:** CEO-Wechsel 63, Prüferwechsel 8, Delisting-Hinweis 6 (0 Punkte), verspätete Pflichtmeldung 0 (wird erst ab dem nächsten `sec-8k`-Lauf erfasst).
- **App gegen Pipeline:** 510 von 510 Titeln mit gleichen Punkten und gleichen Ereignissen.
- **Beispiel NVIDIA:** +3 für den CEO-Wechsel vom 12.11.2026 mit Beleg. Die Meldung vom 09.12.2026 (Rückkehr) hat `ceo: false`.

## Verzerrung

- **US-Titel gegen den Rest:** Nur US-Titel können Punkte bekommen. EU-, UK- und Japan-Titel sehen dadurch im Vergleich besser aus. Deshalb steht bei ihnen „offen: keine Primärquelle“ und nicht 0, und die App sagt ausdrücklich, dass das keine Entwarnung ist.
- **CEO-Wechsel:** Häufig und meist harmlos. Mit 3 Punkten verschiebt er den Score nur leicht. Ein planmäßiger Ruhestand zählt wie ein Rücktritt; das benachteiligt Firmen mit geordneter Nachfolge.
- **Firmengröße:** Die Meldepflicht ist für große und kleine Firmen gleich, daher gibt es keine Größenverzerrung durch die Quelle.

## Grenzen und nächste Schritte

1. **Phase 2 (Text):**
   - Rückkehr und Rollentausch beim CEO erkennen, CFO-Wechsel ergänzen.
   - 3.01 prüfen: Börsenwechsel oder Regelverstoß.
   - 4.01 prüfen: mit oder ohne Meinungsverschiedenheit.
   - Abschnitte „Legal Proceedings“ in 10-Q und 10-K: Vorladung, Grand Jury, DOJ, Wells Notice.
2. **Phase 3 (Kalibrierung):** Kursverlauf nach früheren Ereignissen je Art messen, mit den Wochenkursen aus `wende_daten`. Danach Punkte anpassen und `kalibriert` setzen.
3. **Japan und UK prüfen:** EDINET (臨時報告書, 訂正報告書) und FCA NSM. EU bleibt vorerst offen.

## Phase 2a: Textklassen (12.12.2026, nur Messung)

Methode `item_text_v1`, seit demselben Tag `item_text_v2` (siehe unten). Code `sec_ereignisse/sec_8k_klassen.py`, 28 Tests. Die Ergebnisse stehen in `daten/sec_8k_klassen.json`. Entscheidung des Nutzers: erst einteilen und eine Stichprobe prüfen, Punkte danach. Deshalb bleiben die Skala, `fuehrung_recht_v1` und die App unverändert, und alle Klassen haben `scoreContribution: 0`.

Für jede Meldung mit Item 3.01, 4.01 oder 5.02 wird das Hauptdokument einmal geladen (rund 2.600 Meldungen). Geprüft wird nur der Abschnitt des jeweiligen Items, Satz für Satz. Jede Klasse trägt ihren Beleg-Satz.

| Item | Klassen | Regel |
|---|---|---|
| 3.01 | regelverstoss, boersenwechsel, uebernahme, compliance_zurueck | **Widersprechen sich die Treffer oder gibt es keinen, bleibt die Klasse offen.** Übernahme zählt nur zusammen mit Delisting oder Form 25. |
| 4.01 | mit_befund (Meinungsverschiedenheit, wesentliche Kontrollschwäche, Rücktritt oder Verzicht des Prüfers), ohne_befund | Ein Befund zählt nur ohne Verneinung im selben Satz. Standardfloskeln wie „any such disagreement“ zählen nicht. „Ohne Befund“ gilt nur bei ausdrücklicher Verneinung, sonst offen. |
| 5.02 | CFO-Wechsel, CEO-Rückkehr, Stichprobe | CFO-Wechsel nach denselben Satzregeln wie der CEO-Wechsel (v2), nur mit CFO-Titel. CEO-Rückkehr: „resume“, „return“ oder „reassume“ als CEO. Bei `ceo: false` werden bis zu 3 Sätze mit CEO-Titel als Stichprobe für eine CEO-Regel v3 gespeichert. |

**Grenzen:**
- Die Regeln sind noch nicht an echten Meldungen geprüft, weil SEC-Texte nur im Workflow abrufbar sind.
- Der erste Lauf hat ein Zeitbudget von 25 Minuten; was dann noch fehlt, holt der nächste Lauf nach.

**Nächster Schritt:**
1. Nach dem ersten Lauf eine Stichprobe der Belege je Klasse prüfen (alle 3.01- und 4.01-Fälle, 30 CFO-Belege, alle Rückkehr-Belege).
2. Dem Nutzer die Punkte zur Entscheidung vorlegen.
3. Danach CEO-Regel v3 und die Punkte gemeinsam in App und Pipeline einführen.

### Erster Lauf v1 und Korrektur v2 (12.12.2026)

**Lauf v1:** 2.585 Meldungen geladen, keine Fehler; der ganze Workflow lief 16 Minuten. Die Belege zeigen drei eigene Fehler:

| Item | Ergebnis v1 | Ursache | Korrektur in v2 |
|---|---|---|---|
| 3.01 | 12 von 13 offen | Der Item-Titel „Failure to Satisfy … ; Transfer of Listing“ traf in jeder Meldung sowohl „Regelverstoß“ als auch „Börsenwechsel“. Trimble zählte „to regain compliance“ (ein Plan) als „Regeln wieder erfüllt“. | Titel werden entfernt; „wieder erfüllt“ nur in Vergangenheitsform („regained“, „now complies“). |
| 4.01 | 8 von 14 mit Befund | 5 Fehltreffer: Die Satztrennung an „;“ trennte „there were no: (i) …; (ii) … subject of a disagreement“ von der Verneinung. Amcor: Wechsel von PwC Schweiz zu PwC USA zählte als Rücktritt. | 4.01 trennt Sätze nur an „.“; Wechsel innerhalb desselben Prüfernetzwerks ist kein Befund. |
| 5.02 | 0 CEO-Rückkehrer | NVIDIA schreibt „reinstated“ (23.11.2026), das fehlte im Muster. | „reinstated“ aufgenommen. |

- **Echte Befunde bei 4.01:** Die wesentlichen Kontrollschwächen bei Trimble (2025) und Insulet (2025) stehen im Text und gelten auch in v2 als Befund.
- **NVIDIA:** Die Meldung vom 09.12.2026 ist eine Vergütungsmeldung. Sie gilt zu Recht nicht als Wechsel, belegt aber, dass Huang am 11.11.2026 wegen Verstößen gegen den Verhaltenskodex zurückgetreten ist. Die Rückkehr steht in der Meldung vom 23.11.2026.

**Stichprobe CFO-Wechsel (30 von 223, Zufall mit festem Startwert):**
- 27 sind echte CFO-Wechsel der Firma; dazu zählen auch Wiederholungen („as previously announced“) und Nachträge (8-K/A).
- 1 betrifft eine Tochter: Exelon, „ComEd’s … CFO“. Das Besitz-„’s“ im Muster lässt jede Firma zu.
- 2 sind unklar, z. B. Smucker: „promoted to CFO | EVP …“.
- Trefferquote also etwa 90 %.

**Stichprobe CEO (610 Meldungen mit `ceo: false` und CEO-Satz):**
- Die meisten Sätze betreffen zu Recht keinen Wechsel: Töchter, Aufsichtsräte, Vergütung, Lebensläufe.
- Gezielte Suche fand 4 echte CEO-Wechsel, die v2 übersieht:
  - NVIDIA „reinstated“
  - West Pharmaceutical „retire from those positions“
  - Otis „retire from the Company … her successor as CEO“
  - Church & Dwight „commence his role as the Company’s CEO“
- Diese Fälle gehen in die CEO-Regel v3, die App und Pipeline gemeinsam ändern.

Die Methode v2 lädt alle Texte einmal neu (rund 15 Minuten).

## fuehrung_recht_v2: Punkte aus Textklassen (12.12.2026, Entscheidung des Nutzers)

**Lauf `item_text_v2`** (2.585 Meldungen):

| Item | Klassen |
|---|---|
| 3.01 | 10 Börsenwechsel, 1 Regelverstoß (Trimble, Jahresbericht verspätet), 1 „wieder erfüllt“ (Super Micro), 1 offen (Carnival) |
| 4.01 | 9 ohne Befund, 3 mit Befund, 2 offen |
| 5.02 | 223 CFO-Wechsel, 1 CEO-Rückkehr (NVIDIA, „reinstated“) |

- Von den 3 Befunden bei 4.01 war einer falsch: Amcor wechselte von PwC Schweiz zu PwC USA. Die beiden Schreibweisen „PwC“ und „PricewaterhouseCoopers“ galten noch als zwei Netzwerke. Korrigiert in `item_text_v3`.
- Die beiden echten Befunde sind Kontrollschwächen bei Trimble und Insulet.

**Entscheidung des Nutzers:**
- 3.01: Regelverstoß 6, sonst 0.
- 4.01: mit Befund 6, ohne Befund 1, Text unklar 3.
- CFO-Wechsel: 0, nur Hinweis.
- Je Gruppe (Börse, Prüfer) zählt nur das Ereignis mit den meisten Punkten.
- Ohne gültige Textklassen gilt die v1-Wertung.
- Die App prüft die Klassen-Belege mit eigenen Mustern nach (Risikoscore 0.11, `valueapp-cf/RISIKOSCORE.md`).

**Probelauf auf main-Daten:**
- 7 Titel ändern sich:
  - Insulet 3 → 6
  - News Corp (2 Aktiengattungen), Citizens, McCormick, ResMed und Amcor jeweils 3 → 1
- Ebenfalls 76 Titel mit Punkten. Verteilung: 1 Punkt bei 6 Titeln, 3 bei 62, 6 bei 3, 9 bei 2, 10 bei 3.
- Abgleich App gegen Pipeline: 510 von 510 gleich.

**Verzerrung:**
- Firmen, die ausdrücklich „keine Meinungsverschiedenheit“ schreiben, bekommen 1 statt 3. Unklare Texte behalten 3, damit fehlende Angaben nicht belohnt werden.
- Börsenwechsel bleiben bei 0 Punkten (6 Titel). Neu ist, dass ein echter Regelverstoß 6 Punkte bekommt; derzeit trifft das keinen aktiven Fall.

## CEO-Regel v3 (`ceo_wechsel_text_v3`, Klassen `item_text_v4`, 12.12.2026, Wunsch des Nutzers)

**Anlass:** Die Stichprobe der Textklassen (610 Sätze mit CEO-Titel aus 5.02-Meldungen ohne erkannten CEO-Wechsel) zeigte echte Wechsel, die v2 übersieht. Eigener Fehler, offen benannt.

| Änderung | Beispiel |
|---|---|
| „reinstated … as CEO“ zählt als Ernennung | NVIDIA 23.11.2026 |
| „CEO … retire from those positions“ | West Pharmaceutical |
| „successor commences service as CEO“ | Otis |
| „commence his role as CEO“ | Church & Dwight |
| Tochter-Test prüft alle großgeschriebenen Wörter nach „of“ (vorher zwei) | „CEO of NextEra Energy Resources“ zählt nicht für NextEra Energy |
| „CEO and Chair of the Board (of Directors)“ ist die eigene Firma | West Pharmaceutical |
| Fremde Besitzform vor dem Titel zählt nicht | „IPG’s CEO“ bei Omnicom, „ComEd’s CFO“ bei Exelon |

Der Tochter-Test setzt beim letzten CEO-Titel im Treffer an, nicht am Trefferende. Dieselben Satzregeln gelten für den CFO-Hinweis (`item_text_v4`).

**Messung auf zwischengespeicherten Sätzen** (1.084 Sätze: 610 Kandidaten und alle Belege):
- 0 der bisherigen CEO-Belege gehen verloren.
- 6 neue Treffer, alle von Hand bestätigt: NVIDIA, West Pharmaceutical, Otis, Kroger, Church & Dwight, Lennar.
- CFO-Belege: nur Exelon fällt weg („ComEd’s CFO“ ist die Tochter).
- App und Pipeline entscheiden auf allen 1.084 Sätzen gleich.

**Probelauf** (main-Daten vom 12.12.2026, Lauf 15:16 UTC, neue Klassen aus den Kandidatensätzen nachgebildet):
- 3 Titel ändern sich:
  - Otis 0 → 3 (CEO-Wechsel 15.09.2026).
  - NVIDIA bleibt bei 9; das CEO-Ereignis ist jetzt die Rückkehr am 23.11.2026 statt des Rücktritts am 12.11.2026.
  - Exelon verliert den CFO-Hinweis (0 Punkte, keine Wirkung).
- Kroger, Church & Dwight und Lennar liegen mehr als 365 Tage zurück. West Pharmaceutical hatte schon ein jüngeres CEO-Ereignis.
- 77 statt 76 Titel mit Punkten. CEO-Wechsel bei 64 statt 63 Titeln, CFO-Hinweis bei 84 statt 85.
- Abgleich App gegen Pipeline: 510 von 510 gleich.

**Lauf:** Wegen der neuen Methoden lädt der nächste `sec-8k`-Lauf die 5.02-Texte (etwa 2.570) und die Klassentexte (etwa 2.590) neu. Geschätzt 35–45 Minuten bei 60 Minuten Limit; die Klassen haben ihr eigenes Budget von 25 Minuten, Reste folgen im nächsten Lauf. Die neue App verwirft Daten mit `item_text_v3`. Deshalb erst den Lauf abwarten, dann deployen.

**Grenzen und Verzerrung:**
- Geprüft wurde nur auf Satzausschnitten bis 300 Zeichen. Die vollen Texte im Lauf können weitere Treffer bringen.
- Die Besitzform-Regel kann einen echten Wechsel verwerfen, wenn die Firma sich mit einer Kurzform nennt, die weder im SEC-Namen noch im Kürzel steckt (etwa „J&J’s CEO“). Das würde die Firma zu gut aussehen lassen. In der Messung trat das nicht auf (0 verlorene Belege).
- Firmen, die einen Wechsel in ungewöhnlicher Form melden, bleiben weiter unerkannt.

## CFO-Fortführung (Klassen `item_text_v5`, 12.12.2026, Wunsch des Nutzers)

**Befund nach dem sec-8k-Lauf vom 12.12.2026:** NVIDIA hatte einen CFO-Wechsel, Beleg: „Following the reinstatement of Mr. Huang, Ms. Kress will continue to serve as NVIDIA’s Executive Vice President and Chief Financial Officer.“
- Die Form „reinstat… as <Titel>“ überbrückt bis zu 100 Zeichen. Dadurch hing das „as“ von „continue to serve as“ am Wechselwort für Huang.
- Im Probelauf war das nicht aufgefallen. Mein Probelauf-Skript gab den Firmennamen nicht kleingeschrieben weiter, wie es die Produktion tut. Dadurch verwarf die Besitzform-Prüfung den Satz zufällig. Das war ein Fehler im eigenen Skript, nicht im Pipeline-Code.
- Messung an allen 224 CFO-Belegen: 2 Fehltreffer, NVIDIA und SanDisk („who previously served as the Company’s Chief Financial Officer“).

**Regel v5 (`CFO_FORTFUEHRUNG` in `sec_8k_klassen.py`):**
- Steht direkt vor dem CFO-Titel im Treffer eine dieser Formen, zählt der Treffer nicht:
  - „continue(s)/remain(s) (to serve / serving / in her current role) as“;
  - „served as“, „previously/formerly serv… as“, „has been serving as“.
- **Ausnahme Nachfolge:** „Mr. Carter will succeed Robert A. Schriesheim, … who has served as the Company’s Interim Chief Financial Officer“ (Skyworks) ist ein Wechsel und zählt weiter.
- **App:** prüft mit `cfoBelegOk` und derselben Regel. Sie verwirft einen CFO-Beleg nur, wenn jeder CFO-Titel im Satz hinter einer solchen Form steht und kein „succeed“ vorkommt.

**Wirkung (Probelauf auf main):**
- CFO-Belege 224 → 222, CFO-Ereignisse im Fenster 85 → 84 (nur NVIDIA).
- CEO 64, Titel mit Punkten 77, Punkte aller Titel unverändert.
- App gegen Pipeline 510 von 510.
- Der Methodenwechsel liest die Texte im nächsten sec-8k-Lauf neu, wie bei v4.

**Verzerrung und Grenzen:**
- CFO-Wechsel zählen 0 Punkte, der Score ändert sich nicht.
- Die CEO-Regel bleibt unverändert: Dieselbe Prüfung träfe 0 von 169 CEO-Belegen. Das kann sich mit neuen Meldungen ändern.
- Wird ein Treffer verworfen, sucht die Regel im selben Satz keinen späteren Treffer. „X, who has served as interim CFO, was appointed permanent CFO“ ginge so verloren, wenn das Wechselwort davor stünde. Unter den 224 Belegen kommt das nicht vor.

**Tests:**
- `test_sec_8k_klassen.py`: 2 neue Tests. Sie decken NVIDIA, SanDisk und „remain in her current role“ ab; Skyworks, „appointed … to serve as“, Ernennung und „resign … and will continue as advisor“ bleiben Wechsel.
- `valueapp-cf/tests/fuehrung-recht.test.mjs`: 1 neuer Test.
