# Chancen und Risiken je Aktie

Stand 24.12.2026, Methode `chancen_risiken_v1`. Code und Ideen: `value_radar/chancen_risiken/`, Workflow `news-trends.yml` (zweimal täglich), Karte in der Einzelanalyse der App.

## Anlass
Der Nutzer möchte Themen sehen, die einen Kurssprung auslösen können, aber nicht müssen. Es geht um Katalysatoren und Ideen, nicht um eine gemessene Wirkung. Zusätzlich sollen die Nachrichten einfließen, die die Pipeline ohnehin erfasst.

## Ideen (`ideen.json`)

| Regel | Umsetzung |
|---|---|
| Aufbau | Eine Idee steht einmal in der Datei und gilt für mehrere Titel: Titel, These, Chance, Risiko, Anzeichen, Suchmuster |
| Beide Seiten | Ohne Chance oder ohne Risiko bricht der Lauf ab |
| Bezug | `stark` oder `teilweise`; `umgekehrt`, wenn die Chance dieses Unternehmen belastet (17 Zuordnungen) |
| Identität | Notierung, ISIN und Währung müssen zum Universum passen, sonst bleibt der Titel offen |
| Prüfdatum | geprüft 24.12.2026, läuft ab am 24.06.2027; danach zeigt die App „Bitte prüfen“ |
| Score | `scoreContribution: 0`, kein Einfluss auf Fair Value, Score oder Urteil |

**Herkunft:** Die Texte und Zuordnungen sind ein KI-Entwurf. Sie sind nicht einzeln mit Quellen belegt; das steht als `kennzeichnung` in der Datei und in der App.

## Schlagzeilen
Quelle ist das Archiv aus `news_trends_v1`. Es gibt keine neuen Abrufe und keine KI-Kosten. Eine Schlagzeile erscheint bei einer Idee nur, wenn alles zutrifft:

1. Sie wurde für genau diese Notierung erfasst und ist höchstens 30 Tage alt.
2. Sie nennt die Firma: Kern des Namens, Kürzel in Großbuchstaben oder ein Rufname aus `RUFNAMEN`. Groß- und Kleinschreibung zählt.
3. Sie passt zum Suchmuster der Idee. Der eigene Firmenname zählt dabei nicht als Thema.
4. Sie ist keine Routine-Meldung, kein Kauftipp, Aktienvergleich, Kursziel oder Bewertungsartikel (`TIPP`). Solche Artikel wären ein verstecktes Kaufsignal.
5. Der Link beginnt mit `https://`.

Je Titel und Idee erscheinen höchstens die drei neuesten. Ist das Archiv älter als 72 Stunden, bleiben die Schlagzeilen offen, die Ideen bleiben.

Dieser Teil stuft eine Schlagzeile nicht als gut oder schlecht ein. Das macht seit 24.12.2026 nur die Aktualisierung (nächster Abschnitt).

## Warum gerade hier (`bezug`, seit 24.12.2026)
Bei 160 Titeln gilt selbst die speziellste Idee für mindestens 20 Titel. Für diese 160 steht in `ideen.json` ein Text mit höchstens 220 Zeichen, was die Firma von den anderen unterscheidet. KI-Entwurf ohne einzelne Quellenprüfung, gleiche Kennzeichnung und gleiches Prüfdatum wie die Ideen.

Abgleich mit den Schlagzeilen im Archiv am 24.12.2026: 13 Texte nachgebessert, zum Beispiel Lumentum (Marvell will übernehmen), Rotork (Angebot von ABB), Dominion (NextEra), Commerzbank (UniCredit), Bawag (Kauf von Permanent TSB gerichtlich blockiert). Bei Kraft Heinz wurde die Idee „Abspaltung“ entfernt, weil die Führung sie nicht mehr verfolgt. Titel ohne passende Schlagzeile im Archiv sind so nicht geprüft.

## Aktualisierung aus Nachrichten und Trends (`chancen_risiken_ki_v1`, seit 24.12.2026)
Wunsch des Nutzers: Chancen und Risiken sollen sich mit neuen Nachrichten und Trends ändern. `ki_aktualisierung.py` läuft einmal täglich in `news-trends-ki` nach der Trend-Einordnung, ein Aufruf von Claude Haiku 5.5. Ergebnis: `daten/cf_chancen_risiken_ki.json`; `chancen_risiken.py` übernimmt es in die Datei für die App.

**Eingabe:** höchstens 250 (bis 25.12.2026: 300) neue Schlagzeilen der letzten 3 Tage, höchstens 3 je Titel, Ereignisse zuerst (`EREIGNIS`, seit 26.12.2026 höchstens 50), danach reihum je Titel. Ohne Tipps, Routine, Kursseiten und Werbung von Klagekanzleien. Schon ausgewertete Schlagzeilen werden 8 Tage gemerkt und nicht erneut gesendet. Dazu die Themen der Trend-Einordnung, wenn sie höchstens 36 Stunden alt ist.

**Ausgabe:**
1. **Neuigkeit** zu einer hinterlegten Idee: Chance oder Risiko, ein Satz, bis zu 3 Schlagzeilen als Beleg. Bei einem allgemeinen Trend ohne Chance oder Risiko (`trend_neutral_v1`).
2. **Neue Idee**, wenn keine passt (zum Beispiel ein Übernahmeangebot): immer mit Chance und Risiko und mindestens 2 verschiedenen Schlagzeilen.

| Prüfung | Folge |
|---|---|
| Beleg unbekannt oder von einer anderen Aktie | verworfen |
| Idee gehört nicht zur Aktie, oder keine Schlagzeile trifft das Suchmuster der Idee | Meldung erscheint bei der Firma, ohne Idee |
| Trend trifft das Suchmuster der Idee nicht | verworfen |
| Zahl im Text steht in keiner belegenden Schlagzeile | verworfen |
| Kauf-/Verkaufsempfehlung, Kursziel, Bewertungsurteil, zu langer Text | verworfen |
| Neue Idee ohne Risiko, ohne Anzeichen oder mit nur einer Schlagzeile | verworfen |
| Notierung, ISIN oder Währung passt nicht zum Universum | Titel wird nicht gesendet |

- **Ablauf:** 30 Tage nach der neuesten Schlagzeile verschwindet ein Eintrag. Je Aktie, Idee und Seite gilt nur die neueste Neuigkeit; in der App höchstens 2 je Idee und 2 neue Ideen je Titel.
- **Geprüftes bleibt:** `ideen.json`, Bezug und Prüfdatum ändert der Lauf nie. KI-Ideen tragen `ki: true`, alles trägt `scoreContribution: 0` und die Kennzeichnung „nicht geprüft“.
- **Fehler:** Scheitert der Aufruf oder ist das Budget erreicht, bleibt der letzte Stand. Nach 72 Stunden ohne Auswertung nennt die App das.
- **Kosten:** Anteil 0,30 $ im Monat (`ki/KI.md`, bis 26.12.2026: 0,20 $). Gemessen 0,003 bis 0,007 $ je Lauf; mit den Einzelentscheidungen (Regeln 3) 0,006 bis 0,011 $, im Mittel 0,0083 $.

**Probelauf** auf der Datenkopie vom 24.12.2026 mit simulierter Antwort: 300 Schlagzeilen aus 219 Titeln, 46 Schlagzeilen aus Trends, rund 55.000 Zeichen. An den bestehenden Ideen und Schlagzeilen ändert sich nur Kraft Heinz (1.610 → 1.609). Wie gut die Auswertung inhaltlich ist, zeigt erst der erste echte Lauf.

**Erster echter Lauf (25.12.2026, Regeln 1):** 30.662 Tokens ein, 2.823 aus, 0,0045 $. 18 Neuigkeiten, 1 neue Idee, 5 verworfen, 0 allgemeine Trends. Alle 19 Einträge gegen die Schlagzeilen gelesen, Fehler und Korrektur:

| Befund | Ursache | Regeln 2 (25.12.2026) |
|---|---|---|
| Vertrag von Venture Global bei Cheniere | eigener Filter: Kürzel LNG heißt auch Flüssiggas | `KUERZEL_MEHRDEUTIG`; weitere Verwechslungen (PTC, SOLV, ADI, HPQ, WEC, GE, DOW, FOX) in `ANDERE`. Gilt auch für die Schlagzeilen je Idee |
| Werbung von Klagekanzleien bei Caterpillar | Filter zu eng | `SEITE` erweitert, Regel im Prompt |
| 7 Meldungen bei einer unpassenden Idee, z. B. Whistleblower bei „Selbstfahrende Autos“ | die KI musste eine Idee wählen | Themenprüfung über das Suchmuster; sonst ohne Idee bei der Firma |
| Kein Trend | gemeinsame Liste mit den Firmenmeldungen | eigene Liste `trends` |
| 2 Sätze mit Zusätzen, die nicht in der Schlagzeile stehen (Nike, Aufschlag bei Imperial Brands) | freie Ergänzung | strengerer Prompt. Code kann das nur bei Zahlen prüfen |

**Zweiter Lauf (25.12.2026, 9:53 UTC):** kein Ergebnis, 0,0067 $. `effort` mittel war mein Fehler: Das Denken zählt zur Antwort und überschritt die 8.000 Tokens. Zurück auf `low`. Außerdem zeigte die App danach weiter die Einträge nach alten Regeln; jetzt verwirft schon `chancen_risiken.py` sie über `regeln`, unabhängig vom KI-Lauf.

Einträge nach alten Regeln zählen nicht mehr; der nächste Lauf wertet die letzten 3 Tage neu aus. Die Antwort vom 25.12. durch die neuen Regeln geschickt: 16 Meldungen bleiben, 6 bei einer Idee, 10 bei der Firma. Darunter sind 3 (DoorDash, Tesla, Darden), die inhaltlich zur Idee passen, deren Schlagzeile das Stichwort aber nicht nennt. Das ist der gewollte Preis: lieber ohne Idee als falsch zugeordnet.

**Dritter Lauf (25.12.2026, 12:57 UTC, Regeln 2):** 0,0033 $, 7 Neuigkeiten (5 je Firma, 2 Trends), 1 neue Idee. Alle 8 gegen die Schlagzeilen gelesen: Firmen stimmen. Ein US-Gesetz gegen Chinas Zugang zu KI-Chips stand aber bei 25 Titeln als Chance.

**Trends ohne Richtung (`trend_neutral_v1`, 25.12.2026, Entscheidung des Nutzers):** Ein Trend betrifft viele Firmen, seine Richtung kann je Firma verschieden sein. Die KI gibt deshalb keine Richtung mehr an, gespeicherte Trends werden beim Zusammenführen neutral. Bei Meldungen zu einer Firma bleibt Chance oder Risiko. Je Idee gilt nur der neueste Trend.

**Lauf vom 26.12.2026 (Regeln 2):** 250 Schlagzeilen, 8 Meldungen, 0,0032 $. Die KI überging klare Ereignisse, zum Beispiel das Verkaufsverbot für Metas Datenbrille, den Ford-Rückruf, die FDA-Anfrage bei SharkNinja und das Kartellverfahren gegen Amazon (wie zuvor Gilead und DoorDash). Bei Caterpillar meldete sie die Klägersuche einer Kanzlei als Risiko, obwohl der Prompt das ausschließt.

**Einzelentscheidung (`ereignis_einzeln_v1`, Regeln 3, 26.12.2026):**

| Teil | Regel |
|---|---|
| Filter vor der KI (`SEITE2`) | weitere Kanzleien, Pflichtmeldungen zu Beständen und Rückkäufen, Kursprognosen, Serienartikel. Am Archiv gemessen: 288 von 12.655 Überschriften in 30 Tagen, Stichprobe von 90 gelesen |
| Eigener Block `<ereignisse>` | höchstens 50 Schlagzeilen, die das Muster `EREIGNIS` treffen (neu: exit, signs) |
| Entscheidung je Schlagzeile | chance, risiko, meinung, werbung, andere_firma oder nebensache. Die Aktie kommt aus der Schlagzeile, nicht aus der Antwort |
| Ausgelassen | wird als `ohneEntscheidung` gezählt und am nächsten Tag erneut gefragt |

Beleg-, Zahlen- und Textprüfung gelten unverändert. Mehr Meldungen heißt nicht mehr Gewicht: `scoreContribution` bleibt 0. **Verzerrung:** Das Muster kennt nur englische Wörter; Ereignisse ohne Stichwort laufen weiter über die offene Auswahl. Je Aktie, Idee und Seite bleibt nur die neueste Meldung, ein zweites Ereignis derselben Firma kann sie verdrängen.

**Probelauf:** `news-trends-ki` mit `art = probe` auf dem Branch, zwei Aufrufe an den Schlagzeilen vom 26.12. Erwartung und Ziel wurden vorher festgelegt (`probelauf_20261226.json`): mindestens 80 % der Pflicht-Meldungen, höchstens 1 falsche je Lauf.

**Erster Probelauf (26.12.2026, 11:55 UTC, mit Denken):** Ziel erreicht, 15 und 17 von 17 getroffen, 0 falsche, 0 ohne Entscheidung, je 0,008 $. Drei Mängel, danach korrigiert:

| Befund | Korrektur |
|---|---|
| 10.557 und 11.230 von 12.000 erlaubten Tokens bei 46 Ereignissen, davon rund 8.000 Denken. Mit 80 Ereignissen wäre die Antwort abgebrochen, der Monatsanteil von 0,20 $ überschritten | Versuch ohne Denken, siehe zweiter Probelauf |
| RTX: im Block als „meinung“ entschieden, über die offene Auswahl trotzdem gemeldet | Ereignis-Schlagzeilen zählen nur noch im eigenen Block |
| Neue Idee fasste Imperial Brands und DCC zusammen, zwei verschiedene Übernahmen | Regel im Prompt: genau ein Vorhaben je Idee. Code kann das nicht prüfen |

**Zweiter Probelauf (26.12.2026, 13:26 UTC), je zwei Durchgänge:**

| | Pflicht getroffen | falsch | Tokens Antwort | Kosten |
|---|---|---|---|---|
| ohne Denken | 11 und 8 von 17 | 0 und 0 | 3.575 und 5.341 | 0,0046 und 0,0055 $ |
| mit Denken | 17 und 16 von 17 | 0 und 0 | 15.888 und 6.827 | 0,0107 und 0,0062 $ |

Ohne Denken hielt die KI die Übernahme von Imperial Brands bei allen drei Firmen für „andere_firma“ und meldete im zweiten Durchgang reine Kursartikel. Deshalb bleibt das Denken an, mit höchstens 50 statt 80 Ereignissen und 20.000 Tokens. Bricht eine Antwort trotzdem ab, bleibt der letzte Stand. RTX kam mit Denken nicht mehr zurück, vermischte Übernahmen auch nicht.

**Bleibende Schwächen:** Chance oder Risiko schwankt bei Käufern und Stellenabbau (Altria einmal Chance, einmal Risiko; Oracle ebenso). Eine Meldung zu Altria landete bei der Idee „illegale Vapes“. Die Kennzeichnung „nicht geprüft“ bleibt deshalb. Der Probelauf nutzt nur einen Tag; dieselben Schlagzeilen dienten zum Nachschärfen, ein unabhängiger Test sind erst die nächsten Tagesläufe.

**Nachschärfung (`ereignis_neutral_v1`, Regeln 4, 30.12.2026, P70):** Gesammelt über fünf Tagesläufe (26. bis 30.12.), danach einmal geändert. Alle 58 Einträge und 5 KI-Ideen vom 30.12. gelesen.

| Befund | Korrektur |
|---|---|
| Richtung ohne Beleg: Oracles Stellenabbau als Chance; Käufer mal Chance (Altria, Ares, Prysmian), mal Risiko (UnitedHealth, Palo Alto) | Neue Art „neutral“: Käufer, Teilverkauf und Stellenabbau ohne Richtung. Beim Stellenabbau setzt es der Code (`STELLEN`), sonst die KI. Ein Angebot für die Firma selbst bleibt Chance |
| Falsch übersetzt: Netflix habe „die Weltmeisterschaft gewonnen“ (gemeint sind Übertragungsrechte), sichtbar bei 16 Titeln | Regel im Prompt; eine einzelne Firma ist kein Trend |
| Trends aus einer Aktienliste („3 Defense Stocks for 2027“) oder einer Analystenmeinung | Listen filtert der Code (`TIPP`), auch bei den Schlagzeilen je Idee; der Rest steht im Prompt |
| Verdrängt: 74 Meldungen erzeugt, 58 blieben, weil je Firma und Seite nur die neueste ohne Idee zählte (z. B. Aktionärsklage gegen Amazon durch das Kartellverfahren) | Ohne Idee bis zu 3 verschiedene Ereignisse je Firma. Dasselbe Ereignis (`GLEICH_AB`: mindestens die Hälfte der Wörter gleich) zählt einmal |
| Wiederholt: Hack bei Coinbase an zwei Tagen | Die KI sieht im Block `<gemeldet>`, was schon gemeldet ist, und antwortet „bekannt“ |
| Erfundene Begründung: „Nachfrage bleibt laut Ideenthema beliebt“ | Verweise auf die Ideenliste verwirft der Code |
| Neue Ideen nur beim Käufer (Imperial Brands stand nur bei Altria) | Käufer und Ziel zählen, wenn eine Überschrift sie nennt |
| Nebensachen (Klage eines Leibwächters, kleiner Lizenzvertrag) | Beispiele im Prompt |
| „Surgery Partners“ und Fondsgesellschaften bei Partners Group (106 von 109 Treffern in 30 Tagen) | Erkennung nur noch mit „Partners Group“ (`ANDERE`) |
| Costco und Netflix als Trend, trotz Prompt-Regel | Code (`trend_firma_v1`): Beginnt der Satz mit genau einer Firma, die auch jede Schlagzeile nennt, ist es kein Trend. An 17 gespeicherten Trends verworfen: Netflix, Costco und ein Fidelity-Analyst; „Zölle treffen GM und Ford“ bleibt |
| Echte Beteiligungskäufe galten als Routine-Fondsmeldung (19 von 21 in 30 Tagen) | Ausnahme `BETEILIGUNG`, 16 Schlagzeilen kommen hinzu |

Zuerst verworfen, weil die übliche Namenserkennung „US“ für T-Mobile US und „Dow“ für Dow Inc. hält: „Trend nennt nur eine Firma“ als Code-Regel. `trend_firma_v1` umgeht das: Es zählt nur das erste eigene Wort des Namens ab 4 Zeichen (oder ein Rufname) und nur am Satzanfang. Firmen mit kürzerem Namen erkennt die Regel nicht.

**Verzerrung:** „neutral“ nimmt Käufern einen Pluspunkt, den die Überschrift nicht belegt. Firmen mit vielen Meldungen zeigen jetzt bis zu 3 statt 2 Einträge; das trifft vor allem große US-Werte. `scoreContribution` bleibt 0. Schwellen gesetzt, nicht kalibriert. Mit Regeln 4 gelten ältere Einträge nicht mehr: Bis zum nächsten KI-Lauf (täglich 8 Uhr UTC) zeigt die Karte keine Neuigkeiten.

**Probelauf:** zusätzlich `probelauf_20261230.json` (39 Ereignisse, 6 Pflicht-Meldungen, 3 unerwünschte Trends). Ziel je Lauf: 80 % der Pflicht-Meldungen, höchstens 1 falsche, 80 % der festgelegten Richtungen, kein unerwünschter Trend. Die Beispiele kommen aus denselben Tagen wie die Befunde; ein unabhängiger Test sind erst die nächsten Tagesläufe. 

| Probelauf | 26.12. | 30.12. |
|---|---|---|
| 1 (30.12., 0,037 $) | Ziel erreicht: 17 von 17 Pflicht-Meldungen, 0 falsche, 10 von 10 Richtungen (beide Läufe) | verfehlt: 6 von 6 Pflicht-Meldungen, 6 von 6 Richtungen, aber 3 falsche (Pfizer-Werk, Surgery Partners, Rocket Lab) und Costco als Trend |
| 2 (30.12., 0,030 $) | Lauf 1 verfehlt: 11 von 17 Pflicht-Meldungen; Lauf 2 erreicht: 17 von 17, 10 von 10 Richtungen; 0 falsche | Ziel erreicht: 6 von 6 Pflicht-Meldungen, 6 von 6 Richtungen, 1 falsche (Rocket Lab, erlaubt ist 1), kein falscher Trend (beide Läufe) |
| 3 (30.12., 0,037 $) | Ziel erreicht (beide Läufe): 16 und 17 von 17 Pflicht-Meldungen, 0 und 1 falsche, 9 und 10 von 10 Richtungen | Ziel erreicht (beide Läufe): 6 von 6, 6 von 6 Richtungen, 1 falsche (Rocket Lab), kein falscher Trend |

Zum verfehlten Lauf: Die Antwort hatte 2.634 Tokens, die übrigen 11 aller drei Probeläufe 9.894 bis 14.702. Das Modell hat vermutlich ohne Nachdenken geantwortet; bei `adaptive` entscheidet es das selbst. Kommt eine Antwort ohne Denken, wird jetzt genau einmal neu gefragt, sofern das Monatsbudget reicht. Beide Anfragen werden gebucht (`lauf.anfragen`, `lauf.mitDenken`). Fehlt das Denken auch beim zweiten Mal, gilt die Antwort trotzdem und ist erkennbar. Im dritten Probelauf dachte das Modell jedes Mal nach; die Nachfrage ist deshalb nur mit Tests geprüft, nicht im echten Lauf.

Weiter ungenau: Eine Idee zum Angebot für Imperial Brands nennt am 30.12. nur Altria, obwohl Japan Tobacco und Imperial Brands in den Überschriften stehen. Alle drei haben eigene Meldungen aus den Vortagen.

Vor dem zweiten Lauf nimmt die Eingabe vom 30.12. 7 Schlagzeilen heraus, die der Code jetzt vorher aussortiert (darunter Surgery Partners). Grenze des Listenfilters: „Lululemon Is Exiting Footwear. These 2 Shoe Stocks …“ enthält ein echtes Ereignis und fällt mit weg.

**Grenzen:** 234 der 300 Schlagzeilen betrafen Titel an NYSE und NASDAQ, 12 Tokio; kleine und nicht englischsprachige Firmen bekommen seltener Neuigkeiten. Die KI liest nur Überschriften, keine Artikel. Die Prüfung sichert Herkunft und Zahlen, nicht die richtige Deutung. Bekannte Firmen wirken dadurch nicht besser oder schlechter bewertet, weil nichts in den Score fließt.

## Messung (Datenkopie von main, 24.12.2026)

| Größe | Wert |
|---|---|
| Ideen | 332, davon jede mindestens einem Titel zugeordnet |
| Zuordnungen | 4.779, davon 2.174 stark |
| Titel mit Ideen | 1.340 von 1.342; offen: Cboe und Octave Intelligence (ISIN fehlt im Universum) |
| Schlagzeilen | 1.610 bei 879 Titel-Idee-Paaren |
| Titel mit Schlagzeile | 474 von 1.342 (35 %) |
| Laufzeit | rund 3 Sekunden |

**Treffgenauigkeit:** Drei Durchsichten von je 100 zufälligen Schlagzeilen während der Entwicklung, nur anhand der Überschrift. Danach wurden Suchmuster nachgebessert. Grob 5 bis 10 von 100 passen weiterhin nicht zum Thema. Das ist eine Schätzung durch Lesen, keine unabhängige Messung.

## Verzerrungen und Grenzen
- **Große US-Werte:** Eine Schlagzeile haben 212 von 351 Titeln an der NYSE und 118 von 176 an der NASDAQ, aber nur 24 von 225 in Tokio, 6 von 59 in der Schweiz und 2 von 49 in Stockholm. Das Archiv ist überwiegend englisch. Keine Schlagzeile heißt nicht, dass nichts passiert.
- **Aufmerksamkeit ist kein Beleg:** Viele Schlagzeilen machen eine Idee nicht wahrscheinlicher. Die Reihenfolge der Ideen hängt deshalb nicht von den Nachrichten ab.
- **Allgemeine Ideen:** Bei 160 Titeln gilt selbst die speziellste Idee für mindestens 20 Titel. Dort steht seit 24.12.2026 ein Satz zum Firmenbezug (`bezug`).
- **Grobe Stichwörter:** Mehrdeutige Wörter treffen gelegentlich ein anderes Thema. Deshalb steht in der App „automatisch über Stichwörter zugeordnet, nicht geprüft“.
- **Neue Titel** im Universum bleiben offen („Noch keine Idee hinterlegt“), bis sie in `ideen.json` stehen.
