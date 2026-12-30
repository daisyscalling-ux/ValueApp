# Konkrete Einstiegspunkte je Firma (`einstiegspunkte_ki_v1`, P111)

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
| Punkte | je einer zu Geschäft, Ausblick, Risiko | der Risikopunkt verhindert reine Firmenwerbung |
| Zitat | wörtlich im Protokoll, 30–400 Zeichen, nicht von Analysten, keine Frage | Beleg ohne Deutung |
| Zahlen | mit derselben Einheit im Zitat oder in den Schätzungen | keine erfundenen Schwellen |
| Schwelle | bei `zahl` Pflicht; Wörter wie „stark“ verboten | muss mit ja oder nein prüfbar sein |

Was nicht besteht, entfällt mit Grund. Die Grenzwerte sind gesetzt, nicht kalibriert.

## Messung vor dem Lauf (30.12.2026)
- 1.079 von 1.342 Titeln haben eine Telefonkonferenz in der Datenquelle, 876 davon höchstens 100 Tage alt, 263 keine.
- Bei 19 von 20 geprüften Firmen lag das Protokoll vor (36.000 bis 81.000 Zeichen). Bei Sony ist es leer; Hitachi rückt nach. Wie oft das im Universum vorkommt, ist nicht gemessen.
- Bei 4 von 19 (Tesla, Netflix, Toyota, Allianz) lassen sich Fragesteller nicht erkennen, weil das Protokoll keinen passenden Telefonisten führt. Solche Punkte tragen `sprecherGeprueft: false`.

## Probelauf
Workflow `einstiegspunkte-probe` (nur von Hand): 20 Firmen, drei davon doppelt, höchstens 0,15 $ (Grenze im Code, zählt nicht in `ki_kosten.json`). Schreibt nichts ins Repo.

Ziele, vor dem Lauf festgelegt:
1. mindestens 85 % der vorgeschlagenen Punkte bestehen die Prüfung,
2. mindestens 18 von 20 Firmen haben zwei oder mehr Punkte, mindestens 17 einen Risikopunkt,
3. mindestens 5 von 6 erwarteten Themen bei Reddit, Microsoft und Nike getroffen,
4. beim Nachlesen gegen das Protokoll sind mindestens 80 % richtig, firmenspezifisch und eindeutig prüfbar.

## Grenzen und Verzerrung
- Die Firmen wählen selbst, worüber sie sprechen. Die Punkte können deshalb zu freundlich ausfallen.
- Eigene Prognosen setzen Firmen oft vorsichtig an. Eine erreichte Prognose ist kein Qualitätsnachweis; darum darf die höhere Analystenschätzung die Schwelle sein.
- Geprüft werden Zitat und Zahlen, nicht die Auswahl und die Übersetzung.
- Die Punkte sind kein Kaufsignal.

## Offen
Budget für alle Titel (grob 2 $ je Runde, geschätzt), Anzeige in der App und der Abgleich nach den nächsten Zahlen. Entscheidung nach dem Probelauf.
