// Aufruf: node tabellen-luecken.mjs <Ordner daten> [Zieldatei]. Regeln: tabellen-luecken-regeln.ts. Workflow: aenderungen.
import fs from 'node:fs';
import path from 'node:path';
import { auswerten } from './tabellen-luecken-regeln';
const [daten, ziel] = process.argv.slice(2);
const lies = (p: string) => JSON.parse(fs.readFileSync(path.join(daten, p), 'utf8'));
const index = lies('fundamentals/index.json').listings as Record<string, string>;
const doc = auswerten(lies('cf_universum.json').kandidaten, (s) => { try { return index[s] ? lies('fundamentals/' + index[s]) : null; } catch { return null; } });
if (ziel) fs.writeFileSync(ziel, JSON.stringify(doc) + '\n');
console.log(`${doc.titel} Titel, Jahresreihe geprüft: ${doc.jahresreihe_geprueft}`);
console.table(doc.je_feld);
