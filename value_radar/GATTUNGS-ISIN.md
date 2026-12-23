# ISIN der richtigen Aktienklasse (OPL P56, 23.12.2026)

**Anlass:** GOOG trug im Universum die ISIN von GOOGL. Ursache: Das Firmenprofil von ROIC liefert je Firma eine ISIN, meist
die der Klasse A oder der Stammaktie. Die Suche nach der genauen Notierung liefert die richtige.

**Bestand (1.342 Titel, Vergleich mit `roic_isin` aus `cf_story.json`):** 31 Abweichungen.

| Gruppe | Anzahl | Titel | Umgang |
|---|---|---|---|
| Andere Aktienklasse | 22 | siehe unten | korrigiert |
| ADR mit ISIN der Heimataktie | 7 | BP, GSK, HSBC, RIO, UL, VOD, WPP | Paar geprüft, siehe Nachtrag |
| Sonderfälle | 2 | ASML (New-York-Aktie), ROP.SW (Partizipationsschein) | siehe Nachtrag |

**Korrigiert (22):** GOOG, FOXA, NWSA, BF-B, BRK-B; CARL-B, MAERSK-B, ROCK-B; ERIC-B, ESSITY-B, HOLM-B, INDU-C, INVE-B,
SAGA-B, SCA-B, SKF-B, SSAB-B, SWEC-B, TEL2-B; FPE3, HEN3, SRT3.

**Weg:** `reviewed_listing_reference.json`, wie bei VOW3 und VOLV-B seit 28.11.2026. Je Eintrag Notierung, Währung, erlaubte
Ausgangs-ISIN und Namen, Quelle und Prüfsumme für beide Klassen (ESMA-Register FIRDS), dieselbe Firmenkennung (LEI) bei beiden.
Geprüft am 23.12.2026, gültig bis 23.06.2027. Kurse und Finanzwerte ändert die Korrektur nicht.
- NWSA: Das Kurzkürzel im Register lautet bei beiden Klassen „SH CL B“. Maßgeblich ist der volle Name: 24 der 34 Meldungen zu
  US65249B1098 nennen Klasse A, keine Klasse B.

**Eigener Fehler, behoben:** Der Vorwärtstest wertete eine geprüfte Korrektur als Identitätsbruch. VOW3 und VOLV-B fielen
deshalb seit Ende November aus Messungen, die über den Tag der Korrektur liefen. `gleiche_notierung` lässt nur ISIN gelten, die
in derselben gültigen Prüfung derselben Notierung stehen. Gilt auch für Kursband-Test, Signalvergleich und Long/Short.

**Probelauf (Daten vom 23.12.2026, gegen main ohne die Änderung):**
- Bewertung: 22 ISIN geändert, kein Bewertungsfeld bei keinem der 1.342 Titel anders.
- Vorwärtstest: 8 Messungen zurückgewonnen (2 mit Widerspruch, 6 gleichläufig), Kursband-Test 6.
- Korrektur greift in 8 geprüften Tagesständen seit 09.12. bei allen 22 Titeln.
- Nicht im Probelauf messbar (braucht ROIC): 18 der 22 Titel melden heute „ROIC: ISIN … statt …“ bei den
  Quartalsabschlüssen. Dieser Grund entfällt; erst der nächste `fundamentals-daily` zeigt, wie viele Quartale dazukommen.

## ADRs und Roche (23.12.2026, Nachtrag)

**Roche (ROP.SW), korrigiert:** Roche hat die Genussscheine am 17.03.2026 in Partizipationsscheine getauscht (Kürzel ROP, ISIN
CH1499059983). Das Universum führte die ISIN der Inhaberaktie CH0012032113. Belege: ESMA-Register und Mitteilung von Roche.

**ADRs (8 mit ASML), eigene Liste statt neuer ISIN:** Das Universum führt die ISIN der Heimataktie, ROIC die des US-Papiers.
- Die ISIN im Universum bleibt. An ihr hängt die Suche nach der Heimatnotierung und damit das Umtauschverhältnis
  (`adr_home_quotes.py`); eine US-ISIN schließt diese Suche aus.
- `reviewed_depositary_isin.json` belegt je Titel das Paar aus beiden ISIN: ESMA-Register, gleiche Firmenkennung (LEI), Prüfsummen,
  gültig bis 23.06.2027. Danach gilt der Titel wieder als offen, er fällt nicht aus dem Universum.
- Verwendet wird das nur für die Firmenbeschreibung, mit Vermerk `hinterlegungsschein`. Gleiche Firma heißt nicht gleiche Einheit
  (1 ADR = 1 bis 10 Aktien), Werte je Aktie werden darüber nicht übernommen.
- Wirkung: 9 Beschreibungen (8 ADRs, Roche) sind nicht mehr wegen der ISIN gesperrt, sichtbar nach dem nächsten Lauf von `story`.
- Quartalszahlen: BP, GSK und ASML haben sie von Yahoo. RIO, UL, VOD und WPP haben keine. Bei HSBC fehlt ein Quartal.
  Korrektur 23.12.2026: Die frühere Angabe, es lasse sich aus ROIC füllen, war falsch; das Quartal bleibt offen (1 Titel).

**Eigener Fehler aus der ersten Korrektur, behoben:** Die Korrektur setzt `share_class` auf „B“. Die Regel für die Aktienbasis ließ
nur Titel ohne Klasse zu; Maersk B und Rockwool B hätten ihre Zuordnung verloren. Geprüfte Stammaktienklassen (A, B, C, R) gelten jetzt.

**Grenzen:**
- Nach Ablauf der Prüfung fällt eine Notierung aus dem Universum (`expired`), sie wird nicht still weitergeführt. Die Prüfung
  muss vor dem 23.06.2027 erneuert werden, bei den älteren 17 Einträgen ab 21.04.2027.
- Dasselbe gilt, wenn der Anbieter einen anderen Firmennamen liefert (`input_mismatch`).
- Bis zum nächsten Tageslauf können einzelne gespeicherte Dateien noch die alte ISIN tragen; sie bleiben so lange offen.
- Titel, die `cf_story.json` nicht mit einer ROIC-ISIN vergleicht, sind hier nicht erfasst.
