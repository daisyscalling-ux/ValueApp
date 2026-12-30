/**
 * finanz-klasse.ts - Einordnung der Finanz- und Immobilienwerte fuer Nettoschulden/EBITDA und Cashflow-Puffer
 * (finanz_klasse_v1, seit 30.12.2026, P108, Entscheidung des Nutzers).
 * - dienstleister: Makler, Rating- und Datenfirmen ohne Bankgeschaeft in der Bilanz. Gerechnet wie andere Unternehmen.
 * - immobilien: eigene Skala fuer Nettoschulden/EBITDA; der Cashflow-Puffer bleibt offen, weil Immobilienkaeufe ihn praegen.
 * - finanz: Banken, Versicherer, uebrige Finanzwerte. Beide Kennzahlen bleiben offen (Kapital- und Kreditkennzahlen).
 * Muster identisch in roic_risk_annual.py und risk_construct_coverage.py (Tests vergleichen sie). Identische Kopie in ValueApp.
 */
export const FINANZ_KLASSE_METHODE='finanz_klasse_v1';
export type FinanzKlasse='dienstleister'|'immobilien'|'finanz'|null;
const FINANZ=/finance|financial|bank|insurance|versicher/i;
const DIENST=/^(insurance brokers|financial publishing)\/services$/i;
const IMMOBILIEN=/^real estate (development|investment trusts)$/i;
/** Skala Nettoschulden/EBITDA: unter dem ersten Wert 0, ab dem zweiten 100 Risikopunkte. Immobilien gesetzt, nicht kalibriert. */
export const SKALA_FIRMEN=[1,6] as const,SKALA_IMMOBILIEN=[4,12] as const;
export const IMMO_FCFF_GRUND='Bei Immobilienwerten bewusst offen: Käufe und Neubau prägen den freien Cashflow, er zeigt dort keinen Puffer.';
export const DIENST_PROFIL_GRUND='Offen: Das Unternehmensprofil ist nicht bestätigt (Makler oder Versicherer).';
export function finanzKlasse(r:{sector?:unknown;industry?:unknown}|null|undefined):FinanzKlasse{
 const industry=String(r?.industry??'').trim();
 return DIENST.test(industry)?'dienstleister':IMMOBILIEN.test(industry)?'immobilien':FINANZ.test(String(r?.sector)+' '+industry)?'finanz':null;
}
