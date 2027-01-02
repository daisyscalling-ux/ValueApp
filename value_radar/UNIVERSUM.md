# Export-Universum (Cloudflare)

Stand: 2. Januar 2027.

## Definition

Das Universum für App und Risikoscore besteht aus den Mitgliedern von S&P 500, NASDAQ-100, STOXX Europe 600, Nikkei 225, DAX und seit 02.01.2027 dem Hang Seng China Enterprises Index (HSCEI, 50 Titel), entdoppelt (`roic.export_universum`), dazu einzelne Zusatztitel. Andere Titel gehören nicht dazu. So hat es der Nutzer am 10.11.2026 und am 02.01.2027 entschieden.

| Index | Quelle | Rückfall |
|---|---|---|
| S&P 500 | Wikipedia, Tabelle `constituents`, beschreibender User-Agent `value-radar/1.0 (index membership list)` | `sp500_liste.txt` (Stand im Kopf, höchstens 120 Tage alt) |
| NASDAQ-100 | slickcharts.com, sonst Wikipedia | keiner |
| STOXX Europe 600 | `stoxx600_liste.txt` (iShares-Bestand) | – |
| Nikkei 225 | `nikkei225_liste.txt` (offizielle Komponentenliste) | – |
| DAX | Konstante `DAX40` in `roic.py` | – |
| HSCEI | `daten/hscei_liste.json` (Mitteilung des Indexanbieters, Wertpapierliste der Börse Hongkong, geprüft bis 31.03.2027) | keiner |

Jede Exportzeile trägt `index_membership`, die Datei trägt `index_scope`: Methode `index-members-v1`, Quellen, Anzahl je Index, Vollständigkeit und Mitglieder.

## Befund und Korrektur (10.11.2026)

1. **S&P 500 unvollständig.** Wikipedia lehnt Abrufe ohne erkennbaren User-Agent ab (HTTP 403). `regime.sp500_tickers()` fiel deshalb still auf den Yahoo-Screener zurück, der die 500 größten US-gehandelten Titel liefert. Folge:
   - 274 von 503 S&P-500-Mitgliedern fehlten.
   - Stattdessen standen 215 OTC-Linien und rund 60 ausländische ADRs an NYSE/NASDAQ im Universum, z. B. chinesische Banken, kanadische Banken, NVS und SHEL.
   - Diese Zeilen verursachten überproportional viele offene Kennzahlen: Bei den OTC-Linien waren 9,8 % des Gewichts offen, bei den US-Hauptnotierungen 2,8 %.

   **Korrektur:** `index_membership.sp500_members` verwendet Wikipedia mit beschreibendem User-Agent. Gibt es dort keine plausible Tabelle (480–520 Symbole), gilt die datierte feste Liste. Ein Screener wird nie verwendet.
2. **Indexwerte durch gleichnamige US-Ticker verdrängt.** `precompute.collapse_listings` fasste nach Basissymbol über alle Börsen zusammen. Ein US-Ticker ohne Suffix verdrängte so andere Firmen: DTE.DE durch DTE, MRK.DE durch MRK, AIR.PA durch AIR, SAN.MC durch SAN, PRU.L durch PRU. Mit dem vollständigen S&P 500 wären es 24 europäische Indexwerte gewesen.

   **Korrektur:** Der Export fasst nur noch Notierungen desselben Landes zusammen (`collapse_same_market`, z. B. AMZ.DE/AMZ.F, BHP.L/BHPL.XC). Notierungen derselben Firma in zwei Indizes (ASML und ASML.AS, FER und FER.MC) bleiben beide erhalten; ihre Identität bindet wie bisher die ISIN.
3. **Veröffentlichungsschutz.** `export_continuity.guard` verweigert das Entfernen von mehr als 10 % der Zeilen. Bei vollständiger Indexbeschreibung (`scope_complete`: Methode stimmt, Mindestgrößen S&P 500 ≥ 480, NDX ≥ 95, STOXX ≥ 590, Nikkei ≥ 220, DAX ≥ 40) zählen nur noch entfernte Indexmitglieder. Zeilen ohne Indexzugehörigkeit dürfen gezielt wegfallen. Fehlt eine Liste, ist die Beschreibung unvollständig und die alte Regel greift.

## Messung (Probe ohne ROIC, Aufbereitung wie im Export)

| | bisher | neu |
|---|---|---|
| Titel | 1.330 | 1.345 |
| S&P-500-Mitglieder im Universum | 229 | 503 |
| hinzu | – | 310 (S&P 500: 287, STOXX 600: 22, DAX: 3) |
| entfernt | – | 295, davon kein Indexmitglied (215 OTC, 59 NYSE, 3 NASDAQ, 18 ohne Notierung) |

Neu hinzu kommen in Europa unter anderem SAP.DE, TTE.PA, AIR.PA, SAN.MC, BBVA.MC, MRK.DE, ASML.AS, SU.PA und RACE.MI.

## Folgen und Grenzen

- Die 310 neuen Titel brauchen Fundamentaldaten und Kurshistorien. Der Export und die Risikokette ziehen fehlende Titel vor, die Abdeckung erholt sich also über die nächsten Tagesläufe. In dieser Zeit sinkt die Risikoabdeckung vorübergehend; das ist erwartet und kein Rückschritt der Methode.
- Für die entfernten Zeilen gemachte Sonderprüfungen werden nicht mehr gebraucht: H-Aktien-ISIN in `reviewed_listing_reference.json`, Heimatkurse für ADRs, Versicherer- und Bank-DRs. Sie bleiben vorerst als Daten liegen.
- Die Indexlisten sind nicht zeitpunktgenau: Für historische Auswertungen gilt das heutige Universum nicht rückwirkend (Survivorship).
- Offen: Der NASDAQ-100-Abruf (`roic._html_tabellen`) gibt sich als Chrome-Browser aus. Das widerspricht dem Arbeitsstandard und sollte auf einen beschreibenden User-Agent umgestellt werden. Die STOXX-Liste enthält einzelne veraltete Kürzel (z. B. DPW.DE statt DHL.DE, BT.A); sie wird bei der nächsten Listenpflege geprüft.

## Kurshistorien der Indexwerte (11.11.2026)

19 Notierungen hatten keine verwertbare Kurshistorie. Nach Ursache getrennt:

| Ursache | Titel | Behandlung |
|---|---|---|
| echte Neulinge (unter einem Handelsjahr oder noch ohne Historie) | Sydbank-Fusion, CSG, Magnum Ice Cream, Helvetia Baloise, Honeywell Aerospace, SpaceX, FedEx Freight, Vivmark, Vylor | bleiben offen; ab 253 Handelstagen greift die verkürzte Historie |
| übernommen und von der Börse genommen | Beazley (Zurich, 02.10.2026), Schroders (Nuveen, 02.10.2026) | aus `stoxx600_liste.txt` entfernt, mit Quelle im Kommentar |
| Übernahme ohne belegtes Wirksamkeitsdatum | Covestro (Squeeze-out durch XRG beschlossen) | bleibt, bis das Ende der Notierung belegt ist |
| ROIC-Reihe fehlerhaft, Yahoo-Reihe vollständig (nur Diagnose) | Rosebank, ARCHION, Zegona | Ursache wird geklärt; der Nutzer hat am 11.11.2026 gegen Yahoo als Ersatz entschieden |
| echte Handelsaussetzung | Nebius (2022–2024) | bleibt offen |
| keine eindeutige Notierung bei ROIC | Cboe Global Markets, Nordea, Octave | Diagnose im Export-Log |

Diagnose ab dem nächsten Lauf:
- `retryState` in `cf_risk.json` speichert den Klartextgrund. Gespeichert wird nur bei bekannten, unbedenklichen Meldungen, ohne URLs.
- Findet `roic.py` keine eindeutige Notierung, schreibt es die angebotenen Kandidaten ins Export-Log: Symbol, Art, Hauptnotierung, ISIN-Land. Daraus wird nichts übernommen.

## Zusatztitel (seit 15.11.2026)

Titel außerhalb der Indizes, die der Nutzer benennt, stehen in `daten/universum_zusatz.json` (Methode `curated-additions-v1`, Modul `universe_additions.py`).

**Eintrag:** Ticker in Export-Schreibweise, `listing_symbol`, `isin`, `currency`, `security_type`, Name, Grund, `added_on`, `reviewed_on`, `review_expires`.

**Aufnahme:**
- `roic.export_universum` hängt gültige Einträge an.
- In `index_scope` erscheinen sie als Index `ZUSATZ` mit Quelle und Problemliste.
- Nicht aufgenommen werden Einträge mit fehlenden Feldern, ungültigem Symbol, falscher ISIN-Prüfziffer, Prüfdatum in der Zukunft oder abgelaufener Prüfung. Der Grund steht in `index_scope.sources.ZUSATZ.problems`.

**Identität:**
- Im Export müssen `listing_symbol`, `isin` und `currency` der Zeile (ROIC-Auflösung) zum Eintrag passen.
- Sonst wird die Zeile verworfen (`identity_rejected`, Grund `curated_addition_mismatch:<feld>`), nicht angepasst.
- Gültige Zeilen tragen `universe_addition` (Grund, Prüfdatum, Ablauf) und `index_membership: ["ZUSATZ"]`.

**Wirkung (Entscheidung des Nutzers):** Zusatztitel zählen wie Indexwerte als Peers, in den Rängen (Bilanz), im Screener und in allen Läufen (fundamentals-daily, daily-risk, precompute).

**Ablauf je neuem Titel:**
1. Identität und Datenlage prüfen: Notierung, ISIN, Währung, Wertpapierart; ROIC, Yahoo, SEC; Profil.
2. Eintrag mit Begründung in `universum_zusatz.json`.
3. Nach dem Merge: precompute. Die Zeile entsteht; neue Titel werden zuerst gescannt.
4. Dann fundamentals-daily und daily-risk, dann noch einmal precompute für Peers und Rang.

Banken und Versicherer brauchen für das Finanzprofil zusätzlich ihre Aufsichtskennzahlen. Fehlen diese, bleiben die Kennzahlen offen, mit Grund.

**Erster Titel:** Manulife (NYSE:MFC, ISIN CA56501R1064, Stammaktie an der NYSE, Bericht in CAD).
- Die Bewertung rechnet mit dem EZB-Kurs um (CAD → USD).
- Die Solvenzquote nach kanadischer Aufsicht (LICAT) ist nicht angebunden; die Versicherer-Kennzahl bleibt offen.
- Die ISIN prüft der erste Exportlauf gegen ROIC.

**Zweiter Titel (19.11.2026):** Anthropic (NASDAQ:ANT, ISIN US03703U1079, Class A, Börsengang 19.11.2026).
- **Identität:** CUSIP 03703U 107 aus der Pricing-Mitteilung (FWP) bei der SEC, CIK 2130357. Die ISIN ist daraus abgeleitet, die Prüfziffer gültig. Den Abgleich mit ROIC macht der erste Exportlauf; weicht dort Notierung, ISIN oder Währung ab, wird die Zeile verworfen.
- **Erwartete Lücken in den ersten Monaten** (offen mit Grund, keine Schätzung):
  - Es gibt noch keinen 10-K/10-Q, nur die Abschlüsse im S-1. SEC-Kennzahlen (companyfacts) und ROIC-Jahreswerte können fehlen, bis der erste Quartalsbericht eingereicht ist.
  - Kurshistorie ab 19.11.2026: Für die 52-Wochen-Spanne, die Volatilität, Beta und den größten Rückgang fehlt die Historie. Der größte Rückgang bleibt bei verkürzter Historie bewusst offen (`shortHistory`).
  - Analystenvotum und Konsensschätzungen beginnen erst nach der Ruhefrist der Konsortialbanken (in der Regel 25 Tage).

**Dritter Titel (21.12.2026):** OHB SE (XETR:OHB, ISIN DE0005936124, Stammaktie, EUR; im SDAX, in keinem Index des Universums).
- **Identität:** ISIN mit gültiger Prüfziffer, Notierung und Gattung laut Deutsche Börse (Xetra, MIC XETR) und Eurex-Instrumentenliste (Aktie, EUR). Den Abgleich mit ROIC macht der erste Exportlauf.
- **Anlass:** Für OHB gab es nur eine Ergänzungsdatei auf Anfrage. Ohne Zeile im Universum fehlten die vorbereitete Kurshistorie (Kursrisiko 0 von 30 % befüllt), die Peers und der Rang.
- **Bekannte Lücken** (offen mit Grund):
  - Yahoo liefert kein verwässertes EPS und keine Aktienzahl, und seit Anfang Dezember fehlt die Umsatzzeile; der Abschluss 2025 ist gehalten und bestätigt.
  - Für ROIC gibt es keine EPS-Freigabe, weil OHB nicht in der Messung vom 03.12. war. Das EPS kommt in einem eigenen PR aus den Geschäftsberichten (Entscheidung des Nutzers).
  - Yahoo liefert für OHB kein Hoch und Tief der Kursziele.
- **Verzerrung:** Der Streubesitz ist sehr klein, deshalb schwankt der Kurs stark (52 Wochen: 108 bis 685 EUR). Als Peer kann OHB Raumfahrt- und Rüstungstitel bei Kursrisiko und Bewertung verschieben; das zeigt sich erst nach dem Lauf.

## Gattungs-ISIN VW Vz und Volvo B; Korrekturen ohne Archivbruch (28.11.2026)

ROIC liefert bei zwei Notierungen die ISIN einer anderen Aktiengattung. Geprüft gegen das ESMA-Register FIRDS (amtlich, mit CFI-Code der Gattung); Abfrage-URL und SHA-256 der Antwort stehen in `reviewed_listing_reference.json` (`evidence`):

| Notierung | ROIC-ISIN | richtige ISIN | Beleg (FIRDS) |
|---|---|---|---|
| XETR:VOW3 | DE0007664005 (Stammaktie, CFI ESVUFB) | DE0007664039 | „VOLKSWAGEN AG-PREF“, CFI EPNXXB (Vorzug ohne Stimmrecht) |
| STO:VOLV_B | SE0000115420 (A-Aktie, CFI ESVUFR) | SE0000115446 | „VOLVO AB-B SHS“, CFI ESRUFR (eingeschränktes Stimmrecht) |

- Geprüft am 28.11.2026, gültig bis 28.05.2027. Die Webseiten der Emittenten laden die ISIN per JavaScript nach und waren deshalb nicht lesbar.
- Die drei finnischen Fälle (Kesko B, Orion B, Stora Enso R) waren schon seit 21.10.2026 korrigiert.

**Korrektur ohne Archivbruch:** Bisher froren Fair-Value-Verlauf und ROIC-Archiv eine Notierung ein, sobald sich ihre ISIN änderte („identitaet_abweichend“). Die Änderungsliste setzte für einen Tag aus. Neu ist `listing_reference.korrigierte_isin`: Eine gespeicherte ISIN gilt als dieselbe Notierung, wenn sie die Ausgangs-ISIN einer heute angewendeten, geprüften Korrektur mit https-Quelle ist. Die Identität wird dann umgestellt und in `isinKorrekturen` (von, nach, Prüfdatum, Quellen, Tag) vermerkt. Jede andere Abweichung bleibt abweichend.

**Probelauf** (Universum 28.11.2026):
- Es ändern sich genau 2 Zeilen, VW Vz und Volvo B.
- Ihre Archive werden fortgeführt statt eingefroren: VW 43 Verlaufspunkte und 5 Archivjahre, Volvo 36 Verlaufspunkte und 5 Archivjahre.

**Grenzen:**
- Die App bekommt von ROIC weiter die alte ISIN und übernimmt die Korrektur aus der Scannerzeile (`isin-korrektur.ts`, gleiche Prüfungen, höchstens 183 Tage).
- Am Tag der Umstellung können Verlauf und Archiv in der App einmal fehlen, bis `fv-verlauf` und `precompute-3tage` gelaufen sind.
- Gestartete Positionen im Vorwärtstest mit alter ISIN bleiben ausgeschlossen („ISIN verschieden“). Das betrifft höchstens die beiden Titel.

**Tests:** `tests/test_listing_reference_datei.py` (neu, im Workflow `precompute-3tage`). Neue Fälle in `test_fv_verlauf.py`, `test_roic_archiv.py` und `test_aenderungen.py`.

## China und Indien: Datenlage (02.01.2027, P132)

**Frage:** Reichen die Daten, um chinesische und indische Aktien aufzunehmen? Noch nichts aufgenommen.

**ROIC, gemessen am 01.01.2027:** 42 von 42 großen Titeln (17 Hongkong, 8 Festland, 17 Indien) mit aktuellem Kurs, Jahreswerten und EPS. Analystenschätzungen liefert ROIC nicht.

**Yahoo:** Nur BYD in Hongkong ist belegt (19 Analysten beim EPS des laufenden Jahres). Im Yahoo-Jahresabschluss fehlte dort der Umsatz. Für Indien und das Festland fehlt die Zuordnung im Export, deshalb die Probe `asien-probe.yml` (`asien_probe_v1`, `fundamental_export/asien_probe.py`).

**Maßstab, vor der Messung festgelegt:** Kurs höchstens 7 Tage alt in der erwarteten Währung und nutzbare EPS-Schätzung mit mindestens 3 Analysten. Ein Markt gilt ab 80 % der Titel als ausreichend. Japan läuft mit 5 Titeln als Kontrolle mit (bekannt: 223 von 225 mit nutzbarer Schätzung).

**Grenze:** Geprüft werden nur große Titel. Kleinere sind eher schlechter abgedeckt, das Ergebnis ist eine Obergrenze.

**Ergebnis der Probe (01.01.2027, Lauf 53210630118):** Hongkong 14 von 15, Festland 8 von 10, Indien 14 von 15, Japan 5 von 5. Median der Analysten 13, 4, 28 und 13. Der Jahresabschluss ist bei Yahoo bei keinem der 45 Titel vollständig (Umsatz fehlt), er muss von ROIC kommen.

**Entscheidung des Nutzers (02.01.2027):** mit Hongkong beginnen, vorher die Aktienzahl bei A/H-Doppelnotierungen beheben.

**Aktienzahl (`konzernaktien_hk_v1`, P134):** ROIC rechnet die Aktien der Hongkonger Notierung mit dem Kursverhältnis zur Festlandaktie um (8 von 8 Titeln, Faktor 1,20 bis 1,68). Die Regel rechnet den Faktor heraus, wenn er in mindestens zwei Jahren gleich und die Gesamtzahl doppelt belegt ist, sonst bleibt der Fair Value offen. Rechenweg und Grenzen: `FORTSCHRITT.md` im App-Repo. Probelauf: 1.342 Universumstitel ohne Unterschied.

**Auswahl (Vorschlag, 02.01.2027):** die 50 Mitglieder des Hang Seng China Enterprises Index statt einer eigenen Auswahl, `daten/hscei_liste.json`. Eine Auswahl von Hand würde bekannte Gewinner bevorzugen. Mitglieder laut [Mitteilung vom 20.11.2026](https://www.hsi.com.hk/content/dam/wpb/hsil/en_hk/press_releases/content/20261120T174500.pdf), gültig ab 07.12.2026; ISIN und Handelswährung aus der [Wertpapierliste der Börse Hongkong](https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx). Prüfung bis 31.03.2027, der Index wird vierteljährlich überprüft.

**Zins für HKD (`hkd_10y_interpoliert_v1`):** Maßgeblich ist wie überall die Handelswährung, ein CNY-Zins wird für Hongkong nicht gebraucht. Die Währungsbehörde HKMA nennt seit Januar 2025 keine 10-Jahres-Marke mehr. Der Wert wird aus den beiden Staatsanleihen mit Restlaufzeit knapp unter und über 10 Jahren linear berechnet: 3,86 % am 30.11.2026. Gegen die amtliche Marke an 1.517 Tagen: Abweichung im Median 0,02, größte 0,11 Prozentpunkte. Ohne Anleihen auf beiden Seiten oder bei mehr als 5 Jahren Abstand bleibt der Zins offen. Keine Wirkung auf heutige Titel, keiner handelt in HKD.

**Verzerrung:** Der HKD-Zins folgt dem US-Dollar und enthält kein eigenes Länderrisiko für China (Staatseinfluss, Kapitalverkehr, Anlegerrechte). Chinesische Titel sehen dadurch eher zu günstig aus. Mit dem CNY-Zins (1,56 % am 31.12.2026) wäre das noch stärker. Ob ein Abschlag nötig ist, wird an der Probe entschieden.

**Probe (`hongkong_probe_v1`, `hongkong-probe.yml`):** alle 50 Titel durch den echten Rechenweg, Ergebnis nur als Artefakt. Gemessen werden Datenlage, ISIN bei ROIC gegen Börsenliste, Aktienzahl (P134) und Fair Value.

**Ergebnis der Probe (02.01.2027, Lauf 53302701372):** Daten und Ergänzungsdatei bei 50 von 50 Titeln, Fair Value bei 41. ROIC nennt bei 20 Titeln eine andere ISIN: 16-mal die der Festlandaktie, 4-mal die des US-ADR. Der Fair Value lag ohne Aufschlag im Median 41 % über dem Kurs, im übrigen Universum 12 % darunter. Bei 46 % der Titel lag er über dem Analystenziel, sonst bei 19 %.

## HSCEI im Universum (02.01.2027, P132, Entscheidung des Nutzers: „Aufschlag und Deckel“)

**Aufnahme:** `hscei_liste.py` liest und prüft die Liste, `roic.export_universum` hängt die Titel an. In `index_scope` stehen sie als `HSCEI`. Notierung, ISIN und Währung jeder Zeile müssen zur Börsenliste passen, sonst wird sie verworfen (`hscei_mismatch:<feld>`). Ist die Prüfung abgelaufen, entfallen die Titel; der Grund steht in `index_scope.sources.HSCEI.problem`. Der Index zählt nicht zu `MIN_MEMBERS`: Sein Ablauf soll den Veröffentlichungsschutz der übrigen Indizes nicht abschalten.

**ISIN:** 20 Einträge in `reviewed_listing_reference.json`, Beleg Wertpapierliste der Börse Hongkong, gültig bis 30.06.2027.

**Länderaufschlag (`laenderaufschlag_china_v1`):** 0,91 Prozentpunkte auf Zins und Untergrenze, [Damodaran](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html), Stand 05.01.2026, Rating A1, geprüft bis 30.06.2027. Abgelaufen: Fair Value offen. Der Aufschlag darf den Fair Value nie erhöhen; sonst gilt der Wert ohne ihn.

**Deckel (`kauf_laenderdeckel_v1`):** Jede Hongkonger Notierung bekommt höchstens „beobachten“, mit Grund in der Einzelanalyse. Der Vorwärtstest führt dafür die eigene Region „Hongkong“, und `kurszeit.py` kennt den Börsenschluss (16:10 Uhr Ortszeit). Ob der Deckel fällt, entscheidet der Nutzer, sobald Ergebnisse vorliegen.

**Nebenbefund, behoben:** Bei korrigierten Notierungen rechnete der Scanner weiter mit der ISIN von ROIC (28 Titel im Bestand, z. B. VW Vz). Alibaba hätte den US-Steuersatz bekommen. Der Export gibt jetzt die geprüfte ISIN weiter. Wirkung auf die 1.342 bisherigen Titel: keine.

**PDD (NASDAQ), Entscheidung des Nutzers vom 02.01.2027: gleich behandeln.** Chinesische Firmen an anderen Börsen stehen in `CHINA_TITEL` (`laenderaufschlag.ts`), gebunden an die Notierung, heute nur PDD. Wirkung: Urteil kauf → beobachten. Der Fair Value bleibt 199,80 USD (Kurs 86,48), weil zurzeit nur Forward-Mischung und Analystenziel zählen und beide ohne Zins rechnen. Er gilt schon jetzt als wenig verlässlich. Beleg: [Jahresbericht 20-F für 2025](https://www.sec.gov/Archives/edgar/data/0001737806/000110465926050727/pdd-20251231x20f.htm), gelesen nur über eine [Zusammenfassung Dritter](https://stocktitan.net/sec-filings/PDD/20-f-pdd-holdings-inc-files-annual-report-foreign-issuer-d57c5bec8613.html): Sitz Kaimaninseln, Abschluss in Yuan, Umsatz vor allem von Händlern in China. Geprüft bis 30.06.2027. Im Vorwärtstest bleibt PDD in der Region USA, der Deckel ist über `kauf_laenderdeckel` erkennbar.

**Messung der 50 Hongkonger Titel** (gleiche Eingaben, 02.01.2027):

| | ohne | mit Aufschlag und Deckel |
|---|---|---|
| kauf / beobachten / meiden / Daten prüfen | 5 / 19 / 17 / 9 | 0 / 23 / 18 / 9 |
| Fair Value zum Kurs, Median von 41 Titeln | +41 % | +35 % |

- Der Fair Value sinkt im Median um 4,4 %, am stärksten bei JD.com (−10,2 %). Darin steckt auch der Steuersatz für China (25 %) und Hongkong (16,5 %, OECD), vorher galt der Ersatz von 21 %.
- Allein am Deckel scheitern Tencent, CNOOC, NetEase, Kuaishou und ZTO.
- Bei 5 Titeln hätte der Aufschlag den Fair Value erhöht und entfällt: Xiaomi, BYD, Baidu, Innovent, CSPC.
- Offen mit Grund bleiben 9: ABC, Shenhua, Pop Mart, CITIC (Aktienzahl nicht belegt), XPeng, Akeso, Horizon Robotics, Z.ai, MiniMax (keine tragende eigene Methode).

**Wirkung auf die bisherigen 1.342 Titel:** Die Regeln selbst ändern nur das Urteil von PDD. Die 50 Titel zählen aber als Vergleichsfirmen. Dadurch ändern sich 30 Fair Values (Median 0,2 %, vier um mindestens 5 %: Newmont −8,2 %, CVS +7,4 %, Fresnillo −6,1 %, Kęty −5,1 %), 129 Firmenprofile (meist um einen Punkt) und drei weitere Urteile: SCREEN kauf → beobachten, Rio Tinto (NYSE) beobachten → meiden, Sony meiden → beobachten.

**Verzerrungen und Grenzen:**
- Auch mit Aufschlag liegt der Fair Value im Median 35 % über dem Kurs. Entweder sind die Titel billig oder das Modell unterschätzt das Risiko. Das kann erst der Vorwärtstest zeigen, deshalb der Deckel.
- Japan hat bei Damodaran denselben Aufschlag (0,91 %) und hier keinen. Begründung: Dort steckt das Risiko des Staates im eigenen Zins, der HKD-Zins folgt dem US-Dollar.
- PDD trägt den Aufschlag auf das ganze Geschäft, auch auf Temu außerhalb Chinas. Wie groß dieser Anteil ist, nennt die gelesene Quelle nicht.
- Firmen mit großem China-Geschäft oder China-Beteiligung, aber anderem Sitz (z. B. Prosus, HSBC), bekommen weder Aufschlag noch Deckel.
- 25 Titel haben ihren Sitz auf den Kaimaninseln. Dort gilt die Mindeststeuer von 15 %, obwohl sie meist in China Steuern zahlen. Das hebt den Fair Value eher.
- Das Kursrisiko wird gegen den Hongkonger ETF EWH gemessen, nicht gegen einen China-ETF.
- Die Indexliste gilt ab heute und nicht rückwirkend (Survivorship).

**Ablauf nach dem Merge:** precompute (Zeilen entstehen), `fundamentals-daily` und `daily-risk` (Ergänzungsdateien, Kurshistorie), noch einmal precompute. Bis dahin sind viele Felder der 50 Titel offen. Der Export dauert rund 6 Minuten länger.
