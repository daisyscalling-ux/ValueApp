/* Prüfregeln der Einstiegspunkte im Browser. Übertragung von ../einstiegspunkte.py (einstiegspunkte_ki_v3);
   vergleich.py prüft, dass beide dasselbe Ergebnis liefern. Bei Änderungen immer beide Dateien ändern. */
(function (g) {
  const MAX_JE_ART = 2, ZITAT_MIN = 30, ZITAT_MAX = 400, LAENGE = { titel: 60, bedingung: 200, warum: 240 };
  const CALL_MAX_ALTER_TAGE = 100, KONSENS_MAX_ALTER_TAGE = 7, PROTOKOLL_MIN = 5000;
  const ARTEN = ['geschaeft', 'ausblick', 'risiko'], FRAGEN = ['richtung', 'belegt', 'beantwortbar', 'offen', 'wichtig'];
  const A = '(?<![\\p{L}\\p{N}_])', Z = '(?![\\p{L}\\p{N}_])', W = '[\\p{L}\\p{N}_]*';
  const VERBOTEN = new RegExp(`${A}(?:kaufen sie|jetzt (?:ver)?kaufen|(?:ver)?kaufempfehlung|kursziel|aktienkurs|unterbewertet|überbewertet|fair value)${Z}`, 'iu');
  const VAGE = new RegExp(`${A}(?:stark(?:es|er|e|en)?|solide${W}|robust${W}|gut|gute[rsn]?|weiterhin|positiv entwickelt|stabil(?:isiert)?|deutlich|spürbar|etwa|rund|ungefähr)${Z}`, 'iu');
  const WEITERHIN_FRIST = new RegExp(`${A}weiterhin (?=spätestens${Z}|bis (?:spätestens|zum|Ende)${Z})`, 'giu');
  const EINHEIT = [[new RegExp(`^\\s*-?(?:trillion|billionen|bio${Z})`, 'iu'), 'T'], [new RegExp(`^\\s*-?(?:billion(?!en)|bn${Z}|mrd|milliarden?)`, 'iu'), 'G'],
    [new RegExp(`^\\s*-?(?:million(?:s|en)?${Z}|mio|mn${Z})`, 'iu'), 'M'], [/^\s*-?(?:%|percent(?!age)|prozent(?!punkt))/i, '%'],
    [new RegExp(`^\\s*-?(?:basis points?|bps?${Z}|basispunkte?)`, 'iu'), 'bp']];
  const ZAHL = /(?<![A-Za-z0-9])\d(?:[\d.,\u202f\u00a0']*\d)?/g;
  const NACH = /^\.?\s*(?:Quartal|Geschäftsjahr|Halbjahr|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)/;
  const VOR = /(?:Quartal|Geschäftsjahr|GJ|fiscal(?: year)?|FY)\s*'?$/i;

  function wert(s, deutsch) {
    s = s.replace(/[\u202f\u00a0']/g, '');
    let [tausend, komma] = deutsch ? ['.', ','] : [',', '.'];
    if (deutsch && s.includes('.') && !s.includes(',') && !/^\d{1,3}(?:\.\d{3})+$/.test(s)) [komma, tausend] = ['.', ','];
    s = s.split(tausend).join('').split(komma).join('.');
    return /^\d+(?:\.\d+)?$/.test(s) ? Number(s) : null;
  }
  function zahlen(text, deutsch) {
    const out = [];
    text = String(text || '');
    for (const m of text.matchAll(ZAHL)) {
      const ende = m.index + m[0].length, rest = text.slice(ende), davor = text.slice(Math.max(0, m.index - 14), m.index);
      const v = wert(m[0], deutsch), e = (EINHEIT.find(([r]) => r.test(rest)) || [0, ''])[1];
      if (v === null || (!e && ((v >= 2020 && v <= 2040 && m[0].length === 4) || NACH.test(rest) || VOR.test(davor)))) continue;
      out.push([v, e]);
    }
    return out;
  }
  const FAKTOR = { '': 1, M: 1e6, G: 1e9, T: 1e12 };
  const gleich = (v, e, w, f) => (Math.abs(v - w) < 1e-9 && (e === f || !e || !f))
    || (e in FAKTOR && f in FAKTOR && Math.max(v * FAKTOR[e], w * FAKTOR[f]) >= 1e6 && Math.abs(v * FAKTOR[e] / (w * FAKTOR[f] || 1) - 1) < 1e-9);
  const belegt = (text, quellen) => zahlen(text, true).every(([v, e]) => quellen.some(([w, f]) => gleich(v, e, w, f)));

  function bloecke(text) {
    const out = [];
    for (const a of String(text || '').split('\n\n')) {
      const m = a.match(/^([^:\n]{2,60}):\s/);
      out.push(m ? [m[1].trim(), a.slice(m[0].length)] : [out.length ? out[out.length - 1][0] : '', a]);
    }
    return out;
  }
  const istTelefonist = s => s.toLowerCase().startsWith('operator');
  function analysten(bl) {
    const tel = bl.map((b, i) => i).filter(i => istTelefonist(bl[i][0]));
    const start = tel.find(i => i > 0 && /question|line of|go ahead|q&a/i.test(bl[i][1]));
    if (start === undefined) return new Set();
    const vorher = new Set(bl.slice(0, start).map(b => b[0]));
    return new Set(tel.filter(i => i >= start && i + 1 < bl.length && !vorher.has(bl[i + 1][0]) && !istTelefonist(bl[i + 1][0])).map(i => bl[i + 1][0]));
  }
  const woerter = t => [...t.matchAll(/[\p{L}\p{N}]+(?:[.,]\d+)*|[$€£¥%]/gu)];
  const glatt = s => String(s || '').trim().split(/\s+/).join(' ');
  function zitatFinden(zitat, bl) {
    const z = woerter(String(zitat || '')).map(m => m[0].toLowerCase());
    if (!z.length) return [null, ''];
    for (const [s, t] of bl) {
      const w = woerter(t), k = w.map(m => m[0].toLowerCase());
      for (let i = 0; i <= k.length - z.length; i++) {
        if (k[i] === z[0] && z.every((x, j) => k[i + j] === x)) {
          const l = w[i + z.length - 1], ende = l.index + l[0].length;
          return [s, glatt(t.slice(w[i].index, ende) + (/[.!?]/.test(t[ende] || '') ? t[ende] : ''))];
        }
      }
    }
    return [null, ''];
  }

  function pruefen(antwort, text, zeilen) {
    const bl = bloecke(text), fragende = analysten(bl), gut = [], weg = [];
    const konsens = zahlen(zeilen.map(z => z.replace(/\(Ende [^)]*\)/g, '')).join('\n'), true);
    const zitatGrund = (z, s, w) => z.length < ZITAT_MIN || z.length > ZITAT_MAX ? 'Zitat zu kurz oder zu lang'
      : s === null ? 'Zitat steht nicht im Protokoll'
      : fragende.has(s) || istTelefonist(s) ? 'Zitat stammt nicht von der Firma'
      : w.includes('?') ? 'Zitat ist eine Frage' : null;
    for (const roh of (antwort && Array.isArray(antwort.punkte) ? antwort.punkte : [])) {
      const p = {};
      for (const k of ['art', 'titel', 'bedingung', 'warum', 'zitat', 'zitat_warum']) p[k] = glatt(roh && roh[k]);
      p.bedingung = p.bedingung.replace(/^(?:Einsteigen,?\s*)?wenn\s+/i, '').replace(/[ .]+$/, '');
      p.pruefbar = zahlen(p.bedingung, true).length ? 'zahl' : 'ereignis';
      const [s1, w1] = zitatFinden(p.zitat, bl);
      let [s2, w2] = zitatFinden(p.zitat_warum, bl);
      let grund;
      if (!ARTEN.includes(p.art) || Object.entries(p).some(([k, v]) => k !== 'zitat_warum' && !v)) grund = 'unvollständig';
      else if (gut.filter(x => x.art === p.art).length >= MAX_JE_ART) grund = 'zu viele Kandidaten dieser Art';
      else if (Object.entries(LAENGE).some(([k, n]) => p[k].length > n)) grund = 'zu lang';
      else grund = zitatGrund(p.zitat, s1, w1);
      if (!grund && p.zitat_warum && zitatGrund(p.zitat_warum, s2, w2)) { p.zitat_warum = ''; w2 = ''; }
      if (!grund) {
        const q1 = zahlen(w1, false).concat(konsens);
        if (!belegt(`${p.titel} ${p.bedingung}`, q1)) grund = 'Zahl in der Bedingung nicht belegt';
        else if (!belegt(p.warum, q1.concat(zahlen(w2, false)))) grund = 'Zahl in der Begründung nicht belegt';
        else if (VERBOTEN.test(`${p.titel} ${p.bedingung} ${p.warum}`)) grund = 'Handlungsaufforderung oder Kurs';
        else if (VAGE.test(p.bedingung.replace(WEITERHIN_FRIST, ''))) grund = 'Bedingung nicht eindeutig';
      }
      if (grund) weg.push({ ...p, grund });
      else gut.push({ ...p, zitat: w1, zitat_warum: p.zitat_warum ? w2 : '', sprecher: s1, sprecherGeprueft: fragende.size > 0 });
    }
    return [gut, weg];
  }

  const kopf = (name, zeilen, lage) => `Firma: ${name}\n<stand>\n${lage}\n</stand>\n<schaetzungen>\n${zeilen.join('\n') || 'keine'}\n</schaetzungen>\n`;
  const nachricht = (name, text, zeilen, lage) => `${kopf(name, zeilen, lage)}<protokoll>\n${text}\n</protokoll>`;
  const fragePruefung = (name, kand, zeilen, lage) => kopf(name, zeilen, lage) + kand.map((p, i) =>
    `<punkt nr="${i + 1}" art="${p.art}">\nbedingung: ${p.bedingung}\nwarum: ${p.warum}\nzitat: ${p.zitat}\n${p.zitat_warum ? `zitat_warum: ${p.zitat_warum}\n` : ''}</punkt>`).join('\n');
  function auswaehlen(kand, urteile) {
    const je = new Map(), gut = [], weg = [];
    for (const u of (urteile && Array.isArray(urteile.urteile) ? urteile.urteile : [])) if (u && !je.has(u.nr)) je.set(u.nr, u);
    kand.forEach((p, i) => {
      const u = je.get(i + 1), nein = FRAGEN.filter(f => !u || u[f] !== true);
      if (nein.length) weg.push({ ...p, grund: `Gegenprüfung (${nein.join(', ')}): ${(u && glatt(u.grund)) || 'kein Urteil'}` });
      else if (gut.some(x => x.art === p.art)) weg.push({ ...p, grund: 'Reserve: ein anderer Punkt dieser Art steht schon' });
      else gut.push(p);
    });
    return [gut.sort((a, b) => ARTEN.indexOf(a.art) - ARTEN.indexOf(b.art)), weg];
  }
  function stand(call, heute) {
    const [j, q] = call.quartal < 4 ? [call.jahr, call.quartal + 1] : [call.jahr + 1, 1];
    return `Heute: ${heute}. Letzter Bericht: ${call.quartal}. Quartal des Geschäftsjahres ${call.jahr} (Telefonkonferenz am ${call.datum}). `
      + `Nächster Bericht: ${q}. Quartal des Geschäftsjahres ${j}, ${q === 4 ? 'damit auch das ganze Geschäftsjahr.' : 'also noch nicht das ganze Geschäftsjahr.'}`;
  }
  const tage = (von, bis) => Math.round((Date.parse(bis) - Date.parse(von)) / 864e5);
  g.EP = { belegt, VERBOTEN, pruefen, auswaehlen, nachricht, fragePruefung, stand, tage, zahlen, bloecke, analysten, zitatFinden, CALL_MAX_ALTER_TAGE, KONSENS_MAX_ALTER_TAGE, PROTOKOLL_MIN, FRAGEN, ARTEN };
})(globalThis);
