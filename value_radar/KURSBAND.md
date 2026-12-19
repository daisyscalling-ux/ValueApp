# Kursband: Trefferquote (OPL P39)

Stand: 19.12.2026 · Methode `kursband_treffer_v1` · Modul `value_radar/kursband_test` · Ergebnis `value_radar/daten/kursband_test/ergebnis.json`

## Worum es geht

Die Einzelanalyse der App zeigt seit 19.12.2026 ein Kursband für 1, 3 und 6 Monate (`kursband_unsicherheit_v1`, valueapp-cf `src/lib/kursband.ts`):

- **Mitte:** heutiger Kurs.
- **Grenzen:** Kurs × exp(± z·σ·√t), mit z = 1 für das 68-%-Band und z = 1,645 für das 90-%-Band.
- **σ:** gemessene Jahresschwankung aus der bereinigten Kurshistorie.

Das Band ist eine Streuungsangabe, keine Prognose. Hier wird gemessen, ob es hält, was es sagt: Lag der Kurs nach 1, 3 und 6 Monaten in etwa 68 % bzw. 90 % der Fälle im Band?

Die Messung ist Kontext. Sie trägt `scoreContribution: 0` und ist kein Kauf- oder Verkaufssignal. Ob und wie die App sie zeigt, ist eine spätere Entscheidung.

## Umfang (Entscheidung des Nutzers, 19.12.2026)

„Archiv plus vorwärts“: Die Messung nutzt alles, was schon datiert im Repo liegt, und läuft ab jetzt täglich mit. Neue Rohdaten werden nicht abgelegt.

| Kohorte | Starttage | Bedeutung |
|---|---|---|
| `archiv` | vor 19.12.2026 | Nachträglich aus Archiv-Ständen gebildet. Die App zeigte das Band damals noch nicht so. |
| `laufend` | ab 19.12.2026 | Band und Messung gelten gleichzeitig. |

Beide Kohorten werden getrennt ausgewiesen und nie gemischt.

## Regeln

| Regel | Wert | Begründung |
|---|---|---|
| Start- und Endkurs | Stände des Vorwärtstests (`daten/forward_test/staende`), nur Schema 2 und Kohorte `aktuell`, beide `kind = schluss` | Nur geprüfte Schlusskurse (kurszeit.py). Handelskurse sind zeitlich nicht vergleichbar. |
| Identität | gleiche ISIN und Währung, sonst offen | über `forward_test.rendite` |
| Splits | Kurs × Splitfaktor (Fundamentals); Sprung außerhalb −50 %…+100 % ohne Splitnachweis: offen | wie im Vorwärtstest |
| Zeiträume | 1M = 30, 3M = 91, 6M = 182 Kalendertage; späterer Stand höchstens 10 Tage nach dem Ziel | wie im Vorwärtstest |
| Wartezeit | Ist das Ziel erreicht, liegt aber noch kein Stand vor und das Toleranzfenster läuft, zählt der Fall noch nicht. | So wird kein Fall zu früh als offen gezählt. |
| σ | `price.vol` aus dem Merkmalsarchiv (`daten/risk_observations/features`, `risk-feature-snapshot-v1`, `adjustment = total_return`) | dieselbe Messung, aus der die App σ liest |
| Kein Vorgriff | letztes Archiv mit `observedAt` ≤ Stand; `price.last` ≤ Schlusskurstag; höchstens 7 Tage vor dem Schlusskurstag | σ darf nichts aus der Zukunft kennen. |
| Wertebereich σ | 0,05 bis 2,5, sonst offen | wie `KB_VOLA_MIN/MAX` in der App |
| Währung σ | Währung der Kurshistorie gleich der Kurswährung (GBX/GBp = GBP) | Pence sind eine Einheit des Pfunds. |
| Zeit t | tatsächlicher Abstand der Schlusskurstage / 365,25 | nicht die Nenndauer des Zeitraums |
| Treffer | \|ln(Ende/Start)\| ≤ z·σ·√t | genau die Bandformel der App |

## Ausgabe

`ergebnis.json` enthält:

- **je Kohorte und Zeitraum:**
  - Zahl der Fälle, Titel und Starttage;
  - die Anteile im 68-%- und im 90-%-Band;
  - die Zahl der Fälle über und unter dem 90-%-Band;
  - die Zahl der Fälle mit verkürzter Historie (`shortHistory`);
  - Minimum, Median und Maximum des 90-%-Anteils je Starttag;
  - die Anteile je Region;
  - die offenen Fälle mit ihrem Grund.
- **Quellen:** je Stand den Dateinamen des genutzten Merkmalsarchivs und die sha256 beider Dateien.

## Probelauf 19.12.2026 (Kopie von main)

- 28 Stände (Schema 2) und 41 Merkmalsarchive. Jeder Stand hat ein Merkmalsarchiv davor.
- **Noch kein Zeitraum fällig.** Der erste Schema-2-Stand ist vom 21.11.2026.

  | Zeitraum | erster Wert frühestens |
  |---|---|
  | 1M | um den 21.12.2026 |
  | 3M | um den 20.02.2027 |
  | 6M | um den 22.05.2027 |

- **Nur zur Prüfung der Rechnung** (nicht Teil der Methode, nicht gespeichert): dieselbe Rechnung mit kurzen Zeiträumen, Kohorte `archiv`.

  | Zeitraum | Fälle | Starttage | im 68-%-Band | im 90-%-Band | über / unter 90 % | 90 % je Starttag min–median–max |
  |---|---|---|---|---|---|---|
  | 7 Tage | 20.849 | 20 | 68,4 % | 90,0 % | 910 / 1.179 | 76,2–90,8–97,9 % |
  | 14 Tage | 13.630 | 13 | 71,5 % | 91,7 % | 542 / 588 | 84,5–92,5–95,7 % |
  | 21 Tage | 7.177 | 7 | 77,5 % | 93,7 % | 204 / 249 | 89,0–92,9–95,9 % |

  Der häufigste offene Grund ist „Kein Schlusskurs“ (z. B. 5.633 bei 7 Tagen, Handelskurse in einem der beiden Stände). Danach folgen:
  - „Titel fehlt im Merkmalsarchiv“ (183);
  - „Gemessene Schwankung fehlt“ (67);
  - 2 Fälle mit Vorgriff, die richtig verworfen wurden.

  Die Spanne je Starttag zeigt: An einem Tag liegt das 90-%-Band bei nur 76 %, an einem anderen bei 98 %. Ein einzelner Monat sagt daher wenig.

## Grenzen und Verzerrungen

- **Dividenden:** σ stammt aus der dividendenbereinigten Historie, die Kurse sind Rohkurse. Ein Dividendenabschlag zählt als Kursverlust. Das verschiebt die Fälle leicht nach unten; über/unter wird darum getrennt gezählt.
- **Gemeinsamer Markt:** Alle Titel eines Starttags erleben denselben Markt, die Fälle sind nicht unabhängig. Eine Trefferquote über 1.000 Titel ist eher wenige unabhängige Beobachtungen als 1.000. Deshalb steht die Spanne je Starttag dabei.
- **Überlappende Zeiträume:** Tägliche Starts mit 3 oder 6 Monaten Laufzeit überlappen stark. Belastbar wird die Messung erst über mehrere Marktphasen.
- **Dicke Ränder:** Die Bandformel nimmt eine Normalverteilung der Log-Renditen an. Treten große Bewegungen öfter auf, sinkt der 90-%-Anteil. Das ist gerade die Frage, die die Messung beantworten soll.
- **Auswahl:**
  - Gemessen werden nur Titel im Universum mit geprüftem Schlusskurs an beiden Tagen.
  - Titel, die aus dem Universum fallen (z. B. nach starkem Verfall oder Übernahme), fehlen im späteren Stand und zählen als offen, nicht als Ausreißer. Das kann die Quote **beschönigen**. Die Zahl „Kein späterer Kurs“ wird darum mit ausgewiesen.
- **Archiv-Kohorte:** Sie ist nachträglich gebildet. Die Regeln sind dieselben, aber das Band war damals nicht in der App. Deshalb wird sie getrennt ausgewiesen.

## Betrieb

- Läuft im Workflow `forward-test.yml` nach `forward_test.py auswerten`.
- Die Tests stehen im selben Workflow: `test_kursband_test.py` mit 11 Tests, darunter falsche ISIN, Handelskurs, Währung, Kurssprung, Vorgriff, zu alte Historie, σ außerhalb des Bereichs, Pence/Pfund, Merkmalsarchiv nach dem Stand und falsche Archivmethode.
- Das Ergebnis wird mit den Ständen des Vorwärtstests gespeichert.

## Offene Punkte

- Erste echte 1M-Werte nach dem 21.12.2026 prüfen und hier nachtragen.
- Entscheidung, ob und wie die App die Trefferquote unter dem Kursband zeigt (nach den ersten Monaten).
