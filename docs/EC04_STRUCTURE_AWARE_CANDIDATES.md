# EC-04 — Yapısal RTL ifade bölgelerinden aday üretimi

7 Aralık 2026. Hedef, canlı modelin kabul zincirine girebilecek RTL adayı üretme oranını ölçmek. Bu aşama, bölge çıkarımı ve aday uygulama mekanizmasını sınar. SCI-E algoritması seçimi açıktır.

## Bölge sözleşmesi

- Başarılı Yosys elaboration ve HKL ile bağlı kaynak snapshot'ı, Slang 12'nin elaborated AST'siyle ayrıca incelenir. Slang ve HKL'nin üst modül portları yön, genişlik ve signedness açısından uyuşmalıdır. Derleme dosyaları, include yolları, define'lar ve parametre override'ları çalışmanın snapshot'ından alınır.
- İlk sürüm continuous assignment ve `always_comb` içindeki atamalarda sağ tarafı, tek ifadeli `if` koşullarını ve `case` seçicilerini kapsar. Boolean, aritmetik, mux, decoder ve koşullu ifadeler bu konumlarda gözlenebilir. Case etiketleri ve çevre kontrol ifadeleri bağlam olarak kaydedilir. Bildirim, arayüz, case dalının tamamı veya bütün blok uygulama kapsamında değildir. Tekrarlanan birebir kaynak metinleri sayılır.
- Deterministik `r_<24 hex>` kimliği protokol sürümünü, snapshot'ı, HKL bağlamını, dosyayı, üst modülü, bayt konumunu, ifade rolünü ve özgün metin SHA'sını bağlar. Satır ve sütun 1 tabanlıdır. Bitiş konumu hariçtir. Ham Slang adresleri kimliğe girmez. Katalog Slang JSON, sürüm ve tanı loglarının SHA bağlarını taşır.
- Katalog ifade kaynağını, AST türünü, operatörleri, elaborated etki ve kaynak tipini, okunan ve atanan sembolleri, aktif örnek bağlamını ve enclosing kontrolleri verir. Desteklenmeyen veya bilinmeyen ifade tipi düzenlemeye açılmaz. Kaynak kapsamı bu pilotta üst modülün hedef dosyasıdır.

## Uygulama ve doğrulama

`region_edits_v1` yerel llama.cpp rotasının isteğe bağlı biçimidir. İstem en çok dört bölgenin özgün ifadesini ve yapısal bağlamını taşır. Model bir teklifli bölge kimliği ve bir replacement expression döndürür. Modelin gördüğü bağlamda modül arayüzü, hedef, parametreler, ölçüm kısıtları, gerçek son aday özetleri ve varsa replay verisi bulunur. Tam modül, hazır optimize aday ve diğer kaynak dosyaları isteme eklenmez. Aktif bölge kaynağında olmayan tanımlayıcılar ve ifade dışı işlemler reddedilir.

Motor orijinal kaynak ve bölge SHA'larını kontrol eder. Bir aday yalnız tek bölgede düzenleme içerebilir. Uygulama dışındaki baytlar aynen yeniden kullanılır. Ayrı aday snapshot'ına geçmeden önce uygulama ikinci kez doğrulanır. Aday lint ve Yosys elaboration'dan geçerse Slang, düzenlenen konumda ifade tipini, bit genişliğini ve signedness'i yeniden karşılaştırır. Güvenli aday kapsamı, duplicate denetimi, port kontrolü, gerçek EQY, özgün replay, mapped proof, post-synthesis STA, artefakt bağı, kısıt ve sıralama kapıları korunur. Model yorumları native verdict'i değiştirmez. Bölge onarımı önceki uygun snapshot'ta yeni katalog kullanır. Karşı örnek yalnız özgün replay ile doğrulandığında taşınır.

## Kontrollü pozitif ve negatif örnekler

| Modül | Pozitif düzenleme | Negatif düzenleme |
|---|---|---|
| ALU | Toplam operandlarını değiştirme. EQY ve mapped proof PASS. | Toplama yerine çıkarma. EQY FAIL ve özgün replay PASS. |
| 8 bit MUX | Seçiciyi tersleyip dal sırasını değiştirme. EQY ve mapped proof PASS. | Dal sırasını değiştirme. EQY FAIL ve özgün replay PASS. |
| CV32E40P popcount | Son toplamın operandlarını değiştirme. EQY ve mapped proof PASS. | Son toplamı çıkarma. Ham EQY FAIL, birincil girişleri eksik partition izi, özgün replay UNKNOWN. Nihai eşdeğerlik UNKNOWN. |

Pozitiflerde mapped artefakt bağı PASS. Bu düzenlemeler kontrollü araç testleridir. Sonuçlar model önerisi veya optimizasyon kazanımı olarak sayılmaz. [Yerel kontrol çalışma dizinleri](../artifacts/ec04/20261207-controls-verified).

Ayrı ALU onarım kontrolünde kasıtlı çıkarma adayı EQY FAIL ve özgün replay PASS verdi. İki farklı satır aynı `a - b` ifadesini taşıdı ve farklı bölge kimlikleri aldı. Onarım, tanığa bağlı aday snapshot'ının doğru bölgesine uygulandı. Onarılan aday EQY ve artefakt bağı PASS aldı. Aynı referansın bağımsız Slang elaboration tekrarı dokuz bölgenin normalize katalog içeriğini ve kimliklerini birebir üretti. [Replay kontrolü](../artifacts/ec04/20261207-region-replay-verified/summary.json) · [Katalog tekrarı](../artifacts/ec04/20261207-region-replay-verified/determinism.json).

## Eşit bütçeli canlı deney

Sabit CV32E40P v1.8.3 RV32IMFC compressed decoder. FPU=1, ZFINX=0. Aynı snapshot, Nangate45 typical, aynı SDC, 255 µm² alan sınırı ve varış süresini azaltma hedefi. Her kol iki aday çağrısı, toplam 330 s, aday başına 150 s, 768 çıktı token, aynı örnekleme sıcaklığı ve seed dizisi. İki ayrı model rolü veya Reviewer kullanılmadı. llama.cpp b12753 ve Qwen2.5-Coder 1.5B Instruct Q4_K_M CPU yolunda tek loopback deployment. Kollar aynı deployment'ta ardışık çalışır. Süre, ölçülen duvar saatidir. Önbellek durumu ve eşzamanlı regresyon yükü süre karşılaştırmasını etkileyebilir.

Tam modül, tekil metin ve numaralı satır biçimleri korunur. Daha önceki EC-03 pilot ve kol kayıtları, aynı bütçe ve aynı çağrı koşulları sağlanmadığından tarihsel kanıttır. Hazır `boolean_control` adayı bağımsız çağrılarda kullanılmaz.

| Yöntem | Yapılandırılmış | Uygulandı | Scope PASS | Lint | EQY | Duplicate | Timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tam modül | 0/2 | Uygulanamaz | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 |
| Tekil metin | 2/2 | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 | 0/2 |
| Numaralı satır | 1/2 | 1/2 | 0/2 | 0/2 | 0/2 | 0/2 | 1/2 |
| Yapısal bölge | 2/2 | 2/2 | 2/2 | 0/2 | 0/2 | 2/2 | 0/2 |

Tablonun paydası ilgili kolun iki canlı çağrısıdır. Yapılandırılmış yanıt sayısı kapanan ve protokol yapısını karşılayan yanıtları içerir. Uygulama sayısına özgün metni aynen üreten düzenlemeler dahildir. Lint ve EQY sütunları araca ulaşmayı ölçer. Elaboration PASS, mapped proof PASS ve verified improvement dört kolda da çağrı başına 0/2. Çalıştırılan aday lint ve EQY başına PASS paydaları 0 olduğu için bu oranlar hesaplanmadı. Referans lint ve ölçümü aday oranlarına dahil edilmez. [Pay, payda ve deneme bazında gerçek kayıt](../artifacts/ec04/20261207-matched-verified/comparison.json).

| Yöntem | Giriş token ort. | Çıkış token ort. | Model ort. (s) | Deney toplamı (s) |
|---|---:|---:|---:|---:|
| Tam modül | 6.360 (2/2) | 768 (2/2) | 74,562 | 154,731 |
| Tekil metin | 6.505 (2/2) | 91 (2/2) | 41,924 | 86,201 |
| Numaralı satır | 8.858 (1/2) | 396 (1/2) | 89,658 | 181,674 |
| Yapısal bölge | 1.552 (2/2) | 66 (2/2) | 13,630 | 29,692 |

Numaralı satır timeout çağrısında token sayısı yok. Diğer çağrılarda kullanım sağlayıcı cevabından geldi. Yapısal bölge kolunun gözlenen ortalama girdi boyutu tam modül koluna göre %75,6 daha düşük. Süreler küçük örneklemde gözlenen duvar saatleridir.

Tam modül kolu iki kez çıktı sınırına ulaştı. Tekil metin kolunda iki geçerli yanıtın anchor'ı belirsizdi. Numaralı satır kolunda bir timeout ve bir modül kapsam ihlali oluştu. Bölge kolundaki iki geçerli yanıt, 276. satırdaki `instr_i[12] == 1'b1` ve 506. satırdaki `instr_i[6:2] == 5'b0` ifadelerini aynen döndürdü. Tam hedef dosyası referans SHA'sına döndüğü için iki tekrar da aday lint'ten önce durdu. Hiçbir canlı kol yeni aday için alan veya varış ölçümü üretmedi. Dört koşu 249,774 µm² ve 0,719303 ns referansı korudu. Hazır `boolean_control` adayının %6,95 varış süresi kazancı önceki mühendislik karşılaştırmasında kaldı.

Son decoder kataloğu 52 atama sağ tarafı, 25 koşul ve 6 case seçicisi olmak üzere 83 bölge içerir. Bunların 50'sinde kaynak metni başka konumda da bulunur. İki bölge yanıtının verdiği kimlikler, baz snapshot ve hedef dosya SHA'ları native sonuçlara bağlandı. [Tarayıcı sonucu](../artifacts/ec04/20261207-matched-verified/browser-summary.json) · [Bölge editörü](../artifacts/ec04/20261207-matched-verified/editor.png) · [Aday üretim çağrıları](../artifacts/ec04/20261207-matched-verified/activity-region.png).

Decoder'ın bağımsız Slang elaboration tekrarı 83 bölgenin normalize kataloğunu birebir üretti. İlk ve ikinci canlı bölge istemi kanıttan yeniden oluşturuldu ve kayıtlı SHA-256 değerleriyle eşleşti. İki istem dört gerçek bölge, port ve ölçüm bağlamı taşıdı. Hazır aday veya tam RTL modülü taşımadı. [Decoder katalog ve istem denetimi](../artifacts/ec04/20261207-matched-verified/region-provenance-audit.json).

## Arayüz ve sıradaki iş

Mevcut Optimization Studio profiline `region_edits_v1` eklendi. Hardware Explorer ve Design Analysis, hash bağlı katalog bulunduğunda salt okunur RTL Editor'a bağlanır. Candidate Explorer, düzenleme kaydına bölge kimliğiyle gider. Editor orijinal ifadeyi, model replacement'ını, kaynağını, uygulama ve scope kontrolünü, varsa ifade tipi ve EQY verdict'ini gösterir. Tarayıcı kabulünde 29 API artefaktı ve sekiz ekran görüntüsünün SHA-256'sı doğrulandı. Tamamlanmış işin SQLite kopyasıyla yapılan ek salt okunur kontrolde seçilen bölge, `DUPLICATE` kararı, tekrarın referansı ve EQY `NOT_RUN` birlikte doğrulandı. [Son RTL Editor görüntüsü](../artifacts/ec04/20261207-matched-verified/editor-final.png) · [Editor denetimi](../artifacts/ec04/20261207-matched-verified/editor-evidence.json) · [Mevcut 22 rota regresyonu](../artifacts/ec04/20261207-file-ui-regression/browser-summary.json).

Sıradaki iş, özgün ifadeyi tekrar etmeyen teklif oranını artırmayı sınamak. Küçük ve önceden belirlenmiş bir deneyde modelin gerçek metin değişikliği önermesi veya adaydan çekilmesi açık seçenekler olmalı. EQY'ye ulaşma ve eşdeğerlik kararları yine mevcut araçlardan gelmeli. Bu gözlemler aday üretim darboğazını gösteriyor. SCI-E algoritması ve CG-C kapsamı açık.

## Tam regresyon

`scripts/run_checks.sh` akışı kod 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. Disk alanı için yalnız yeni pytest çalışma dizini RAM'e yönlendirildi. Test ve native EDA komutları aynı kaldı. 749 mevcut ve 13 yeni Python testi olmak üzere **762 test** geçti. Hata, başarısızlık ve atlama sıfır. 14 JavaScript testi ve mevcut 22 rota tarayıcı kabulü geçti.

Yedi PPA çifti EC-03 ile birebir aynı. 14 mapped/binding PASS, yedi negatif replay ve 341 upstream dosya doğrulandı. Çekirdek generic sayımları 24795/24938, lint tanıları 236. CG-C PARTIAL. Tarihsel bağımsız denetim mevcut altı metadata uyuşmazlığını `ERROR` olarak korudu ve kod 2 döndürdü. Kalan 8.144 tarihsel girdi aynı.

RAM'deki pytest kanıtı, yazmasız boyut ölçümünden sonra 117.173.421 baytlık Zstandard arşivi olarak diske alındı. Arşiv bütünlük testi ve SHA-256 kaydı tamamlandı. [Tam EDA özeti](../artifacts/validation/20261207T064431Z_57025/summary.json) · [Pytest XML](../artifacts/validation/20261207T064431Z_57025/pytest.xml) · [Teknoloji ve tarihsel denetim](../artifacts/validation/20261207T064431Z_57025/ec04_regression_audit.json) · [Test kanıt arşivi](../artifacts/validation/20261207T064431Z_57025/pytest-workspace.tar.zst) · [Arşiv SHA-256](../artifacts/validation/20261207T064431Z_57025/pytest-workspace.sha256).

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models --ec04 --output artifacts/ec04/workbench-local
node frontend/tests/browser-region-study.mjs artifacts/ec04/browser-reproduction
"$RTL_ENGINE_PYTHON" -m scripts.audit_region_study artifacts/ec04/browser-reproduction
```

Yerel servis için `RTL_ENGINE_API_TOKEN` ortam değişkeni kullanılır. Tarayıcı koşusu Playwright 1.57.0 ve Chromium headless ile dört profili başlatır. Browser konumu gerektiğinde `PLAYWRIGHT_BROWSERS_PATH`, Playwright modül konumu `RTL_PLAYWRIGHT_MODULE` ile verilir. Tarayıcı koşusu kendi yerel servisini ve yeni deney dizinini açar.
