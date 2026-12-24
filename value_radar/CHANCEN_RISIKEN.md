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

Nicht umgesetzt, mit Absicht: Eine Schlagzeile wird nicht als gut oder schlecht eingestuft. Nachrichten erzeugen oder ändern keine Idee.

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
- **Allgemeine Ideen:** Bei 160 Titeln gilt selbst die speziellste Idee für mindestens 20 Titel. Dort fehlt der Firmenbezug.
- **Grobe Stichwörter:** Mehrdeutige Wörter treffen gelegentlich ein anderes Thema. Deshalb steht in der App „automatisch über Stichwörter zugeordnet, nicht geprüft“.
- **Neue Titel** im Universum bleiben offen („Noch keine Idee hinterlegt“), bis sie in `ideen.json` stehen.
