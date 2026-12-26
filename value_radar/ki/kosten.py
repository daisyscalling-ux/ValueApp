"""Gemeinsames Kostenprotokoll aller KI-Funktionen (seit 22.11.2026, Testmonat des Nutzers).

daten/ki_kosten.json je Kalendermonat: usd, laeufe, tokens und je Funktion usd/laeufe. Gleiches Format wie
nachrichten_trends/ki_einordnung.py. Monatsbudget KI_BUDGET_USD über alle Funktionen; die Ausgabegrenze in der
Anthropic Console (2 $) greift zusätzlich. Preise: Claude Haiku 5.5 bei Prompts bis 100.000 Tokens.
"""
import json
from pathlib import Path

MODELL = 'claude-haiku-5-5'
PREIS_EIN, PREIS_AUS = 0.10 / 1e6, 0.50 / 1e6
PROMPT_MAX_TOKENS = 90_000
# Feste Anteile je Funktion (seit 22.11.2026, Entscheidungen des Nutzers): keine Funktion verdrängt die anderen.
# News-Briefing (dreimal täglich, ersetzt Themen des Tages) 0,70 $; zusammen 2,10 $, dazu 0,30 $ für die Fair-Value-Erklärung
# in Cloudflare = 2,40 $ unter der Console-Grenze von 3 $ (vom Nutzer am 22.11.2026 erhöht). KI-Portfolio seit 22.11. zweistufig: 0,55 $.
# Wochenbild seit 23.11.2026 täglich statt wöchentlich (Entscheidung des Nutzers): 0,10 -> 0,20 $ (rund 0,0055 $ je Lauf);
# Summe 2,35 $ + 0,30 $ Cloudflare = 2,65 $ unter 3 $.
# News-Briefing seit 05.12.2026 0,90 $ (Entscheidung des Nutzers): Anrisse (~42.000 statt ~21.500 Tokens) und längere Punkte;
# Summe 2,55 $ + 0,30 $ Cloudflare = 2,85 $ unter 3 $.
# Neuaufteilung 09.12.2026 (Entscheidung des Nutzers): Die Anteile sind Obergrenzen; gemessen 01.–09.12. und auf den Monat
# hochgerechnet verbrauchten Ereignis-Vorprüfung ~0,55 $, News-Briefing ~0,47 $, KI-Portfolio ~0,22 $, Trends ~0,19 $ (0,0063 $ je Lauf).
# Ereignisse und Briefing 0,90 -> 0,70 $ (je 0,15–0,25 $ über dem Verbrauch), Trends 0,20 -> 0,25 $ (täglich plus Läufe von Hand),
# neu Story des Unternehmens (story_ki_v1) 0,15 $. Summe 2,35 $ + 0,30 $ Cloudflare = 2,65 $; 0,35 $ unter der Console-Grenze von 3 $,
# davon 0,20 $ vorgesehen für Story Baustein 2 (Guidance aus Earnings Calls), sobald er gebaut ist.
# 24.12.2026: neu Chancen und Risiken (chancen_risiken_ki_v1) 0,20 $, geschätzt rund 0,006 $ je Tag. Dafür KI-Portfolio 0,55 -> 0,50 $
# (verbraucht 01.–24.12.: 0,17 $). Summe 2,50 $ + 0,30 $ Cloudflare = 2,80 $; die 0,20 $ für Story Baustein 2 bleiben frei.
# 26.12.2026: Chancen und Risiken 0,20 -> 0,30 $ (Einzelentscheidung je Ereignis, gemessen im Mittel 0,0083 $ je Lauf, rund 0,26 $ im Monat).
# Dafür KI-Portfolio 0,50 -> 0,40 $ (verbraucht 01.–26.12.: 0,19 $). Summe unverändert.
ANTEILE = {'risiko_ereignisse': 0.70, 'news_briefing': 0.70, 'ki_portfolio': 0.40, 'trends_einordnung': 0.25, 'story_beschreibung': 0.15, 'chancen_risiken': 0.30}
KI_BUDGET_USD = round(sum(ANTEILE.values()), 2)


def lies(pfad):
 p = Path(pfad)
 return json.loads(p.read_text(encoding='utf8')) if p.exists() else {'schema': 1, 'monate': {}}


def monat_usd(pfad, monat):
 return lies(pfad)['monate'].get(monat, {}).get('usd', 0.0)


def funktion_usd(pfad, monat, funktion):
 return lies(pfad)['monate'].get(monat, {}).get('funktionen', {}).get(funktion, {}).get('usd', 0.0)


def passt(pfad, monat, input_tokens, max_tokens, funktion):
 """Höchstschätzung des Aufrufs gegen den Anteil der Funktion und gegen die Summe. Unbekannte Funktion: kein Budget."""
 hoechstens = input_tokens * PREIS_EIN + max_tokens * PREIS_AUS
 anteil = ANTEILE.get(funktion)
 if anteil is None:
  return False
 return funktion_usd(pfad, monat, funktion) + hoechstens <= anteil and monat_usd(pfad, monat) + hoechstens <= KI_BUDGET_USD


def buchen(pfad, monat, funktion, tokens_ein, tokens_aus):
 usd = tokens_ein * PREIS_EIN + tokens_aus * PREIS_AUS
 d = lies(pfad)
 m = d['monate'].get(monat, {'usd': 0.0, 'laeufe': 0, 'funktionen': {}, 'tokens': {'ein': 0, 'aus': 0}})
 f = m.get('funktionen', {}).get(funktion, {'usd': 0.0, 'laeufe': 0})
 t = m.get('tokens', {'ein': 0, 'aus': 0})
 d['monate'][monat] = {'usd': round(m['usd'] + usd, 6), 'laeufe': m['laeufe'] + 1,
                       'funktionen': {**m.get('funktionen', {}), funktion: {'usd': round(f['usd'] + usd, 6), 'laeufe': f['laeufe'] + 1}},
                       'tokens': {'ein': t['ein'] + tokens_ein, 'aus': t['aus'] + tokens_aus}}
 p = Path(pfad); p.parent.mkdir(parents=True, exist_ok=True)
 tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')), encoding='utf8'); tmp.replace(p)
 return usd


def api_fehler(e):
 """Lesbarer Grund eines API-Fehlers für das Protokoll (seit 23.11.2026; vorher nur die Nummer, z. B. „API-Fehler 400“).
 Nur Statuscode, Fehlertyp und die Meldung der API, gekürzt; nie Anfrageinhalte oder Schlüssel."""
 body = getattr(e, 'body', None)
 err = body.get('error') if isinstance(body, dict) and isinstance(body.get('error'), dict) else {}
 text = ' '.join(str(err.get('message') or getattr(e, 'message', '') or '').split())[:300]
 typ = str(err.get('type') or '')[:40]
 return f"API-Fehler {getattr(e, 'status_code', '?')}" + (f' ({typ})' if typ else '') + (f': {text}' if text else '')
