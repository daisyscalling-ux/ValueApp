"""Regelbasierte Aktienbasis fuer Stammaktien mit abweichender Berichtswaehrung.

Eine Notierung ist die Stammaktie selbst (1 handelbare Einheit = 1 Stammaktie), wenn
- der Wertpapiertyp "stock" ist und keine Sonderaktienklasse vorliegt und
- die ISIN keine US-ISIN ist: Depositary Receipts tragen eigene US-ISINs, die auslaendische
  Stammaktie ihre Heimat-ISIN (z. B. OTC:KYCCF mit JP3236200006, LSE:DGE mit GB0002374006).
Echte ADRs/DRs bleiben ausgeschlossen; sie brauchen ein geprueftes Umtauschverhaeltnis in share_basis.json.
Die App prueft danach selbst EZB-Kurs, Waehrungen und Alter (verifiedFxScale in valueapp-cf).
"""
import datetime as dt
import re

METHOD = 'rule_ordinary_share_isin_v1'
ISIN = re.compile(r'[A-Z]{2}[A-Z0-9]{9}[0-9]')


KLASSEN = {'A', 'B', 'C', 'R'}   # stimmberechtigte Stammaktienklassen; Vorzug und Partizipationsschein bleiben offen


def klasse_ok(row):
    """Keine Sonderklasse, oder eine Stammaktienklasse aus einer geprueften ISIN-Korrektur mit Quelle (seit 23.12.2026, P56)."""
    if row.get('share_class') in (None, '', 'common', 'ordinary'):
        return True
    return row.get('listing_reference_status') == 'applied' and row.get('share_class') in KLASSEN and \
        any(str(q).startswith('https://') for q in row.get('listing_reference_sources') or [])


def basis_nachtragen(data, row, today=None):
    """Aktienbasis fuer den behaltenen Jahresabschluss (seit 23.12.2026, P57). Liefert Yahoo keinen Abschluss, entsteht sie beim
    Abruf nicht, weil die Berichtswaehrung fehlt; der gespeicherte Abschluss kommt erst danach dazu. Vorhandene Basen bleiben."""
    if not data.get('share_basis'):
        m = data.get('market') or {}
        b = ordinary_basis(row, data.get('annual'), m.get('currency'), m.get('source_url'), today)
        if b and b['symbol'] == data.get('symbol'):
            data['share_basis'] = b
    return data


def ordinary_basis(row, annual, quote_currency, quote_source_url, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    symbol = row.get('listing_symbol') or row.get('ticker')
    isin = str(row.get('isin') or '').upper()
    report = (annual or {}).get('currency')
    if not symbol or row.get('security_type') not in ('stock', 'common_stock', 'common', 'equity'):
        return None
    if not klasse_ok(row) or not ISIN.fullmatch(isin) or isin.startswith('US'):
        return None
    if not report or not quote_currency or report == quote_currency or {report, quote_currency} == {'GBP', 'GBp'}:
        return None
    if not str(quote_source_url or '').startswith('https://'):
        return None
    return {'symbol': symbol, 'kind': 'ordinary', 'ordinary_shares_per_unit': 1, 'report_currency': report, 'quote_currency': quote_currency,
            'annual_eps_basis': 'ordinary', 'reviewed_at': today.isoformat(), 'source_url': quote_source_url, 'method': METHOD,
            'evidence': f'Security type stock with the non-US ordinary ISIN {isin}; depositary receipts carry separate ISINs.'}
