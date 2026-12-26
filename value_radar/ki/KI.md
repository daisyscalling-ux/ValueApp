# KI im Tool

Stand 22.11.2026. Testmonat des Nutzers mit eigenem API-Schlüssel (Secret `ANTHROPIC_API_KEY`), Modell Claude Haiku 5.5. Ausgabegrenze 2 $ pro Monat in der Anthropic Console.

## Grundsätze
- KI liefert **keine Zahlen für Bewertung oder Score**. Sie ordnet ein, sortiert vor oder erklärt. Alles ist gekennzeichnet („nicht geprüft“) und trägt `scoreContribution: 0`.
- Eingaben aus fremden Quellen stehen als Daten im Prompt, mit der Anweisung, darin enthaltene Anweisungen nicht zu befolgen. Antworten sind an ein JSON-Schema gebunden.
- Jede Antwort wird gegen die Eingabe geprüft: nur vorhandene IDs, nur bekannte Kategorien. Der Rest wird verworfen und gezählt. Die App prüft beim Lesen erneut.
- **Kosten:** `count_tokens` vor jedem Aufruf. Abbruch, wenn der Anteil der Funktion oder die Summe in `daten/ki_kosten.json` mit der Höchstschätzung überschritten würde. Jeder Aufruf wird gebucht (`kosten.py`).
- **Änderung 24.12.2026:** neu „Chancen und Risiken“ (`chancen_risiken_ki_v1`, `CHANCEN_RISIKEN.md`) mit 0,20 $. Dafür sinkt das KI-Portfolio von 0,55 auf 0,50 $ (verbraucht 01.–24.12.: 0,17 $). Pipeline zusammen 2,50 $, mit Cloudflare 2,80 $; mit den 0,20 $ für Story Baustein 2 ist die Console-Grenze von 3 $ ausgeschöpft.
- **Änderung 26.12.2026:** Chancen und Risiken 0,20 → 0,30 $, weil die KI jede Ereignis-Schlagzeile einzeln entscheidet (gemessen im Mittel 0,0083 $ je Lauf, rund 0,26 $ im Monat). Dafür KI-Portfolio 0,50 → 0,40 $ (verbraucht 01.–26.12.: 0,19 $). Summe unverändert.
- **Feste Anteile, Stand 09.12.2026 (Entscheidung des Nutzers, Neuaufteilung nach Messung):**

  | Funktion | Anteil pro Monat | Verbrauch hochgerechnet (01.–09.12.) |
  |---|---:|---:|
  | Ereignis-Vorprüfung | 0,70 $ (bis 09.12.: 0,90 $) | ~0,55 $ |
  | News-Briefing | 0,70 $ (bis 09.12.: 0,90 $) | ~0,47 $ |
  | KI-Portfolio | 0,55 $ | ~0,22 $ |
  | Trends-Einordnung | 0,25 $ (bis 09.12.: 0,20 $) | ~0,19 $ |
  | Story des Unternehmens (neu) | 0,15 $ | – |
  | **Pipeline zusammen** | **2,35 $** | **~1,43 $** |
  | Fair-Value-Erklärung (Cloudflare) | 0,30 $ | |

  Zusammen 2,65 $, 0,35 $ unter der Console-Grenze von 3 $. Davon sind 0,20 $ für Story Baustein 2 vorgesehen (Guidance aus Earnings Calls).
  Begründung: Die Anteile sind Obergrenzen. Ereignisse und Briefing lagen 0,35–0,43 $ über dem Verbrauch, die Trends am Anteil, sodass
  ein Lauf von Hand den Anteil gesprengt hätte. Wird ein Anteil erreicht, setzt nur diese Funktion bis Monatsende aus.

- **Frühere Anteile (22.11.–09.12.2026):**

  | Funktion | Anteil pro Monat |
  |---|---:|
  | Ereignis-Vorprüfung | 0,90 $ |
  | News-Briefing (seit 22.11. statt „Themen des Tages“ mit 0,20 $) | 0,70 $ |
  | KI-Portfolio | 0,40 $ |
  | Trends-Einordnung | 0,20 $ (bis 22.11.2026: 0,10 $) |
  | **Pipeline zusammen** | **2,10 $** |
  | Fair-Value-Erklärung (Cloudflare) | 0,30 $ |

  Zusammen 2,40 $, unter der Console-Grenze von 3 $. Der Nutzer hat die Grenze am 22.11.2026 von 2 $ auf 3 $ erhöht. Eine unbekannte oder abgelöste Funktion hat kein Budget.

## Funktionen

| Funktion | Methode | Takt | geschätzte Kosten pro Monat |
|---|---|---|---:|
| Trends-Einordnung | `news_trends_ki_v1` (`nachrichten_trends/ki_einordnung.py`) | täglich 9 Uhr (bis 22.11.2026 montags) | ~0,17 $ |
| Vorprüfung negativer Ereignisse | `risk_event_ki_v1` (`ki/ereignisse.py`) | täglich | ~0,6–0,9 $ (gemessen 22.11.) |
| News-Briefing (ersetzt Themen des Tages) | `news_briefing_ki_v1` (`ki/news_briefing.py`) | dreimal täglich | ~0,50 $ |

## Vorprüfung negativer Ereignisse (`risk_event_ki_v1`)
- **Anlass:** Die Suchmuster in `company_news.py` markierten am 21.11. nur 71 von 5.542 Unternehmensschlagzeilen, 67 davon Kanzleiaufrufe. Prognosesenkungen, Ermittlungen oder Rücktritte ohne die genauen Wörter fehlten.
- **Eingabe:** alle Unternehmensschlagzeilen der letzten 7 Tage zu Universumstiteln, die noch nicht geprüft sind, mit dem Firmennamen. Stapel zu 350, höchstens 8 Aufrufe je Lauf, Einstellung `effort: low`.
- **Ausgabe:** nur Treffer mit Einstufung (`negatives_ereignis`, `anwaltsaufruf`, `andere_firma`), Kategorie (7 feste) und einem Satz Begründung aus der Schlagzeile. Alle geprüften IDs werden gemerkt, damit nichts doppelt bezahlt wird.
- **Datei:** `daten/cf_risk_event_ki.json`, 7 Tage rollierend. Die versiegelte Ereignisprüfung (`cf_risk_event_review.json`) bleibt unverändert; eine Bestätigung braucht weiter die Originalquelle (`reviewed-risk-events.json`).
- **Probelauf der Eingabe (22.11., ohne API):** 5.672 offene Schlagzeilen, 17 Stapel zu je rund 12.000 Tokens, etwa 0,002 $ je Stapel. Der Rückstand ist nach etwa 3 Läufen abgearbeitet; danach etwa 3–4 Stapel pro Tag.
- **Grenzen und Verzerrungen:**
  - Das Modell sieht nur die Schlagzeile. Die Einstufung kann falsch sein, deshalb ist der Beleg immer verlinkt.
  - Fehlt eine Einstufung, heißt das nicht „kein Ereignis“.
  - Titel mit vielen Schlagzeilen werden häufiger getroffen; die Zahl der Treffer ist kein Risikomaß.
- **Tests:** `test_ki.py` (5, API simuliert).

## Erster echter Lauf (22.11.2026)

| | Trends-Einordnung | Ereignis-Vorprüfung |
|---|---|---|
| Aufrufe | 1 | 4 (von 8 erlaubten) |
| Tokens ein / aus | 27.317 / 4.010 | 95.560 / 26.245 |
| Kosten | 0,0047 $ | 0,0227 $ |
| Ergebnis | 8 Themen, 4 neue Themen, 4 Aussagen ohne Beleg verworfen | 1.050 Schlagzeilen geprüft: 24 negative Ereignisse, 36 Kanzleiaufrufe, 25 andere Firma; 0 verworfen |

**Abweichungen vom Probelauf:**
- **Tokens:** Die Eingabe hatte etwa doppelt so viele Tokens wie geschätzt (Schätzung 3,5 Zeichen je Token; tatsächlich rund 1,8). Ein Ereignis-Stapel kostet daher etwa 0,0057 $ statt 0,002 $.
- **Eigener Fehler:** Der vierte Ereignis-Stapel brach mit `max_tokens` (8.000) ab und wird im nächsten Lauf wiederholt. Behoben: 250 Schlagzeilen je Stapel, 16.000 Antwort-Tokens.

**Neue Kostenschätzung:**
- Ereignis-Vorprüfung etwa 0,6–0,9 $ pro Monat, bei 800–1.400 neuen Schlagzeilen pro Tag.
- Trends-Einordnung etwa 0,02 $ pro Monat.
- Das liegt nahe am Pipeline-Budget von 1 $. Eine Senkung (Antwort ohne Denken, kürzere Begründung) entscheidet der Nutzer.

**Stichprobe der Treffer:** überwiegend plausibel, z. B. Nissan-Hackerangriff, Intuit senkt die Umsatzprognose, Nike erwartet erneut sinkende Umsätze. Bekannte Fehleinstufungen:
- „HALO Faces Legal Setback … Over MRK's Keytruda“ als negatives Ereignis für Merck, obwohl es Halozyme betrifft;
- spekulative Fragen wie „JPMorgan Faces Data Leak …: Risks Mount?“ gelten als Ereignis.

Deshalb bleibt die Kennzeichnung „nicht geprüft“.

## Themen des Tages (`daily_topics_ki_v1`, 22.11.2026; am selben Tag durch das News-Briefing ersetzt)
- **Abschnitte:**
  - **Markt:** `cf_news.json`, letzte 24 h.
  - **Aktien:** `cf_company_news.json`, letzte 48 h, ohne Routine-Meldungen, höchstens 2 je Titel. Am Wochenende kommen kaum Unternehmensnachrichten (21.11.: 41 gegen 1.042 am 20.11.).
  - **Welt:** `cf_world_news.json`, letzte 24 h. Neue Welt-Rubriken: BBC World, FT World, WSJ World, Bloomberg Politics. Stündlich im Workflow `market-news`, nur Titel, Datum und Link. Am 22.11. waren alle vier öffentlich erreichbar.
- **Ausgabe je Abschnitt:** ein Lagesatz und bis zu 5 Punkte, jeder mit 1–6 Belegen nur aus dem eigenen Abschnitt. Aktien-Symbole werden nur übernommen, wenn eine zitierte Schlagzeile sie betrifft. Abschnitte mit weniger als 5 Schlagzeilen bleiben offen, mit Grund.
- **Probelauf der Eingabe** (22.11., Sonntag, ohne API): Markt 117, Aktien 72, Welt 54 Schlagzeilen, rund 14.300 Tokens, also etwa 0,004 $ je Lauf.
- **Tests:** 3 (API simuliert).

## KI-Papierdepot (`ki_paper_portfolio_v1`, seit 22.11.2026)
**Simulation mit 50.000 € virtuell.** Kein echter Broker, keine echten Orders, kein Anlagerat. Code: `ki/portfolio.py`, Workflow `ki-portfolio` (Dienstag bis Samstag 04:31 UTC und manuell).

**Entscheidungen des Nutzers (22.11.2026):**
- **Auswahl:** Die KI wählt frei aus dem ganzen Universum.
- **Takt:** täglich prüfen und handeln, wenn der Kaufgrund nicht mehr gilt (z. B. schwache Zahlen, schlechte Nachrichten, gekippter Trend).
- **Regeln:** „ausgewogen“, dazu Nachkaufen erlaubt, wenn der Kurs gefallen ist, die Daten aber gut sind.
- **Vergleich:** S&P 500 und FTSE All-World.

| Regel | Umsetzung (Code, nicht KI) |
|---|---|
| Ausführung | am **nächsten** geprüften Schlusskurs (`exchange_close_v1`), der neuer ist als der bei der Entscheidung. Am Wochenende wird also nicht zum bekannten Freitagskurs ausgeführt. Nicht ausführbare Aufträge verfallen nach 3 Läufen. |
| Gebühren, Stückelung | 0,1 % je Kauf und Verkauf; nur ganze Stück (japanische Handelseinheiten von 100 Stück sind nicht abgebildet) |
| Währung | Depot in EUR, Umrechnung mit dem EZB-Referenzkurs (höchstens 5 Tage alt); ohne Kurs kein Handel |
| Grenzen | höchstens 10 Positionen, 12 % je Titel, 30 % je Branche, mindestens 5 % Cash. Größere Aufträge werden gekürzt, der Grund steht im Journal. |
| Stop-Loss | −15 % auf den durchschnittlichen Einstand (Notierungswährung), täglich zum Schlusskurs |
| Take-Profit | +35 %: die Hälfte wird verkauft, für den Rest gilt ein Stop beim Einstand |
| Nachkauf | nur unter dem Einstand; neuer Einstand als Durchschnitt |
| KI | Claude Haiku 5.5, `effort: medium`, Antwort als JSON-Schema. Eingabe: Regeln, Depot mit These je Position, Schlagzeilen und KI-Ereignisse der Positionen, Universum kompakt (1.339 Titel, rund 68.000 Tokens). Geprüft: Aktion, Symbol mit geprüftem Kurs, Anteil 0,5–12 %, Teilverkauf 10–90 %, Verkauf nur aus dem Depot, je Symbol eine Entscheidung. Verworfenes steht mit Grund im Journal. |
| Ohne KI | Aufträge, Stops und Bewertung laufen immer, auch ohne Schlüssel, bei leerem Budget oder unlesbarer Antwort. Dann gibt es an diesem Tag keine neuen Aufträge. |
| Vergleich | Schlusskurse von SXR8 (iShares Core S&P 500, Xetra, EUR) und VWCE (Vanguard FTSE All-World, Xetra, EUR). Geprüft: Währung EUR, Börse Xetra, höchstens 5 Tage alt. ETFs statt Index, deshalb mit Kosten und Wiederanlage. |
| Ablage | `daten/ki_portfolio/depot.json` (Stand, Positionen, Aufträge, Tagesverlauf); Journal je Monat `journal/JJJJ-MM.jsonl`, nur anhängen, nie löschen |

**Verzerrungen und Grenzen:**
- **Nur Schlusskurse:** Ein Stop-Loss greift erst zum Tagesschluss. Kurslücken (z. B. nach Zahlen) können den Verlust über 15 % treiben. Das ist realistisch, aber gröber als ein echter Stop-Auftrag.
- **Überlebende im Universum:** Das Universum enthält nur heute gelistete Titel. Die KI kann also keine Firma kaufen, die gerade aus dem Universum fällt.
- **Nicht wiederholbar:** Die KI-Entscheidungen lassen sich nicht exakt wiederholen. Gewertet wird erst nach mehreren Monaten gegen beide Vergleichs-ETFs; einzelne Wochen sind Zufall.
- **Kosten:** Probelauf der Eingabe am 22.11.: rund 68.000 Tokens, also etwa 0,011 $ je Lauf und rund 0,25 $ im Monat. Anteil 0,40 $.

**Tests:** `test_portfolio.py` (8, API simuliert):
- Ausführung am Folgetag und nicht zum Wochenendkurs;
- Gebühr, ganze Stück, Yen;
- Stop-Loss, Take-Profit und Stop beim Einstand ohne KI;
- Nachkauf nur unter Einstand mit Durchschnittskurs;
- Grenzen für Titel, Branche, Cash und Anzahl;
- Prüfung der KI-Antwort;
- Budget, zu große Eingabe, unlesbare und unvollständige Antwort;
- fremdes Depotformat, fehlende Kurse.

### Erster Lauf (22.11.2026) und zwei eigene Fehler
- **Lauf:** 8 Kaufaufträge zu je 11 %, 0 verworfen, 85.348 Tokens Eingabe, 2.717 Ausgabe, 0,0099 $.
- **Fehler 1, Reihenfolge:** Das Universum lag alphabetisch vor der KI. Alle 8 Käufe kamen von Position 1–187 der 1.340 Titel (Athen, Madrid, Kopenhagen, Euronext). 27 Titel erfüllten das Profil, das die KI selbst als Begründung nannte, 8 davon in der hinteren Hälfte, darunter Industrivärden (Composite 88), Investor AB (84) und CF Industries (80).
- **Fehler 2, Zahlen:** `_f` kürzte bei ganzen Zahlen die Null weg: Composite 80 wurde zu „8“, Momentum 90 zu „9“. Betroffen waren 398 von 1.339 Titeln.
- **Entscheidung des Nutzers:**
  - Sortierung nach Composite absteigend, jede Zeile mit Region (USA, Europa, GB, Japan, übrige). Die KI wählt weiter frei.
  - Die 8 Aufträge werden storniert (`STORNO`, Journal-Art „storniert“) und neu entschieden.
- **Folge der Sortierung:** Die KI wird eher Titel wählen, die unsere Scores gut finden, und erbt deren Schwächen, etwa den Abstand der US-Werte im Fair Value. Unter den ersten 100 Zeilen stehen jetzt 45 aus den USA, 32 aus Europa, 15 aus Großbritannien und 8 aus Japan.
- **Eingabe:** etwa 72.000 Tokens (Regionsspalte), weiter unter der Preisgrenze von 100.000.
- **Tests:** 3 neu (Sortierung und Region, ganze Zahlen, Storno).

## News-Briefing (`news_briefing_ki_v1`, seit 22.11.2026; ersetzt „Themen des Tages“)
**Entscheidung des Nutzers:** Das Briefing steht im News-Tab, nach Regionen und Themen gegliedert und tiefer als „Themen des Tages“. Es läuft dreimal täglich (05:53 und 12:53 UTC sowie 21:27 UTC) und nutzt acht neue Quellen. Modul und Workflow `themen-des-tages` sind entfernt; die alte Datei `cf_themen_tag.json` bleibt als Daten erhalten.

| Region | Quellen (Feeds 24 h, Unternehmen 48 h) |
|---|---|
| USA | Marktfeed ohne FT (Bloomberg, WSJ, MarketWatch, Motley Fool, Investing.com, Yahoo) + Unternehmensnachrichten von US-Titeln |
| Europa | FT Europe, Deutsche Welle Business, Euronews Business, FAZ Finanzen, tagesschau Wirtschaft + FT aus dem Marktfeed + Unternehmensnachrichten von Titeln aus EU, GB, CH und Nordics |
| Asien | Nikkei Asia, FT Asia-Pacific, Economic Times Markets + Unternehmensnachrichten von Japan-Titeln (Asien im Universum nur Japan) |
| Welt | BBC World, FT World, WSJ World, Bloomberg Politics |

- **Abschnitte:**
  - USA, Europa und Asien: Märkte, Konjunktur & Zinsen, Industrie & Sektoren, Unternehmen.
  - Welt: Politik, Konjunktur, Rohstoffe & Handel.
  - Je Abschnitt bis zu 4 Punkte, je Region ein Lagesatz.
- **Prüfung:** Belege nur aus der eigenen Region (IDs u…, e…, a…, w…); Symbole nur bei zitierter Unternehmensschlagzeile. Regionen mit weniger als 5 Schlagzeilen bleiben offen.
- **Neue Quellen** (`scripts/export_market_news.py regional`, Datei `cf_regional_news.json`, stündlich in `market-news`): Nur Titel, Datum und Link. Am 22.11. waren alle acht erreichbar.
  - Deutsche Welle und Nikkei liefern RSS 1.0 (RDF); dafür gibt es einen eigenen Leser.
  - **Nikkei Asia liefert kein Datum.** Dort gilt die Zeit des ersten Abrufs als Ersatz, gekennzeichnet mit `datumErsatz: "erfasst"`; nach 7 Tagen fällt der Artikel weg.
- **Probelauf der Eingabe** (22.11., ohne API): USA 80, Europa 83, Asien 67, Welt 58 Schlagzeilen, rund 16.000 Tokens. Geschätzt etwa 0,006 $ je Lauf und 0,50 $ im Monat; Anteil 0,70 $.
- **Tests:** 3 (API simuliert) sowie 2 für die Feeds (Regionen, RDF mit und ohne Datum).

### Zwei Stufen mit vollen Datenblättern (22.11.2026, Entscheidung des Nutzers)
**Frage des Nutzers:** Wertet die KI die erarbeiteten Werte aus (Finanzkennzahlen, Risiko, Scores)? Bisher nur zum Teil: 15 Spalten je Titel.

| Stufe | Eingabe | Ausgabe |
|---|---|---|
| 1 Auswahl (`effort: low`) | Liste aller Titel nach Composite, je Zeile die bisherigen Werte plus Finanzlage, 12M-Ziel in %, Value-Trap und Volatilität (aus `cf_risk.json`) | bis zu 25 Kandidaten; nur Symbole mit geprüftem Kurs |
| 2 Entscheidung (`effort: medium`) | volles Datenblatt je Kandidat und Position: Fair Value mit Verlässlichkeit und Konfidenz, 12M-Ziel, Analystenziel, Urteil, Phase; alle Scores (Composite, Value, Qualität, Growth, Momentum, Catalyst, Quantum, Finanzlage); KGV, KBV, EV/EBITDA, EPS-Prognose, Erwartungslücke; Umsatzwachstum, EKR, Margen, FCF-Marge, Nettoschulden/EBITDA, Cash-Conversion; Beta, Volatilität, größter Rückgang, Abstand zum Hoch, Value-Trap-Warnung; 3 neueste Schlagzeilen. Dazu Depot und Nachrichten wie bisher. | Entscheidungen. Käufe nur aus der Vorauswahl („nicht in der Vorauswahl“ wird verworfen). |

- **Nicht enthalten: der Risikoscore.** Er wird nur in der App gerechnet (Kurshistorie, Markt, Peers). Stattdessen gehen seine Rohwerte ein (Volatilität, größter Rückgang, Abstand zum Hoch, Beta). Den Score in der Pipeline vorzurechnen wäre eine eigene Aufgabe.
- **Messung auf den Daten vom 22.11.:**
  - Stufe 1 rund 78.500 Tokens (unter der Preisgrenze von 100.000), Stufe 2 rund 13.200 Tokens für 25 Kandidaten.
  - Etwa 0,013 $ je Lauf, rund 0,29 $ im Monat.
  - Volatilität für 1.325 von 1.339 Titeln.
- **Budget-Anteil:** Portfolio 0,55 $ (vorher 0,40 $). Pipeline zusammen 2,25 $, mit der Fair-Value-Erklärung 2,55 $, unter der Console-Grenze von 3 $.
- **Tests:** 1 neu (zwei Stufen, Datenblatt, Vorauswahl); bestehende Tests auf zwei Aufrufe umgestellt.

## Pünktliche Läufe über den Cloudflare-Worker, Wochenbild täglich (23.11.2026, Entscheidung des Nutzers)

**Befund:**
- Das Wochenbild (Trends-Einordnung) lief nur montags um 07:31 UTC. Der Lauf vom 23.11. war um 10 Uhr UTC noch nicht gestartet.
- GitHub startet geplante Läufe oft Stunden zu spät. Beispiele: `news-trends` geplant 11:13 UTC, gelaufen 18:29 UTC. `news-briefing` geplant 21:27 UTC, gelaufen 01:53 UTC.
- Eigener Fehler: `news-briefing`, `news-trends`, `news-trends-ki`, `ki-ereignisse` und `ki-portfolio` teilten sich die Concurrency-Gruppe `news-trends`. GitHub hält je Gruppe nur einen wartenden Lauf und verwirft den älteren wartenden. So konnten Läufe stillschweigend entfallen.

**Änderung:**

| Lauf | Start durch den Worker (Berliner Zeit) | GitHub-Rückfall (UTC) | Sperre beim Rückfall |
|---|---|---|---|
| market-news | 6:30, 13:30, 21:30 | stündlich (wie bisher) | keine (keine KI) |
| news-briefing | 7:00, 14:00, 22:00 | 7:13, 14:13, 22:13 | Briefing jünger als 4 h |
| news-trends | 8:30, 20:30 | 11:13, 23:13 | keine (keine KI) |
| news-trends-ki (Wochenbild) | 9:00 täglich | 10:17 | heute (Berliner Datum) schon erstellt |

- **Worker:** `worker/laufplan.ts` in valueapp-cf, Cron alle 30 Minuten. Er startet die Läufe per `workflow_dispatch` mit `QUANTUM_GITHUB_TOKEN` (Actions: schreiben, nur ValueApp). Jeder Start wird je Tag im KV vermerkt und höchstens einmal ausgelöst. Schlägt er fehl, versucht der Worker es beim nächsten Tick noch einmal, längstens 3 Stunden.
- **Rückfall:** Läufe vom Worker (`workflow_dispatch`) laufen immer. Ein geplanter GitHub-Lauf prüft vorher `value_radar/ki/laufwache.py` und überspringt, wenn das Ergebnis schon frisch ist. So entsteht kein doppelter, kostenpflichtiger Aufruf.
- **Warteschlangen:** Jede KI-Workflow-Datei hat eine eigene Concurrency-Gruppe. Gleichzeitige Pushes fängt der vorhandene `git pull --rebase` mit 3 Versuchen ab.
- **Wochenbild:** Es wird jeden Morgen über die letzten 7 Tage neu geschrieben, rund 0,0055 $ je Lauf, also etwa 0,17 $ im Monat. Der Budgetanteil steigt von 0,10 auf 0,20 $. Pipeline zusammen 2,35 $, mit der Fair-Value-Erklärung 2,65 $, unter der Console-Grenze von 3 $.

**Tests:** `ki/test_laufwache.py` prüft nur geplante Läufe, das Berliner Datum über Mitternacht UTC, alte, fehlende und kaputte Dateien, Zeitzone und Zukunftsdaten. Die Budget-Tests sind an 2,35 $ und 0,20 $ angepasst.

## KI-Depot: Auswahlliste zu groß, kompakter und mit Wächter (23.11.2026)

**Befund, eigener Fehler:** Der Lauf vom 23.11. hat die Aufträge vom 22.11. storniert, aber keine neue Auswahl getroffen. Die Liste aller Titel war mit den neuen Spalten (Finanzlage, Ziel, Value-Trap, Volatilität) auf 97.628 Tokens gewachsen und lag damit über `PROMPT_MAX_TOKENS` (90.000). Der Aufruf wurde vor dem Senden abgelehnt (keine Kosten). Das Depot blieb bei 50.000 € Cash.

**Korrektur:**
- **Kompaktere Liste:** Kurs, Fair Value und Währung entfallen in Stufe 1. Upside% enthält das Verhältnis, die vollen Werte stehen in den Datenblättern der Stufe 2. Namen sind auf 18 Zeichen gekürzt, Spalten und Urteil haben Kurzformen; eine Legende steht vor der Liste.
- **Gemessen auf main:** 142.003 → 103.302 Zeichen, geschätzt rund 71.000 Tokens; mit der Volatilitätsspalte etwa 75.000.
- **Wächter:** Passt die Liste trotzdem nicht, fällt das schwächste Viertel nach Composite weg, höchstens zweimal. Die Kürzung steht im Ergebnis (`auswahl_gekuerzt_auf`). Vorher fiel dann der ganze Tag aus.
- **Tests:** `test_portfolio.py`, neu: Wächter kürzt von 4 auf 3 Titel und entscheidet; Liste ohne Kurs und Fair Value, Kurzform des Urteils. `value_radar/ki` 26/26.

## News-Briefing: API-Fehler 400, flaches Antwortformat, Fehlertext im Protokoll (23.11.2026)

**Befund:** Keiner der Briefing-Läufe hat ein Briefing erzeugt: 22.11. 19:16 Uhr, 23.11. 2:53 Uhr und 23.11. 19:11 Uhr. Das Protokoll meldete jeweils „News-Briefing nicht erstellt: API-Fehler 400“. Der Workflow war trotzdem grün, weil das Skript bei Fehlern absichtlich die letzte Fassung behält. Den Grund der Ablehnung hat mein Code verworfen, protokolliert wurde nur die Nummer.

**Geprüft und ausgeschlossen:** Die Eingabe vom 23.11. umfasst 254 Schlagzeilen und 23.977 Zeichen, ohne ungültige Zeichen und unter der Token-Grenze. Das Schema hält die dokumentierten Regeln ein (`additionalProperties: false`, keine Zahlen- oder Längengrenzen).

**Änderung:**
- **Fehlertext im Protokoll:** `kosten.api_fehler` schreibt Status, Fehlertyp und die Meldung der API (höchstens 300 Zeichen) ins Protokoll; Anfrageinhalte oder Schlüssel nie. Das gilt für alle KI-Läufe: Briefing, Ereignisse, Trends-KI und Depot.
- **Flaches Antwortformat fürs Briefing:** Vorher 4 Regionen mit bis zu 5 Abschnitten, also 15 Listen von Objekten, das umfangreichste Schema aller KI-Funktionen. Jetzt eine Liste von Regionen mit Punkten, Region und Abschnitt als Aufzählung (2 Objekttypen, 766 statt 5.224 Zeichen). Die Pipeline baut die Gliederung selbst und verwirft Punkte mit fremdem Abschnitt und doppelte Regionen (gezählt).
- **Grenze der Diagnose:** Ob das Schema wirklich die Ursache war, zeigt erst der nächste Lauf. Scheitert er wieder, steht die Meldung der API jetzt im Protokoll.

**Tests:** `test_ki.py`: flaches Format mit fremdem Abschnitt und doppelter Region, Fehlertext (Kürzung, ohne Body). `value_radar/ki` OK, `nachrichten_trends` OK.

## KI-Depot über den Worker-Laufplan (24.11.2026)
- **Anlass:** Der Lauf vom 24.11. kam 10,5 Stunden zu spät (geplant 4:31 UTC, gelaufen 15:04 UTC).
- **Start durch den Worker:** Der Cloudflare-Worker startet `ki-portfolio` jetzt Dienstag bis Samstag um 6:30 Uhr Berliner Zeit (valueapp-cf `worker/laufplan.ts`).
- **Rückfall:** Der GitHub-Zeitplan steht auf 7:17 UTC und dient nur als Rückfall. Ein zweiter Lauf am selben Tag endet mit „Heute schon gelaufen“, ohne KI-Aufruf.
- **Erster Kauf:** Die Aufträge vom 24.11. (8 Titel je 10 %, Entscheidung auf Kursen vom 23.11.) führt der nächste Lauf zum Schlusskurs vom 24.11. aus.

## News-Briefing: Anrisse des Verlags statt nur Schlagzeilen (05.12.2026)
**Entscheidung des Nutzers:** Die KI liest zu jeder Schlagzeile den kurzen Anrisstext mit, den der Verlag selbst im öffentlichen RSS-Feed liefert. Vollständige Artikel liest sie nicht.

**Warum keine Artikeltexte:**
- **Bezahlschranke:** FT, WSJ, Bloomberg und Nikkei stehen hinter einer Bezahlschranke. Ihren Text abzurufen würde sie umgehen (Grundsatz 9).
- **Schiefe Gewichtung:** Frei lesbar wären nur einzelne Quellen; das Briefing würde dadurch schief gewichtet.
- **Kosten:** Etwa 460.000 Tokens je Lauf, weit über der Grenze von 90.000 je Aufruf; rund 4 $ im Monat nur für das Briefing.

**Umsetzung:**
- **Einlesen (`scripts/export_market_news.py`):** Das Feld `anriss` kommt aus `description` (RSS 2.0 und RDF). HTML wird entfernt, maskiertes HTML ebenfalls. Gekürzt wird an der Wortgrenze auf höchstens 400 Zeichen (`ANRISS_MAX`), gekennzeichnet mit „…“.
- **Ohne Anriss:**
  - Ist die Beschreibung leer, fehlt das Feld; es wird nicht als leerer Text gespeichert.
  - Beginnt sie nur mit der Schlagzeile (Google-News-Index für Yahoo), fehlt das Feld ebenfalls.
  - Kein Abruf von Artikelseiten.
- **Briefing (`ki/news_briefing.py`):**
  - Zeile `ID | Verlag | Region | Schlagzeile ¦ Anriss: …`.
  - Der Systemprompt erlaubt in einem Punkt nur, was in Schlagzeile oder Anriss der zitierten IDs steht.
  - Belege bleiben Schlagzeile und Originallink.
  - Neu in der Ausgabe: `eingabe.art = schlagzeile_und_anriss_v1` und `eingabe.anrisse` (Anzahl).
  - Die Methode `news_briefing_ki_v1` bleibt, weil das Ausgabeformat gleich ist und die App sie prüft.
- **Unternehmensnachrichten** (`cf_company_news.json`, ROIC und Google News) haben keinen Anriss und bleiben Schlagzeilen.

**Messung vor der Änderung (Feeds 05.12.):**

| Quelle | Anriss | Ø Zeichen |
|---|---|---|
| MarketWatch, Motley Fool, FT (alle Rubriken), Bloomberg, WSJ, BBC, DW, Euronews, FAZ, FT Asia | alle Artikel | 82–274 |
| tagesschau, Economic Times | 34 von 36, 36 von 50 | 214, 334 |
| Investing.com, Nikkei Asia | keiner | – |
| Yahoo (Google-News-Index) | nur Schlagzeile wiederholt, verworfen | – |

**Probelauf auf einer Kopie von main (05.12.):**
- **Eingabe:** 417 Zeilen, davon 250 mit Anriss (USA 120, Europa 116, Asien 92, Welt 89).
- **Prompt:** 85.391 statt 43.740 Zeichen, geschätzt rund 42.000 statt 21.500 Tokens (hochgerechnet am Lauf vom 05.12. mit 21.472 Tokens). Damit unter der Grenze von 90.000.

**Kosten:**
- **Je Lauf:** etwa +0,002 $.
- **Im Monat:** bei drei Läufen am Tag etwa +0,18 $. Das Briefing kostet dann rund 0,55 $ und bleibt im Anteil von 0,70 $. Der Anteil bleibt unverändert.

**Grenzen und Verzerrung:**
- **Weniger Zusammenhang bei manchen Quellen:** Für Nikkei Asia, Investing.com, Yahoo und die Unternehmensnachrichten sieht die KI weiter nur die Schlagzeile. Zusammenhänge zu diesen Quellen können im Briefing knapper ausfallen.
- **Werbliche Anrisse:** Anrisse sind Werbetexte des Verlags (Motley Fool: „This is the wrong question…“). Sie können zuspitzen.
- **Ungeprüft:** Das Briefing bleibt „nicht geprüft“ und trägt `scoreContribution: 0`.

**Tests:**
- `test_export_market_news.py`: Anriss aus RSS und RDF, maskiertes HTML, fehlender Anriss, Google-News-Wiederholung, Kürzung.
- `test_ki.py`: Anriss im Prompt, Zählung, nie in den Belegen, Grenzen ≤ 300 Zeichen.

## News-Briefing: ausführlichere Punkte, Budgetanteil 0,90 $ (05.12.2026)
**Entscheidung des Nutzers:**
- Punkte werden länger, ihre Zahl bleibt gleich: bis zu 4 je Abschnitt.
- Der Budgetanteil steigt von 0,70 auf 0,90 $.

**Befund (erster Lauf mit Anrissen, 05.12. 21:01 UTC):**
- **Eingabe:** 341 Schlagzeilen, davon 198 mit Anriss; 29.492 Tokens Eingabe, 2.304 Tokens Antwort, 0,0041 $.
- **Ausgabe:** Nur 13 Punkte, im Mittel 165 Zeichen (höchstens 287); der Lagesatz im Mittel 201 Zeichen.

**Änderung:**
- **Prompt:**
  - Punkte haben 2–5 statt 1–3 Sätze: Was ist passiert, welche Zahlen nennen die Quellen, welcher Grund oder Hintergrund wird berichtet, wer ist betroffen, welche Folgen deuten die Quellen für Anleger an.
  - Die Lage umfasst 2–4 statt 1–2 Sätze.
  - Ausdrücklich: Kein Satz wird mit Vermutungen gefüllt. Gibt das Material wenig her, bleibt der Punkt kürzer. Die Regel bleibt: nur Inhalte aus Schlagzeile oder Anriss der zitierten IDs.
- **Längengrenzen:**
  - Punkt 1.200 statt 700 Zeichen, Lage 900 statt 500 Zeichen (`PUNKT_MAX_ZEICHEN`, `LAGE_MAX_ZEICHEN`).
  - Die App (valueapp-cf `src/lib/news-briefing.ts`) kürzt gleich, eigener PR.
  - Reihenfolge: Erst die App deployen, sonst schneidet sie die längeren Punkte bei 700 Zeichen ab.
- **Budget (`kosten.py`):**
  - Das News-Briefing erhält 0,90 $; die Pipeline zusammen 2,55 $.
  - Mit der Fair-Value-Erklärung in Cloudflare sind es 2,85 $, unter der Console-Grenze von 3 $.
  - Seit 09.12.2026 neu aufgeteilt (siehe oben): Pipeline 2,35 $, mit Cloudflare 2,65 $.

**Erwartung (Schätzung, nicht gemessen):**
- **Antwort:** etwa doppelt so lang, rund 4.500 statt 2.300 Tokens.
- **Kosten:** etwa +0,001 $ je Lauf. Mit Anrissen rund 0,005–0,007 $ je Lauf, also 0,45–0,65 $ im Monat.
- **Prüfen:** Nach dem nächsten Lauf `kosten.output_tokens` und die Zeichen je Punkt in `cf_news_briefing.json` gegen diese Erwartung vergleichen.

**Grenze:** Längere Texte erhöhen das Risiko, dass das Modell über die Quellen hinaus deutet. Dagegen helfen:
- **Prompt:** Er verbietet Vermutungen.
- **Belege:** Jeder Punkt verlinkt seine Quellen.
- **Kennzeichnung:** Das Briefing bleibt „nicht geprüft“ mit `scoreContribution: 0`.

Eine automatische inhaltliche Prüfung gibt es nicht.

**Tests:** `test_ki.py` prüft den Prompt-Auftrag, die Grenzen 1.200 und 900 Zeichen und das Budget von 2,55 $ (Summe und Anteil).

## News-Briefing: Abschnitt „Ausblick“ (`briefing_ausblick_v1`, 06.12.2026)
**Entscheidung des Nutzers:**
- Das Briefing bekommt einen Blick nach vorn: je Region einen Abschnitt „Ausblick“ mit Prognosen, Erwartungen, Marktausblicken und Guidance aus Schlagzeilen und Anrissen.
- Prognosen von Anlage-Ratgebern bleiben drin, aber gekennzeichnet.
- Terminkalender, Gewinnerwartungen je Region und Konjunkturprognosen der Institutionen wurden nicht gewählt.

**Regeln:**
- **Urheber:** Jeder Ausblick-Punkt nennt, von wem die Erwartung stammt (`prognose_von`, höchstens 80 Zeichen).
- **Art des Urhebers** (`prognose_art`): `notenbank`, `regierung`, `institution`, `unternehmen` (eigene Guidance), `bank_analyst`, `ratgeber` oder `medien`.
- **Verwerfen:** Ohne Urheber, mit Art `keine` oder mit unbekannter Art wird der Punkt verworfen und gezählt.
- **Formulierung:** Indirekte Rede („Goldman Sachs erwartet …“), nie als Tatsache. Die KI gibt selbst keine Prognose ab.
- **Ratgeber:** Zitiert ein Punkt einen Verlag aus `RATGEBER_VERLAGE` (zurzeit The Motley Fool), stuft die Pipeline ihn als `ratgeber` ein, auch wenn die KI etwas anderes sagt (`umgestuft: true`). Die App prüft das beim Lesen erneut.
- **Hinweis je Punkt:**
  - Ratgeber: „Meinung eines Anlage-Ratgebers, keine unabhängige Prognose“.
  - Alle anderen: „Erwartung laut Quelle, nicht eingetreten und nicht geprüft“.
- **Ausgabe:** Jeder Ausblick-Punkt trägt `prognose: {method, von, art, hinweis, umgestuft}`. Andere Punkte tragen nie eine Prognose.
- **Methode:** `news_briefing_ki_v1` bleibt; der Ausblick hat eine eigene Unter-Methode. Die App muss vor der Pipeline deployt werden (valueapp-cf-PR), sonst zeigt die alte App Ausblick-Punkte ohne Kennzeichnung.

**Messung vor der Änderung (Eingabe vom 06.12., Sonntag; Stichwortsuche nach forecast, outlook, expect, guidance, prediction, will, 2027, Prognose, erwartet):**

| Region | Schlagzeilen | vorausschauend | davon Motley Fool |
|---|---|---|---|
| USA | 99 | 24 | 18 |
| Europa | 80 | 10 | 0 |
| Asien | 43 | 2 | 0 |
| Welt | 52 | 14 | 0 |

**Verzerrung:**
- **USA:** Im US-Ausblick stammen drei Viertel der vorausschauenden Schlagzeilen von einem Ratgeber, der überwiegend optimistische Kursprognosen schreibt. Daher die Pflichtkennzeichnung, die die Pipeline erzwingt.
- **Asien:** Der Ausblick wird oft leer bleiben, weil es zu wenig vorausschauende Schlagzeilen gibt. Die App zeigt dann „Keine belegte Entwicklung“.
- **Fehlende Gegenposition:** Prognosen Dritter sind Meinungen. Ein einzelner Ausblick-Punkt zeigt keine Gegenposition, wenn die Quellen keine nennen.

**Kosten:**
- **Erwartung:** etwa 500–800 Tokens mehr Antwort je Lauf, also rund +0,0004 $ je Lauf und etwa +0,04 $ im Monat. Das liegt im Anteil von 0,90 $.
- **Ungemessen:** Hier ist kein Probelauf gegen die API möglich, weil kein API-Schlüssel vorhanden ist.

**Tests:** `test_ki.py` (Klasse `Ausblick`):
- Urheber ist Pflicht; die Arten `keine` und unbekannt werden verworfen.
- Ratgeber-Umstufung bei Motley Fool, auch gegen die KI.
- Nur Ausblick-Punkte tragen eine Prognose.
- Gliederung, Schema und Prompt.

## 09.12.2026 · Ereignisarchiv für den Halte-Check (risk_event_archive_v1, Wunsch des Nutzers)

**Anlass.** Der Halte-Check soll zeigen, ob sich seit dem Kauf etwas an Management oder Strategie geändert hat. Die KI-Vorprüfung der Schlagzeilen (risk_event_ki_v1) hält aber nur 7 Tage vor.

**Pipeline** (`value_radar/ki/ereignis_archiv.py`, Schritt im Workflow ki-ereignisse): Nach jedem Lauf werden die neuen Treffer mit Einstufung `negatives_ereignis` an `daten/cf_ereignis_archiv.json` angehängt.
- **Quelle erneut geprüft:** Methode, scoreContribution 0, Kennzeichnung „nicht geprüft“, Kategorie aus der festen Liste, Link http(s), Datum.
- **Identität:** Notierung, ISIN und Währung aus dem Universum bei der Aufnahme. Weicht die ISIN später ab, wird das Archiv der Notierung verworfen und gezählt.
- **Aufbewahrung:** Eine ID wird nur einmal aufgenommen und nie überschrieben (Feld `erfasst`). Ereignisse älter als 730 Tage fallen heraus; je Notierung bleiben höchstens 200.

**App:**
- Die App prüft beim Lesen erneut: Schema, Methode, Kennzeichnung, Alter ≤ 72 h, Startdatum, Identität und jedes Ereignis.
- Im Halte-Check stehen die Kategorien Management/Governance, Wettbewerb und Finanzierung/Liquidität, gezählt seit dem Kaufdatum. Ohne Kaufdatum gelten die letzten 90 Tage.
- Meldungen werden je Tag und Kategorie gebündelt, weil mehrere Medien dieselbe Nachricht bringen. Jede Meldung hat einen Link zur Quelle.
- **Nur Hinweis, kein Warnsignal:** Die Einstufung ist eine nicht geprüfte KI-Vorprüfung, und Kontextdaten zählen nach dem Arbeitsstandard erst mit geprüftem Modell. Die Skydance-Entlassungen nach der Fusion etwa stehen unter Management/Governance.

**Grenzen.**
- Das Archiv beginnt am 09.12.2026. Bei einem früheren Kaufdatum steht „erfasst erst seit 2026-12-09“.
- Die KI meldet nur negative Ereignisse. Einen geordneten CEO-Wechsel oder eine Strategieänderung ohne negativen Anlass erfasst sie nicht; dafür folgen die SEC-Meldungen 8-K.

**Messung** beim ersten Lauf (Fenster 02.–09.12.2026):
- 239 negative Ereignisse bei 97 Titeln.
- Davon in den Halte-Kategorien: 41 Schlagzeilen bei 23 Titeln, gebündelt 33 Meldungen. Am meisten bei NVDA (6), dazu je 2 bei ANT, TSLA, BAC, NKE und SKYD.

Tests: `tests/ereignis-archiv.test.mjs` (8 Fälle) und `value_radar/ki/test_ereignis_archiv.py` (7 Fälle).

