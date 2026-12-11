# Agalar Ski Trip

Yılbaşı kayak tatili için ortak harita. Bilerek sade: iki sekme ve bir düğme.

- **Merkezler:** Türkiye'deki kayak merkezleri karlı kabartma haritada (büyükler varsayılan, küçükler bir tıkla).
- **Evler:** eklenen bütün evler, en yenisi üstte.
- **+ Ev ekle:** ilanın linki, fiyatı, kaç kişilik olduğu ve haritada konumu. Herkes anında görür.

Haritanın sağ üstünde iki görünüm var: **Yükselti** (karlı kabartma) ve **Normal harita** (OpenStreetMap; yollar, köyler, binalar). Konum seçerken Normal harita kendiliğinden açılır, böylece ev ilandaki haritayla aynı yere konur.

Hesap ya da isim gerekmez: linki alan girer, ekler.

- **Site:** https://oguzzkk.github.io/agalar-ski-trip/
- **Erişim:** agalara bu adresi gönder; kod ya da hesap gerekmez. Adresi bilen herkes ev ekleyip silebilir
  (bilerek böyle: erişim kodu 2026-12-11'de sadelik için kaldırıldı). Bir şey bozulursa aşağıdaki yedeklerden geri alınır.

## Nasıl çalışıyor

| Parça | Nerede | Ne yapar |
|---|---|---|
| Site | `docs/` → GitHub Pages | Harita, form, hesaplamalar. Sadece dosya sunar, veri saklayamaz. |
| Veri sunucusu | `apps-script/Code.gs` → Google Apps Script (Gmail hesabındaki bir E-Tablo'ya bağlı) | Evleri E-Tablo'da tutar; siteye JSON verir. |
| Harita verisi | `docs/data`, `docs/img` | OSM'den pist/lift/yol/köy, uydu verisinden kabartma (`scripts/` üretir). |

GitHub Pages yalnızca dosya sunduğu için girilen bilgileri saklayamıyor; bu yüzden veri, hesabındaki bir Google
E-Tablosunda duruyor. Arkadaşların hiçbir hesaba ihtiyaç duymaz.

## Veri sunucusu kurulumu (bir kez, ~5 dk)

1. Gmail hesabıyla <https://sheets.new> → boş tabloya **Agalar Ski Trip** adını ver.
2. **Uzantılar → Apps Script** → açılan editördeki kodu sil, `apps-script/Code.gs` içeriğini yapıştır → **Kaydet**.
3. Üstteki fonksiyon listesinden `kurulum` seç → **Çalıştır** → izin ekranında hesabını seç →
   "Google bu uygulamayı doğrulamadı" uyarısında **Gelişmiş → ...(güvenli değil) sayfasına git → İzin ver**.
   İzin ekranında iki madde olmalı: *yalnızca bu e-tablo* (kodun başındaki `@OnlyCurrentDoc`) ve *sen yokken
   çalışma* (saatlik yedek için). "Tüm e-tabloların" yazıyorsa onaylama: kod değişmiş demektir.
4. **Dağıt → Yeni dağıtım** → tür: **Web uygulaması** · Yürütme: **Ben** · Erişimi olanlar: **Herkes** → **Dağıt** →
   çıkan **Web uygulaması URL'sini** (`.../exec`) kopyala.
5. Bu URL'yi `docs/config.js` içine yaz (`api: '...'`) ve push et (ya da Claude'a ver). Agalara site adresini
   gönder.

`Code.gs`'yi sonradan değiştirirsen: **Dağıt → Dağıtımları yönet → kalem → Sürüm: Yeni sürüm → Dağıt** (URL aynı kalır).

## Yedekler (kayıtlar bir hatayla bozulmasın diye)

1. **Kayıt sayfası:** her ekleme, düzenleme ve silme, geldiği cihazın etiketiyle (`cihaz-xxxx`) ve tam veriyle eklenir; site bu sayfayı hiç silmez.
2. **Silme geri alınabilir:** "Sil" satırı kaldırmaz, `Evler` sayfasındaki `silindi` sütununu doldurur. Geri almak = o hücreyi boşalt.
3. **Saatlik anlık görüntü:** değişiklik varsa tüm veri aynı tablodaki **Yedekler** sayfasına yeni satır olarak yazılır
   (ayrı dosya yok; kod yalnızca bu tabloya erişebiliyor). Kayıt ve Yedekler sayfaları elle değiştirilince uyarı verir.
   Geri yüklemek: Apps Script'te `geriYukle` fonksiyonu (varsayılan son satır; önce mevcut hali de yedekler).
   Dosyanın tamamı silinirse Drive çöp kutusunda 30 gün durur.
4. **Google'ın sürüm geçmişi:** Dosya → Sürüm geçmişi.

## Veri yapısı (E-Tablo sayfaları — sütun sırasını değiştirme)

| Sayfa | Sütunlar |
|---|---|
| Evler | id, merkez, tur (airbnb/otel/diger), baslik, url, fiyat, fiyatTip (toplam/gecelik/kisi), kap, lat, lon, km, not, ekleyen, eklendi, guncellendi, silindi |
| Oylar, Agalar, Ayar | eski sürümden (oy, il, tarih); site artık kullanmıyor, sunucu hâlâ kabul ediyor |
| Kayıt | zaman, kisi, islem, veri (JSON) |

İsim sorulmaz; `ekleyen` sütununa ve Kayıt sayfasına görünmez bir cihaz etiketi yazılır. Linki olan herkes yazabildiği
için linki sadece agalarla paylaş.

## Yerelde deneme

```bash
node scripts/gas_fake_server.mjs apps-script/Code.gs docs 8768
```

`Code.gs`'yi bellekteki sahte bir E-Tablo ile çalıştırır; `http://localhost:8768/` aç. `/__dump` tabloları, `/__yedek` yedeği, `/__geri` geri yüklemeyi gösterir.

## Harita verisini yeniden üretme

```bash
cd scripts
RAW=/tmp/agalar_raw   # ham indirmeler repo dışında kalsın
uv run --with requests python -I 01_fetch_ski.py $RAW
uv run python -I 02_cluster.py $RAW
uv run --with requests python -I 03c_fetch_detail_batch.py resorts_config.json $RAW   # 03: merkez merkez, 03c: tek sorgu
uv run --with requests python -I 03b_fetch_meta.py $RAW
uv run --with requests python -I 04_fetch_dem.py resorts_config.json $RAW
uv run --with numpy --with pillow --with shapely --with pyshp python -I 05_relief.py resorts_config.json $RAW ../docs $RAW
uv run --with numpy --with shapely --with pyshp python -I 06_data.py resorts_config.json $RAW $RAW ../docs
```

Merkez eklemek/çıkarmak: `resorts_config.json`. Overpass yoğunsa 03 yedek sunuculara geçer, 03c hepsini tek sorguda çeker.

## Kaynaklar ve sınırlar

- Pist, lift, yol, köy, otel, zirve ve "Normal harita" görünümü: **© OpenStreetMap katkıcıları (ODbL)**, Aralık 2026.
- İl sınırları, göller: **Natural Earth** (kamu malı). Kabartma ve rakım: **AWS Terrain Tiles** (SRTM vb.).
- Pist km'si yalnızca OSM'de çizili pistlerden hesaplanır; bazı küçük merkezlerin pisti hiç çizili değil.
  Rakımlar uydu verisinden (±10–30 m). Mesafeler kuş uçuşu.
- Aynı haritanın Claude hesabı gerektiren ilk sürümü claude.ai'de duruyor; ortak kullanım için bu site esas.
