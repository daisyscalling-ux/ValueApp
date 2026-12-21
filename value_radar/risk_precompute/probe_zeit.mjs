// Uhrzeit für Probeläufe (probe_zeit_v1, seit 21.12.2026, P42): setzt Date auf PROBE_JETZT (ISO-Zeit), damit eine
// Nachrechnung mit der Uhrzeit des Exports rechnet. Nur für ts_bewertung.py probelauf --jetzt; nie im Tageslauf.
const T = Date.parse(process.env.PROBE_JETZT ?? '');
if (!Number.isFinite(T)) throw new Error('PROBE_JETZT fehlt oder ist keine gültige Zeit');
const R = Date;
class D extends R { constructor(...a) { super(...(a.length ? a : [T])); } static now() { return T; } }
globalThis.Date = D;
