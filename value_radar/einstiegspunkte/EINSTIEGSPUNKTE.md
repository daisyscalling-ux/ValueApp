# Konkrete Einstiegspunkte je Firma (`einstiegspunkte_ki_v3`, P111)

Stand 30.12.2026: **nur Probelauf**, nichts in der App, kein Einfluss auf Fair Value, Score und Urteil (`scoreContribution: 0`).

## Anlass
Wunsch des Nutzers: „Einsteigen, wenn …“ mit konkreten Punkten je Firma, zum Beispiel bei Reddit Nutzerzahl, Ausblick und Google-Vertrag.
Allgemeine Bedingungen für alle Firmen hat der Nutzer verworfen, weil Urteil und Checkliste das schon abdecken.

## Quellen
- **Protokoll** der letzten Telefonkonferenz (ROIC), gebunden an die Notierung (`listing_symbol`, ISIN), mit Endpunkt, Datum, Abrufzeit und `sha256`.
- **Schätzungen** der Analysten für die nächsten zwei Quartale (`quartal_konsens`, höchstens 7 Tage alt).

## Regeln
| Regel | Wert | Grund |
|---|---|---|
| Alter der Konferenz | höchstens 100 Tage | ein Quartal und Puffer, danach gibt es meist neue Zahlen |
| Neueres Quartal schon berichtet | offen | die Aussage ist überholt |
| Punkte | höchstens je einer zu Geschäft, Ausblick, Risiko, aus bis zu sechs Kandidaten | der Risikopunkt verhindert reine Firmenwerbung |
| Zitat | wörtlich im Protokoll (Satzzeichen dürfen abweichen, gezeigt wird das Original), 30–400 Zeichen, nicht von Analysten, keine Frage | Beleg ohne Deutung |
| Zahlen | Bedingung: im ersten Zitat oder in den Schätzungen; Begründung: auch im zweiten Zitat; jeweils mit derselben Einheit | keine erfundenen Schwellen |
| Schwelle | bei `zahl` Pflicht; Wörter wie „stark“ verboten | muss mit ja oder nein prüfbar sein |
| Gegenprüfung | zweiter KI-Aufruf ohne Protokoll bejaht alle fünf Fragen: Richtung, Beleg, beantwortbar, noch offen, wichtig | fängt verdrehte und belanglose Punkte ab |

Was nicht besteht, entfällt mit Grund. Die Grenzwerte sind gesetzt, nicht kalibriert.

## Messung vor dem Lauf (30.12.2026)
- 1.079 von 1.342 Titeln haben eine Telefonkonferenz in der Datenquelle, 876 davon höchstens 100 Tage alt, 263 keine.
- Bei 19 von 20 geprüften Firmen lag das Protokoll vor (36.000 bis 81.000 Zeichen). Bei Sony ist es leer; Hitachi rückt nach. Wie oft das im Universum vorkommt, ist nicht gemessen.
- Bei 4 von 19 (Tesla, Netflix, Toyota, Allianz) lassen sich Fragesteller nicht erkennen, weil das Protokoll keinen passenden Telefonisten führt. Solche Punkte tragen `sprecherGeprueft: false`.

## Erster Probelauf (30.12.2026, 22:29 UTC, v1, 20 von Hand gewählte Firmen): Ziele verfehlt
| Ziel | Soll | Ist |
|---|---|---|
| Punkte, die die Prüfung bestehen | 85 % | 75 % (45 von 60) |
| Firmen mit mindestens zwei Punkten | 18 | 16 |
| Firmen mit Risikopunkt | 17 | 15 |
| erwartete Themen | 5 von 6 | 5 von 6 |
| beim Nachlesen in Ordnung | 80 % | 73 % (33 von 45) |

Kosten 0,067 $, im Mittel 0,0029 $ je Aufruf.

- **15 verworfen:** 12 mit einer Zahl ohne eigenes Zitat, meist im Begründungssatz. 2 durch einen Fehler im eigenen Code (ausgeschriebene Yen-Beträge nicht als Billionen erkannt), 1 wegen eines fehlenden Kommas im Zitat.
- **12 inhaltlich schwach, davon 9 Risikopunkte:** Bei JPMorgan war die Richtung verdreht (einsteigen, wenn die Rückstellungen steigen), bei Nike die Bedingung schon verletzt, bei Realty Income die Schwelle unrealistisch, bei ExxonMobil passte das Zitat nicht, bei der Allianz diente die obere Grenze als Ziel.

Daraus v2: zweites Zitat, mehr Kandidaten, Gegenprüfung, beide Codefehler behoben.

## Zweiter Probelauf
Workflow `einstiegspunkte-probe` auf dem Branch `claude/p111-einstiegspunkte-v2`: 20 neue Firmen, zufällig gezogen aus 856 Titeln mit frischer Telefonkonferenz (Startwert 20261230, höchstens zwei je Branche), dazu 7 alte zur Kontrolle. Höchstens 0,20 $ (Grenze im Code, zählt nicht in `ki_kosten.json`). Bei allen 20 neuen liegt das Protokoll vor.

Ziele, vor dem Lauf festgelegt, nur über die neuen Firmen gezählt:
1. mindestens 18 von 20 mit zwei oder mehr Punkten, mindestens 15 mit Risikopunkt,
2. beim Nachlesen mindestens 85 % richtig, firmenspezifisch und eindeutig prüfbar, keine verdrehte Richtung.

Geändert gegenüber dem ersten Lauf: Der Anteil bestandener Punkte ist kein Ziel mehr, weil jetzt absichtlich mehr Kandidaten entstehen, als gezeigt werden. Das Ziel für Risikopunkte sinkt von 17 auf 15, weil die Gegenprüfung schwache streicht; dafür steigt die Anforderung beim Nachlesen von 80 auf 85 %.

### Ergebnis (30.12.2026, 22:40 UTC): Ziele deutlich verfehlt
| Ziel (20 neue Firmen) | Soll | Ist |
|---|---|---|
| Firmen mit mindestens zwei Punkten | 18 | 4 |
| Firmen mit Risikopunkt | 15 | 4 |
| beim Nachlesen in Ordnung | 85 % | 82 % (14 von 17) |
| verdrehte Richtung | 0 | 0 |

108 Kandidaten, 17 gezeigt, 9 Firmen ohne Punkt. Kosten 0,118 $, je Firma 0,0044 $.

- **Gegenprüfung zu streng, Fehler in der eigenen Anweisung:** Sie strich 68 Kandidaten, beim Nachlesen 25 davon zu Unrecht. Die erste Anweisung erlaubt den zuletzt genannten Wert als Schwelle, die zweite verlangte denselben Zeitraum und wertete erreichte Werte als „schon erfüllt“. Außerdem kannte sie den nächsten Berichtstermin nicht und strich Jahresziele, die mit dem nächsten Bericht feststehen.
- **Auch eine fehlerfreie Gegenprüfung genügt nicht:** Mit den 25 zu Unrecht gestrichenen Punkten hätten 13 Firmen zwei oder mehr Punkte und 7 einen Risikopunkt (von Hand gezählt). Engpass sind die Vorschläge selbst, vor allem bei Risiken.

Folgerung: Weitere Änderungen an der Anweisung reichen mit Claude Haiku 5.5 voraussichtlich nicht. Nicht in die App übernehmen. Der nächste Schritt (stärkeres Modell für weniger Titel) ist eine Entscheidung des Nutzers.

## Dritter Probelauf (Entscheidung des Nutzers vom 30.12.2026)
Claude Sonnet 5.6 statt Haiku 5.5. Zielgruppe sind Titel mit Urteil „kauf“ oder „beobachten“ (179 mit frischer Telefonkonferenz). Geändert (v3):
- Beide Aufrufe kennen Datum und nächsten Bericht (Zählung von ROIC). Ein Jahresziel zählt nur, wenn der nächste Bericht das Geschäftsjahr abschließt.
- Die Gegenprüfung erlaubt untere Prognosegrenze, Analystenschätzung und zuletzt genannten Wert als Schwelle. Eine Ablehnung braucht einen konkreten Fehler.
- Ob eine Bedingung eine Zahl nennt, bestimmt der Code. „Verdoppelt sich“ wird nicht mehr verworfen.

Probe: 10 Firmen, zufällig gezogen aus 170 Titeln der Zielgruppe ohne früheren Lauf (Startwert 20261231, höchstens zwei je Branche). Höchstens 0,80 $ (Grenze im Code). Geändert wurden Modell und Anweisung zugleich; der Lauf zeigt deshalb, ob das Ganze taugt, nicht den Anteil des Modells.

Ziele, vor dem Lauf festgelegt (gleiche Anteile wie im zweiten Lauf, Risiko auf 8 aufgerundet):
1. mindestens 9 von 10 mit zwei oder mehr Punkten, mindestens 8 mit Risikopunkt,
2. beim Nachlesen mindestens 85 % richtig, firmenspezifisch und eindeutig prüfbar, keine verdrehte Richtung.

Werden sie verfehlt, wird das Thema nach Empfehlung vom 30.12.2026 beendet.

### Ergebnis (30.12.2026, 22:52 UTC): Ziele erreicht
| Ziel (10 Firmen) | Soll | Ist |
|---|---|---|
| Firmen mit mindestens zwei Punkten | 9 | 9 (alle neun mit drei) |
| Firmen mit Risikopunkt | 8 | 9 |
| beim Nachlesen in Ordnung | 85 % | 93 % (25 von 27) |
| verdrehte Richtung | 0 | 0 |

- **TotalEnergies nicht ausgewertet:** Die eigene Kostengrenze griff vor dem letzten Aufruf. Die Firma zählt oben als verfehlt.
- **Zwei schwache Punkte:** Boston Scientific (Watchman darf „im niedrigen einstelligen Prozentbereich“ sinken, unscharf) und Cognizant (Schwelle 4 % für 2027 ist kein Ziel der Firma, sondern ihr erwarteter Stand zum Jahresende).
- **Eigene Prüfung zu streng:** Von 6 im Code verworfenen Kandidaten scheiterten 4 an der Wortliste, 3 davon am Wort „weiterhin“ in eindeutigen Sätzen. Vor dem Einbau berichtigen.
- **Gegenprüfung fast ohne Wirkung:** Sie verwarf 1 von 48 Kandidaten; auf die gezeigten Punkte hatte das keinen Einfluss.
- **Kosten:** 0,72 $, je Firma 0,080 $. Für 179 Titel 14,30 $ je Runde, mit Batch-Rabatt (50 %) 7,20 $. Das ist mehr als die vorab geschätzten 5 bis 11 $. Im stärksten Monat (Oktober: 91 Konferenzen) 3,60 $ mit Rabatt.

Grenze der Aussage: 9 ausgewertete Firmen sind eine kleine Stichprobe. Beim Einbau die ersten Ergebnisse erneut nachlesen.

## Artefakt statt App (31.12.2026)
Entscheidung des Nutzers: keine Karte in der App und kein Lauf über alle Titel, sondern ein privates Artefakt in Claude. Man gibt eine Aktie ein und wertet genau diese aus.

| Datei in `artefakt/` | Aufgabe |
|---|---|
| `index.html` | Suche, Auswertung in zwei Schritten, gespeicherte Ergebnisse, eigenes Protokoll |
| `pruefung.js` | Prüfregeln aus `einstiegspunkte.py` für den Browser |
| `aktualisieren.py` | lädt neue Protokolle nach |
| `zusatz.js` | Nachprüfen und Fragen |
| `vergleich.py` | prüft, dass beide Fassungen dasselbe liefern (läuft in `test_einstiegspunkte.py` mit) |
| `bauen.py` | erzeugt Titelliste, Anweisungen und Protokollpakete |

- **Protokolle** stammen von ROIC.ai, werden dem privaten Artefakt beigelegt und gehören nicht in dieses öffentliche Repo; `bauen.py` lehnt einen Zielordner im Repo ab.
- **Kosten:** Die Auswertung läuft über das Claude-Kontingent des Nutzers, nicht über den API-Schlüssel. Angefragt wird Claude Sonnet 5.6 mit Aufwand `low` wie in der Probe. Antwortet ein anderes Modell, steht das am Ergebnis.
- **Frische:** Telefonkonferenz höchstens 100 Tage alt, Schätzungen höchstens 7 Tage. Ältere Schätzungen entfallen, das Ergebnis nennt es. Ergebnisse gelten als veraltet, sobald eine neuere Telefonkonferenz in der Titelliste steht.
- **Falsche Protokolle bei ROIC (31.12.2026):** Unter Camden Property (CPT) kam das Protokoll von Baytex Energy, unter Nissan (7201.T) das der Grupo Aval. Notierung und Datum stimmten, deshalb hatte die Probe dafür keine Prüfung. Neu ist `name_passt`: Ein kennzeichnendes Wort des Firmennamens muss am Protokollanfang oder mindestens dreimal vorkommen. Für 64 Firmen, die sich nur mit Kurznamen melden, gibt es eine nachgelesene Liste (Ablauf 31.12.2027). Vier weitere Titel (Advantest, Yamaha, Tokio Marine, T&D) bleiben offen, weil der Name nicht sicher erkennbar ist. Grenze: Firmen mit gleichem Namenswort unterscheidet die Regel nicht.
- **Abdeckung:** 870 von 1.342 Titeln auswertbar; 261 ohne Telefonkonferenz, 203 mit einer älter als 100 Tage, 6 mit unklarer Zugehörigkeit, 2 ohne eindeutige Notierung.
- **Nicht automatisch:** Neue Protokolle kommen erst mit einem neuen Bau in das Artefakt. Bis dahin kann der Nutzer ein eigenes Protokoll einfügen; dessen Zugehörigkeit zur Aktie ist nicht geprüft und so gekennzeichnet.
- **Unterschied zur Probe:** Das Antwortformat wird nur angewiesen, nicht erzwungen. Unlesbare oder gekürzte Antworten werden verworfen.
- **Regel berichtigt:** „weiterhin spätestens …“ gilt nicht mehr als unscharf.
- Die neun ausgewerteten Firmen der Probe sind übernommen, ohne die zwei schwachen Punkte.

### Nachprüfen und Fragen (`nachpruefung_v1`, `frage_v1`, 31.12.2026)
Beide stehen in `artefakt/zusatz.js` (nur Browser), Tests in `zusatz.test.mjs`.

| Regel | Punkte nachprüfen | Frage an die Telefonkonferenz |
|---|---|---|
| Quelle | Protokoll eines späteren Quartals | letztes oder eigenes Protokoll |
| Zitat | wörtlich, nur von der Firma | wörtlich, Analysten gekennzeichnet |
| Zahlen | nur mit gleicher Einheit im Zitat | nur mit gleicher Einheit im Zitat |
| Fällt die Prüfung durch | Punkt bleibt offen, mit Grund | Aussage entfällt und wird gezählt |

- **Schwelle:** Nennt die Bedingung genau eine Zahl mit eindeutiger Richtung (mindestens, nicht unter, über, mehr als, höchstens), rechnet der Code nach. Widerspricht der gemeldete Wert dem Urteil der KI, bleibt der Punkt offen. Ebenso, wenn die Rundung über das Ergebnis entscheidet (4,8 gegen 4,82 Mrd. $).
- **Übersprungenes Quartal** wird am Ergebnis genannt.
- **Verlauf:** Neue Punkte zu einer anderen Konferenz überschreiben die alten nicht; diese stehen samt Urteil unter „Frühere Einstiegspunkte“.
- **Verzerrung:** Offene Punkte zählen nicht als erfüllt. Erfüllte Punkte sagen nichts über den Kurs und sind kein Kaufsignal.
- **Grenze:** Ob Zeitraum und Abgrenzung (bereinigt, organisch) übereinstimmen, beurteilt nur die KI. Getestet mit nachgestellten Antworten, noch nicht mit echten.

### Neue Protokolle nachladen (31.12.2026)
Eine geplante Aufgabe führt mittwochs und samstags `artefakt/aktualisieren.py` von diesem Branch aus und spielt das Ergebnis ins Artefakt.
- Geladen wird nur, was seit dem letzten Mal neu ist (gleiche Notierung, ISIN und Konferenz gilt als vorhanden). Neue Protokolle kommen in neue Pakete, leere Pakete werden entfernt. Schätzungen werden für alle Titel erneuert.
- Nichts wird geändert, wenn `cf_earnings.json` älter als 3 Tage ist, der Zugriff abgelehnt wird, 5 Abrufe in Folge scheitern oder mehr als 10 % der Titel ohne Altersgrund wegfallen.
- Probelauf am 30.12.2026: 6 Abrufe statt 876, 870 Titel vorher und nachher auswertbar.

## Grenzen und Verzerrung
- Die Firmen wählen selbst, worüber sie sprechen. Die Punkte können deshalb zu freundlich ausfallen.
- Eigene Prognosen setzen Firmen oft vorsichtig an. Eine erreichte Prognose ist kein Qualitätsnachweis; darum darf die höhere Analystenschätzung die Schwelle sein.
- Zitat und Zahlen prüft der Code, Auswahl und Übersetzung nur ein zweiter Aufruf derselben KI. Gemeinsame Fehler beider Aufrufe bleiben möglich.
- Die Punkte sind kein Kaufsignal.

## Offen
Budget für alle Titel (876 Firmen mit frischer Telefonkonferenz × 0,0029 $ = rund 2,50 $ je Runde nach dem ersten Lauf; v2 mit Gegenprüfung wird teurer), Anzeige in der App und der Abgleich nach den nächsten Zahlen. Entscheidung nach dem Probelauf.
