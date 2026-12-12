# RTL AI Engine

Formel eşdeğerlik doğrulaması ve tekrarlanabilir EDA ölçümleriyle RTL alternatiflerini değerlendiren, gerçek IP ve multicore araştırmalarına genişlemesi hedeflenen genel EDA platformu.

Git deposu motor kodunu, RTL örneklerini, konfigürasyonları, testleri ve teknik belgeleri içerir. Yerel EDA paketleri, model ağırlıkları, SQLite veritabanları ve tam deney arşivi çalışma makinesinde tutulur. CV32E40P checkout'u kaynak kilidindeki sabit sürümle kurulur. [Dış IP kurulumu](third_party/README.md), [araç ve Python ortamı](docs/development.md), [akademik demo kanıtları](artifacts/published/README.md).

Tarihsel raporlardaki `artifacts/` bağlantılarının bir bölümü yerel arşive aittir. Dondurulmuş çekirdek deneyleri ve bunlara bağlı tam regresyon testleri ilgili tarihsel kanıt paketlerini gerektirir. Bağımsız modül ve API koşuları yeni klonda araç kurulumu sonrasında yeniden üretilebilir. [Backend kullanım kılavuzu](docs/ACADEMIC_DEMO_BACKEND_API.md).

## EC-18 yerel release

Doğrulanan işletim ortamı Ubuntu 24.04 x86-64. Kurulu EDA araçlarını ve sabit upstream kaynaklarını kullanarak:

```bash
bash scripts/release.sh setup
bash scripts/release.sh doctor
bash scripts/release.sh start --workbench
bash scripts/release.sh stop
```

[Kurulum ve kullanıcı kılavuzu](docs/EC18_INSTALL_AND_USE.md) · [27 Aralık demo akışı](docs/EC18_DEMO_RUNBOOK.md) · [Kabiliyet matrisi](docs/EC18_RELEASE_CAPABILITIES.md)

Yerel grafik arayüz, mevcut `serve` komutunun `--workbench` seçeneğiyle açılır. Profil seçimi, iş kuyruğu, formel kanıt, alan ve zamanlama ölçümü, RTL farkı ve karşı örnek VCD'si tek çalışma alanından erişilebilir. [Arayüz kurulumu ve doğrulama kayıtları](docs/ACADEMIC_DEMO_FRONTEND.md).

Workbench, izinli RTL profillerinin yanında kullanıcı kaynaklarını da top, parametre ve bağımlılık konfigürasyonuyla kabul eder. Project Import Wizard değişmez bir kaynak revizyonu kaydeder. Yerel Inspect Design ve Optimization Studio mevcut EDA zincirine bağlıdır. [22 rota ve API kapsamı](docs/UI02_ROUTE_API_COVERAGE.md) · [Import ve kaynak güvenliği](docs/UI02_IMPORT_AND_SECURITY.md) · [UI-01 kabulü](docs/UI01_FRONTEND_INTEGRATION.md).

İki sabit çevrimdışı llama.cpp modeliyle ALU aday üretimini, karşı örnekle onarımı ve danışman incelemesini çalıştırmak için yerel model başlatıcısı kullanılabilir. [UI-02 kurulumu ve kanıtlar](docs/ACADEMIC_DEMO_UI_02.md).

Aynı başlatıcının `--ec03` seçeneği, sabit CV32E40P compressed decoder için iki canlı strateji profili ve ayrı replay kontrolü açar. [EC-03 deneyleri ve çalıştırma](docs/EC03_CV32E40P_LIVE_OPTIMIZATION.md).

`--ec04`, aynı decoder üzerinde dört eşit bütçeli üretim profili açar. Bölge tabanlı adaylar ve kaynak kataloğu arayüzde salt okunur incelenebilir. [EC-04 deneyleri ve çalıştırma](docs/EC04_STRUCTURE_AWARE_CANDIDATES.md).

`--ec05`, serbest bölge, PROPOSE/ABSTAIN, dönüşüm rehberli ve deterministik üretim profillerini açar. Aynı decoder üzerinde deterministik reduction adayı gerçek EQY ve mapped proof sonrası zamanlama hedefinde %9,86 iyileşme sağladı. [EC-05 deneyleri ve çalıştırma](docs/EC05_STRUCTURED_TRANSFORMATIONS.md).

`--ec06`, aynı dört profili CV32E40P decoder için altı sabit ve önceden doğrulanan bölgeyle açar. Canlı rehberli modelin bir adayı gerçek EQY ve mapped proof zincirini geçti. [EC-06 deneyleri ve çalıştırma](docs/EC06_FIXED_ELIGIBLE_REGIONS.md).

`--ec07`, modelin serbest ifade üretimi ile kaynak ve tipe bağlı motor işlemi seçimini karşılaştırır. Tip denetimli kol altı gerçek decoder adayında EQY ve mapped proof PASS aldı. [EC-07 deneyleri ve çalıştırma](docs/EC07_TYPED_OPERATION_SELECTION.md).

EC-08, iki CV32E40P blokunda K=1,3,5 EDA bütçeleriyle yapısal ve rastgele sıralamayı, yerel model kararını ve tam taramayı karşılaştırır. [EC-08 sonuçları ve çalıştırma](docs/EC08_BUDGETED_CANDIDATE_RANKING.md) · [Tam çekirdek entegrasyon durumu](docs/EC08_CORE_INTEGRATION_STATUS.md).

Motor v1/v2 manifest, çok dosyalı RTL snapshot'ı, hiyerarşi analizi, lint, EQY, karşı örnek tekrarı, Yosys sentezi ve SQLite deney geçmişini destekler. `optimize` komutu dosyadan veya modelden gelen kombinasyonel adayları ölçer ve ispatlı alan veya zamanlama iyileşmesini seçer. Çevrimdışı model üretimi, onarım ve ayrı bir modelin aday incelemesi gerçek EDA ile doğrulandı. Özgün araştırma algoritması henüz seçilmedi. [Faz A sonuçları](docs/ACADEMIC_DEMO_PHASE_A.md), [Faz B canlı model kanıtı](docs/ACADEMIC_DEMO_PHASE_B.md), [Faz C model yönlendirme](docs/ACADEMIC_DEMO_PHASE_C.md).

Sıralı devreler için ayrı `verify-sequential` komutu senkron reset veya açık dört fazlı asenkron reset sözleşmesiyle SBY/Bitwuzla ispatı ve özgün RTL'de Icarus tekrarı yapar. CV32E40P OBI bloğunda asenkron kontrol doğrulandı; bu akış sleep/core clock-gating veya tam çekirdek proof'u sağlamaz.

Ayrı `verify-clock-gate`/CG-A pilotu, upstream simülasyon gate'i ile kullanılan generic dosyanın küçük dört fazlı model eşdeğerliğini, sekiz cover/özgün kaynak replay ve üç hatalı kontrolle doğrular. Bu, kendi başına sleep/core/teknoloji ICG veya gated-clock STA kabulü değildir.

Ardından CG-B pilotu izole `COREV_CLUSTER=0` sleep+gate bileşimini doğrudan ispatladı; 15 cover/14 özgün replay, üç hatalı kontrol ve iki çevrim durmuş saatte reset FAIL/replay tamamlandı. CG-B tam kontrolünde önceki 237 + 27 yeni = **264 test geçti**; yedi PPA ayarı/14 mapped PASS tekrarlandı ve karşılaştırılabilir v6 metrikleri korundu. Tam core, ISA/WFI ve teknoloji ICG/STA hâlâ ayrı açık kapılardır.

CG-C envanter/fizibilite akışı gerçek core hiyerarşisindeki saat/reset tüketicilerini çıkarır ve core-elaborated decoder için PASS/gerçek negatif FAIL/replay üretir. İlk CG-C kontrolünde **288 test geçti**, önceki yedi PPA ayarı/14 mapped PASS ve metrikleri korundu. O kayıtta CG-C **PARTIAL** ve core olay ispatı NOT_RUN idi; sonraki deney aşağıdadır. [Kanıt ve kapsam](docs/CORE_INTEGRATION_FEASIBILITY.md).

İlk v1 bütün-top olay akışı 13 fiziksel çıkış/113 biti ve dört gözlemi karşılaştırır. Altı erişim hedefi ve özgün kaynakların sv2v→Icarus replay’i doğrulandı; native sınırlı temel kontrol geçerken tümevarım **TIMEOUT** kaldı. Bu core PASS/işlevsel FAIL veya yeni optimizasyon değildir. [Kanıt ve bütçeler](docs/CORE_EVENT_VALIDATION.md). Ek deney `bash scripts/run_checks.sh --include-experimental-core` ile çalışır; tamamlanmayan proof kod 2 verir.

Önceki v1 koşusunda **307 test geçti**; temel regresyonlar PASS_WITH_WARNINGS, yedi PPA ayarı/14 mapped PASS ve önceki metrikler korundu. Ek çekirdek ispatı TIMEOUT kaldığından bütün deneme PASS sayılmadı. [Güncel sonuçlar](docs/validation_results.md).

Core-event v2 aşamasında **313 test geçti**; yedi PPA ayarı/14 mapped PASS ve metrikleri korundu. Yedi cover/altı kaynak replay ve scan'siz normal fetch için bağımsız kaynak denetimi PASS verdi. Güvenlik ispatının scan varsayımları daraltılmadı; sınırsız core proof induction TIMEOUT ve CG-C PARTIAL kaldı. [V2 kanıtları](docs/CORE_EVENT_NORMAL_FETCH.md).

**Teknoloji ölçümü:** isteğe bağlı Nangate45/Yosys-ABC eşleme ve OpenSTA alan/STA, ALU, mux, senkron sayaç ve gerçek CV32E40P popcount bloğunda çalışır. Yalnız formal PASS adaylar ölçülür; eşit veya alan açısından kötü adayda referans korunur. Ölçüm standard-cell alanı ve parazitiksiz post-synthesis zamanlamadır.

Her ölçümlü referans/aday için **gerçek mapped netlistin kendi RTL'sine eşdeğerliği** ve mapping/model/proof SHA bağı artık zorunludur. Bu kapı PASS olmadan STA/PPA kabul edilmez. Güncel sonuç şeması v6; geçmiş sonuçlar korunur.

Gerçek CV32E40P sıkıştırılmış komut çözücüsü için üç parametre ayarında blok proof/alan/STA ve FPU kapalı çekirdekte tek dosya değişimi, instance/bağlantı ve derleme/sentez fizibilite kontrolü de vardır. Bu pilot tam çekirdek eşdeğerliği veya optimizasyon başarısı değildir.

## Hızlı başlangıç

Proje kökünde, araç ve Python ortamını otomatik seçen komutlar:

```bash
bash scripts/run_engine.sh evaluate configs/alu4_validation.json
bash scripts/run_engine.sh evaluate configs/hierarchical_datapath_validation.json
bash scripts/run_engine.sh verify-sequential configs/sequential_counter_validation.json
bash scripts/run_engine.sh evaluate configs/alu4_ppa_validation.json
bash scripts/run_engine.sh optimize configs/alu4_ppa_validation.json --target-file reference.sv
bash scripts/run_ppa_checks.sh
bash scripts/run_cv32e40p_decoder.sh
bash scripts/run_cv32e40p_clock_gate.sh
bash scripts/run_cv32e40p_sleep.sh
bash scripts/run_cv32e40p_integration.sh
bash scripts/run_engine.sh list
```

Bütün testler ve gerçek EDA örnekleri:

```bash
bash scripts/run_checks.sh
```

Sanal ortam zaten açıksa `python -m rtl_engine` aynı komutları destekler.

## Dosyalar nerede?

| Dizin | Ne bulunur? |
|---|---|
| [rtl_engine/](rtl_engine/) | Motorun Python kaynak kodu |
| [benchmarks/](benchmarks/) | ALU, seçici ve çok dosyalı/hiyerarşik veri yolu örnekleri |
| [configs/](configs/) | Deney yapılandırmaları ve sabit EDA paket sürümü |
| [third_party/](third_party/README.md) | Değiştirilmeden saklanan sabit CV32E40P Git klonu |
| [platforms/](platforms/) | IP'ye özgü generic model ve doğrulama kontrol varyantları |
| [tests/](tests/) | Birim testleri ve gerçek araç entegrasyon testleri |
| [scripts/](scripts/) | Ortam seçimi, motoru başlatma ve bütün kontroller |
| [docs/](docs/) | Proje, mimari, kullanım, sonuçlar ve araştırma notları |
| [artifacts/](artifacts/README.md) | Deney geçmişi, loglar, netlistler ve tarihsel arşiv |

`.venv/` Python ortamını, `.tools/` kurulu EDA araçlarını içerir. Bunlar kaynak koddan ayrı tutulur.

## Belgeler

1. [Kalıcı geliştirme kararları](AGENTS.md)
2. [Nihai kapsam, sekiz haftalık MVP ve single-core/multicore hedefleri](docs/PROJECT_SCOPE.md)
3. [SCI-E araştırma sözleşmesi](docs/RESEARCH_CONTRACT.md)
4. [Multicore teknik fizibilite ve geliştirme kapıları](docs/MULTICORE_FEASIBILITY.md)
5. [Kısa proje özeti ve yapay zekânın rolü](docs/overview.md)
6. [Yazılım mimarisi ve modüller](docs/architecture.md)
7. [Kullanım, geliştirme ve araç kurulumu](docs/development.md)
8. [Gerçek test ve sentez sonuçları](docs/validation_results.md)
9. [Literatür ve değişken araştırma notları](docs/research_notes.md)
10. [Hardware Knowledge Layer V1 ve modül analiz planı](docs/HARDWARE_KNOWLEDGE_LAYER.md)
11. [CV32E40P pilotu, gerçek EQY/sentez sonuçları ve uyarılar](docs/CV32E40P_PILOT.md)
12. [Sıralı proof sözleşmesi, gerçek PASS/FAIL/UNKNOWN ve çok çevrimli RTL tekrarı](docs/SEQUENTIAL_VALIDATION.md)
13. [Asenkron reset ve gerçek CV32E40P OBI PASS/FAIL/replay sonuçları](docs/ASYNCHRONOUS_VALIDATION.md)
14. [Teknoloji alan/STA ölçüm sözleşmesi ve kabul koşulları](docs/PPA_MEASUREMENT_CONTRACT.md)
15. [Gerçek Nangate45 alan/zamanlama sonuçları ve regresyonlar](docs/PPA_VALIDATION.md)
16. [OpenSTA/Nangate45 yerel kurulum ve kaynak kilitleri](docs/TECHNOLOGY_TOOLCHAIN.md)
17. [Gerçek sıkıştırılmış komut çözücüsü ve çekirdek entegrasyon fizibilitesi](docs/CV32E40P_DECODER_PILOT.md)
18. [Gerçek RTL → mapped netlist PASS/FAIL ve karşı örnekler](docs/POSTMAP_VALIDATION.md)
19. [Clock-gating/reset çekirdek proof sözleşmesi — uygulanmamış CG-01 taslağı](docs/CORE_INTEGRATION_PROOF_CONTRACT.md)
20. [Adaptif çoklu LLM: araştırma kararı, literatür ve mimari genişletme planı — AMO-01](docs/research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md)
21. [Clock-gate modeli CG-A: gerçek safety/cover PASS, hatalı modellerde FAIL ve özgün RTL olay replay](docs/CLOCK_GATE_VALIDATION.md)
22. [Sleep unit + gate CG-B: doğrudan bileşim proof'u, durmuş saatte reset ve özgün kaynak replay](docs/SLEEP_UNIT_VALIDATION.md)

İlk gerçek single-core platformu CV32E40P; 2/4 çekirdek pilotu ve PULP/Snitch değerlendirmeleri ileri hedeflerdir. Çekirdek altyapı RISC-V'ye bağımlı olmayacak. SCI-E hedefi için özgün algoritma gereklidir; algoritma, yayınlanabilir yenilik ve üstünlük henüz kesinleştirilmedi. Multicore çalıştırabilmek tek başına bilimsel katkı değildir.

## Sonuçları görüntüleme

```bash
bash scripts/run_engine.sh list
bash scripts/run_engine.sh show <deney_kimliği>
```

Her deneyin raporu `artifacts/experiments/runs/<kimlik>/REPORT.md` dosyasındadır. Son tam kontrol [artifacts/validation/latest.json](artifacts/validation/latest.json), son teknoloji deneyleri [artifacts/ppa/latest.json](artifacts/ppa/latest.json) içindedir. Standart hücre alanı ve post-synthesis STA ölçülür; fiziksel çip alanı, parazitik/post-route zamanlama ve güç ölçülmez.

Eski başlangıç paketi ve mükerrer belgeler etkin yapıdan kaldırıldı; önceki kod ve kanıtlar [tek tarihsel arşivde](artifacts/README.md) korundu. Dosya adları ve modül adları ASCII/İngilizce, açıklamalar Türkçe tutulur.

Yeni [durum sınırı doğrulama paketi](docs/STATE_BOUNDARY_VALIDATION.md), gerçek core modelinde koşullu veri/saat/reset/çıkış lemalarını ve sonlu reset başlangıcını ayrı sınar. Durum-sınırı aşamasında **341 test geçti**; yerel paket PASS, yedi PPA karşılaştırması aynı metriklerle ve 14 mapped/binding PASS ile korundu. `bash scripts/run_checks.sh --include-state-boundary` mevcut akışları, taze core-event'i ve bu paketi birlikte kaydeder. Yerel paket kabulü sınırsız core eşdeğerliği değildir; core TIMEOUT, CG-C PARTIAL ve birleşik komut kod2 kalır.

Ana motora [doğrudan native JSON/global-FF proof API'si](docs/NATIVE_MODEL_VALIDATION.md) eklendi. 1 Kasım temel kontrolünde **366 test geçti**, yedi aynı metrikli PPA çifti/14 mapped PASS korundu. Native model kabulü kaynak RTL kabulünden ayrıdır; gerçek CV32E40P model deneyi induction TIMEOUT, CG-C PARTIAL kalır.

8 Kasım: ana motora [kapalı kaynak/native model üretimi ve ayrı davranışsal köprü](docs/NATIVE_ORIGIN_VALIDATION.md) eklendi. **392 test geçti**, yedi PPA çiftinin tüm metrikleri ve 14 mapped PASS korundu. Sayaç/sleep köprüleri PASS; gerçek CV32E40P origin PASS, davranışsal bridge induction TIMEOUT. Tam core kabulü ve SCI-E algoritma seçimi açık.

8 Kasım EC-01: [native proof tanıları ve bağımsız fiziksel çıkış yükümlülükleri](docs/EC01_CORE_FORMAL_DIAGNOSTICS.md) uygulandı. Yeni tam kontrol **428 test** ve yedi aynı metrikli PPA çifti/14 mapped PASS verdi. Taze core monolithic ve çıktı tanıları TIMEOUT; negatif kontroller gerçek FAIL/replay, CG-C PARTIAL.

EC-01 tarihsel bütünlük notu: altı eski yardımcı Git komut metadata dosyası başlangıç audit hatasıyla yeniden yazıldı; native ispatlar sağlam, yardımcı metadata bütünlüğü ERROR olarak raporlandı. [Olay ve koruma](docs/EC01_CORE_FORMAL_DIAGNOSTICS.md).

8 Kasım native saat/latch geçmişi devamı: [dört bağımsız native history assert lemaları](docs/NATIVE_HISTORY_VALIDATION.md) PASS; beş native cover ve iki gerçek native negatif iz denetimi tamamlandı. Tam kontrol **449 test**, yedi aynı PPA çifti/14 mapped PASS verdi. Güçlendirilmiş core kaynak/native köprü base24 PASS/induction TIMEOUT; CG-C PARTIAL ve önceki altı yardımcı metadata bütünlük istisnası sürer.

26 Kasım: [bütün kaynak/native state hizalaması](docs/STATE_ALIGNMENT_VALIDATION.md) eklendi. **475 test geçti**; yedi aynı metrikli PPA çifti/14 mapped PASS korundu. Sayaç/sleep state proof ve replay PASS; gerçek core 2438 state biti+113 fiziksel bit base 24 PASS/induction 120 s TIMEOUT. CG-C PARTIAL ve önceki altı metadata bütünlük istisnası sürer.

26 Kasım bölüm ispatları: [dependency/SCC yükümlülükleri](docs/ALIGNMENT_PARTITIONS_VALIDATION.md) eklendi. Gerçek core'da fetch_enable_q için 1-bit yerel hizalama PASS; 2367-bit bağlı hedef TIMEOUT ve 5 grup NOT_RUN. Yeni tam kontrol **524 test**, yedi aynı metrikli PPA çifti/14 mapped PASS verdi. CG-C PARTIAL ve altı tarihsel metadata integrity istisnası sürer.
