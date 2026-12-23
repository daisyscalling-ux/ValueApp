# Hinweis bei Workflow-Fehlern (`workflow_hinweis_v1`)

Stand 23.12.2026, P54 Paket 4. Anlass: `news-trends` und `news-trends-ki` schlugen vom 10. bis 14.12.2026 zusammen 26-mal fehl, ohne dass ein Hinweis erschien.

## Regeln

| Punkt | Regel |
|---|---|
| Fehler | Der letzte wertbare Lauf auf `main` endete mit Fehler oder Zeitüberschreitung |
| Ausfall | Der letzte Erfolg ist älter als das Höchstalter des Workflows |
| Zählt nicht | Läufe aus Pull Requests, übersprungene und abgebrochene Läufe. Von Hand abgeschaltete Workflows (derzeit `quantum-peers`) |
| Hinweis | Höchstens ein offenes GitHub-Issue je Workflow, dem Repo-Besitzer zugewiesen, mit Link zum Lauf. Weitere Fehler ändern nur den Text |
| Ende | Nach dem nächsten Erfolg schließt sich das Issue mit einem Kommentar |
| Unklar | Ist die Abfrage nicht möglich, bleibt alles unverändert und der Prüflauf schlägt fehl |

Geprüft wird nach jedem überwachten Lauf der betroffene Workflow und täglich um 15:53 UTC alle 20. Ein Test erzwingt, dass jeder neue geplante Workflow aufgenommen wird.

## Höchstalter

Gemessen am 23.12.2026 an den letzten bis zu 100 Läufen je Workflow (größter Abstand zwischen zwei Erfolgen):

| Workflows | Höchstalter | größter normaler Abstand |
|---|---:|---:|
| tägliche und mehrmals tägliche | 36 h | 34 h |
| `market-news` | 12 h | 9 h |
| `rates-daily` (Mo bis Sa) | 60 h | 51 h |
| `ki-portfolio` (Di bis Sa) | 84 h | 74 h |
| wöchentliche | 192 h | 175 h |

Über der Grenze lagen `news-trends` (122 h) und `news-trends-ki` (144 h und 50 h) sowie einmal `regulatory-daily` (43 h).

## Grenzen

- Ein grüner Lauf mit unvollständigen Daten fällt nicht auf. Geprüft wird nur das Ergebnis des Workflows.
- GitHub begrenzt Ketten aus `workflow_run`. `geschaeft-trend` nach `daily-risk` nach `precompute-3tage` wird deshalb eventuell erst von der täglichen Prüfung erfasst.
- Fällt GitHub Actions ganz aus, läuft auch dieser Hinweis nicht.
- Ob eine E-Mail kommt, hängt von den Benachrichtigungen im GitHub-Konto ab.
- Von Hand gestartete Forschungsläufe ohne Zeitplan werden nicht überwacht.
