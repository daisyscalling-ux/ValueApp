# Europäische Banken: EBA-Kapital, EZB-Anforderung, NPL

Stand 09.11.2026. Erweitert die Bankdaten von US-Holdings (FR Y-9C) auf Banken in EU und EWR.

## Quellen

- **EBA EU-wide Transparency Exercise 2025**, Full database: `tr_oth.csv` (Kapital, Leverage), `tr_cre.csv` (Kreditqualität), `TR_Metadata.xlsx` (120 Institute mit LEI). Vier Stichtage, der jüngste ist der 30.06.2025. https://www.eba.europa.eu/risk-and-data-analysis/risk-analysis/eu-wide-transparency-exercise
- **EZB-Bankenaufsicht, Pillar 2 requirement**: P2R je direkt beaufsichtigter Bank für 2024, 2025 und 2026. https://www.bankingsupervision.europa.eu/activities/srep/pillar-2-requirement/html/index.en.html
- **GLEIF**: ISIN → LEI (`lei-records?filter[isin]=…`), nur bei genau einem Treffer.

Die Rohdateien (rund 140 MB) werden nicht eingecheckt. `daten/regulatory/eu-bank-capital.json` enthält die übernommenen Werte mit Quell-URLs und SHA-256 der Dateien.

## Zuordnung (`eu-bank-map.json`)

33 Banken: Die LEI aus GLEIF muss mit der berichtenden LEI bei der EBA übereinstimmen. Der EZB-Name ist von Hand geprüft (24 Banken unter direkter EZB-Aufsicht). Dänemark, Schweden, Norwegen und Polen haben keine P2R. Offen und begründet im Abschnitt `open`:

- Crédit Agricole (EBA meldet die Gruppe, nicht Crédit Agricole S.A.);
- Eurobank und Piraeus (EBA 2025 noch mit der LEI der früheren Holding);
- Bank of Ireland (keine eindeutige GLEIF-Zuordnung);
- Erste Group, mBank, Bank Millennium, Erste Bank Polska, Sydbank, Ringkjøbing, Sparebanken Norge, Storebrand (nicht in der EBA-Stichprobe 2025).

Depositary Receipts (z. B. NYSE:SAN, NYSE:ING) übernehmen seit 10.11.2026 den Eintrag der im selben Lauf geprüften Stammaktie mit derselben ISIN (`depositaryOf`); die Quoten gelten für den Konzern. Ohne geprüfte Stammaktie (ABN-AMRO-Zertifikate) bleiben sie offen.

## Berechnung (`import_eu_banks.py`)

- Kapital: CET1 (transitional, Position 2520140), Tier 1, Gesamtkapital, CET1 fully loaded, Leverage Ratio, jeweils vom jüngsten Stichtag. CET1 ≤ Tier 1 ≤ Gesamtkapital muss gelten, sonst wird die Bank abgelehnt.
- NPL: notleidende / gesamte Kredite und Darlehen (Position 2520603, konsolidiert, ohne Aufteilung nach Portfolio oder Land).
- Teilanforderung CET1: 4,5 % + 2,5 % + 56,25 % × P2R des Jahres des Kapitalstichtags. Ohne antizyklische, systemische und O-SII/G-SII-Puffer. 56,25 % ist der gesetzliche Mindestanteil; die Aufsicht kann mehr verlangen.

Ergebnis 09.11.2026: 33 Banken, alle mit NPL, 24 mit Teilanforderung, nichts abgelehnt. In der täglichen Vorberechnung werden daraus 37 Notierungen (7 Depositary Receipts abgelehnt). Zusammen mit den US-Holdings haben 44 statt 7 Bank-Notierungen geprüfte Kapitaldaten.

## Weiterleitung

`regulatory_context.py` schreibt `euBanks` in `cf_regulatory_context.json`. `regulatory-context.ts` übernimmt EU-Daten nur, wenn keine US-Holdingdaten vorliegen, prüft Identität, Stichtag (höchstens 730 Tage, Nutzerentscheidung), Prüffrist der Zuordnung, Quellprüfsummen und Kapitalhierarchie und rechnet den Puffer neu. Belegt gelten CET1 und Kreditqualität. Die bankspezifische Anforderung bleibt offen, weil sie nur teilweise belegt ist; LCR bleibt offen.

## Aktualisierung

Die EBA veröffentlicht die nächste Transparency Exercise üblicherweise im Dezember. Dann die neuen Dateien und die neue P2R-Tabelle in einen Ordner laden, in `import_eu_banks.py` `EBA_BASE` und `EXERCISE` anpassen, die Zuordnung prüfen (neue Institute, LEI-Änderungen) und so ausführen:

    python value_radar/regulatory_export/import_eu_banks.py ORDNER value_radar/daten/regulatory/eu-bank-capital.json

## Säule 3 aus dem EBA Pillar 3 Data Hub (10. November 2026)

Seit Januar 2026 veröffentlicht die EBA die Säule-3-Offenlegung großer EU-Institute zentral und unverändert, als PDF und als XBRL-CSV. Die Originaldateien liegen öffentlich unter `https://errp.eba.europa.eu/public-documents/<Modul>/input/<LEI>.<CON|IND>_<Land>_PILLAR3…_<Stichtag>_<Zeitstempel>.zip`. Für die Bewertung verwenden wir die Tabelle **EU KM1** (Modul CODIS, Taxonomie 4.2, Tabelle K_61.00, Spalte T).

**Ablauf (quartalsweise, von Hand):**
1. `node p3dh_collect.js p3dh-submissions.json` liest die öffentliche Einreichungsliste im EDAP-Portal (Power BI, ohne Anmeldung) und speichert die Adressen der CODIS-Einreichungen. Beim ersten Lauf waren es 1.999 von 7.936 Einreichungen.
2. `python import_eu_pillar3.py p3dh-submissions.json ../daten/regulatory/eu-pillar3-km1.json` lädt je LEI aus `eu-bank-map.json` die jüngste Einreichung (konsolidiert vor Einzelinstitut, bei HTTP 404 die nächstältere) und prüft sie:
   - Taxonomie 4.2
   - `entityID` = LEI und Konsolidierungskreis
   - `refPeriod` = Stichtag im Dateinamen, höchstens 270 Tage alt
   - Kapitalkette CET1 ≤ Tier 1 ≤ Gesamtkapital

   Je Bank werden Prüfsumme und Quelladresse gespeichert.
3. `regulatory_context.py` hängt LCR (`eba-p3dh-km1-lcr-v1`) und vollständige CET1-Anforderung (`eba-p3dh-km1-cet1-requirement-v1`) an. Die bisherige EZB-Teilanforderung bleibt als Rückfall. `regulatory-context.ts` und die App (`src/lib/eu-bank.ts`) prüfen erneut: Methode, Alter, Prüfsumme, Quellhost und Wertebereich, den Puffer rechnen sie selbst nach.

**CET1-Anforderung** = 4,5 % + CET1-Anteil der SREP-Zusatzanforderung (EU 7e) + kombinierte Kapitalpufferanforderung (Zeile 11). Sie wird übernommen, wenn die Gesamtanforderung (EU 11a) auf 0,05 Prozentpunkte der SREP-Gesamtanforderung (EU 7g) plus kombinierter Pufferanforderung entspricht. Fehlt EU 7e und beträgt die SREP-Gesamtanforderung genau 8 % (keine Säule-2-Zusatzanforderung), ist der CET1-Anteil 0. Das ist so gekennzeichnet (Pekao, PKO). Der Puffer wird mit der CET1-Quote desselben KM1-Stichtags berechnet.

**Erster Import:** 33 von 33 Banken, Stichtage 31.03.–30.09.2026, alle mit LCR und NSFR. 32 haben eine vollständige Anforderung. Offen bleibt BBVA, weil die Werte auf ganze Prozent gerundet sind (OCR 13 % ≠ SREP 10 % + Puffer 4 %). Bei KBC war die neueste Einreichung nicht abrufbar (404), verwendet wird der 31.03.2026.

**Probelauf** (Kette auf einer Kopie von main, gegen main ohne die Änderung):
- Bank-LCR-Lücken 93 → 50
- CET1-Puffer-Lücken 56 → 47
- Banken 55,2 → 58,0, gesamt 77,6 → 77,9

## Banken nur aus der Säule 3 (10. November 2026)

Elf EU-Banken des Universums stehen nicht in der EBA-Transparenzübung (`open`). Zehn davon reichen unter einer eindeutigen LEI im Pillar 3 Data Hub ein. Die LEI stammt aus GLEIF (`filter[isin]`, genau ein Treffer). Diese zehn stehen jetzt unter `pillar3Only` in `eu-bank-map.json`: Crédit Agricole S.A., Eurobank, Piraeus, Erste Group, mBank, Erste Bank Polska, Bank Millennium, Ringkjøbing Landbobank, Sydbank und Sparebanken Norge. Eurobank und Piraeus reichen bereits unter der LEI der börsennotierten Nachfolgegesellschaft ein. Offen bleiben Bank of Ireland (keine eindeutige LEI über die ISIN) und Storebrand (Versicherungskonzern).

Für diese Banken kommen CET1-, Tier-1-, Gesamtkapital- und Leverage-Quote, Anforderung und LCR **ausschließlich aus EU KM1** (`capitalSource: eba_p3dh_km1`, Feldcodes `P3DH:K_61.00/<Zeile>`), mit derselben Prüfung wie oben. Die Daten dürfen höchstens 270 Tage alt sein, und die Quelle muss die Originaldatei im Hub sein. Eine NPL-Quote gibt es dafür noch nicht: Die Kreditqualitätstabellen der Säule 3 sind noch nicht ausgewertet.

**Ergebnis:**
- 9 von 10 Banken übernommen.
- Bank Millennium ist abgelehnt: Ihre letzte Einreichung vom 31.12.2025 ist über 270 Tage alt.
- Crédit Agricole S.A. meldet den CET1-Anteil der Säule-2-Anforderung als 0,9281 statt 0,009281, also in Prozent statt als Anteil. Seit 12.11.2026 gibt es dafür eine **geprüfte Einheitenkorrektur** (`km1UnitCorrections` in `eu-bank-map.json`, Funktion `apply_unit_corrections`). Sie gilt nur, wenn alle Bedingungen erfüllt sind:
  - Der Hub meldet genau den hinterlegten Wert.
  - Korrigierter Wert × 100 = gemeldeter Wert.
  - Die daraus berechnete Anforderung liegt höchstens 0,1 Prozentpunkte neben der von der Bank veröffentlichten (8,8 % laut Mitteilung zur Säule-2-Anforderung, über mfn.se; credit-agricole.com war im Wartungsmodus).
  - Nachweis mit https-URL und sha256.
  - Prüfung gültig (12.11.2026–31.03.2027; am 01.12.2026 erneut geprüft, siehe `risk_precompute/PRUEFFRISTEN.md`).

  Ergebnis: 4,5 % + 0,928 % + 3,32 % = **8,748 %**. Der Datensatz trägt `derivation = reviewed_unit_correction_p2r_cet1_percent` und `unitCorrection` mit dem Nachweis. Eine bereits vorhandene Anforderung wird nie ersetzt. Schlägt eine Bedingung fehl, bleibt die Anforderung offen (`unit_correction_not_applicable` oder `unit_correction_check_failed`). Die App prüft den Nachweis beim Lesen erneut (valueapp-cf, `derivationOk`). Verzerrung: Die Korrektur erhöht die Anforderung. Ohne sie fehlte die Kennzahl; mit dem Hub-Wert als Anteil gelesen (+92,8 Prozentpunkte) wäre sie unsinnig. Ab 01.01.2027 ist die Anforderung wieder offen, bis die Prüfung für 2027 erneuert ist.
- Bei AL Sydbank bleibt die Anforderung offen: Die KM1 zum 30.09.2026 enthält die Gesamtanforderung (Zeile 12) und den kombinierten Puffer, aber nicht die SREP-Zeilen EU 7a–7d. Der CET1-Anteil der Säule-2-Anforderung (dänisch „individuelt solvensbehov“) ist daraus nicht ableitbar; die Differenz zur Gesamtanforderung enthält Kapital aller Klassen. Grund in der App: „Geprüfte Kapitalquote mit Anforderung fehlt“.

**Probelauf:**
- Bank-LCR-Lücken 50 → 41
- CET1-Puffer 47 → 40
- Banken 58,0 → 59,0

## Notleidende Kredite aus EU CR1 (10. November 2026)

Zusätzlich zum Modul CODIS (KM1) importiert `import_eu_pillar3.py` jetzt das Modul **FINDIS** und daraus die Tabelle EU CR1 (K_21.01.a). Gelesen wird Zeile 010 „Loans and advances“, Bruttobuchwert, Spalte a (nicht notleidend) und Spalte d (notleidend). Daraus ergibt sich NPL = d / (a + d), dieselbe Abgrenzung wie die NPL-Quote der EBA-Transparenzübung. Barguthaben bei Zentralbanken stehen in einer eigenen Zeile und sind nicht enthalten.

Es gelten dieselben Prüfungen wie bei KM1: Taxonomie 4.2, Institut und Stichtag, höchstens 270 Tage alt, Prüfsumme. Die CR1-Quote hat Vorrang vor der älteren EBA-Quote, die als Rückfall bleibt.

**Kontrolle gegen die EBA-Quote:** Bei 32 Banken mit beiden Quellen beträgt die mittlere Abweichung 0,2 Prozentpunkte, obwohl ein Jahr zwischen den Stichtagen liegt. Am weitesten liegt Monte dei Paschi auseinander (1,35 Prozentpunkte, sinkender NPL-Bestand).

**Ergebnis:** 40 von 42 Banken haben eine NPL-Quote. Bei ABN AMRO fehlt die CR1-Tabelle, bei Ringkjøbing gibt es keine aktuelle Einreichung. (Stand 12.11.2026: Ringkjøbing reicht CR1 im Hub nur zum 31.12.2025 ein; das sind 316 Tage, also mehr als die erlaubten 270. Der Halbjahresbericht der Bank enthält keine CR1. Die Kreditqualität bleibt offen, bis der Jahresbericht 2026 erscheint.)

**Probelauf** gegen den Stand „Banken nur aus der Säule 3“: Bank-Kreditqualitätslücken 76 → 68, Banken 59,0 → 59,4.

### Nachtrag: ING Bank Śląski und Unicaja (11. November 2026)

Mit dem Index-Universum kamen zwei EU-Banken ohne Zuordnung hinzu. Beide haben eine eindeutige LEI per ISIN bei GLEIF und Einreichungen im Pillar 3 Data Hub. Sie stehen jetzt unter `pillar3Only`:
- **Unicaja Banco** (5493007SJLLCTM6J6M37), Stichtag 30.06.2026: CET1 15,8 %, CET1-Anforderung 8,65 %, LCR 295 %, NPL (CR1) 1,8 %.
- **ING Bank Śląski** (259400YLRTOBISHBVX41) bleibt offen. In den Einreichungen zu Q2 und Q3 2026 fehlt die KM1-Tabelle (`km1_missing`), die Q1-Quoten sind unvollständig oder nicht stimmig, Q4 2025 ist zu alt. Die Zuordnung bleibt, damit eine spätere vollständige Einreichung automatisch greift.
- **Bank of Ireland:** GLEIF liefert zur ISIN keine LEI. Eine Namenssuche ist kein Identitätsnachweis, deshalb bleibt sie offen. Seit 12.11.2026 erledigt über ESMA FIRDS (siehe nächster Nachtrag).

### Nachtrag: LEI über ESMA FIRDS, Bank of Ireland und Nordea (12. November 2026)

Findet GLEIF über `filter[isin]` keine LEI, gilt jetzt auch das ESMA-Instrumentenregister FIRDS als Nachweis. Es ordnet jeder ISIN die LEI des Emittenten zu, gemeldet von den Handelsplätzen. Bedingungen:
- Alle FIRDS-Einträge der ISIN, die eine LEI nennen, nennen dieselbe LEI.
- Kein Eintrag widerspricht.
- Die Abfrage-URL steht in `firdsSource`.
- Ein Repository-Test erzwingt für jede `pillar3Only`-Zuordnung einen ISIN-basierten Nachweis (GLEIF oder FIRDS).

Der Name ist weiterhin kein Nachweis.

| Bank | ISIN | LEI | FIRDS | Hub, Stichtag 30.06.2026 |
|---|---|---|---|---|
| Bank of Ireland Group | IE00BD1RP616 | 635400C8EK6DRI12LJ39 | 81 von 83 Einträgen mit dieser LEI, 2 ohne | CET1 14,73 %, Anforderung 11,39 %, LCR 191 %, NPL (CR1) 2,02 % |
| Nordea Bank Abp | FI4000297767 | 529900ODI3047E2LIV03 | 88 von 89 Einträgen mit dieser LEI, 1 ohne | CET1 15,38 %, Anforderung 13,84 %, LCR 156 %, NPL (CR1) 0,91 % |

Importiert wurden nur diese beiden LEIs (`build` mit eingeschränkter Zuordnung) und in `eu-pillar3-km1.json` eingefügt (`additions`). Die übrigen Banken sind unverändert.

Probelauf (Kopie von main 17fd7243): Bei EURONEXT:BIRG sind CET1-Puffer, LCR und Kreditqualität jetzt befüllt, sonst keine Änderung. Notierungen ohne Lücke 1.264 → 1.265. Nordea (NDA-FI.HE) greift erst, wenn der Export die Notierung `HEL:NDA_FI` mit ISIN auflöst (ValueApp#183, nächster precompute-3tage-Lauf).

Import nur der beiden neuen Banken (`build` mit eingeschränkter Zuordnung), in die bestehende `eu-pillar3-km1.json` eingefügt. Der Eintrag `additions` dokumentiert das; die übrigen Banken sind unverändert.

**Probelauf:** Unicaja erhält CET1-Puffer, LCR und Kreditqualität. Kein Titel schlechter.
