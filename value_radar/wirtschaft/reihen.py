"""Wirtschaftsreihen für die Branchentreiber abrufen und prüfen (P38, Stufe 1).

Schreibt ``daten/cf_wirtschaft_reihen.json``. Reiner Kontext: ``scoreContribution: 0``.
Jede Reihe trägt Quelle, Quell-URL, sha256 der Antwort, Abrufzeit, Takt, Einheit und Status.
Eine Reihe, die nicht abrufbar, nicht eindeutig oder zu alt ist, bleibt offen und nennt den Grund.
Doku: value_radar/WIRTSCHAFT_TREIBER.md, Abschnitt „Wirtschaftsreihen“.
"""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from xml.etree.ElementTree import ParseError, iterparse

SCHEMA = 1
METHODE = 'wirtschaftsreihen_v1'
AB_MONAT = '2015-01'
# Höchstalter der letzten Periode, gerechnet ab dem Ende der Periode (Monatsende bzw. 31.12.).
MAX_ALTER_TAGE = {'monatlich': 75, 'jaehrlich': 450}
# Mindestlänge gegen abgeschnittene Antworten; die Messung je Firma prüft ihre eigene Länge.
MIN_PUNKTE = {'monatlich': 36, 'jaehrlich': 5}
SEC_ABRUF_MAX_TAGE = 45
TIMEOUT_S = 60
USER_AGENT = 'ValueApp-Wirtschaftsreihen/1'

EUROSTAT = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/'
EZB = 'https://data-api.ecb.europa.eu/service/data/'
WELTBANK = ('https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/'
            'related/CMO-Historical-Data-Monthly.xlsx')
# US-Reihen (seit 18.12.2026, Entscheidung des Nutzers „US-Zwilling je Treiber“): FRED war aus GitHub Actions nicht
# erreichbar. Stattdessen die amtlichen Primärquellen: Federal Reserve G.17 (Industrieproduktion) und US-Finanzministerium
# (Renditekurve). Beide sind Werke der US-Bundesregierung.
FED_G17 = 'https://www.federalreserve.gov/releases/g17/Current/ipdisk/ip_sa.txt'
TREASURY = ('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/'
            'all/all?type=daily_treasury_yield_curve&field_tdr_date_value=all&page&_format=csv')
# Zweite Stufe (18.12.2026): BLS (Verbraucherpreise), University of Michigan (Verbraucherstimmung), Census
# (Einzelhandel) und Federal Reserve H.8 (Unternehmenskredite). BLS, Census und Fed sind Werke der US-Bundesregierung.
# BLS-API v1 ohne Schlüssel: höchstens 10 Jahre je Abfrage und 25 Abfragen am Tag je Adresse; wir brauchen 4.
BLS = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
BLS_JAHRE_JE_ABFRAGE = 10
UMICH = 'https://www.sca.isr.umich.edu/files/tbmics.csv'
CENSUS_MRTS = 'https://www.census.gov/retail/mrts/www/mrtssales92-present.xlsx'
FED_H8 = 'https://www.federalreserve.gov/datadownload/Output.aspx?rel=H8&filetype=zip'
H8_MAX_BYTES = 400_000_000  # Schutz gegen eine aufgeblähte ZIP-Datei; gemessen 18.12.2026: 79 MB entpackt
# Japan-Reihen (erste Stufe 18.12.2026, Entscheidung des Nutzers „Ohne Schlüssel“): OECD (Industrieproduktion,
# Einzelhandel), Finanzministerium Japan (Renditen), Cabinet Office ESRI (Verbrauchervertrauen). e-Stat (Branchen-
# produktion) braucht einen App-Schlüssel und METI lehnt automatische Abrufe ab (HTTP 403); beides bleibt offen.
OECD_STES = 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_INDSERV,/'
OECD_ACCEPT = 'application/vnd.sdmx.data+csv'
MOF_JGB = ('https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv',
           'https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv')
ESRI_VERTRAUEN = 'https://www.esri.cao.go.jp/en/stat/shouhi/shouhi2.xlsx'
MONATE_EN = {m: i for i, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
                                          'September', 'October', 'November', 'December'], start=1)}

_IP = {'indic_bt': 'PRD', 's_adj': 'SCA', 'unit': 'I21', 'geo': 'EU27_2020'}
INDEX = (10.0, 400.0)
PREIS = (0.01, 1_000_000.0)

# Eine Reihe je Treiber aus value_radar/wirtschaft/branchen_treiber.json.
REIHEN: list[dict] = [
    *[{'id': tid, 'treiber': tid, 'quelle': 'eurostat', 'name': name, 'takt': 'monatlich',
       'einheit': 'Index 2021=100, saison- und kalenderbereinigt', 'bereich': INDEX,
       'datensatz': 'sts_inpr_m', 'filter': {**_IP, 'nace_r2': nace}}
      for tid, name, nace in [
          ('ip_eu', 'Industrieproduktion EU (B-D)', 'B-D'),
          ('ip_eu_elektronik', 'Produktion Elektronik EU (C26)', 'C26'),
          ('ip_eu_kfz', 'Produktion Kraftfahrzeuge EU (C29)', 'C29'),
          ('ip_eu_chemie', 'Produktion Chemie EU (C20)', 'C20'),
          ('ip_eu_maschinen', 'Produktion Maschinenbau EU (C28)', 'C28'),
          ('ip_eu_luftfahrt', 'Produktion Luft- und Raumfahrzeuge EU (C303)', 'C303')]],
    {'id': 'bau_eu', 'treiber': 'bau_eu', 'quelle': 'eurostat', 'name': 'Bauproduktion EU (F)',
     'takt': 'monatlich', 'einheit': 'Index 2021=100, saison- und kalenderbereinigt', 'bereich': INDEX,
     'datensatz': 'sts_copr_m', 'filter': {**_IP, 'nace_r2': 'F'},
     # Eurostat veröffentlicht den EU-Wert der Bauproduktion erst etwa 75 bis 80 Tage nach Monatsende
     # (gemessen 17.12.2026: letzter Wert 2026-09, 78 Tage). Entscheidung des Nutzers: eigene Grenze 110 Tage.
     'max_alter_tage': 110},
    {'id': 'einzelhandel_eu', 'treiber': 'einzelhandel_eu', 'quelle': 'eurostat',
     'name': 'Einzelhandelsumsatz EU, real (G47)', 'takt': 'monatlich',
     'einheit': 'Index 2021=100, saison- und kalenderbereinigt', 'bereich': INDEX,
     'datensatz': 'sts_trtu_m', 'filter': {**_IP, 'indic_bt': 'VOL_SLS', 'nace_r2': 'G47'}},
    {'id': 'vertrauen_eu', 'treiber': 'vertrauen_eu', 'quelle': 'eurostat', 'name': 'Verbrauchervertrauen EU',
     'takt': 'monatlich', 'einheit': 'Saldo in Prozentpunkten, saisonbereinigt', 'bereich': (-80.0, 30.0),
     'datensatz': 'ei_bsco_m', 'filter': {'indic': 'BS-CSMCI', 's_adj': 'SA', 'unit': 'BAL', 'geo': 'EU27_2020'}},
    {'id': 'inflation_eu', 'treiber': 'inflation_eu', 'quelle': 'eurostat', 'name': 'Inflation HVPI EU',
     'takt': 'monatlich', 'einheit': 'Veränderung zum Vorjahresmonat in %', 'bereich': (-5.0, 30.0),
     'datensatz': 'prc_hicp_minr', 'filter': {'unit': 'RCH_A', 'coicop18': 'TOTAL', 'geo': 'EU'}},
    {'id': 'zins_10j', 'treiber': 'zins_10j', 'quelle': 'ezb', 'name': 'Rendite 10 Jahre Euroraum (AAA)',
     'takt': 'monatlich', 'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 15.0),
     'schluessel': 'YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y', 'ezb_einheit': 'PCPA', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zins_2j', 'treiber': None, 'quelle': 'ezb', 'name': 'Rendite 2 Jahre Euroraum (AAA), Baustein der Zinskurve',
     'takt': 'monatlich', 'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 15.0),
     'schluessel': 'YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y', 'ezb_einheit': 'PCPA', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zinskurve', 'treiber': 'zinskurve', 'quelle': 'abgeleitet', 'name': 'Zinskurve Euroraum 10 J minus 2 J',
     'takt': 'monatlich', 'einheit': 'Prozentpunkte', 'bereich': (-5.0, 6.0),
     'differenz': ('zins_10j', 'zins_2j')},
    {'id': 'kredit_unternehmen', 'treiber': 'kredit_unternehmen', 'quelle': 'ezb',
     'name': 'Kredite an Unternehmen Euroraum, Wachstum', 'takt': 'monatlich',
     'einheit': 'Veränderung zum Vorjahr in % (bereinigt um Umgliederungen)', 'bereich': (-15.0, 30.0),
     'schluessel': 'BSI/M.U2.Y.U.A20.A.I.U2.2240.Z01.A', 'ezb_einheit': 'PCCH'},
    {'id': 'usd_eur', 'treiber': 'usd_eur', 'quelle': 'ezb', 'name': 'US-Dollar je Euro, Monatsdurchschnitt',
     'takt': 'monatlich', 'einheit': 'USD je EUR', 'bereich': (0.5, 2.5),
     'schluessel': 'EXR/M.USD.EUR.SP00.A', 'ezb_einheit': 'USD'},
    *[{'id': tid, 'treiber': tid, 'quelle': 'weltbank', 'name': name, 'takt': 'monatlich',
       'einheit': f'USD {einheit}, Monatsdurchschnitt, nominal', 'bereich': PREIS,
       'blatt': 'Monthly Prices', 'spalte': spalte, 'wb_einheit': f'($/{einheit})'}
      for tid, name, spalte, einheit in [
          ('oel', 'Ölpreis Brent', 'Crude oil, Brent', 'bbl'),
          ('erdgas_eu', 'Erdgaspreis Europa', 'Natural gas, Europe', 'mmbtu'),
          ('kupfer', 'Kupferpreis', 'Copper', 'mt'),
          ('aluminium', 'Aluminiumpreis', 'Aluminum', 'mt'),
          ('eisenerz', 'Eisenerzpreis', 'Iron ore, cfr spot', 'dmtu'),
          ('gold', 'Goldpreis', 'Gold', 'troy oz')]],
    {'id': 'agrar', 'treiber': 'agrar', 'quelle': 'weltbank', 'name': 'Getreidepreisindex (Weltbank)',
     'takt': 'monatlich', 'einheit': 'Index 2010=100, nominal USD', 'bereich': INDEX,
     'blatt': 'Monthly Indices', 'spalte': 'Grains'},
    {'id': 'duenger', 'treiber': 'duenger', 'quelle': 'weltbank', 'name': 'Düngerpreisindex (Weltbank)',
     'takt': 'monatlich', 'einheit': 'Index 2010=100, nominal USD', 'bereich': INDEX,
     'blatt': 'Monthly Indices', 'spalte': 'Fertilizers **'},
    {'id': 'zellstoff', 'treiber': 'zellstoff', 'quelle': 'keine', 'name': 'Holz/Zellstoff',
     'takt': 'monatlich', 'einheit': None,
     'offen': 'Pink Sheet enthält keinen Zellstoffpreis; der Holzindex (Stämme, Schnittholz) ist kein '
              'gleichwertiger Ersatz'},
    {'id': 'ki_capex', 'treiber': 'ki_capex', 'quelle': 'sec', 'name': 'Investitionen der Cloud-Anbieter',
     'takt': 'jaehrlich', 'einheit': 'Mrd. USD je Kalenderjahr des Geschäftsjahresendes', 'bereich': (10.0, 5000.0)},
    # US-Zwillinge europäischer Treiber; gelten nur für Titel mit Land US (treiber_messung.US_ZWILLING).
    *[{'id': rid, 'treiber': None, 'us_zwilling_fuer': eu, 'quelle': 'fed', 'name': name, 'takt': 'monatlich',
       'einheit': 'Index 2017=100, saisonbereinigt', 'bereich': INDEX, 'fed_code': code, 'fed_label': label}
      for rid, eu, name, code, label in [
          ('ip_us', 'ip_eu', 'Industrieproduktion USA (B50001)', 'B50001', 'Total index'),
          ('ip_us_elektronik', 'ip_eu_elektronik', 'Produktion Computer und Elektronik USA (G334)', 'G334',
           'Computer and electronic product'),
          ('ip_us_kfz', 'ip_eu_kfz', 'Produktion Kraftfahrzeuge und Teile USA (G3361T3)', 'G3361T3',
           'Motor vehicles and parts'),
          ('ip_us_chemie', 'ip_eu_chemie', 'Produktion Chemie USA (G325)', 'G325', 'Chemical'),
          ('ip_us_maschinen', 'ip_eu_maschinen', 'Produktion Maschinenbau USA (G333)', 'G333', 'Machinery'),
          ('ip_us_luftfahrt', 'ip_eu_luftfahrt', 'Produktion Luft- und Raumfahrt und übrige Fahrzeuge USA (G3364T9)',
           'G3364T9', 'Aerospace and miscellaneous transportation eq.')]],
    {'id': 'zins_10j_us', 'treiber': None, 'us_zwilling_fuer': 'zins_10j', 'quelle': 'treasury',
     'name': 'Rendite 10 Jahre US-Staatsanleihen (Treasury Par Yield)', 'takt': 'monatlich',
     'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 20.0),
     'spalte': '10 Yr', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zins_2j_us', 'treiber': None, 'quelle': 'treasury',
     'name': 'Rendite 2 Jahre US-Staatsanleihen (Treasury Par Yield), Baustein der Zinskurve', 'takt': 'monatlich',
     'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 20.0),
     'spalte': '2 Yr', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zinskurve_us', 'treiber': None, 'us_zwilling_fuer': 'zinskurve', 'quelle': 'abgeleitet',
     'name': 'Zinskurve USA 10 J minus 2 J', 'takt': 'monatlich', 'einheit': 'Prozentpunkte',
     'bereich': (-10.0, 10.0), 'differenz': ('zins_10j_us', 'zins_2j_us')},
    # Zweite Stufe der US-Zwillinge (18.12.2026, Entscheidung des Nutzers: Einzelhandel real über CPI, Bau über den
    # Fed-Index Baumaterial). Bausteine tragen treiber None und keinen us_zwilling_fuer; sie werden nicht gemessen.
    {'id': 'bau_us', 'treiber': None, 'us_zwilling_fuer': 'bau_eu', 'quelle': 'fed',
     'name': 'Produktion Baumaterial USA (B54100), Näherung für die Bauleistung', 'takt': 'monatlich',
     'einheit': 'Index 2017=100, saisonbereinigt', 'bereich': INDEX, 'fed_code': 'B54100',
     'fed_label': 'Construction supplies',
     'hinweis': 'Baumaterial statt Bauleistung: misst die Produktion von Baustoffen, nicht den Bau selbst'},
    {'id': 'erdgas_us', 'treiber': None, 'us_zwilling_fuer': 'erdgas_eu', 'quelle': 'weltbank',
     'name': 'Erdgaspreis USA (Henry Hub)', 'takt': 'monatlich', 'einheit': 'USD mmbtu, Monatsdurchschnitt, nominal',
     'bereich': PREIS, 'blatt': 'Monthly Prices', 'spalte': 'Natural gas, US', 'wb_einheit': '($/mmbtu)'},
    {'id': 'vertrauen_us', 'treiber': None, 'us_zwilling_fuer': 'vertrauen_eu', 'quelle': 'umich',
     'name': 'Verbraucherstimmung USA (University of Michigan, ICS)', 'takt': 'monatlich',
     'einheit': 'Index 1966=100, nicht saisonbereinigt', 'bereich': (20.0, 150.0), 'spalte': 'ICS_ALL'},
    {'id': 'cpi_us', 'treiber': None, 'quelle': 'bls', 'ab': '2014-01',
     'name': 'Verbraucherpreisindex USA (CPI-U), nicht saisonbereinigt, Baustein der Inflation', 'takt': 'monatlich',
     'einheit': 'Index 1982-84=100', 'bereich': (100.0, 1000.0), 'bls_reihe': 'CUUR0000SA0'},
    {'id': 'cpi_us_sa', 'treiber': None, 'quelle': 'bls', 'ab': '2014-01',
     'name': 'Verbraucherpreisindex USA (CPI-U), saisonbereinigt, Baustein des realen Einzelhandels',
     'takt': 'monatlich', 'einheit': 'Index 1982-84=100', 'bereich': (100.0, 1000.0), 'bls_reihe': 'CUSR0000SA0'},
    # Inflation und Einzelhandel: abgerufen, aber noch kein Zwilling (Entscheidung des Nutzers 18.12.2026). Der CPI für
    # Oktober 2025 wurde nie erhoben; die Lücke kürzt die gemeinsame Firmenmessung unter 56 Monate. Wieder prüfen,
    # sobald das Monatsarchiv länger ist (etwa Februar 2027).
    {'id': 'inflation_us', 'treiber': None, 'zwilling_spaeter_fuer': 'inflation_eu', 'quelle': 'abgeleitet',
     'name': 'Inflation USA (CPI-U)', 'takt': 'monatlich', 'einheit': 'Veränderung zum Vorjahresmonat in %',
     'bereich': (-5.0, 30.0), 'vorjahr': 'cpi_us'},
    {'id': 'einzelhandel_us_nominal', 'treiber': None, 'quelle': 'census',
     'name': 'Einzelhandelsumsatz USA ohne Kfz, nominal, Baustein', 'takt': 'monatlich',
     'einheit': 'Mio. USD, saisonbereinigt', 'bereich': (50_000.0, 5_000_000.0),
     'zeile': 'Retail sales, total (excl. motor vehicle and parts dealers)'},
    {'id': 'einzelhandel_us', 'treiber': None, 'zwilling_spaeter_fuer': 'einzelhandel_eu', 'quelle': 'abgeleitet',
     'name': 'Einzelhandelsumsatz USA ohne Kfz, real (mit CPI-U bereinigt)', 'takt': 'monatlich',
     'einheit': 'Mio. USD zu Preisen 1982-84, saisonbereinigt', 'bereich': (10_000.0, 5_000_000.0),
     'quotient': ('einzelhandel_us_nominal', 'cpi_us_sa')},
    {'id': 'kredit_us_rate', 'treiber': None, 'quelle': 'fed_h8', 'ab': '2014-01',
     'name': 'Kredite an Unternehmen USA (C&I), Monatsrate annualisiert, bruchbereinigt, Baustein', 'takt': 'monatlich',
     'einheit': 'Prozent p. a.', 'bereich': (-200.0, 200.0), 'h8_reihe': 'B1023NCBCMG',
     'h8_label': 'Commercial and industrial loans, all commercial banks, seasonally adjusted, annual growth rate '
                 '(break adjusted)'},
    {'id': 'kredit_us', 'treiber': None, 'us_zwilling_fuer': 'kredit_unternehmen', 'quelle': 'abgeleitet',
     'name': 'Kredite an Unternehmen USA (C&I), Wachstum', 'takt': 'monatlich',
     'einheit': 'Prozent p. a., Mittel der annualisierten Monatsraten der letzten 12 Monate (bruchbereinigt)',
     'bereich': (-30.0, 50.0), 'mittel12': 'kredit_us_rate'},
    # Japan-Zwillinge europäischer Treiber (erste Stufe 18.12.2026); gelten nur für Titel mit Land JP
    # (treiber_messung.ZWILLING). Bau, Branchenproduktion, Kredite und Inflation bleiben für Japan offen.
    *[{'id': rid, 'treiber': None, 'jp_zwilling_fuer': eu, 'quelle': 'oecd', 'name': name, 'takt': 'monatlich',
       'einheit': 'Index 2015=100, saisonbereinigt', 'bereich': INDEX, 'oecd_schluessel': schl, 'oecd_basis': '2015',
       **({'max_alter_tage': alter} if alter else {})}
      for rid, eu, name, schl, alter in [
          ('ip_jp', 'ip_eu', 'Industrieproduktion Japan (B-D, OECD)', 'JPN.M.PRVM.IX.BTE.Y._Z._Z.N', None),
          # Die OECD übernimmt den Einzelhandel später als die Industrieproduktion (gemessen 18.12.2026: letzter Wert
          # 2026-09, 79 Tage). Entscheidung des Nutzers: eigene Grenze 110 Tage wie bei der EU-Bauproduktion.
          ('einzelhandel_jp', 'einzelhandel_eu', 'Einzelhandelsumsatz Japan, real (G47, OECD)',
           'JPN.M.TOVM.IX.G47.Y._Z._Z.N', 110)]],
    {'id': 'zins_10j_jp', 'treiber': None, 'jp_zwilling_fuer': 'zins_10j', 'quelle': 'mof',
     'name': 'Rendite 10 Jahre japanische Staatsanleihen (Finanzministerium Japan)', 'takt': 'monatlich',
     'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 15.0),
     'spalte': '10Y', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zins_2j_jp', 'treiber': None, 'quelle': 'mof',
     'name': 'Rendite 2 Jahre japanische Staatsanleihen, Baustein der Zinskurve', 'takt': 'monatlich',
     'einheit': 'Prozent p. a., Wert am letzten Handelstag des Monats', 'bereich': (-3.0, 15.0),
     'spalte': '2Y', 'aggregation': 'monatsletzter_wert'},
    {'id': 'zinskurve_jp', 'treiber': None, 'jp_zwilling_fuer': 'zinskurve', 'quelle': 'abgeleitet',
     'name': 'Zinskurve Japan 10 J minus 2 J', 'takt': 'monatlich', 'einheit': 'Prozentpunkte',
     'bereich': (-5.0, 6.0), 'differenz': ('zins_10j_jp', 'zins_2j_jp')},
    {'id': 'vertrauen_jp', 'treiber': None, 'jp_zwilling_fuer': 'vertrauen_eu', 'quelle': 'esri',
     'name': 'Verbrauchervertrauen Japan (Cabinet Office, Consumer Confidence Index)', 'takt': 'monatlich',
     'einheit': 'Indexpunkte (0 bis 100), Haushalte ab zwei Personen, saisonbereinigt', 'bereich': (10.0, 70.0),
     'spalte': 'Consumer Confidence Index',
     'hinweis': 'Erhebungsart seit Oktober 2018 Post und online; die Quelle weist auf einen möglichen Bruch hin'},
    {'id': 'erdgas_jp', 'treiber': None, 'jp_zwilling_fuer': 'erdgas_eu', 'quelle': 'weltbank',
     'name': 'Flüssiggaspreis Japan (LNG, Weltbank)', 'takt': 'monatlich',
     'einheit': 'USD mmbtu, Monatsdurchschnitt, nominal', 'bereich': PREIS, 'blatt': 'Monthly Prices',
     'spalte': 'Liquefied natural gas, Japan', 'wb_einheit': '($/mmbtu)'},
]

# Cloud-Anbieter für ki_capex, gebunden an Notierung und ISIN (Grundsatz 3).
KI_CAPEX_FIRMEN = {
    'NASDAQ:MSFT': 'US5949181045',
    'NASDAQ:GOOGL': 'US02079K3059',
    'NASDAQ:AMZN': 'US0231351067',
    'NASDAQ:META': 'US30303M1027',
    'NYSE:ORCL': 'US68389X1054',
}


class Offen(Exception):
    """Die Reihe bleibt offen; die Nachricht ist der Grund, den die App zeigt."""


def _utc(now: dt.datetime | None = None) -> dt.datetime:
    return now or dt.datetime.now(dt.timezone.utc)


def periodenende(periode: str, takt: str) -> dt.date:
    if takt == 'jaehrlich':
        return dt.date(int(periode), 12, 31)
    j, m = (int(x) for x in periode.split('-'))
    return dt.date(j, m, calendar.monthrange(j, m)[1])


def holen(url: str, daten: bytes | None = None) -> bytes:
    """GET, oder POST mit JSON-Körper, wenn daten gesetzt ist (BLS-API: Zeitraum nur per POST)."""
    kopf = {'User-Agent': USER_AGENT, **({'Content-Type': 'application/json'} if daten is not None else {}),
            **({'Accept': OECD_ACCEPT} if url.startswith(OECD_STES) else {})}
    req = urllib.request.Request(url, data=daten, headers=kopf)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return resp.read()


def _zahl(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def eurostat_url(r: dict) -> str:
    q = dict(r['filter'])
    q['sinceTimePeriod'] = AB_MONAT
    return EUROSTAT + r['datensatz'] + '?' + urllib.parse.urlencode(q)


def eurostat_lesen(roh: bytes, r: dict) -> list[list]:
    try:
        d = json.loads(roh)
    except ValueError as e:
        raise Offen('Eurostat-Antwort ist kein JSON') from e
    ids, groesse = d.get('id') or [], d.get('size') or []
    if 'time' not in ids or len(ids) != len(groesse):
        raise Offen('Eurostat-Antwort ohne erwartete Dimensionen')
    for dim, soll in {**r['filter'], 'freq': 'M'}.items():
        kat = list(((d.get('dimension') or {}).get(dim) or {}).get('category', {}).get('index', {}) or {})
        if kat != [soll]:
            raise Offen(f'Eurostat-Dimension {dim} nicht eindeutig {soll}: {kat[:3]}')
    zeit = d['dimension']['time']['category']['index']
    if any(g != 1 for i, g in zip(ids, groesse) if i != 'time'):
        raise Offen('Eurostat-Antwort enthält mehr als eine Reihe')
    werte = d.get('value') or {}
    punkte = []
    for periode, pos in sorted(zeit.items(), key=lambda kv: kv[1]):
        if not re.fullmatch(r'\d{4}-\d{2}', periode):
            raise Offen(f'Eurostat-Periode unerwartet: {periode}')
        v = werte.get(str(pos)) if isinstance(werte, dict) else (werte[pos] if pos < len(werte) else None)
        f = _zahl(v)
        if f is not None:
            punkte.append([periode, f])
    return punkte


def ezb_url(r: dict) -> str:
    return EZB + r['schluessel'] + '?' + urllib.parse.urlencode({'format': 'csvdata', 'startPeriod': AB_MONAT})


def _monatsletzte(tage: list[tuple[str, float]], heute: dt.date) -> list[list]:
    """Letzter Wert je Kalendermonat; der laufende Monat ist noch nicht abgeschlossen und fällt weg."""
    laufend = heute.strftime('%Y-%m')
    je_monat: dict[str, tuple[str, float]] = {}
    for tag, v in sorted(tage):
        if tag[:7] < laufend:
            je_monat[tag[:7]] = (tag, v)
    return [[m, je_monat[m][1]] for m in sorted(je_monat)]


def ezb_lesen(roh: bytes, r: dict, heute: dt.date) -> list[list]:
    try:
        zeilen = list(csv.DictReader(io.StringIO(roh.decode('utf-8'))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise Offen('EZB-Antwort ist kein lesbares CSV') from e
    if not zeilen:
        raise Offen('EZB-Antwort ohne Werte')
    schluessel = r['schluessel'].replace('/', '.')
    werte: list[tuple[str, float]] = []
    for z in zeilen:
        if z.get('KEY') != schluessel:
            raise Offen(f'EZB-Schlüssel weicht ab: {z.get("KEY")}')
        if z.get('UNIT') != r['ezb_einheit']:
            raise Offen(f'EZB-Einheit {z.get("UNIT")} statt {r["ezb_einheit"]}')
        f = _zahl(z.get('OBS_VALUE'))
        if f is not None:
            werte.append((z.get('TIME_PERIOD') or '', f))
    if r.get('aggregation') == 'monatsletzter_wert':
        if not all(re.fullmatch(r'\d{4}-\d{2}-\d{2}', t) for t, _ in werte):
            raise Offen('EZB-Tagesreihe mit unerwartetem Datum')
        return _monatsletzte(werte, heute)
    if not all(re.fullmatch(r'\d{4}-\d{2}', t) for t, _ in werte):
        raise Offen('EZB-Monatsreihe mit unerwarteter Periode')
    if len({t for t, _ in werte}) != len(werte):
        raise Offen('EZB-Monatsreihe mit doppelter Periode')
    return [[t, v] for t, v in sorted(werte)]


def fed_lesen(roh: bytes, r: dict) -> list[list]:
    """Federal Reserve G.17, Datei ip_sa.txt: Kennzeile „"CODE: Bezeichnung"“, dann Zeilen „"CODE" JAHR 12 Werte“."""
    try:
        text = roh.decode('utf-8')
    except UnicodeDecodeError as e:
        raise Offen('G.17-Datei ist kein lesbarer Text') from e
    code = r['fed_code']
    kopf = [z for z in text.splitlines() if z.startswith(f'"{code}:')]
    if len(kopf) != 1:
        raise Offen(f'G.17-Reihe {code} nicht eindeutig ({len(kopf)} Kennzeilen)')
    if not kopf[0][len(code) + 3:].strip().strip('"').startswith(r['fed_label']):
        raise Offen(f'G.17-Bezeichnung für {code} weicht ab')
    werte: dict[str, float] = {}
    for z in text.splitlines():
        if not z.startswith(f'"{code}" '):
            continue
        teile = z.split()
        if len(teile) < 3 or not re.fullmatch(r'\d{4}', teile[1]) or len(teile) > 14:
            raise Offen(f'G.17-Zeile für {code} unerwartet')
        for i, v in enumerate(teile[2:], start=1):
            f = _zahl(v)
            if f is None:
                raise Offen(f'G.17-Wert für {code} keine Zahl')
            monat = f'{teile[1]}-{i:02d}'
            if monat in werte:
                raise Offen(f'G.17-Reihe {code} mit doppelter Periode')
            if monat >= AB_MONAT:
                werte[monat] = f
    if not werte:
        raise Offen(f'G.17-Reihe {code} ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


def treasury_lesen(roh: bytes, r: dict, heute: dt.date) -> list[list]:
    """US-Finanzministerium, tägliche Par-Yield-Kurve: Spalte nach Name, Datum MM/DD/YYYY; letzter Wert je Monat."""
    try:
        zeilen = list(csv.reader(io.StringIO(roh.decode('utf-8-sig'))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise Offen('Treasury-Antwort ist kein lesbares CSV') from e
    if not zeilen or zeilen[0][:1] != ['Date'] or zeilen[0].count(r['spalte']) != 1:
        raise Offen(f'Treasury-Kopf ohne eindeutige Spalte {r["spalte"]}')
    i = zeilen[0].index(r['spalte'])
    werte = []
    for z in zeilen[1:]:
        m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', z[0] if z else '')
        if not m:
            raise Offen('Treasury-Datum unerwartet')
        f = _zahl(z[i]) if i < len(z) and z[i] != '' else None
        tag = f'{m[3]}-{m[1]}-{m[2]}'
        if f is not None and tag[:7] >= AB_MONAT:
            werte.append((tag, f))
    if len({t for t, _ in werte}) != len(werte):
        raise Offen('Treasury-Reihe mit doppeltem Datum')
    return _monatsletzte(werte, heute)


def bls_zeitraeume(r: dict, heute: dt.date) -> list[tuple[int, int]]:
    """Eine Abfrage je 10 Jahre (Grenze der BLS-API v1 ohne Schlüssel), ab dem Startjahr des Bausteins."""
    von = int(r.get('ab', AB_MONAT)[:4])
    aus = []
    while von <= heute.year:
        bis = min(von + BLS_JAHRE_JE_ABFRAGE - 1, heute.year)
        aus.append((von, bis))
        von = bis + 1
    return aus


def bls_koerper(r: dict, von: int, bis: int) -> bytes:
    """JSON-Körper für POST. Eigener Fehler bis 18.12.2026: Zeitraum als GET-Parameter übergeben; die API übergeht
    ihn dort und liefert die letzten 3 Jahre, beide Abfragen waren gleich („doppelte Periode“)."""
    return json.dumps({'seriesid': [r['bls_reihe']], 'startyear': str(von), 'endyear': str(bis)}).encode()


def bls_lesen(antworten: list[bytes], r: dict, zeitraeume: list[tuple[int, int]] | None = None) -> list[list]:
    """BLS-API v1: je Antwort genau die erwartete Reihe; nur Monate M01 bis M12 (M13 ist der Jahresdurchschnitt).
    Jedes Jahr muss im angefragten Zeitraum liegen, sonst wurde der Zeitraum nicht beachtet."""
    werte: dict[str, float] = {}
    for i, roh in enumerate(antworten):
        try:
            d = json.loads(roh)
        except ValueError as e:
            raise Offen('BLS-Antwort ist kein JSON') from e
        if d.get('status') != 'REQUEST_SUCCEEDED':
            raise Offen('BLS-Abfrage nicht ausgeführt: ' + '; '.join(map(str, d.get('message') or []))[:160])
        serien = ((d.get('Results') or {}).get('series')) or []
        if len(serien) != 1 or serien[0].get('seriesID') != r['bls_reihe']:
            raise Offen(f'BLS-Antwort ohne eindeutige Reihe {r["bls_reihe"]}')
        for x in serien[0].get('data') or []:
            m = re.fullmatch(r'M(\d{2})', str(x.get('period') or ''))
            if not m or m[1] == '13' or not re.fullmatch(r'\d{4}', str(x.get('year') or '')):
                continue
            if zeitraeume and not zeitraeume[i][0] <= int(x['year']) <= zeitraeume[i][1]:
                raise Offen(f'BLS-Antwort außerhalb des angefragten Zeitraums {zeitraeume[i][0]}–{zeitraeume[i][1]}')
            f = _zahl(x.get('value'))
            if f is None:
                continue  # z. B. „-“ für einen nicht erhobenen Monat; die Lücke bleibt sichtbar
            monat = f'{x["year"]}-{m[1]}'
            if monat in werte:
                raise Offen(f'BLS-Reihe {r["bls_reihe"]} mit doppelter Periode')
            werte[monat] = f
    if not werte:
        raise Offen(f'BLS-Reihe {r["bls_reihe"]} ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


def umich_lesen(roh: bytes, r: dict, heute: dt.date) -> list[list]:
    """University of Michigan, Datei tbmics.csv: Spalten Month (englischer Name), YYYY und die Indexspalte.
    Der laufende Monat ist ein vorläufiger Wert (Mitte des Monats) und fällt weg. Eigener Fehler bis 18.12.2026: Er
    wurde übernommen, die Prüfung verwarf die ganze Reihe („Letzte Periode liegt in der Zukunft“)."""
    try:
        zeilen = list(csv.reader(io.StringIO(roh.decode('utf-8-sig'))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise Offen('UMich-Datei ist kein lesbares CSV') from e
    if not zeilen or [c.strip() for c in zeilen[0]] != ['Month', 'YYYY', r['spalte']]:
        raise Offen(f'UMich-Kopf weicht ab (erwartet Month, YYYY, {r["spalte"]})')
    werte: dict[str, float] = {}
    for z in zeilen[1:]:
        if not z or not ''.join(z).strip():
            continue
        if len(z) != 3 or z[0].strip() not in MONATE_EN or not re.fullmatch(r'\d{4}', z[1].strip()):
            raise Offen('UMich-Zeile unerwartet')
        f = _zahl(z[2])
        monat = f'{z[1].strip()}-{MONATE_EN[z[0].strip()]:02d}'
        if monat in werte:
            raise Offen('UMich-Reihe mit doppelter Periode')
        if f is not None and r.get('ab', AB_MONAT) <= monat < heute.strftime('%Y-%m'):
            werte[monat] = f
    if not werte:
        raise Offen('UMich-Reihe ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


_MON_ABK = {'Jan': 1, 'Feb': 2, 'Mar': 3, 'Apr': 4, 'May': 5, 'Jun': 6, 'Jul': 7, 'Aug': 8, 'Sep': 9, 'Oct': 10,
            'Nov': 11, 'Dec': 12}


def census_mrts_lesen(roh: bytes, r: dict) -> list[list]:
    """Census, mrtssales92-present.xlsx: ein Blatt je Jahr; die Zeile wird im Abschnitt ADJUSTED über ihren Namen
    gefunden, die Monate über die Kopfzeile („Jan. 2026“, vorläufige Werte mit „(p)“)."""
    try:
        import openpyxl
    except ImportError as e:
        raise Offen('openpyxl fehlt') from e
    try:
        wb = openpyxl.load_workbook(io.BytesIO(roh), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - jede Lesestörung hält die Reihe offen
        raise Offen('Census-Datei nicht lesbar') from e
    ab = r.get('ab', AB_MONAT)
    werte: dict[str, float] = {}
    for blatt in wb.sheetnames:
        if not re.fullmatch(r'\d{4}', blatt) or blatt < ab[:4]:
            continue
        zeilen = list(wb[blatt].iter_rows(values_only=True))
        spalten: dict[int, str] = {}
        for z in zeilen[:8]:
            for j, c in enumerate(z):
                m = re.fullmatch(r'([A-Z][a-z]{2})\.? (\d{4})(\(p\))?', str(c or '').strip())
                if m and m[1] in _MON_ABK:
                    if m[2] != blatt:
                        raise Offen(f'Census-Blatt {blatt} mit Monat aus {m[2]}')
                    spalten[j] = f'{m[2]}-{_MON_ABK[m[1]]:02d}'
            if spalten:
                break
        if not spalten:
            raise Offen(f'Census-Blatt {blatt} ohne Monatskopf')
        start = [i for i, z in enumerate(zeilen) if len(z) > 1 and str(z[1] or '').strip().startswith('ADJUSTED')]
        if len(start) != 1:
            raise Offen(f'Census-Blatt {blatt}: Abschnitt ADJUSTED nicht eindeutig')
        treffer = [z for z in zeilen[start[0]:] if len(z) > 1 and str(z[1] or '').strip() == r['zeile']]
        if len(treffer) != 1:
            raise Offen(f'Census-Blatt {blatt}: Zeile „{r["zeile"]}“ nicht eindeutig ({len(treffer)} Treffer)')
        for j, monat in spalten.items():
            f = _zahl(treffer[0][j]) if j < len(treffer[0]) else None
            if f is None:
                continue
            if monat in werte:
                raise Offen('Census-Reihe mit doppelter Periode')
            werte[monat] = f
    if not werte:
        raise Offen('Census-Reihe ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


def fed_h8_lesen(roh: bytes, r: dict) -> list[list]:
    """Federal Reserve H.8, ZIP mit H8_data.xml: Reihe über SERIES_NAME, bestätigt über die Kurzbeschreibung."""
    try:
        z = zipfile.ZipFile(io.BytesIO(roh))
        info = z.getinfo('H8_data.xml')
    except (zipfile.BadZipFile, KeyError) as e:
        raise Offen('H.8-Datei ohne H8_data.xml') from e
    if info.file_size > H8_MAX_BYTES:
        raise Offen('H8_data.xml größer als erwartet')
    code, ab = r['h8_reihe'], r.get('ab', AB_MONAT)
    gefunden, beschreibung, werte = 0, None, {}
    try:
        with z.open(info) as f:
            for _, el in iterparse(f, events=('end',)):
                tag = el.tag.rsplit('}', 1)[-1]
                if tag != 'Series':
                    continue
                if el.attrib.get('SERIES_NAME') == code:
                    gefunden += 1
                    if gefunden > 1:
                        raise Offen(f'H.8-Reihe {code} nicht eindeutig (mehrere Treffer)')
                    if el.attrib.get('FREQ') != '129' or el.attrib.get('SA') != 'SA':
                        raise Offen(f'H.8-Reihe {code} nicht monatlich und saisonbereinigt')
                    for a in el.iter():
                        if a.tag.endswith('AnnotationText') and beschreibung is None:
                            beschreibung = (a.text or '').strip()
                        if a.tag.rsplit('}', 1)[-1] == 'Obs':
                            t = a.attrib.get('TIME_PERIOD') or ''
                            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', t):
                                raise Offen(f'H.8-Datum unerwartet: {t[:12]}')
                            v = _zahl(a.attrib.get('OBS_VALUE'))
                            if v is None or a.attrib.get('OBS_STATUS', 'A') != 'A' or t[:7] < ab:
                                continue
                            if t[:7] in werte:
                                raise Offen(f'H.8-Reihe {code} mit doppelter Periode')
                            werte[t[:7]] = v
                el.clear()
    except ParseError as e:
        raise Offen('H8_data.xml nicht lesbar') from e
    if gefunden != 1:
        raise Offen(f'H.8-Reihe {code} nicht eindeutig ({gefunden} Treffer)')
    if beschreibung != r['h8_label']:
        raise Offen(f'H.8-Beschreibung für {code} weicht ab')
    if not werte:
        raise Offen(f'H.8-Reihe {code} ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


def oecd_url(r: dict) -> str:
    return f'{OECD_STES}{r["oecd_schluessel"]}?startPeriod={r.get("ab", AB_MONAT)}'


def oecd_lesen(roh: bytes, r: dict) -> list[list]:
    """OECD SDMX-CSV. Jede Zeile muss genau zum Schlüssel passen (Land, Takt, Maß, Einheit, Wirtschaftszweig, Bereinigung)
    und die Indexbasis tragen; eine abweichende Zeile verwirft die ganze Reihe (Grundsatz 3)."""
    try:
        zeilen = list(csv.DictReader(io.StringIO(roh.decode('utf-8-sig'))))
    except (UnicodeDecodeError, csv.Error) as e:
        raise Offen('OECD-Antwort ist kein lesbares CSV') from e
    felder = ['REF_AREA', 'FREQ', 'MEASURE', 'UNIT_MEASURE', 'ACTIVITY', 'ADJUSTMENT', 'TRANSFORMATION', 'TIME_HORIZ',
              'METHODOLOGY']
    soll = dict(zip(felder, r['oecd_schluessel'].split('.')))
    if not zeilen or any(f not in zeilen[0] for f in [*felder, 'TIME_PERIOD', 'OBS_VALUE', 'BASE_PER']):
        raise Offen('OECD-Antwort ohne erwartete Spalten')
    werte: dict[str, float] = {}
    for z in zeilen:
        if any(z[f] != v for f, v in soll.items()):
            raise Offen('OECD-Zeile passt nicht zum Schlüssel')
        if z['BASE_PER'] != r['oecd_basis']:
            raise Offen(f'OECD-Indexbasis {z["BASE_PER"] or "fehlt"} statt {r["oecd_basis"]}')
        if z.get('UNIT_MULT') not in (None, '', '0'):
            raise Offen('OECD-Einheitenfaktor unerwartet')
        p = z['TIME_PERIOD']
        if not re.fullmatch(r'\d{4}-\d{2}', p):
            raise Offen('OECD-Periode im falschen Format')
        if p in werte:
            raise Offen('OECD-Reihe mit doppelter Periode')
        f = _zahl(z['OBS_VALUE'])
        if f is not None and p >= AB_MONAT:
            werte[p] = f
    if not werte:
        raise Offen('OECD-Reihe ohne Werte')
    return [[p, werte[p]] for p in sorted(werte)]


def mof_tage(roh: bytes, spalte: str) -> dict[str, float]:
    """Finanzministerium Japan, englische CSV: Titelzeile mit „(Unit : %)“, dann Kopf „Date,1Y,…“, Datum JJJJ/M/T,
    „-“ für fehlende Werte. Die Spalte wird über den Namen gefunden, nie über die Lage."""
    try:
        zeilen = list(csv.reader(io.StringIO(roh.decode('utf-8-sig', errors='replace'))))
    except csv.Error as e:
        raise Offen('MOF-Datei ist kein lesbares CSV') from e
    if not zeilen or '(Unit : %)' not in ','.join(zeilen[0]):
        raise Offen('MOF-Einheit Prozent nicht bestätigt')
    kopf = [c.strip() for c in zeilen[1]] if len(zeilen) > 1 else []
    if not kopf or kopf[0] != 'Date' or kopf.count(spalte) != 1:
        raise Offen(f'MOF-Kopf ohne eindeutige Spalte {spalte}')
    j = kopf.index(spalte)
    tage: dict[str, float] = {}
    for z in zeilen[2:]:
        m = re.fullmatch(r'(\d{4})/(\d{1,2})/(\d{1,2})', z[0].strip()) if z else None
        if not m:
            continue  # Leer- und Hinweiszeilen am Dateiende
        try:
            tag = dt.date(*(int(x) for x in m.groups())).isoformat()
        except ValueError as e:
            raise Offen('MOF-Datum ungültig') from e
        if tag in tage:
            raise Offen('MOF-Datei mit doppeltem Datum')
        f = _zahl(z[j]) if j < len(z) and z[j].strip() != '-' else None
        if f is not None:
            tage[tag] = f
    return tage


def mof_lesen(roh_alle: list[bytes], r: dict, heute: dt.date) -> list[list]:
    """Historische Datei (bis Ende Vormonat) und laufende Datei (aktueller Monat) zusammen; ein Tag in beiden muss
    denselben Wert tragen. Monatswert ist der letzte Handelstag; der laufende Monat fällt weg."""
    tage: dict[str, float] = {}
    for roh in roh_alle:
        for tag, v in mof_tage(roh, r['spalte']).items():
            if tag in tage and abs(tage[tag] - v) > 1e-9:
                raise Offen(f'MOF-Dateien widersprechen sich am {tag}')
            tage[tag] = v
    punkte = [p for p in _monatsletzte(list(tage.items()), heute) if p[0] >= r.get('ab', AB_MONAT)]
    if not punkte:
        raise Offen('MOF-Reihe ohne Werte')
    return punkte


def esri_lesen(roh: bytes, r: dict, heute: dt.date) -> list[list]:
    """Cabinet Office (ESRI), Tabelle 2 saisonbereinigt: Code JJJJ00MMMM, japanisches Jahr, Monat, englischer Monat,
    dann die Indexspalte. Kopf und Bereinigung werden über den Text bestätigt."""
    try:
        import openpyxl
    except ImportError as e:
        raise Offen('openpyxl fehlt') from e
    try:
        wb = openpyxl.load_workbook(io.BytesIO(roh), read_only=True, data_only=True)
        zeilen = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
    except Exception as e:  # noqa: BLE001 - jede Lesestörung hält die Reihe offen
        raise Offen('ESRI-Datei nicht lesbar') from e
    if not any('seasonally adjusted series' in str(z[0] or '') for z in zeilen[:6] if z):
        raise Offen('ESRI-Datei nicht als saisonbereinigt bestätigt')
    treffer = [(i, j) for i, z in enumerate(zeilen[:12]) for j, c in enumerate(z or ())
               if isinstance(c, str) and c.strip() == r['spalte']]
    if len(treffer) != 1:
        raise Offen(f'ESRI-Spalte „{r["spalte"]}“ nicht eindeutig ({len(treffer)} Treffer)')
    kopf, spalte = treffer[0]
    laufend = heute.strftime('%Y-%m')
    werte: dict[str, float] = {}
    for z in zeilen[kopf + 1:]:
        if not z or isinstance(z[0], bool) or not isinstance(z[0], int):
            continue
        code = str(z[0])
        mon = _MON_ABK.get(str(z[3] or '').strip().rstrip('.')[:3]) if len(z) > 3 else None
        if not re.fullmatch(r'\d{4}00\d{4}', code) or mon is None or int(code[-2:]) != mon:
            raise Offen('ESRI-Zeile unerwartet (Code und Monat passen nicht)')
        monat = f'{code[:4]}-{mon:02d}'
        if monat in werte:
            raise Offen('ESRI-Reihe mit doppelter Periode')
        f = _zahl(z[spalte]) if spalte < len(z) else None
        if f is not None and r.get('ab', AB_MONAT) <= monat < laufend:
            werte[monat] = f
    if not werte:
        raise Offen('ESRI-Reihe ohne Werte')
    return [[m, werte[m]] for m in sorted(werte)]


def _monat_minus(monat: str, n: int) -> str:
    j, m = (int(x) for x in monat.split('-'))
    k = j * 12 + m - 1 - n
    return f'{k // 12:04d}-{k % 12 + 1:02d}'


def ableiten(r: dict, erg: dict) -> tuple[list[list], list[str], str]:
    """Abgeleitete Reihe aus geprüften Bausteinen. Gibt Punkte, Bausteine und den Text der Ableitung zurück.

    Ein Monat entsteht nur, wenn alle nötigen Werte vorhanden sind; eine Lücke im Baustein bleibt eine Lücke.
    """
    if 'differenz' in r:
        art, teile = 'differenz', list(r['differenz'])
    elif 'quotient' in r:
        art, teile = 'quotient', list(r['quotient'])
    elif 'vorjahr' in r:
        art, teile = 'vorjahr', [r['vorjahr']]
    elif 'mittel12' in r:
        art, teile = 'mittel12', [r['mittel12']]
    else:
        raise Offen('Ableitung unbekannt')
    offen = [x for x in teile if not erg.get(x) or erg[x].get('status') != 'ok']
    if offen:
        raise Offen('Baustein-Reihe offen: ' + ', '.join(offen))
    a = dict(map(tuple, erg[teile[0]]['punkte']))
    b = dict(map(tuple, erg[teile[1]]['punkte'])) if len(teile) > 1 else {}
    punkte = []
    for p in sorted(a):
        if p < AB_MONAT:
            continue
        if art == 'differenz' and p in b:
            punkte.append([p, round(a[p] - b[p], 6)])
        elif art == 'quotient' and p in b and b[p] > 0:
            punkte.append([p, round(a[p] / b[p] * 100, 3)])
        elif art == 'vorjahr' and _monat_minus(p, 12) in a and a[_monat_minus(p, 12)] > 0:
            punkte.append([p, round((a[p] / a[_monat_minus(p, 12)] - 1) * 100, 4)])
        elif art == 'mittel12':
            fenster = [_monat_minus(p, k) for k in range(12)]
            if all(m in a for m in fenster):
                punkte.append([p, round(sum(a[m] for m in fenster) / 12, 4)])
    text = {'differenz': f'{teile[0]} minus {teile[-1]} je Monat',
            'quotient': f'{teile[0]} geteilt durch {teile[-1]} mal 100 je Monat',
            'vorjahr': f'Veränderung von {teile[0]} zum Vorjahresmonat in %',
            'mittel12': f'Mittel von {teile[0]} über den Monat und die 11 Vormonate'}[art]
    return punkte, teile, text


def weltbank_lesen(roh: bytes, reihen: list[dict]) -> tuple[dict, str]:
    """Liest alle Weltbank-Reihen aus einer Datei. Spalten werden über den Namen gefunden, nie über die Lage."""
    try:
        import openpyxl
    except ImportError as e:
        raise Offen('openpyxl fehlt') from e
    try:
        wb = openpyxl.load_workbook(io.BytesIO(roh), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - jede Lesestörung hält die Reihen offen
        raise Offen('Weltbank-Datei nicht lesbar') from e
    stand = None
    ergebnis: dict[str, list[list] | Offen] = {}
    blaetter: dict[str, list] = {}
    for r in reihen:
        if r['blatt'] not in wb.sheetnames:
            ergebnis[r['id']] = Offen(f'Weltbank-Blatt {r["blatt"]} fehlt')
            continue
        zeilen = blaetter.setdefault(r['blatt'], list(wb[r['blatt']].iter_rows(values_only=True)))
        for z in zeilen[:6]:
            m = re.match(r'Updated on (\w+ \d{1,2}, \d{4})', str(z[0] or ''))
            if m:
                stand = dt.datetime.strptime(m.group(1), '%B %d, %Y').date().isoformat()
        treffer = [(i, j) for i, z in enumerate(zeilen[:12]) for j, c in enumerate(z)
                   if isinstance(c, str) and c.strip() == r['spalte'].strip()]
        if len(treffer) != 1:
            ergebnis[r['id']] = Offen(f'Weltbank-Spalte „{r["spalte"]}“ nicht eindeutig ({len(treffer)} Treffer)')
            continue
        kopf, spalte = treffer[0]
        if 'wb_einheit' in r:
            einheit = str(zeilen[kopf + 1][spalte] or '').strip()
            if einheit != r['wb_einheit']:
                ergebnis[r['id']] = Offen(f'Weltbank-Einheit {einheit or "fehlt"} statt {r["wb_einheit"]}')
                continue
        elif not any('2010=100' in str(z[0] or '') for z in zeilen[:4]):
            ergebnis[r['id']] = Offen('Weltbank-Indexbasis 2010=100 nicht bestätigt')
            continue
        punkte = []
        for z in zeilen[kopf + 1:]:
            m = re.fullmatch(r'(\d{4})M(\d{2})', str(z[0] or ''))
            if not m:
                continue
            periode = f'{m.group(1)}-{m.group(2)}'
            f = _zahl(z[spalte]) if spalte < len(z) else None
            if periode >= AB_MONAT and f is not None:
                punkte.append([periode, f])
        ergebnis[r['id']] = punkte
    if stand is None:
        raise Offen('Weltbank-Datei ohne Stand „Updated on“')
    return ergebnis, stand


def ki_capex_lesen(sec: dict, now: dt.datetime) -> tuple[list[list], list[dict]]:
    """Summe der Investitionen (cashPpe) der fünf Cloud-Anbieter je Kalenderjahr des Geschäftsjahresendes.

    Ein Jahr zählt nur, wenn alle fünf Firmen einen geprüften Wert haben; sonst wäre die Summe zu niedrig.
    """
    if sec.get('method') != 'sec-cashflow-history-v1':
        raise Offen('SEC-Cashflow-Historie mit unbekannter Methode')
    je_jahr: dict[int, dict[str, dict]] = {}
    for symbol, isin in KI_CAPEX_FIRMEN.items():
        s = (sec.get('stocks') or {}).get(symbol)
        if not s:
            raise Offen(f'SEC-Cashflow-Historie fehlt für {symbol}')
        ident = s.get('inputIdentity') or {}
        if ident.get('isin') != isin or ident.get('listing_symbol') != symbol or ident.get('security_type') != 'stock':
            raise Offen(f'Identität weicht ab für {symbol}')
        try:
            abruf = dt.datetime.fromisoformat(s['retrievedAt'])
        except (KeyError, TypeError, ValueError) as e:
            raise Offen(f'Abrufzeit fehlt für {symbol}') from e
        if (now - abruf).days > SEC_ABRUF_MAX_TAGE:
            raise Offen(f'SEC-Abruf für {symbol} älter als {SEC_ABRUF_MAX_TAGE} Tage')
        for p in s.get('periods') or []:
            wert = _zahl(p.get('cashPpe'))
            if p.get('currency') != 'USD' or wert is None or wert <= 0:
                continue
            jahr = int(str(p.get('end'))[:4])
            if jahr in je_jahr.get(symbol, {}):
                raise Offen(f'Zwei Geschäftsjahre enden {jahr} bei {symbol}')
            je_jahr.setdefault(symbol, {})[jahr] = {
                'symbol': symbol, 'ende': p.get('end'), 'wert_usd': wert, 'konzept': p.get('concept'),
                'accession': p.get('accession'), 'quelle_url': p.get('sourceUrl')}
    jahre = sorted(set.intersection(*(set(v) for v in je_jahr.values()))) if len(je_jahr) == 5 else []
    punkte, bestandteile = [], []
    for j in jahre:
        teile = [je_jahr[s][j] for s in KI_CAPEX_FIRMEN]
        punkte.append([str(j), round(sum(t['wert_usd'] for t in teile) / 1e9, 3)])
        bestandteile.extend(teile)
    return punkte, bestandteile


def reihe_pruefen(e: dict, now: dt.datetime) -> str | None:
    """Gibt den Grund zurück, aus dem die Reihe nicht zählt, oder None."""
    punkte = e.get('punkte') or []
    takt = e.get('takt')
    if takt not in MAX_ALTER_TAGE:
        return 'Unbekannter Takt'
    muster = r'\d{4}-\d{2}' if takt == 'monatlich' else r'\d{4}'
    perioden = [p[0] for p in punkte]
    if any(not isinstance(p, str) or not re.fullmatch(muster, p) for p in perioden):
        return 'Periode im falschen Format'
    if perioden != sorted(set(perioden)):
        return 'Perioden nicht aufsteigend oder doppelt'
    lo, hi = e.get('bereich') or (None, None)
    for _, v in punkte:
        f = _zahl(v)
        if f is None:
            return 'Wert fehlt oder ist keine Zahl'
        if lo is not None and not lo <= f <= hi:
            return f'Wert {f} außerhalb des Bereichs {lo} bis {hi}'
    if len(punkte) < MIN_PUNKTE[takt]:
        return f'Nur {len(punkte)} Werte, mindestens {MIN_PUNKTE[takt]} nötig'
    if not e.get('sha256') or not re.fullmatch(r'[0-9a-f]{64}', e['sha256']):
        return 'Prüfsumme fehlt'
    grenze = e.get('max_alter_tage') or MAX_ALTER_TAGE[takt]
    alter = (now.date() - periodenende(perioden[-1], takt)).days
    if alter > grenze:
        return f'Letzte Periode {perioden[-1]} ist {alter} Tage alt (höchstens {grenze})'
    if alter < 0:
        return f'Letzte Periode {perioden[-1]} liegt in der Zukunft'
    return None


def _eintrag(r: dict, punkte: list[list], url: str, sha: str, abgerufen: str, **mehr) -> dict:
    e = {
        'id': r['id'], 'treiber': r['treiber'], 'name': r['name'], 'quelle': r['quelle'], 'quelle_url': url,
        **{k: r[k] for k in ('us_zwilling_fuer', 'jp_zwilling_fuer') if r.get(k)},
        **({'zwilling_spaeter_fuer': r['zwilling_spaeter_fuer']} if r.get('zwilling_spaeter_fuer') else {}),
        'sha256': sha, 'abgerufen': abgerufen, 'takt': r['takt'], 'einheit': r['einheit'],
        'aggregation': r.get('aggregation', 'wie_quelle'), 'bereich': list(r['bereich']),
        'max_alter_tage': r.get('max_alter_tage', MAX_ALTER_TAGE[r['takt']]), 'punkte': punkte,
        **({'hinweis': r['hinweis']} if r.get('hinweis') else {}),
        **mehr,
    }
    if punkte:
        e['erste_periode'], e['letzte_periode'] = punkte[0][0], punkte[-1][0]
    return e


def _offen(r: dict, grund: str, url: str | None = None) -> dict:
    return {'id': r['id'], 'treiber': r['treiber'], 'name': r['name'], 'quelle': r['quelle'],
            **{k: r[k] for k in ('us_zwilling_fuer', 'jp_zwilling_fuer') if r.get(k)},
            'quelle_url': url, 'takt': r['takt'], 'einheit': r.get('einheit'), 'punkte': [],
            'status': 'offen', 'grund': grund}


def bauen(daten: Path, holer=holen, now: dt.datetime | None = None, ohne: set[str] = frozenset(),
          vorher: dict | None = None) -> dict:
    now = _utc(now)
    jetzt = now.isoformat(timespec='seconds')
    gesperrt: dict[str, str] = {}  # Host → Grund; ein abgelehnter Host wird im Lauf nicht erneut angefragt.
    roh_cache: dict[str, tuple[bytes, str]] = {}

    def abrufen(url: str, daten: bytes | None = None) -> tuple[bytes, str]:
        schluessel = url if daten is None else url + '\n' + daten.decode()
        if schluessel in roh_cache:
            return roh_cache[schluessel]
        host = urllib.parse.urlsplit(url).hostname or ''
        if host in gesperrt:
            raise Offen(gesperrt[host])
        try:
            roh = holer(url) if daten is None else holer(url, daten)
        except urllib.error.HTTPError as e:
            gesperrt[host] = f'Abruf abgelehnt: HTTP {e.code}'
            raise Offen(gesperrt[host]) from e
        except Exception as e:  # noqa: BLE001 - Netzfehler halten die Reihe offen
            gesperrt[host] = f'Abruf fehlgeschlagen: {type(e).__name__}'
            raise Offen(gesperrt[host]) from e
        roh_cache[schluessel] = (roh, hashlib.sha256(roh).hexdigest())
        return roh_cache[schluessel]

    erg: dict[str, dict] = {}
    wb_reihen = [r for r in REIHEN if r['quelle'] == 'weltbank']
    wb_daten: dict | Offen | None = None
    wb_meta: dict = {}
    if wb_reihen and 'weltbank' not in ohne:
        try:
            roh, sha = abrufen(WELTBANK)
            wb_daten, stand = weltbank_lesen(roh, wb_reihen)
            wb_meta = {'sha': sha, 'stand': stand}
        except Offen as e:
            wb_daten = e

    for r in REIHEN:
        url = None
        if r['quelle'] in ohne:
            erg[r['id']] = _offen(r, 'In diesem Lauf nicht abgerufen')
            continue
        try:
            if 'offen' in r:
                raise Offen(r['offen'])
            if r['quelle'] == 'eurostat':
                url = eurostat_url(r)
                roh, sha = abrufen(url)
                e = _eintrag(r, eurostat_lesen(roh, r), url, sha, jetzt)
            elif r['quelle'] == 'ezb':
                url = ezb_url(r)
                roh, sha = abrufen(url)
                e = _eintrag(r, ezb_lesen(roh, r, now.date()), url, sha, jetzt)
            elif r['quelle'] == 'fed':
                url = FED_G17
                roh, sha = abrufen(url)
                e = _eintrag(r, fed_lesen(roh, r), url, sha, jetzt, quelle_code=r['fed_code'])
            elif r['quelle'] == 'treasury':
                url = TREASURY
                roh, sha = abrufen(url)
                e = _eintrag(r, treasury_lesen(roh, r, now.date()), url, sha, jetzt, quelle_spalte=r['spalte'])
            elif r['quelle'] == 'weltbank':
                url = WELTBANK
                if isinstance(wb_daten, Offen):
                    raise wb_daten
                wert = wb_daten[r['id']]
                if isinstance(wert, Offen):
                    raise wert
                e = _eintrag(r, wert, url, wb_meta['sha'], jetzt, quelle_stand=wb_meta['stand'],
                             lizenz='Nutzungsbedingungen der Weltbank für Datensätze; die Quellseite verweist auf CC BY, '
                             'für das Pink Sheet nicht einzeln bestätigt')
            elif r['quelle'] == 'abgeleitet':
                punkte, teile, text = ableiten(r, erg)
                sha = hashlib.sha256(''.join(erg[x]['sha256'] for x in teile).encode()).hexdigest()
                e = _eintrag(r, punkte, None, sha, jetzt, abgeleitet_aus=teile, ableitung=text)
            elif r['quelle'] == 'bls':
                url = BLS
                zeitraeume = bls_zeitraeume(r, now.date())
                antworten = [abrufen(BLS, bls_koerper(r, von, bis)) for von, bis in zeitraeume]
                sha = hashlib.sha256(''.join(x[1] for x in antworten).encode()).hexdigest()
                try:
                    punkte = bls_lesen([x[0] for x in antworten], r, zeitraeume)
                except Offen as ex:
                    if 'nicht ausgeführt' in str(ex):  # Tagesgrenze o. ä.: Host im Lauf nicht erneut anfragen
                        gesperrt[urllib.parse.urlsplit(BLS).hostname or ''] = str(ex)
                    raise
                e = _eintrag(r, punkte, BLS + r['bls_reihe'], sha, jetzt,
                             quelle_code=r['bls_reihe'], abfragen=len(zeitraeume))
            elif r['quelle'] == 'umich':
                url = UMICH
                roh, sha = abrufen(url)
                e = _eintrag(r, umich_lesen(roh, r, now.date()), url, sha, jetzt, quelle_spalte=r['spalte'],
                             lizenz='Surveys of Consumers, University of Michigan; frei abrufbar, Quellenangabe nötig, '
                             'Bedingungen nicht einzeln bestätigt')
            elif r['quelle'] == 'census':
                url = CENSUS_MRTS
                roh, sha = abrufen(url)
                e = _eintrag(r, census_mrts_lesen(roh, r), url, sha, jetzt, quelle_zeile=r['zeile'])
            elif r['quelle'] == 'fed_h8':
                url = FED_H8
                roh, sha = abrufen(url)
                e = _eintrag(r, fed_h8_lesen(roh, r), url, sha, jetzt, quelle_code=r['h8_reihe'])
            elif r['quelle'] == 'oecd':
                url = oecd_url(r)
                roh, sha = abrufen(url)
                e = _eintrag(r, oecd_lesen(roh, r), url, sha, jetzt, quelle_code=r['oecd_schluessel'],
                             lizenz='OECD-Daten, frei nutzbar mit Quellenangabe (OECD Terms and Conditions), '
                             'nicht einzeln bestätigt')
            elif r['quelle'] == 'mof':
                url = MOF_JGB[0]
                teile = [abrufen(u) for u in MOF_JGB]
                sha = hashlib.sha256(''.join(x[1] for x in teile).encode()).hexdigest()
                e = _eintrag(r, mof_lesen([x[0] for x in teile], r, now.date()), url, sha, jetzt,
                             quelle_spalte=r['spalte'], quelle_urls=list(MOF_JGB))
            elif r['quelle'] == 'esri':
                url = ESRI_VERTRAUEN
                roh, sha = abrufen(url)
                e = _eintrag(r, esri_lesen(roh, r, now.date()), url, sha, jetzt, quelle_spalte=r['spalte'])
            elif r['quelle'] == 'sec':
                pfad = daten / 'cf_sec_cashflow_history.json'
                try:
                    sec = json.loads(pfad.read_text(encoding='utf-8'))
                except (OSError, ValueError) as ex:
                    raise Offen('SEC-Cashflow-Historie nicht lesbar') from ex
                punkte, teile = ki_capex_lesen(sec, now)
                sha = hashlib.sha256(json.dumps(teile, sort_keys=True).encode()).hexdigest()
                e = _eintrag(r, punkte, 'value_radar/daten/cf_sec_cashflow_history.json', sha, jetzt,
                             aggregation='summe_fuenf_firmen_je_kalenderjahr_des_geschaeftsjahresendes',
                             bestandteile=teile)
            else:
                raise Offen(f'Unbekannte Quelle {r["quelle"]}')
            grund = reihe_pruefen(e, now)
            e['status'] = 'offen' if grund else 'ok'
            if grund:
                e['grund'] = grund
            erg[r['id']] = e
        except Offen as ex:
            erg[r['id']] = _offen(r, str(ex), url)
            alt = ((vorher or {}).get('reihen') or {}).get(r['id'])
            if alt and alt.get('punkte') and alt.get('sha256'):
                # Letzten erfolgreichen Stand datiert behalten; er zählt nur, solange er frisch ist.
                alt = dict(alt)
                alt['abruf_fehler'] = str(ex)
                grund = reihe_pruefen(alt, now)
                alt['status'] = 'offen' if grund else 'ok'
                alt.pop('grund', None)
                if grund:
                    alt['grund'] = grund
                erg[r['id']] = alt

    for e in erg.values():
        if e.get('letzte_periode'):
            e['alter_tage'] = (now.date() - periodenende(e['letzte_periode'], e['takt'])).days
    ok = sum(1 for e in erg.values() if e['status'] == 'ok')
    return {
        'schema': SCHEMA, 'methode': METHODE, 'generatedAt': jetzt, 'scoreContribution': 0,
        'hinweis': 'Kontext für die Branchentreiber (P38). Fließt nicht in Fair Value, 12-Monats-Ziel oder Score ein.',
        'regeln': {'max_alter_tage': MAX_ALTER_TAGE, 'min_punkte': MIN_PUNKTE, 'ab_monat': AB_MONAT},
        'anzahl': {'reihen': len(erg), 'ok': ok, 'offen': len(erg) - ok},
        'reihen': erg,
    }


def main(argv: list[str]) -> int:
    ohne = set()
    args = []
    for a in argv:
        if a.startswith('--ohne='):
            ohne |= set(a.split('=', 1)[1].split(','))
        else:
            args.append(a)
    daten = Path(args[0] if args else 'value_radar/daten')
    ziel = daten / 'cf_wirtschaft_reihen.json'
    vorher = None
    if ziel.exists():
        try:
            vorher = json.loads(ziel.read_text(encoding='utf-8'))
        except ValueError:
            vorher = None
    erg = bauen(daten, ohne=ohne, vorher=vorher)
    ziel.write_text(json.dumps(erg, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'Wirtschaftsreihen: {erg["anzahl"]["ok"]} ok, {erg["anzahl"]["offen"]} offen')
    for e in erg['reihen'].values():
        if e['status'] != 'ok':
            print(f'  offen {e["id"]}: {e.get("grund")}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
