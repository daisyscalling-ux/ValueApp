# Studie KGV-Niveau (29.11.2026)

Entscheidung des Nutzers: vorsichtig bleiben, Marktniveau zeigen. Bezug: Abschnitte „Ausreißer“ und „Verlässlichkeit“ in `BEWERTUNG_RECHENWEG.md`.

**Frage:** Bei 93 von 110 Titeln mit uneinigen eigenen Methoden liegt der Branchenvergleich (EV/EBITDA, Kurs-Buchwert, im Median beim Kurs) beim 2,5-Fachen der Gewinn- und Cashflow-Rechnung (DCF, begründetes KGV, im Median 0,6 × Kurs). Ist die absolute Rechnung zu tief kalibriert?

**Studie** (`studien/kgv_niveau.py`, reproduzierbar):
- **Daten:** 4.631 Firmenjahre 2010–2024 aus den Jahresblöcken je Aktie (Jahresendkurs, Gewinn je Aktie, Dividende).
- **Gemessen:** Überrendite der folgenden 1–2 Jahre gegenüber dem Median desselben Jahres.

| Maßstab | Rangkorrelation 1 Jahr | 2 Jahre |
|---|---|---|
| absolut: KGV ÷ 15 | −0,053 | −0,074 |
| relativ: KGV ÷ Markt-KGV desselben Jahres | −0,058 | −0,073 |
| historisch: KGV ÷ eigener Median der drei Vorjahre | −0,047 | −0,022 |

- **Vorhersage:** Günstige Titel schlagen den Markt leicht, der Zusammenhang ist schwach. Absoluter und relativer Maßstab sagen gleich gut vorher, weil sie innerhalb eines Jahres identisch ordnen.
- **Niveau:** Das mittlere KGV dieser Firmen lag 2010–2024 in jedem Jahr zwischen 16 und 27, im Median der Jahre 20,6. Das faire KGV des Modells liegt im Median bei rund 13. Deshalb erklärt die absolute Rechnung fast jeden Titel für überbewertet.
- **Grenze:** Nur heutige Indexmitglieder (Survivorship). Das schönt die Renditen, nicht das gezahlte KGV-Niveau.

**Entscheidung:** Die Rechnung bleibt vorsichtig, ohne Kalibrierung. Eine Kalibrierung würde die Rangfolge nicht verbessern, aber fast alle Fair Values anheben und „kauf“ häufiger machen. Die Einzelanalyse zeigt zusätzlich den Wert beim langjährigen Markt-KGV (20,6 × berichteter Gewinn je Aktie) als Einordnung, ohne Rechenwirkung, mit Quelle dieser Studie.

**Tests:** `tests/test_kgv_niveau.py`.
