# Geschäftsjahr aus dem Originalbericht (`jahr_bericht_v1`, P106)

Stand 30.12.2026. Bisher ein Eintrag: SanDisk, Geschäftsjahr 2022.

**Anlass:** Der Fair Value von SanDisk war offen. ROIC und die SEC-Unternehmensdaten nennen nur 2023 bis 2026, davon zwei Jahre mit negativem EBITDA. Dann ist die Zyklusmitte nicht bestimmbar (`zyklus_tief_historie_v1`). Das fünfte Jahr steht im geprüften Abschluss des Registrierungsdokuments S-1. Der Nutzer hat die Zahlen geliefert.

| Mio. USD | GJ 2022 | Fundstelle |
|---|---:|---|
| Umsatz | 9.754 | S. F-5 |
| Operatives Ergebnis | 1.200 | S. F-5 |
| Abschreibungen | 525 | S. F-7 |
| Nettogewinn | 1.064 | S. F-5 |
| EBITDA (gerechnet) | 1.725 (17,7 %) | |

**Beleg:** `sec_beleg.py` ruft das Dokument über den Workflow `sec-beleg` ab (`SEC_USER_AGENT`), bildet die Prüfsumme und sucht jede Zeile mit den Werten für 2024, 2023 und 2022.

**Prüfsumme (`sha256_basis: ohne_server_skript_v1`, 31.12.2026):** Der SEC-Server hängt an jedes HTML-Dokument vor `</body></html>` ein leeres Skript mit wechselnder Adresse an. Am 30.12. hatte der S-1 deshalb 4.560.678 Bytes, am 31.12. 4.560.674, bei gleichen Zahlen. Eigener Fehler: Die Prüfsumme galt der rohen Antwort und passte schon am nächsten Tag nicht mehr. Jetzt wird genau dieses Skript vorher entfernt; jede andere Abweichung meldet der Workflow weiter. Neu gesetzt für SanDisk und Genmab. Grenze: Das Dokument vom 30.12. liegt nicht vor. Dass damals nur das Skript anders war, folgt aus den gleichen Tabellenzeilen und dem Größenunterschied von 4 Bytes, nicht aus einem direkten Vergleich.

**Regel:**

| Prüfung | Wo |
|---|---|
| Notierung, ISIN, Währung, Quelle, Prüfsumme, Fundstelle, Prüfung nicht abgelaufen (30.12.2027), Beträge plausibel | Pipeline und App |
| Jahr liegt direkt vor der Reihe, Reihe hat weniger als 5 Jahre, die Quelle hat für das Jahr keine EBITDA-Marge | App |
| Umsatz des Anschlussjahres 2023 in Bericht und Reihe auf 1 % gleich (selber Geschäftsumfang) | App |

Das Jahr zählt nur für die Zyklusmitte und das Ziel-KBV. Tabellen und Wachstum bleiben unverändert. „Berechnung und Datenqualität“ nennt die Herkunft.

**Wirkung (Probelauf, Eingaben vom 30.12., 04:27 UTC):** Von 1.342 Titeln ändert sich nur SanDisk: Fair Value offen → 54,31 $ (Kurs 86,52 $), Urteil „Daten prüfen“ → „meiden“, Gesamtnote 79 unverändert.

**Grenzen:**
- Der Wert ist wenig belastbar. EV/EBITDA 22,02 $, Ertragswert 10,98 $ und Buchwert 6,91 $ stehen gegen ein Analystenziel von 220,45 $. Bei 15 von 81 Gewichtspunkten trägt das Analystenziel rund drei Viertel des Fair Value.
- Die Zyklusmitte (11,8 %) unterstellt, dass die Marge von heute (61,9 %) nicht bleibt. Ob der Speicherboom das Niveau dauerhaft hebt, beantwortet die Regel nicht.
- 2023 enthält eine Firmenwertabschreibung von 671 Mio. $. Sie wird nicht herausgerechnet, weil ROIC für 2023 keine Abschreibungen liefert. Bereinigt läge der Schnitt bei rund 14 % und der Fair Value bei rund 58 $.

**Verzerrung:** Ein gutes Jahr von Hand nachzutragen hebt den Schnitt. Deshalb zählt nur das direkt anschließende Jahr, unabhängig davon, ob es gut oder schlecht war.
