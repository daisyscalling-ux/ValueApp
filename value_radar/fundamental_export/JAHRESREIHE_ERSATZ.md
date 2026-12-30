# Eigenkapital und Gewinn je Aktie aus der Yahoo-Jahresreihe (`eigenkapital_jahresreihe_v1`, `eps_jahresreihe_v1`, 30. Dezember 2026, P103)

**Anlass:** Bei 25 US-Titeln (z. B. AT&T, Johnson & Johnson, Procter & Gamble) nennt die SEC-Datenschnittstelle kein Eigenkapital. KBV und Eigenkapitalrendite fehlten in der Bewertung, obwohl die Jahresreihe je Aktie derselben Datei den Yahoo-Wert enthält. Bei CaixaBank fehlte so der Gewinn je Aktie.

**Entscheidung des Nutzers (30.12.2026):** Eigenkapital für alle 25 Titel übernehmen, den Gewinn je Aktie nur bei CaixaBank.

## Regel

Alles nötig, sonst bleibt der Wert offen:

| Prüfung | Eigenkapital | Gewinn je Aktie |
|---|---|---|
| Abschluss | SEC, ohne Eigenkapital | Yahoo, ohne EPS |
| Titel | jeder, der die Prüfungen besteht | geprüfte Liste (BME:CABK, ISIN, Geschäftsjahr 2025, Prüfung bis 30.12.2027) |
| Stichtag | ±7 Tage (52/53-Wochen-Jahre) | ±7 Tage |
| Währung | gleich | gleich |
| Jahresgewinn beider Quellen | auf 0,1 % gleich | auf 0,1 % gleich |
| Abruf der Jahresreihe | höchstens 30 Tage alt | höchstens 30 Tage alt |
| Wertebereich | ungleich 0, höchstens die Bilanzsumme | EPS × Aktien auf 5 % gleich dem Gewinn, kein Split seit dem Stichtag |

- Ein vorhandener Wert wird nie überschrieben. Sobald die SEC das Eigenkapital liefert, gilt es wieder.
- Der Ersatz wird bei jedem Lauf neu belegt; `ohne_ersatz` nimmt ihn vor dem Abgleich mit dem Vortag zurück.
- `field_sources` trägt Methode, Quelle, Stichtag, Prüfsumme, Abrufdatum und Identität. Die App prüft alles erneut und zeigt den Hinweis unter „Berechnung und Datenqualität“. Sie lässt bis zu 40 Tage Abrufalter zu, weil die Datei selbst bis zu 7 Tage alt sein darf.
- Negatives Eigenkapital (Crown Castle, Yum) ist echt und wird übernommen; KBV und Rendite bleiben dort offen.

Die Schwellen sind gesetzt, nicht kalibriert.

**Warum den Gewinn je Aktie nicht allgemein?** Er fehlt auch bei Titeln, bei denen er zu Recht offen ist: Comcast, FedEx und Honeywell haben Geschäft abgespalten, bei Airbnb und Yamaha Motor widerlegt die Plausibilitätsprüfung den Yahoo-Wert.

**Zuverlässigkeit:** Bei 389 US-Titeln mit beiden Quellen stimmt das Eigenkapital bei 387 auf 0,5 % überein. Ausnahmen: Strategy (15,7 %) und Masco (0,54 %). Dort gilt weiter die SEC.

## Probelauf (1.342 Titel, Eingaben vom 30.12., 04:27 UTC, gegen main ohne die Regel)

| Titel | Fair Value | Gesamtnote | Urteil |
|---|---|---|---|
| ADM | 39,58 → 54,55 $ | 37 → 35 | gleich |
| Marsh | 157,76 → 183,75 $ | gleich (60) | gleich |
| Brown & Brown | 64,37 → 51,37 $ | 73 → 71 | gleich |
| Carrier | 34,45 → 31,16 $ | gleich (42) | gleich |
| CaixaBank | offen → 11,43 € | 48 → 37 | Daten prüfen → meiden |
| AT&T | gleich | 55 → 59 | beobachten → kauf |
| Orange | gleich | 53 → 50 | beobachten → meiden (Vergleichsgruppe) |
| NRG | gleich | 21 → 35 | gleich |

Insgesamt 5 Fair Values, 3 Urteile und 68 Gesamtnoten.

## Verzerrung und Grenzen

- Die Lücke wirkte in beide Richtungen: Ohne Eigenkapital fehlten Punkte für Rendite und KBV (NRG, AT&T) oder ein Dämpfer (Hasbro, F5).
- Bei hoher Verschuldung oder Aktienrückkäufen ist das Eigenkapital klein und die Rendite sehr hoch (NRG). Das gilt für alle Titel und ist kein Effekt dieser Quelle.
- Das Eigenkapital kann Vorzugsaktien enthalten; gekürzt wird das bisher nur bei Finanzwerten (`stammkapital_v1`).
- Warum die SEC-Schnittstelle das Feld nicht liefert, ist nicht geprüft.
- Weiter offen: Munich Re und Belimo, dort nennt auch die Jahresreihe kein Eigenkapital.

**Tests:** `test_jahresreihe_ersatz.py` (7), App `tests/jahresreihe-ersatz.test.mjs` (5).
