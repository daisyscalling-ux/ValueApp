/* node zusatz.test.mjs */
import fs from 'node:fs'; import vm from 'node:vm'; import test from 'node:test'; import assert from 'node:assert/strict';
for (const f of ['pruefung.js', 'zusatz.js']) vm.runInThisContext(fs.readFileSync(new URL(f, import.meta.url), 'utf8'));
const S = b => { const s = ZU.schwelle(b); return s && [s.v, s.e, s.art, s.streng]; };
const TEXT = `Operator: Welcome.

Jane Boss: GMV was up 30.1% to $140 billion this quarter, ahead of our plan. Revenue was $4.8 billion for the fourth quarter of the year. Subscription gross margin was 78% in the quarter, down from last year. We lifted two cargoes from the UAE in December and expect more. Orders declined 5% year over year in the quarter.

Operator: We take questions now. The first question comes from Bob.

Bob Bank: I think that your revenue grew 35% and tariffs will cost you 50 basis points next year.`;
const P = b => ({ bedingung: b, warum: 'x', zitat: 'y' });
const eins = (b, u) => ZU.nachpruefen([P(b)], { urteile: [{ nr: 1, ist: '', ...u }] }, TEXT)[0];
const GMV = 'GMV was up 30.1% to $140 billion this quarter, ahead of our plan.';
const UMS = 'Revenue was $4.8 billion for the fourth quarter of the year.', MAR = 'Subscription gross margin was 78% in the quarter, down from last year.';

test('Schwellen aus den Bedingungen der Probe', () => {
  assert.deepEqual(S('das Handelsvolumen (GMV) im 4. Quartal um mindestens 29,5 % zum Vorjahr wächst'), [29.5, '%', 'min', false]);
  assert.deepEqual(S('der Umsatz im 4. Quartal laut Analysten mindestens 4,82 Mrd. USD erreicht'), [4.82, 'G', 'min', false]);
  assert.deepEqual(S('die Bruttomarge im Abogeschäft nicht unter 79 % fällt'), [79, '%', 'min', false]);
  assert.deepEqual(S('die Raffinerie-Auslastung im Gesamtjahr 2026 über 90 % liegt'), [90, '%', 'min', true]);
  assert.deepEqual(S('der Vertragswert um mehr als 2,5 % wächst'), [2.5, '%', 'min', true]);
  assert.deepEqual(S('die bereinigte Vergütungsquote höchstens 65 % beträgt'), [65, '%', 'max', false]);
  for (const b of ['die Firma die Prognose von 15 % bis 20 % nicht senkt', 'der Umsatz im Jahresvergleich höchstens um 5 % sinkt', 'das Neugeschäft um weniger als 4 % sinkt oder sogar wächst', 'die Firma wieder Öl verladen konnte'])
    assert.equal(S(b), null, b);
});
test('Vergleich mit Rundung und Einheiten', () => {
  const e = (b, i) => ZU.erreicht(ZU.schwelle(b), ZU.istWert(i));
  assert.equal(e('mindestens 4,82 Mrd. $', '4,85 Mrd. $'), true);
  assert.equal(e('mindestens 4,82 Mrd. $', '4,8 Mrd. $'), 'gerundet');
  assert.equal(e('mindestens 4,82 Mrd. $', '4,7 Mrd. $'), false);
  assert.equal(e('mindestens 0,95 Mrd. $', '960 Mio. $'), true);
  assert.equal(e('mehr als 2,5 %', '2,5 %'), false);
  assert.equal(e('mindestens 2,5 %', '2,5 %'), true);
  assert.equal(e('mindestens 5 % wächst', '-5 %'), false);
  assert.equal(e('höchstens 65 %', '66 %'), false);
  assert.equal(e('mindestens 5 %', '5,2 Mrd. $'), null);
});
test('Nachprüfung: erfüllt, nicht erfüllt, Ereignis', () => {
  const a = eins('GMV um mindestens 29,5 % wächst', { status: 'erfuellt', ist: '30,1 %', grund: 'Das Volumen wuchs um 30,1 %.', zitat: GMV });
  assert.equal(a.status, 'erfuellt'); assert.equal(a.sprecher, 'Jane Boss'); assert.equal(a.gerechnet, true);
  assert.equal(eins('die Marge nicht unter 79 % fällt', { status: 'nicht_erfuellt', ist: '78 %', grund: 'Sie lag bei 78 %.', zitat: MAR }).status, 'nicht_erfuellt');
  assert.equal(eins('die Firma wieder Öl verladen konnte', { status: 'erfuellt', grund: 'Zwei Ladungen im Dezember.', zitat: 'We lifted two cargoes from the UAE in December and expect more.' }).status, 'erfuellt');
});
test('Nachprüfung: bleibt offen bei Fehlern', () => {
  const o = (b, u, h) => { const r = eins(b, u); assert.equal(r.status, 'offen'); assert.equal(r.hinweis, h); assert.equal(r.zitat, ''); };
  const v = { status: 'erfuellt', ist: '30,1 %', grund: 'Gut.', zitat: GMV };
  o('GMV um mindestens 35 % wächst', v, 'Gemeldeter Wert widerspricht dem Urteil');
  o('GMV um mindestens 29 % wächst', { ...v, ist: '31 %' }, 'Gemeldeter Wert nicht belegt');
  o('GMV um mindestens 29 % wächst', { ...v, ist: '' }, 'Gemeldeter Wert fehlt');
  o('GMV um mindestens 29 % wächst', { ...v, grund: 'Plus 32 %.' }, 'Zahl in der Begründung nicht belegt');
  o('GMV um mindestens 29 % wächst', { ...v, zitat: 'GMV was up 31.1% to $140 billion this quarter.' }, 'Zitat steht nicht im Protokoll');
  o('der Umsatz mindestens 30 % wächst', { ...v, ist: '35 %', zitat: 'I think that your revenue grew 35% and tariffs will cost you' }, 'Zitat stammt nicht von der Firma');
  o('der Umsatz mindestens 4,82 Mrd. $ erreicht', { status: 'nicht_erfuellt', ist: '4,8 Mrd. $', grund: 'Knapp darunter.', zitat: UMS }, 'gerundet');
  o('die Aufträge um mindestens 5 % wachsen', { status: 'erfuellt', ist: '-5 %', grund: 'Minus.', zitat: 'Orders declined 5% year over year in the quarter.' }, 'Gemeldeter Wert widerspricht dem Urteil');
  o('x', { status: 'ja' }, 'keine Antwort');
  assert.equal(ZU.nachpruefen([P('a'), P('b')], null, TEXT).length, 2);
});
test('Frage: nur belegte Aussagen', () => {
  const r = ZU.aussagenPruefen({ aussagen: [{ satz: 'Der Umsatz lag bei 4,8 Mrd. $.', zitat: UMS }, { satz: 'Der Umsatz lag bei 4,9 Mrd. $.', zitat: UMS }, { satz: 'Ein Analyst erwartet Zollkosten von 50 Basispunkten.', zitat: 'tariffs will cost you 50 basis points next year.' },
    { satz: 'Erfunden.', zitat: 'We never said anything like this in the call at all.' }, { satz: 'Die Aktie ist unterbewertet.', zitat: UMS }] }, TEXT);
  assert.deepEqual(r.aussagen.map(a => a.analyst), [false, true]); assert.equal(r.verworfen, 3);
  assert.deepEqual(ZU.aussagenPruefen({ aussagen: [] }, TEXT), { aussagen: [], verworfen: 0 });
  assert.equal(ZU.aussagenPruefen({}, TEXT), null);
});
test('Quartalsabstand', () => {
  const c = (jahr, quartal) => ({ jahr, quartal });
  assert.equal(ZU.uebersprungen(c(2026, 4), c(2027, 1)), 0); assert.equal(ZU.uebersprungen(c(2026, 3), c(2027, 1)), 1); assert.ok(ZU.uebersprungen(c(2026, 3), c(2026, 3)) < 0);
});
