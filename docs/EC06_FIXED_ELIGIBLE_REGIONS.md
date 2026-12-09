# EC-06 — Dönüşüme uygun sabit decoder bölgeleri

8 Aralık 2026. EC-05'te rehberli model iki kez desteklenen aile bulunmayan bölgeyi seçti. Bu deney her çağrıya tek bir önceden sabitlenmiş ve gerçek EDA ile doğrulanmış bölge verir. Amaç, bölge uygunluğu ve bölge seçimi kaynaklı kayıplar giderildiğinde modelin kapsamı geçerli, farklı bir ifade üretebilmesini ölçmektir.

## Deney düzeni

EC-05'teki CV32E40P v1.8.3 RV32IMFC compressed decoder snapshot'ı kullanıldı. Desteklenen dönüşüm ailesi bulunan konumlar kaynak sırasına kondu. EC-05 deterministik kolunda düzenlenen dört konum çıkarıldı. Kalan her farklı özgün ifade için ilk konum alındı. Bu kural altı bölge verdi. Ön seçim PPA değerlerine göre yapılmadı. Dört kollu koşudan önce liste ve bütçe dosyaya yazıldı. [Bölge planı](../configs/cv32e40p_ec06_region_schedule.json) · [Koşu öncesi kayıt](../artifacts/ec06/20261208-eligible-regions/pre-registration.json).

| Sıra | Kaynak satırı | Özgün ifade |
|---|---:|---|
| 1 | 71 | `instr_i[12:5] == 8'b0` |
| 2 | 230 | `instr_i[11:7] == 5'b0` |
| 3 | 292 | `instr_i[6:2] == 5'b0` |
| 4 | 438 | `instr_i[12] == 1'b1` |
| 5 | 505 | `instr_i[12] == 1'b0` |
| 6 | 599 | `instr_i[1:0] != 2'b11` |

- Yerel üretici profiline eklenen isteğe bağlı bölge planı v1, referans snapshot SHA-256'sını ve sıralı bölge kimliklerini bağlar. Native Slang kataloğunda herhangi bir konum veya uygunluk uyuşmazlığı, ilgili denemeyi çağrı gönderilmeden reddettirir. Bölgeyi başka bir bölgeyle tamamlama yoktur. Geçerli slot başına tek bölge verilir. Plansız seçim ve onarım profilleri önceki sözleşmelerini kullanır.
- Deterministik D kolu üç model kolundan önce çalışır. Altı kaynak düzenlemesinin EQY, mapped proof ve artefakt bağını geçmesi ön koşuldur. Altı bölgenin aynı karşılaştırma → reduction ailesine ait olması bu çalışmanın kapsamını sınırlar.
- A serbest, B PROPOSE/ABSTAIN, C aile rehberli. C istemi dönüşüm ailesini ve donanım koşullarını taşır. Deterministik değiştirme metni, D kolunun sonuçları veya geçmiş hazır adaylar üç model istemine dahil edilmez. Her kol kendi denemelerinin mevcut geri bildirimini taşır.
- Karşılaştırılan model girdileri, istem biçimi ve o kolun önceki deneme durumları bakımından farklıdır. Üç kol aynı Qwen2.5-Coder 1.5B Instruct Q4_K_M, llama.cpp b12753, dört CPU thread, 16.384 context, 768 çıktı token sınırı ve seed dizisini kullanır. Her kol altı deneme, deneme başına 110 s ve toplam 690 s ile sınırlıdır. FPU=1, ZFINX=0, Nangate45 typical, aynı SDC ve 255 µm² üst sınırında minimum data arrival hedefi kullanılır.
- EC-05 ile bölge havuzu ve çağrı başına bölge sayısı farklıdır. Çalışmalar arası kıyas betimseldir. EC-06 içindeki üç model kolu aynı altı slotu paylaştı. Altı deneme, tek modül, tek dönüşüm ailesi ve tek model sonuçların genellenmesini sınırlar.

## Sonuçlar

| Ölçüm | A · Serbest | B · Benzersiz/ABSTAIN | C · Rehberli | D · Deterministik |
|---|---:|---:|---:|---:|
| Gerçek model çağrısı | 6 | 6 | 6 | 0 |
| Geçerli JSON kararı | 6/6 | 6/6 | 6/6 | 6/6 |
| PROPOSE | 6/6 | 2/6 | 4/6 | 6/6 |
| ABSTAIN | 0/6 | 4/6 | 2/6 | 0/6 |
| Birebir referans tekrarı | 5/6 | 2/6 | 1/6 | 0/6 |
| Scope PASS | 6/6 | 2/6 | 4/6 | 6/6 |
| Farklı ve benzersiz ifade | 1/6 | 0/6 | 3/6 | 6/6 |
| Kabul edilen lint ve elaboration PASS | 1/6 | 0/6 | 3/6 | 6/6 |
| EQY'ye ulaşan | 1/6 | 0/6 | 3/6 | 6/6 |
| EQY PASS / FAIL | 0/1 / 1/1 | — | 1/3 / 2/3 | 6/6 / 0/6 |
| Mapped proof ve bağ PASS | 0/6 | 0/6 | 1/6 | 6/6 |
| Ölçülmüş iyileşme / ölçülmüş eşitlik | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 1/6 | 5/6 / 1/6 |

Oranların paydası altı denemedir. EQY verdict paydası koşulan EQY sayısıdır. EQY UNKNOWN, TIMEOUT ve ERROR sayıları sıfır. Scope PASS, aynı ifadeyi aynen döndüren kapsamı doğru yanıtları içerir. Yapısal olarak farklı ve kapsamı geçerli ifade EQY'den önceki ölçümdür. A ve C'nin üç başarısız adayında gerçek RTL işlev farkı doğrulandı. Decoder lint'inin PASS_WITH_WARNINGS kararı mevcut UNUSEDPARAM sözleşmesine dayanır. [Aday ve aşama bazında kayıt](../artifacts/ec06/20261208-eligible-regions/browser/comparison.json).

| Kol | Girdi / çıktı token toplamı | Model süresi (s) | Referans / aday EDA süresi (s) | Koşu süresi (s) |
|---|---:|---:|---:|---:|
| A | 4.144 / 404 | 24,877 | 1,927 / 1,549 | 28,927 |
| B | 4.229 / 225 | 21,546 | 1,905 / — | 24,039 |
| C | 4.661 / 316 | 25,820 | 2,010 / 5,805 | 34,214 |
| D | — | — | 1,901 / 18,110 | 20,856 |

D'nin sağlayıcı toplamı 0,003330 s. Her model kolunda altı çağrının token ve süre verisi mevcut. EDA süresi değerlendirilen adayları toplar. Kısa istemler, CPU yükü ve çalışma sırası duvar saati farklarını etkileyebilir. RTX 3050 Ti için sürücü erişimi açılmadı. Yerel deney CPU ile tamamlandı.

### Canlı model adayları

C kolunda 71. satırdaki `instr_i[12:5] == 8'b0` ifadesi `instr_i[12:5] == 8'b0 ? 1'b1 : 1'b0` olarak yeniden yazıldı. EQY ve mapped proof PASS. Referans ve adayda standard-cell alanı 249,774 µm², varış 0,719303 ns, hücre sayısı 248. Karar `VERIFIED_NO_IMPROVEMENT`. Aday, rehberli profilden geldi. Tercih ettiği koşullu ifade rehberde önerilen reduction dönüşümünden farklıydı.

| Kol ve slot | Değişiklik | Özgün RTL replay |
|---|---|---|
| A · 6 | `instr_i[1:0] != 2'b11` → `instr_i[1:0] == 2'b11` | `instr_i=0` için `is_compressed_o` 1 → 0 |
| C · 5 | `instr_i[12] == 1'b0` → `instr_i[12] == 1'b0 ? 1'b0 : 1'b1` | `instr_i=36866` için `illegal_instr_o` 0 → 1, `instr_o` 1048691 → 103 |
| C · 6 | `instr_i[1:0] != 2'b11` → `instr_i[1:0] == 2'b00` | `instr_i=51265` için `is_compressed_o` 1 → 0 |

Üçünde native EQY FAIL ve tam özgün RTL replay PASS. Seçim ve PPA yalnız formel PASS adaylara açık kaldı. [Replay ve mapped kanıt karmaları](../artifacts/ec06/20261208-eligible-regions/source-proof-audit.json).

### Deterministik karşılaştırma

| Slot | Alan (µm²) | Data arrival (ns) | Sonuç |
|---|---:|---:|---|
| Referans | 249,774 | 0,719303 | Başlangıç |
| 1 · satır 71 | 250,838 | 0,648357 | Seçildi |
| 2 · satır 230 | 250,838 | 0,648357 | Aynı en iyi ölçüm |
| 3 · satır 292 | 250,838 | 0,648357 | Aynı en iyi ölçüm |
| 4 · satır 438 | 249,774 | 0,719303 | Referansla aynı |
| 5 · satır 505 | 252,168 | 0,666281 | Kısıt içinde iyileşme |
| 6 · satır 599 | 253,232 | 0,669309 | Kısıt içinde iyileşme |

Seçilen aday `~|(instr_i[12:5])` düzenlemesidir. Veri varışı %9,86 azaldı ve standard-cell alanı %0,43 büyüdü. EC-05'teki farklı kaynak satırında seçilen aday aynı alan ve varış değerlerini vermişti. Bu sonuç kaynak ifadesine bağlı teknoloji eşleme ve post-synthesis STA kapsamındadır. Tablodaki her aday, aynı referansa karşı tek bağımsız düzenleme içerir.

Gerçek tarayıcı koşusunda sekiz ekran görüntüsü ve 99 API kanıtı kaydedildi. Bölge planı, iş/sonuç SHA-256 bağları ve D kolunun canlı çağrılardan önce tamamlandığı denetlendi. Üç model kolunun 18 istem gövdesi native sonuçtan yeniden oluşturuldu ve kayıtlı SHA-256 değerleriyle birebir eşleşti. [Tarayıcı özeti](../artifacts/ec06/20261208-eligible-regions/browser/browser-summary.json) · [İstem denetimi](../artifacts/ec06/20261208-eligible-regions/browser/prompt-provenance.json) · [Rehberli kol aktivitesi](../artifacts/ec06/20261208-eligible-regions/browser/activity-guided.png) · [Bölge editörü](../artifacts/ec06/20261208-eligible-regions/browser/editor.png).

## Tekrarlama

```bash
source scripts/environment.sh
node frontend/tests/browser-region-study.mjs artifacts/ec06/browser-reproduction ec06
"$RTL_ENGINE_PYTHON" -m scripts.audit_transformation_study artifacts/ec06/browser-reproduction
bash scripts/run_checks.sh
```

Playwright 1.57.0 için `RTL_PLAYWRIGHT_MODULE` ve gerektiğinde `PLAYWRIGHT_BROWSERS_PATH` verilebilir. Tarayıcı testi loopback üzerinde ayrı çalışma dizini ve SQLite deposu açar. Workbench'te profilleri elle açmak için `scripts.run_workbench_models` modülünün `--ec06` bayrağı kullanılabilir.

## Regresyon

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile bitti. **784 Python testi** (778 önceki, 6 yeni), **15 JavaScript testi** ve **22 Chromium rotası** geçti. Pytest XML'de hata, başarısızlık ve atlama sıfır. Yedi teknoloji karşılaştırmasının metrikleri EC-05 ile birebir aynı. 14 mapped/binding PASS, yedi negatif kaynak replay ve 341 upstream dosyanın bütünlüğü doğrulandı. Bağımsız tarihsel denetim 8.144 sağlam dosyayı ve aynı altı metadata uyuşmazlığını kaydetti. Tarihsel durum `ERROR`, CG-C `PARTIAL`. [Tam koşu özeti](../artifacts/validation/20261208T095507Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261208T095507Z_2/pytest.xml) · [Bağımsız denetim](../artifacts/validation/20261208T095507Z_2/ec06_regression_audit.json) · [22 rota](../artifacts/ec06/20261208-22-routes/browser-summary.json) · [Kanıt SHA listesi](../artifacts/ec06/evidence.sha256).

## Sıradaki mühendislik işi

Model, uygunluk sorunu giderildiğinde farklı adaylar üretti. Gözlenen hatalar karşılaştırma yönünün ters çevrilmesi ve eşitsizlik yerine daha dar bir koşul yazılmasıydı. Bir sonraki kontrollü çalışma, serbest ifade ile bölgeye bağlanmış tipli dönüşüm seçimini karşılaştırabilir. Model açık bir işlem ve bölge kimliği seçer veya çekilir. Motor desteklenen işlemi kaynak snapshot'ına uygular ve her adayı aynı formal ve PPA zincirinden geçirir. Modelin deterministik karşılaştırmaya ne kattığı, yeni bölge ve dönüşüm ailelerinde ayrıca ölçülmelidir. SCI-E yöntemi açık ve CG-C PARTIAL.
