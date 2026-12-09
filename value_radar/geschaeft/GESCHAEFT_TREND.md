# 09.12.2026 · Halte-Check v2: Geschäftsentwicklung über mehrere Jahre (geschaeft_trend_v1, Entscheidung des Nutzers)

**Anlass.** Wunsch des Nutzers: Der Halte-Check soll auch fragen, ob sich am Unternehmen etwas geändert hat. Vorbild ist Buffetts Verkaufsregel: Er verkauft, wenn sich das Geschäft dauerhaft verschlechtert, nicht wegen des Kurses. Dieser Schritt deckt die Jahreszahlen ab. Management- und Strategiewechsel folgen als eigene Module: KI-Ereignisse ab jetzt archivieren und SEC-Meldungen 8-K (Item 5.02 und 2.01).

**Regeln.** Je Kennzahl wird das letzte Geschäftsjahr gegen den Median der drei Vorjahre verglichen. Nötig sind vier aufeinanderfolgende Jahre aus einer Quelle; die Quellen werden nicht gemischt.

| Kennzahl | Signal | Quelle |
|---|---|---|
| Umsatz | zweimal in Folge gesunken und insgesamt ≥ 10 % | ROIC-Archiv (roic_annual_archive_v1) |
| EBITDA-Marge | ≥ 5 Pp und ≥ 20 % unter dem Median (nur bei positivem Median) | ROIC-Archiv |
| Gesamtkapitalrendite (Jahresüberschuss ÷ Bilanzsumme) | ≥ 3 Pp und ≥ 30 % unter dem Median (nur bei positivem Median) | Finanzhistorie (SEC oder ROIC) |
| Nettoschulden ÷ Bilanzsumme | ≥ 15 Pp über dem Median (z. B. große Übernahme) | Finanzhistorie |

**Wirkung auf die Stufe.**
- Jedes Signal zählt als Warnsignal, wie eine gesenkte Gewinnschätzung. Ein Signal ergibt „Prüfen“; zwei Signale mit dem Urteil „meiden“ ergeben „Verkauf erwägen“.
- Bei Zyklikern (dataCyclical) zählt nur der Schuldenanstieg. Die drei anderen Signale erscheinen dort als Hinweis „kann Zyklus sein“.
- Endet das Geschäftsjahr nach dem Kaufdatum laut Logbuch, steht dabei „Geschäftsjahr endete nach deinem Kauf“.

**Offen statt falsch.**
- Eine Kennzahl bleibt mit Grund offen, wenn:
  - weniger als vier lückenlose Jahre vorliegen;
  - das letzte Geschäftsjahr älter als 550 Tage ist;
  - die Berichtswährung wechselt;
  - die Vorjahre keinen positiven Wert haben;
  - die Identität abweicht (Notierung, ISIN, Währung).
- Bei Finanzwerten sind EBITDA-Marge und Nettoschulden by_design offen.
- Die App prüft beim Lesen erneut:
  - Schema, Methode und scoreContribution 0;
  - Alter höchstens 96 h und gleiche Schwellen;
  - Jahresfolge und Wertebereich.
- Die App rechnet jedes Signal selbst nach. Weicht es von der Pipeline ab, bleibt die Kennzahl offen.

**Messung** am 09.12.2026 (1.340 Titel):

| Kennzahl | Signal | ohne Signal | offen |
|---|---|---|---|
| Umsatz | 72 | 1.244 | 24 |
| EBITDA-Marge | 83 | 937 | 320 (274 Finanzwerte) |
| Gesamtkapitalrendite | 149 | 1.086 | 105 |
| Nettoschulden | 29 | 928 | 383 (274 Finanzwerte) |

**Probelauf** über das Universum mit App-Code, ohne Fair Value seit Kauf:
- 2 Titel ohne Daten; bei 0 Kennzahlen weicht die Pipeline von der App-Nachrechnung ab.
- Stufen v1 → v2:

| Stufe | v1 | v2 |
|---|---|---|
| Verkauf erwägen | 253 | 306 |
| Prüfen | 856 | 818 |
| Halten | 210 | 195 |
| Offen | 23 | 23 |

- 68 Wechsel: 15 von Halten zu Prüfen, 53 von Prüfen zu Verkauf erwägen.
- Auslöser der Wechsel: Gesamtkapitalrendite 49, Marge 32, Umsatz 21, Schulden 16 (ein Titel kann mehrere haben).
- Beispiele:
  - SNPS: Marge, Rendite und Schulden (Ansys-Übernahme) → Verkauf erwägen.
  - IFX.DE: Umsatz, Marge und Rendite → Prüfen.
  - Micron bleibt bei „Prüfen“, weil die Gewinne am Margenhoch liegen; die Jahreszahlen zeigen keinen Bruch.

**Verzerrung und Grenzen.**
- **Rohstoffwerte:** Der Zyklik-Test (Margenschwankung) erfasst nicht alle Rohstoffwerte. 12 der 68 Wechsel betreffen Energie- und Rohstofftitel wie COP, EOG und DVN. Deren Rendite fällt mit dem Rohstoffpreis, nicht mit dem Burggraben. Diese Titel sehen damit eher zu schlecht aus.
- **Übernahmen:** Wer mit Schulden zukauft, bekommt ein Signal, auch wenn der Zukauf sinnvoll ist. Das ist gewollt: Buffett prüft genau dann, ob das Management Kapital gut einsetzt.
- **Nur Jahreswerte:** Ein Bruch zeigt sich erst mit dem nächsten Jahresabschluss.
- **Nicht kalibriert:** Die Schwellen sind gesetzt, nicht gemessen. Kein Signal ist ein Verkaufssignal.
