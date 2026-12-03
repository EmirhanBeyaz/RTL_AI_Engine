# Academic demo frontend

3 Aralık 2026. İlk arayüz dilimi, gerçek loopback API'ye bağlanan modül düzeyindeki EDA iş akışıdır. Başlangıç revizyonu `5abc6e3`. Devir paketindeki iç arşiv ve Markdown dosyası `SHA256SUMS.txt` ile eşleşti. Stitch arşivinin SHA-256 değeri `ea96ad88960cd2927ba910c9fe4690bb48fe86d1071db1a1a768b6a527affec9`. İzole geçici dizindeki 22 HTML sayfası ve tasarım sistemi belgesi statik olarak incelendi. Gönderilen arşivler kendi konumlarında korunur.

## Çalıştırma

Python ortamını, EDA araçlarını ve seçilen profilin kilitli RTL kaynaklarını hazırladıktan sonra mevcut yerel API'yi arayüzle başlatın.

```bash
bash scripts/run_engine.sh serve --profiles configs/demo_job_profiles.json --workbench
```

`RTL_ENGINE_API_TOKEN` mevcut API kurallarına göre servis ortamında tanımlanır. Tarayıcıda `http://127.0.0.1:8765/workbench/` açılır ve anahtar giriş alanına girilir. Son kullanılan iş ve aday bağlantının hash bölümünde tutulur. Sekme yeniden yüklendiğinde anahtar yeniden girilir. Sonuçlar SQLite iş geçmişinden tekrar okunur.

## Mimari

- [`frontend/src/app.js`](../frontend/src/app.js) bağlantı, job polling, iptal, ortak seçili iş/adayı ve kanıt yükleme durumunu yönetir. [`navigation.js`](../frontend/src/navigation.js) 22 ekranı tek rotalama kaydında toplar.
- [`api.js`](../frontend/src/api.js) aynı adres üzerindeki `/v1/` çağrılarını, iş/veri modellerini ve çalışma zamanında şema doğrulamasını yönetir. İş sonucu ve araç sonucu ayrı alanlardan okunur. İş tamamlandıktan sonra native sonuç ve kayıtlı artefaktlar talep edilir. POST otomatik yeniden denenmez.
- [`views.js`](../frontend/src/views.js), [`components.js`](../frontend/src/components.js), [`model.js`](../frontend/src/model.js), [`vcd.js`](../frontend/src/vcd.js) ve [`styles.css`](../frontend/src/styles.css) ortak paneller, durumlar, ölçüm karşılaştırması, diff ve sayısal iz görüntüleme sağlar. Stitch'in slate-navy paleti, camgöbeği etkileşim rengi, dar navigasyon ve inspector düzeni korunur. Yerel ES modülleri ve CSS doğrudan sunulur. Üretim çalışma zamanında Node, CDN, harici font veya paket kurulumu gerekmiyor. Sistem yazı tipleriyle çevrimdışı çalışır.
- [`rtl_engine/job_api.py`](../rtl_engine/job_api.py), [`rtl_engine/__main__.py`](../rtl_engine/__main__.py) ve [`rtl_engine/job_service.py`](../rtl_engine/job_service.py) kapsamındaki ekler, isteğe bağlı `--workbench` varlık servisi ve katalogdaki salt okunur top/parametre/bütçe/aday kaynağı alanlarıdır. İş, iptal, sonuç ve artefakt sözleşmeleri mevcut işçiyi kullanır. Varlık servisi loopback Host/Origin kontrolü ve aynı adresle sınırlı içerik güvenlik politikası uygular. İş ve kanıt uç noktaları mevcut bearer yetkilendirmesini kullanır. İstemci anahtarı tab belleğinde tutar. Uzak rota için açık izin kutusu bulunur. Her yerel demo profilinin aday kaynağı `Existing RTL file` olarak görünür.
- [`tests/test_job_api.py`](../tests/test_job_api.py), [fonksiyon testleri](../frontend/tests/workbench.test.js) ve [tarayıcı koşusu](../frontend/tests/browser-check.mjs) servis ve arayüz kabulünü denetler.

## Stitch ekran eşleştirmesi

| Stitch klasörü | Rota | İlk dilim ve teknik düzeltme |
|---|---|---|
| project_launcher | launcher | Canlı katalog ve son işler. Proje açılışı güvenilen profil seçimiyle yapılır. |
| optimization_studio | studio | Canlı profil, gerçek bütçe ve hedef, inspect/evaluate/optimize, native seçim ve adaylar. Çizilmiş örnek boru hattı yerine gerçekleşen trial'lar gösterilir. |
| job_monitor | jobs | Canlı iş kaydı, iptal ve zaman damgasından geçen süre. Yüzdelik aşama tahmini gösterilmez. |
| hardware_explorer | hardware | Hash denetimli HKL portları, modül ve instance kimlikleri. Hiyerarşi yalnız gözlenen yapıdan gelir. |
| design_analysis | analysis | Kayıtlı analiz planı, gerçek parametreler, inspect proof/measurement NOT_RUN. |
| candidate_explorer | candidates | Tek koşudaki trial ve attempt tabloları. Tekrarlar ve reddedilen adaylar gerçek attempt durumuyla gösterilir. |
| formal_verification_center | formal | Ayrı RTL, mapped, bağ ve özgün replay göstergeleri. Replay PASS yalnız gerçek farkın yeniden üretildiğini gösterir. |
| area_timing_analysis | metrics | Aynı bağlamda referans ve aday alan/varış/slack ve mapped hücre sayıları. Güç alanı yoktur. |
| rtl_diff_waveform_viewer | diff | Gerçek unified diff ve özgün replay'e bağlı VCD. Scalar/bus, X/Z, scope, cursor ve zoom. Eksik timescale ham tick olarak gösterilir. |
| evidence_reproducibility_center | evidence | Gerçek hash ve boyut, log ve native JSON erişimi. Tarihsel arşiv durumu ayrı tutulur. |
| academic_demo_mode | demo | RV32IMFC profilini seçen modül rehberi ve mevcut koşudan kanıta bağlantılar. |
| ai_model_manager | models | Seçilen koşunun model rol kayıtları salt okunur. Uç nokta düzenleme ve canlı cihaz sorgusu planlı. |
| experiment_history | history | Mevcut API veritabanının son işleri salt okunur. Arşivler arası tarama açık. |
| settings_environment_manager | environment | Gerçek bağlantı, profil ve tool evidence mevcudiyeti salt okunur. |
| multi_model_workflow_studio | workflow | Planlı. Gerçek model rollerinin kabulü CLI/API tarafında kalır. |
| rtl_editor | editor | Planlı. Dosya değiştirme veya tam kaynak okuma arayüzü yok. |
| project_import_wizard | import | Planlı. Dosya yükleme veya kabuk komutu yok. |
| optimization_preview | preview | Planlı. Ölçümden önce optimizasyon kazancı tahmini gösterilmez. |
| algorithm_registry | algorithms | Planlı. Özgün araştırma algoritması seçilmedi. |
| research_lab | research | Planlı. Uydurma koşu veya istatistik gösterilmez. |
| single_core_architecture | single-core | Planlı. Tam çekirdek yükümlülüğü açık. |
| multicore_architecture | multicore | Planlı. Küme doğrulaması ve ölçümü gösterilmez. |

## Devir bulgularının durumu

| Bulgu | İlk dilim |
|---|---|
| X01–X02 | Ortak bileşenler, tek navigasyon kaydı, deep link ve geri gezinme. Planlı alanlar gerçek bağlantıları olan durum sayfalarıdır. |
| X03 | Statik yerel varlıklar. Harici isteklere karşı tarayıcı denetimi var. |
| X04–X05 | İş, trial, profil ve seçili kanıt için ortak durum. Entegre uygulama Stitch örnek verilerini okumaz. |
| X06–X07 | Tek adres üzerinden doğrulanan engine kataloğu. İşlemler profilin izin verdiği seçeneklerden gelir. Model portu veya algılanmamış cihaz durumu gösterilmez. |
| X08 | Daraltılabilir navigasyon ve inspector, klavyeyle değiştirilebilir inspector genişliği, yerel kaydırma ve kontrastlı odak. Koyu tema uygulanmıştır. |
| X09 | Bellekte bearer, aynı adres, açık uzak kaynak izni ve mevcut backend yetkileri. |
| X10 | Güncel artefakt kontrolü API'de. Tarihsel altı metadata uyuşmazlığı bağımsız arşiv kaydı olarak korunur ve seçili işin verdict'ine taşınmaz. |

## Tekrar çalıştırma

```bash
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Tarayıcı kabulü Playwright 1.57.0 ve Chromium headless ile ayrı bir lokal servis ve izole iş veritabanı açar. `RTL_PLAYWRIGHT_MODULE` kurulu Playwright modülünü gösterir. Playwright tarayıcıları geçici bir klasördeyse `PLAYWRIGHT_BROWSERS_PATH` de verilir.

```bash
node frontend/tests/browser-check.mjs artifacts/ui_validation/browser-review
```

İlk koşu tarayıcıda görünüm dizilerinin DOM'a metin olarak eklenmesi nedeniyle durdu. Alt görünüm listeleri düzleştirildi. Kısa VCD izlerinde tekrar eden tick etiketleri kaldırıldı ve sinyal isimleri dalga çizgileriyle hizalandı.

### Tarayıcı kabulü

11 JavaScript ve 28 odaklı Python testi geçti. Canlı Chromium koşusunda gerçek CV32E40P decoder inspect ve optimize, ALU evaluate ve ayrı bir decoder işinin iptali doğrulandı. Decoder adayında native sonuç IMPROVED, RTL ve mapped proof PASS. Seçilen adayın 0,669309 ns veri varış süresi ve 253,232 µm² alanı native dosyadan okundu. Negatif decoder adayı RTL FAIL ve replay PASS verdi. İndirilen native JSON, API'nin döndürdüğü dosyayla byte düzeyinde eşleşti. 22 rotanın başlığı, geri gezinme, yeniden bağlantı, klavye ile inspector genişliği, üç masaüstü boyutu ve harici ağ isteklerinin yokluğu denetlendi. [Tarayıcı özeti](../artifacts/ui_validation/20261203/browser-acceptance/browser-summary.json), [17 artefakt ve ekran görüntüsü denetimi](../artifacts/ui_validation/20261203/browser-acceptance/evidence-check.json).

[1366×768](../artifacts/ui_validation/20261203/browser-acceptance/studio-1366x768.png) · [1440×900](../artifacts/ui_validation/20261203/browser-acceptance/studio-1440x900.png) · [1920×1080](../artifacts/ui_validation/20261203/browser-acceptance/studio-1920x1080.png) · [Decoder VCD](../artifacts/ui_validation/20261203/browser-acceptance/decoder-waveform.png).

İlk tam regresyon koşusu SIGTERM ile kesildi. Yeni kayıt dizinindeki tekrar `bash scripts/run_checks.sh` komutunda çıkış kodu 0 ve `PASS_WITH_WARNINGS` verdi. **734 test geçti**, hata, başarısızlık ve atlama sıfır. Yedi teknoloji çiftinin metrikleri birebir eşleşti, 14 mapped/binding PASS ve yedi özgün kaynak negatif replay doğrulandı. CG-C PARTIAL kaldı. Ayrı arşiv denetimi bilinen altı tarihsel metadata uyuşmazlığını tekrar buldu. [Tam koşu](../artifacts/validation/20261203T114122Z_3/summary.json), [JUnit](../artifacts/validation/20261203T114122Z_3/pytest.xml), [regresyon denetimi](../artifacts/validation/20261203T114122Z_3/frontend_regression_audit.json).

Bu kabul ilk arayüz diliminin tarihsel kaydıdır. Model profilleri, üretim ve onarım deneyleri ile güncel rota durumu UI-02 belgesinde yer alır. [UI-02 canlı model entegrasyonu](ACADEMIC_DEMO_UI_02.md).
