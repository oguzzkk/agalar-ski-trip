/** @OnlyCurrentDoc */
/**
 * Agalar Ski Trip — ortak veri sunucusu (Google Apps Script)
 *
 * Bir Google E-Tablosuna bağlı çalışır (E-Tablo → Uzantılar → Apps Script) ve
 * "Web uygulaması" olarak dağıtılır: Yürüten = Ben, Erişim = Herkes.
 * Kurulum adımları: README.md → "Veri sunucusu kurulumu".
 *
 * İzin: @OnlyCurrentDoc sayesinde kod YALNIZCA bağlı olduğu bu e-tabloya erişir
 * (diğer e-tablolarına, Drive'ına erişim istemez). İkinci izin, saatlik yedeğin arka planda çalışması içindir.
 *
 * Güvenlik: Sitenin kodu herkese açık; veriyi okumak ve yazmak için paylaşım linkindeki
 * ?k= erişim kodu gerekir. Kod, kurulum() çalışınca üretilir ve sadece bu projede saklanır.
 *
 * Yedek (kayıtlar bir hatayla bozulmasın diye):
 *  1. Her yazma işlemi "Kayıt" sayfasına tam haliyle eklenir; bu sayfa hiç silinmez.
 *  2. Silinen evler satırdan kaldırılmaz, "silindi" sütunu doldurulur (geri almak = hücreyi boşalt).
 *  3. Saatte bir, değişiklik varsa tüm veri "Yedekler" sayfasına yeni satır olarak yazılır.
 *  4. Google E-Tablolar'ın kendi sürüm geçmişi (Dosya → Sürüm geçmişi).
 *  Geri yükleme: geriYukle(satırNo) — Yedekler sayfasındaki satırı veriye geri yazar.
 */

const SITE_URL = 'https://oguzzkk.github.io/agalar-ski-trip/';
const TZ = 'Europe/Istanbul';
const T = {ev: 'Evler', oy: 'Oylar', aga: 'Agalar', ayar: 'Ayar', log: 'Kayıt', bilgi: 'Bilgi', yedek: 'Yedekler'};
const HEAD = {
  'Evler': ['id', 'merkez', 'tur', 'baslik', 'url', 'fiyat', 'fiyatTip', 'kap', 'lat', 'lon', 'km', 'not', 'ekleyen', 'eklendi', 'guncellendi', 'silindi'],
  'Oylar': ['kisi', 'tur', 'hedef', 'deger', 'zaman'],
  'Agalar': ['kisi', 'il', 'zaman'],
  'Ayar': ['anahtar', 'deger', 'kisi', 'zaman'],
  'Kayıt': ['zaman', 'kisi', 'islem', 'veri']
};
const TURLER = ['airbnb', 'otel', 'diger'];
const TIPLER = ['toplam', 'gecelik', 'kisi'];

/* ---------------- web uç noktaları ---------------- */

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (!keyOk_(p.k)) return out_({ok: false, err: 'kod'});
  return out_({ok: true, state: state_()});
}

function doPost(e) {
  let req;
  try {
    req = JSON.parse(e.postData.contents);
  } catch (err) {
    return out_({ok: false, err: 'json'});
  }
  if (!keyOk_(req.k)) return out_({ok: false, err: 'kod'});
  const kisi = str_(req.kisi, 30, false);
  if (!kisi) return out_({ok: false, err: 'kisi'});
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return out_({ok: false, err: 'mesgul'});
  try {
    const res = apply_(String(req.op || ''), kisi, req.data || {});
    log_(kisi, req.op, req.data);
    CacheService.getScriptCache().remove('state');
    return out_({ok: true, id: res && res.id, state: state_()});
  } catch (err) {
    return out_({ok: false, err: String((err && err.message) || err)});
  } finally {
    lock.releaseLock();
  }
}

/* ---------------- işlemler ---------------- */

function apply_(op, kisi, d) {
  const now = new Date();
  if (op === 'katil') {
    if (!findRow_(T.aga, function (o) { return o.kisi === kisi; })) {
      sheet_(T.aga).appendRow(row_(T.aga, {kisi: kisi, il: '', zaman: now}));
    }
    return {};
  }
  if (op === 'il') {
    upsert_(T.aga, function (o) { return o.kisi === kisi; }, {kisi: kisi, il: str_(d.il, 40, false), zaman: now});
    return {};
  }
  if (op === 'oy') {
    const tur = d.t === 'r' ? 'r' : 'i';
    const hedef = str_(d.id, 60, false);
    const v = Number(d.v);
    if (!hedef || [1, -1, 0].indexOf(v) < 0) throw new Error('oy');
    upsert_(T.oy, function (o) { return o.kisi === kisi && o.tur === tur && o.hedef === hedef; },
      {kisi: kisi, tur: tur, hedef: hedef, deger: v, zaman: now});
    return {};
  }
  if (op === 'trip') {
    ['giris', 'cikis', 'kisi'].forEach(function (a) {
      if (!(a in d)) return;
      let v = d[a];
      if (a === 'kisi') v = (Number(v) > 0 && Number(v) < 100) ? Math.round(Number(v)) : '';
      else v = /^\d{4}-\d{2}-\d{2}$/.test(String(v || '')) ? String(v) : '';
      upsert_(T.ayar, function (o) { return o.anahtar === a; }, {anahtar: a, deger: v, kisi: kisi, zaman: now});
    });
    return {};
  }
  if (op === 'ilan') {
    const rec = {
      merkez: str_(d.r, 20, false),
      tur: TURLER.indexOf(d.tur) >= 0 ? d.tur : 'diger',
      baslik: str_(d.baslik, 80, false),
      url: /^https:\/\//i.test(String(d.url || '')) ? str_(d.url, 500, false) : '',
      fiyat: num_(d.fiyat, 0, 1e9),
      fiyatTip: TIPLER.indexOf(d.fiyatTip) >= 0 ? d.fiyatTip : 'toplam',
      kap: d.kap ? Math.round(num_(d.kap, 1, 99)) : '',
      lat: num_(d.lat, 30, 46),
      lon: num_(d.lon, 20, 50),
      km: (d.km === null || d.km === undefined || d.km === '') ? '' : num_(d.km, 0, 1000),
      not: str_(d.not, 500, true),
      guncellendi: now
    };
    if (!rec.merkez || !rec.baslik || !(rec.fiyat > 0) || rec.lat === '' || rec.lon === '') throw new Error('eksik');
    if (d.id) {
      const id = str_(d.id, 40, false);
      if (!findRow_(T.ev, function (o) { return o.id === id; })) throw new Error('yok');
      upsert_(T.ev, function (o) { return o.id === id; }, rec);
      return {id: id};
    }
    const nid = 'e' + Utilities.getUuid().replace(/-/g, '').slice(0, 11);
    rec.id = nid;
    rec.ekleyen = kisi;
    rec.eklendi = now;
    rec.silindi = '';
    sheet_(T.ev).appendRow(row_(T.ev, rec));
    return {id: nid};
  }
  if (op === 'ilanSil') {
    const id = str_(d.id, 40, false);
    if (!findRow_(T.ev, function (o) { return o.id === id; })) throw new Error('yok');
    upsert_(T.ev, function (o) { return o.id === id; },
      {silindi: Utilities.formatDate(now, TZ, 'yyyy-MM-dd HH:mm') + ' · ' + kisi, guncellendi: now});
    return {id: id};
  }
  throw new Error('islem');
}

/* ---------------- okuma ---------------- */

function state_() {
  const cache = CacheService.getScriptCache();
  const hit = cache.get('state');
  if (hit) return JSON.parse(hit);
  const ilanlar = rows_(T.ev).filter(function (r) { return r.id && !r.silindi; }).map(function (r) {
    return {
      id: String(r.id), r: String(r.merkez), tur: String(r.tur), baslik: String(r.baslik), url: String(r.url),
      fiyat: Number(r.fiyat) || 0, fiyatTip: String(r.fiyatTip),
      kap: r.kap === '' ? null : Number(r.kap), lat: Number(r.lat), lon: Number(r.lon),
      km: r.km === '' ? null : Number(r.km), not: String(r.not), by: String(r.ekleyen), at: ms_(r.eklendi)
    };
  });
  const oylar = {};
  rows_(T.oy).forEach(function (r) {
    const v = Number(r.deger);
    if (v !== 1 && v !== -1) return;
    const k = String(r.kisi);
    const t = r.tur === 'r' ? 'r' : 'i';
    oylar[k] = oylar[k] || {r: {}, i: {}};
    oylar[k][t][String(r.hedef)] = v;
  });
  const agalar = {};
  rows_(T.aga).forEach(function (r) { if (r.kisi) agalar[String(r.kisi)] = {il: String(r.il || '')}; });
  const trip = {};
  rows_(T.ayar).forEach(function (r) {
    const a = String(r.anahtar);
    if (a === 'giris' || a === 'cikis') trip[a] = day_(r.deger);
    else if (a === 'kisi') trip.kisi = Number(r.deger) || null;
  });
  const s = {ilanlar: ilanlar, oylar: oylar, agalar: agalar, trip: trip, t: Date.now()};
  try { cache.put('state', JSON.stringify(s), 15); } catch (err) { /* 100 KB üstü önbelleğe girmez */ }
  return s;
}

/* ---------------- yedek ---------------- */

/** Saatlik tetikleyici çağırır: veri değiştiyse tüm veriyi "Yedekler" sayfasına yeni satır olarak yazar. */
function yedekAl() {
  const props = PropertiesService.getScriptProperties();
  const dump = {};
  [T.ev, T.oy, T.aga, T.ayar].forEach(function (n) { dump[n] = sheet_(n).getDataRange().getValues(); });
  const json = JSON.stringify(dump);
  const h = Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, json, Utilities.Charset.UTF_8));
  if (props.getProperty('YEDEK_SON') === h) return 'değişiklik yok';
  const parts = [];
  for (let i = 0; i < json.length; i += 45000) parts.push("'" + json.slice(i, i + 45000));
  yedekSheet_().appendRow([new Date(), dump[T.ev].length - 1, dump[T.oy].length - 1, dump[T.aga].length - 1].concat(parts));
  props.setProperty('YEDEK_SON', h);
  return 'yedeklendi';
}

function yedekSheet_() {
  const ss = SpreadsheetApp.getActive();
  let s = ss.getSheetByName(T.yedek);
  if (!s) {
    s = ss.insertSheet(T.yedek);
    s.appendRow(['zaman', 'ev', 'oy', 'aga', 'veri (JSON, parça 1)', 'parça 2', 'parça 3', 'parça 4', 'parça 5']);
    s.setFrozenRows(1);
  }
  return s;
}

/** Yedekler sayfasındaki bir satırı (varsayılan: son satır) veriye geri yazar. Önce şimdiki hali yedekler. */
function geriYukle(satir) {
  const props = PropertiesService.getScriptProperties();
  const s = yedekSheet_();
  const r = Number(satir) > 1 ? Number(satir) : s.getLastRow();
  const row = s.getRange(r, 1, 1, s.getLastColumn()).getValues()[0];
  const dump = JSON.parse(row.slice(4).filter(function (c) { return c !== ''; }).join(''));
  props.deleteProperty('YEDEK_SON');
  yedekAl();
  Object.keys(dump).forEach(function (n) {
    const sh = sheet_(n);
    sh.clearContents();
    const vals = dump[n].map(function (rr) { return rr.map(cell_); });
    if (vals.length) sh.getRange(1, 1, vals.length, vals[0].length).setValues(vals);
  });
  CacheService.getScriptCache().remove('state');
  log_('sistem', 'geriYukle', {satir: r});
  return 'geri yüklendi: satır ' + r;
}

/* ---------------- kurulum ---------------- */

/** Bir kez çalıştır: sayfaları, erişim kodunu ve saatlik yedeği kurar. */
function kurulum() {
  const ss = SpreadsheetApp.getActive();
  [T.ev, T.oy, T.aga, T.ayar, T.log].forEach(sheet_);
  [ss.getSheetByName(T.log), yedekSheet_()].forEach(function (s) {
    if (!s.getProtections(SpreadsheetApp.ProtectionType.SHEET).length) {
      s.protect().setDescription('Yedek/kayıt: elle değiştirme').setWarningOnly(true);
    }
  });
  const props = PropertiesService.getScriptProperties();
  if (!props.getProperty('KEY')) props.setProperty('KEY', Utilities.getUuid().replace(/-/g, '').slice(0, 12));
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'yedekAl') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('yedekAl').timeBased().everyHours(1).create();
  yedekAl();
  const link = SITE_URL + '?k=' + props.getProperty('KEY');
  let b = ss.getSheetByName(T.bilgi);
  if (!b) {
    const bos = ss.getSheets().filter(function (s) { return /^(Sayfa1|Sheet1)$/.test(s.getName()) && s.getLastRow() === 0; })[0];
    b = bos ? bos.setName(T.bilgi) : ss.insertSheet(T.bilgi, 0);
  }
  b.clear();
  b.getRange(1, 1, 7, 2).setValues([
    ['Agalara gönderilecek link', link],
    ['Yedekler', 'Saatte bir, değişiklik varsa tüm veri "Yedekler" sayfasına yeni satır olarak yazılır.'],
    ['Kayıt', 'Her ekleme, oy ve silme yapanın adıyla "Kayıt" sayfasına eklenir; bu sayfa hiç silinmez.'],
    ['Silinen evler', 'Evler sayfasında "silindi" sütunu dolu olanlar. Geri almak için o hücreyi boşalt.'],
    ['Uyarı', 'Sütunların sırasını ve başlıklarını değiştirme; site bu sırayla okur.'],
    ['Geri yükleme', 'Apps Script\'te geriYukle fonksiyonu: Yedekler sayfasındaki satırı veriye geri yazar.'],
    ['Kurulum', new Date()]
  ]);
  b.setColumnWidth(1, 200);
  b.setColumnWidth(2, 640);
  Logger.log('Paylaşım linki: ' + link);
  return link;
}

/* ---------------- yardımcılar ---------------- */

function sheet_(name) {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName(name);
  if (!sh) {
    sh = ss.insertSheet(name);
    sh.getRange(1, 1, 1, HEAD[name].length).setValues([HEAD[name].map(cell_)]);
    sh.setFrozenRows(1);
  }
  return sh;
}

function rows_(name) {
  const vals = sheet_(name).getDataRange().getValues();
  return vals.slice(1)
    .filter(function (r) { return r.some(function (c) { return c !== ''; }); })
    .map(function (r) { return obj_(name, r); });
}

function obj_(name, r) {
  const o = {};
  HEAD[name].forEach(function (h, i) { o[h] = r[i] === undefined ? '' : r[i]; });
  return o;
}

/** Değerleri e-tablonun "yazılmış gibi" yorumlamasına karşı korur: metin hep metin kalır. */
function cell_(v) {
  if (v === null || v === undefined) return '';
  if (v instanceof Date || typeof v === 'number' || typeof v === 'boolean') return v;
  const s = String(v);
  return s === '' ? '' : "'" + s;
}

function row_(name, o) {
  return HEAD[name].map(function (h) { return cell_(o[h]); });
}

function findRow_(name, match) {
  const vals = sheet_(name).getDataRange().getValues();
  for (let r = 1; r < vals.length; r++) {
    if (match(obj_(name, vals[r]))) return r + 1;
  }
  return 0;
}

function upsert_(name, match, patch) {
  const sh = sheet_(name);
  const vals = sh.getDataRange().getValues();
  const head = HEAD[name];
  for (let r = 1; r < vals.length; r++) {
    const o = obj_(name, vals[r]);
    if (match(o)) {
      const merged = head.map(function (h) { return cell_(h in patch ? patch[h] : o[h]); });
      sh.getRange(r + 1, 1, 1, head.length).setValues([merged]);
      return r + 1;
    }
  }
  sh.appendRow(row_(name, patch));
  return sh.getLastRow();
}

function log_(kisi, op, data) {
  let s = '';
  try { s = JSON.stringify(data || {}); } catch (err) { s = '?'; }
  sheet_(T.log).appendRow([new Date(), cell_(kisi), cell_(String(op || '')), cell_(s.slice(0, 45000))]);
}

function str_(v, max, multiline) {
  let s = String(v === null || v === undefined ? '' : v);
  s = multiline ? s.replace(/[\u0000-\u0009\u000b-\u001f]/g, ' ') : s.replace(/[\u0000-\u001f]/g, ' ');
  return s.trim().slice(0, max);
}

function num_(v, min, max) {
  const n = Number(v);
  if (!isFinite(n) || n < min || n > max) return '';
  return Math.round(n * 1e5) / 1e5;
}

function day_(v) {
  if (v instanceof Date) return Utilities.formatDate(v, TZ, 'yyyy-MM-dd');
  const s = String(v || '');
  return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : '';
}

function ms_(v) {
  if (v instanceof Date) return v.getTime();
  const t = Date.parse(String(v || ''));
  return isFinite(t) ? t : null;
}

function keyOk_(k) {
  const key = PropertiesService.getScriptProperties().getProperty('KEY');
  return !!key && typeof k === 'string' && k === key;
}

function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
