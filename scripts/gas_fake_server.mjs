// Yerel test sunucusu: apps-script/Code.gs'yi sahte Google servisleriyle (bellekte e-tablo) çalıştırır,
// docs/ klasörünü yayınlar ve config.js'yi bu sunucuya yönlendirir. Yayına GİTMEZ.
// Kullanım: node scripts/gas_fake_server.mjs apps-script/Code.gs docs 8766
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import crypto from 'node:crypto';

const [, , codePath, docsDir, portArg] = process.argv;
const PORT = Number(portArg || 8766);

// E-tablo, yazılan metni "elle girilmiş gibi" yorumlar: tarih, sayı, formül. Kodun buna karşı korunduğunu sınar.
const parseInput = (v) => {
  if (typeof v !== 'string') return v;
  if (v.startsWith("'")) return v.slice(1);
  if (v.startsWith('=')) return '#FORMUL!' + v;
  if (/^-?\d+(\.\d+)?$/.test(v)) return Number(v);
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return new Date(v + 'T00:00:00+03:00');
  return v;
};
class Range {
  constructor(sh, r, c, nr, nc) { Object.assign(this, { sh, r, c, nr, nc }); }
  getValues() {
    const out = [];
    for (let i = 0; i < this.nr; i++) {
      const row = this.sh.data[this.r - 1 + i] || [];
      const o = [];
      for (let j = 0; j < this.nc; j++) { const v = row[this.c - 1 + j]; o.push(v === undefined ? '' : v); }
      out.push(o);
    }
    return out;
  }
  setValues(v) {
    for (let i = 0; i < v.length; i++) {
      const ri = this.r - 1 + i;
      while (this.sh.data.length <= ri) this.sh.data.push([]);
      for (let j = 0; j < v[i].length; j++) this.sh.data[ri][this.c - 1 + j] = parseInput(v[i][j]);
    }
    return this;
  }
  setValue(x) { return this.setValues([[x]]); }
  setNumberFormat() { return this; }
}
class Sheet {
  constructor(name) { this.name = name; this.data = []; }
  getName() { return this.name; }
  setName(n) { this.name = n; return this; }
  getLastRow() { return this.data.length; }
  getLastColumn() { return Math.max(0, ...this.data.map((r) => r.length)); }
  getMaxRows() { return 1000; }
  getDataRange() { return new Range(this, 1, 1, Math.max(1, this.getLastRow()), Math.max(1, this.getLastColumn())); }
  getRange(r, c, nr = 1, nc = 1) { return new Range(this, r, c, nr, nc); }
  appendRow(a) { this.data.push(a.map(parseInput)); return this; }
  setFrozenRows() { return this; }
  setColumnWidth() { return this; }
  clear() { this.data = []; return this; }
  clearContents() { this.data = []; return this; }
  protect() { this.prot = true; const o = { setDescription: () => o, setWarningOnly: () => o }; return o; }
  getProtections() { return this.prot ? [{}] : []; }
}
class SS {
  constructor(id, name) { this.id = id; this.name = name; this.sheets = [new Sheet('Sayfa1')]; }
  getId() { return this.id; }
  getSheets() { return this.sheets; }
  getSheetByName(n) { return this.sheets.find((s) => s.name === n) || null; }
  insertSheet(n, idx) { const s = new Sheet(n); if (idx === 0) this.sheets.unshift(s); else this.sheets.push(s); return s; }
}
const files = { main: new SS('main', 'Agalar Ski Trip') };
const props = new Map();
const cache = new Map();
const pad = (n) => String(n).padStart(2, '0');
const ctx = {
  console,
  SpreadsheetApp: {
    getActive: () => files.main,
    create: (name) => { const id = 'y' + crypto.randomUUID().slice(0, 6); files[id] = new SS(id, name); return files[id]; },
    openById: (id) => { if (!files[id]) throw new Error('yok'); return files[id]; },
    ProtectionType: { SHEET: 'SHEET' },
  },
  PropertiesService: { getScriptProperties: () => ({ getProperty: (k) => (props.has(k) ? props.get(k) : null), setProperty: (k, v) => props.set(k, String(v)), deleteProperty: (k) => props.delete(k) }) },
  CacheService: { getScriptCache: () => ({ get: (k) => cache.get(k) ?? null, put: (k, v) => { if (v.length > 100000) throw new Error('büyük'); cache.set(k, v); }, remove: (k) => cache.delete(k) }) },
  LockService: { getScriptLock: () => ({ tryLock: () => true, waitLock() {}, releaseLock() {} }) },
  ContentService: { createTextOutput: (s) => ({ s, setMimeType() { return this; } }), MimeType: { JSON: 'json' } },
  Utilities: {
    getUuid: () => crypto.randomUUID(),
    formatDate: (d, tz, fmt) => {
      const t = new Date(d.getTime() + 3 * 3600e3);
      const m = { yyyy: t.getUTCFullYear(), MM: pad(t.getUTCMonth() + 1), dd: pad(t.getUTCDate()), HH: pad(t.getUTCHours()), mm: pad(t.getUTCMinutes()) };
      return fmt.replace(/yyyy|MM|dd|HH|mm/g, (k) => m[k]);
    },
    base64Encode: (b) => Buffer.from(b).toString('base64'),
    computeDigest: (alg, s) => [...crypto.createHash('md5').update(s, 'utf8').digest()],
    DigestAlgorithm: { MD5: 'md5' },
    Charset: { UTF_8: 'utf8' },
  },
  ScriptApp: { getProjectTriggers: () => [], deleteTrigger() {}, newTrigger: () => ({ timeBased() { return this; }, everyHours() { return this; }, create() { return {}; } }), getService: () => ({ getUrl: () => null }) },
  Logger: { log: (m) => console.log('[Logger]', m) },
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(codePath, 'utf8'), ctx, { filename: 'Code.gs' });
const link = ctx.kurulum();
const KEY = props.get('KEY');
console.log('KEY', KEY);

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png' };
http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  const send = (code, body, type = 'application/json') => { res.writeHead(code, { 'Content-Type': type, 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store' }); res.end(body); };
  if (u.pathname === '/api') {
    if (req.method === 'GET') return send(200, ctx.doGet({ parameter: Object.fromEntries(u.searchParams) }).s);
    let b = '';
    req.on('data', (c) => (b += c));
    req.on('end', () => send(200, ctx.doPost({ postData: { contents: b } }).s));
    return;
  }
  if (u.pathname === '/__dump') return send(200, JSON.stringify(Object.fromEntries(Object.entries(files).map(([k, s]) => [k, Object.fromEntries(s.sheets.map((x) => [x.name, x.data]))])), null, 1));
  if (u.pathname === '/__yedek') return send(200, JSON.stringify(ctx.yedekAl()));
  if (u.pathname === '/__geri') return send(200, JSON.stringify(ctx.geriYukle(Number(u.searchParams.get('satir')) || 0)));
  if (u.pathname === '/config.js') return send(200, `window.AST_CONFIG={api:'http://localhost:${PORT}/api'};`, 'text/javascript');
  const f = path.join(docsDir, decodeURIComponent(u.pathname === '/' ? '/index.html' : u.pathname));
  if (!f.startsWith(path.resolve(docsDir)) && !path.resolve(f).startsWith(path.resolve(docsDir))) return send(403, 'no', 'text/plain');
  fs.readFile(f, (err, data) => (err ? send(404, 'yok', 'text/plain') : send(200, data, MIME[path.extname(f)] || 'application/octet-stream')));
}).listen(PORT, '127.0.0.1', () => console.log(`hazır http://localhost:${PORT}/?k=${KEY}`));
