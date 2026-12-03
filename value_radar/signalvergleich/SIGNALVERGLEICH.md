# Signalvergleich (signal_comparison_v1)

Stand: 29.11.2026. Reine Messung: `scoreContribution: 0`, keine Wirkung auf Fair Value, Urteil oder App.

## Frage und Entscheidung

Ergeben die heutigen Fair-Value-Berechnungen eine bessere Reihenfolge der Aktien als einfache Alternativen? Der Rückblick
2008–2025 (rund 9.500 Firmenjahre) zeigte als bestes einfaches Signal die Gewinnrendite (Rangkorrelation +0,08, bestes
Fünftel +9,9 % gegen schlechtestes +3,8 % Überrendite im Jahr). Ein Rückblick kann aber den heutigen Fair Value nicht
nachbilden. Entscheidung des Nutzers vom 29.11.2026: **erst messen, dann entscheiden.** Ab jetzt werden die Signale jeden Tag
festgehalten und gegen die späteren Kurse geprüft. Bericht je Quartal. Fair Value und Urteil bleiben bis zum Ergebnis
unverändert.

## Verglichene Signale

| Signal | Bedeutung | Offen, wenn |
|---|---|---|
| `fv_abstand` | Fair Value ÷ Kurs − 1 | kein positiver Fair Value |
| `ep_rang` | Perzentil der Gewinnrendite (Gewinn je Aktie ÷ Kurs) im eigenen Sektor am Stichtag; Verluste zählen als niedrigste Gewinnrendite | kein Gewinn je Aktie oder Sektor unter 10 Titeln |
| `composite` | Composite-Score des Scanners | außerhalb 0–100 |
| `quantum` | Quantum-Score des Scanners | außerhalb 0–100 |

Urteil (`kauf_urteil`) und Verlässlichkeit (`fv_confidence`) werden mitgespeichert, um später nach ihnen zu trennen.

## Ablauf

1. **Tagesstand** (`signalvergleich.py stand`, im Workflow `fv-verlauf` nach jedem precompute-3tage und täglich um 9:47 UTC):
   eine Datei je Kalendertag unter `value_radar/daten/signal_staende/JJJJ-MM-TT.json.gz` (gzip, rund 47 KB je Tag, etwa
   17 MB im Jahr). Ein bestehender Tag wird nie überschrieben. Die Kursart wird mit `forward_test.kursart` neu geprüft und
   nicht ungeprüft übernommen.
2. **Auswertung** (`signalvergleich.py`): Für jeden Stand t0 und Horizont 1M/3M/6M/12M (30/91/182/365 Tage) wird der
   Stand gesucht, der dem Horizont am nächsten liegt, höchstens 10 Tage daneben. Die Rendite rechnet `forward_test.rendite`:
   - nur Schlusskurse;
   - gleiche Währung und ISIN;
   - split-bereinigt;
   - ein Kurssprung außerhalb −50 % bis +100 % ohne Splitnachweis bleibt offen.

   Die Überrendite ist die Rendite minus Median der Region (Regionen wie im Vorwärtstest, mindestens 20 Titel). Je Signal
   werden berechnet:
   - die Rangkorrelation (Spearman) mit der Überrendite;
   - die mittlere Überrendite des oberen und des unteren Fünftels.

   Das Ergebnis steht in `value_radar/daten/cf_signalvergleich.json`. Es wird nur geschrieben, wenn sich der Inhalt ändert.

## Schwellen

| Konstante | Wert | Begründung |
|---|---|---|
| `TOLERANZ_TAGE` | 10 | Wochenenden und Lücken im Lauf; mehr würde Horizonte vermischen |
| `MIN_REGION` | 20 | wie im Vorwärtstest; ein Median aus wenigen Titeln ist kein Markt |
| `MIN_SEKTOR` | 10 | Rang aus weniger Titeln ist zu grob |
| `MIN_PAARE` | 200 | darunter „zu wenige Daten“, keine Kennzahl |
| `MIN_ZEITRAEUME` | 4 | darunter `vorlaeufig: true`; ein einziger Marktzeitraum kann jedes Ergebnis erklären |

## Nachtrag aus der Git-Historie

Am 29.11.2026 wurden 45 Tagesstände aus der Historie von `cf_universum.json` nachgetragen (13.10. bis 29.11.2026; je Tag der
letzte Stand). Ältere Stände haben keine Notierungskennung und werden nicht geschrieben. Erst ab dem 21.11.2026 gibt es eine
nachgeprüfte Kursart. Die Stände davor zählen deshalb nicht im Hauptergebnis (`horizonte`). Sie erscheinen nur im
gekennzeichneten Nebenblock `horizonte_kursart_ungeprueft` (`kursart_ungeprueft: true`), weil der Kurs dort auch ein Tageskurs
sein kann.

## Erster Messstand (29.11.2026)

| Block | 1M | 3M | 6M | 12M |
|---|---|---|---|---|
| Hauptergebnis (geprüfte Schlusskurse) | 0 Paare | 0 | 0 | 0 |
| Kursart ungeprüft | 25.250 Paare aus 25 Starttagen, **1 unabhängiger Zeitraum** | 0 | 0 | 0 |

Vorläufige Werte für 1M mit ungeprüfter Kursart, nur ein Monat (Mitte Oktober bis Ende November 2026):

| Signal | Rangkorrelation | oberes Fünftel | unteres Fünftel |
|---|---|---|---|
| Gewinnrendite-Rang im Sektor | +0,12 | +0,7 % | −3,3 % |
| Fair-Value-Abstand | +0,05 | −0,9 % | −3,3 % |
| Quantum | −0,04 | −0,8 % | 0,0 % |
| Composite | −0,11 | −2,8 % | −0,1 % |

Das ist **kein Ergebnis**. Alle Paare stammen aus einem einzigen Marktmonat, die täglichen Starts überlappen fast vollständig.
Die Richtung passt zum Rückblick 2008–2025, aber ein Monat kann ebenso gut eine Sektor- oder Stilbewegung sein.

## Trennung nach Fair-Value-Regeln (29.11.2026)

Das Signal `fv_abstand_neue_regeln` zählt nur Stände ab den neuen Fair-Value-Regeln (`fv_stetig_v1`, `methoden_ausreisser_v1`, gemergt am 29.11.2026 um 14:45 UTC). `fv_abstand` enthält alte und neue Regeln. Details stehen in `VORWAERTSTEST.md`.

## Grenzen

- Überlappende Zeiträume, und derselbe Titel steht in vielen Paaren. Deshalb gibt es keinen Signifikanztest; maßgeblich ist
  `unabhaengige_zeitraeume`.
- Titel, die später nicht mehr im Universum stehen, fallen heraus (mögliche Überlebensverzerrung zugunsten aller Signale).
- Dividenden sind nicht enthalten. Das benachteiligt Titel mit hoher Ausschüttung leicht, darunter oft solche mit hoher
  Gewinnrendite.
- Ändert sich die Fair-Value-Methode, misst der Vergleich eine Mischung. Bei Bedarf später nach `scanner_method` trennen.

## Zeitplan

- **Ende Dezember 2026:** erste 1M-Werte mit geprüften Schlusskursen.
- **Ende Februar 2027:** erster Quartalsbericht (3M, dann etwa 3 unabhängige 1M-Zeiträume).
- **Frühestens Ende 2027:** Entscheidung über eine Änderung am Fair Value, und nur bei klarem Abstand über mehrere unabhängige
  Zeiträume.

## Value-Trap-Verdacht im Tagesstand (03.12.2026)
- Jeder Tagesstand speichert aus der Universumszeile `value_trap_pruefung` (Methode `value_trap_signale_v1`, valueapp-cf `VALUE-TRAP.md`) die Felder `vt_verdacht`, `vt_billig` und `vt_n`.
- Gelesen werden nur gültige Zeilen: Methode, `scoreContribution` 0, ganzzahlige Anzahl. Sonst steht dort `null`.
- `_value_trap_messung` vergleicht je Horizont die Überrendite gegen den Median der Region: billige Titel mit Verdacht gegen billige Titel ohne Verdacht. Je Gruppe mindestens 10 Werte (`VT_MIN_GRUPPE`), sonst mit Grund offen.
- Ergebnis unter `horizonte.<Zeitraum>.value_trap`.
- Erste Monatswerte etwa ab dem 03.01.2027. Erst danach entscheidet der Nutzer über eine Wirkung aufs Urteil.
