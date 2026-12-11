# Yazılım mimarisi

`serve`, loopback HTTP isteklerini operatör tarafından tanımlanmış profillerle eşler. Ayrı SQLite iş kuyruğu mevcut EDA değerlendiricilerini tek işçi üzerinden çalıştırır. Native rapor, RTL farkı ve karşı örnekler iş kimliğine ve artefakt karmasına bağlanır. İş durumu ile formel/ölçüm sonucu ayrı alanlarda taşınır. [Backend API sözleşmesi](ACADEMIC_DEMO_BACKEND_API.md).

Faz C görev bazlı model atamasında `ModelRoutes`, üretim, replay tabanlı onarım ve isteğe bağlı inceleme sağlayıcılarını çözer. Kontrolcü adayın EDA sonucunu ve her rolün olayını birlikte saklar. İnceleme, aday snapshot'ına bağlı sınırlı görüş verir. Onarım veya iyileştirme isteği bu görüşü bağlam olarak taşıyabilir. [Faz C sözleşmesi](ACADEMIC_DEMO_PHASE_C.md).

EC-15 `ModelRoutes` v2, operatör tanımlı provider kimliklerini, görev zincirlerini ve ortak per-job bütçeyi mevcut `CandidateProvider` sözleşmesi üzerinden çözer. `ProviderChain` aday veya açık ABSTAIN döndürür. Optimizer formal, mapped, ölçüm ve EC-14 kabulünden sorumludur. `local_model` doğrulanmış llama.cpp paketinin yükleme ve boşaltmasını, `provider_network` HTTPS ve public IP bağını yönetir. HTTP keşif ve probe uçları yalnız operatörün tanımlı profillerini kullanır. [Sağlayıcı sözleşmesi ve kanıtlar](EC15_UNIFIED_AI_PROVIDERS.md).

EC-16, v2 manifestine isteğe bağlı orkestrasyon planı ekler. API istemcisi onaylı profil ve seçenekleri seçer. Analyzer ve Critic yapılandırılmış bağlam sağlar, Repairer SHA bağlı özgün replay ile tetiklenir, Ranker aday önceliği önerir ve Reporter sonuç kapsamını açıklar. Tek yönetilen süreç slotu, model başına ve iş genelindeki tavanlar, sistem kaynak ölçümleri ve sınırlı rol turları birlikte uygulanır. Native kabul ve iş durumları `orchestration.events` içindeki model görüşlerinden ayrı sözleşmelerdir. [EC-16 API ve kanıt sözleşmesi](EC16_MULTI_MODEL_ORCHESTRATION.md#api-güvenlik-ve-kanıt-sözleşmesi).

## Akademik demo optimizasyon akışı

Faz B, `CandidateRequest` içine referans ölçümleri, kısıtlar ve isteğe bağlı `CandidateSeed` ekler. `RefineFromEvidence` son RTL replay ile doğrulanmış hatayı veya ölçülen eşdeğer adayı kullanır. Model taşıma katmanı Ollama, yerel llama.cpp ve izinli HTTPS Chat Completions uç noktalarını ortak iptal edilebilir işçi üzerinden çağırır. Denetleyici hem aday snapshot'ını hem doğrulama sözleşmesini deney kaydına bağlar. [Canlı üretim ve onarım kanıtı](ACADEMIC_DEMO_PHASE_B.md).

`optimize` komutu manifestten kombinasyonel üst modülü ve izinli kaynak dosyasını seçer. `CandidateProvider`, `CandidateRequest` ile gelen hedefe `Proposal` döndürür. Denetleyici kapsam geçidinden sonra her adayı aynı sabit referansa karşı EDARunner ile sınar. Yalnız RTL eşdeğerliği, mapped-netlist eşdeğerliği ve artefakt bağı PASS alan ölçümler sıralamaya girer. `SearchStrategy` sonraki isteği veya duruşu, `RankingPolicy` amaç ve fizibiliteyi belirler. Süre ve adet bütçelerini denetleyici uygular, `Feedback` ise sonuçların sınırlı yapısal özetidir.

`FileProvider` tekrarlanabilir aday girdisi sağlar. `OllamaProvider` yalnız loopback üzerinden yerel mod doğrulandıktan sonra çalışır. LOCAL/SERVER/CLOUD kimlikleri ortak arayüzü kullanır. Sonuçlar v1 optimizasyon kaydı ve mevcut SQLite ile saklanır. [Kanıtlar ve sınırlar](ACADEMIC_DEMO_PHASE_A.md).

State-port devamı: `state_implications.derive_role_obligation` ilk bound cross-history/source inventory üzerinden rol bazında bit fan-in çıkarır; `role_implication_miter` koşullu property projection üretir, `verify_role_proof` ilk native girdi/model/kanıt ve canonical önerme bağını yeniden denetler. Eşitlikler assume değildir; antecedents_closed=false, yeni state kapsamı 0 ve kaynak/core kabulü NOT_RUN kalır. Platform hedefleri yeni profildedir; mevcut native EDARunner kullanılır, ikinci EDA/SQL altyapısı veya algoritma politikası eklenmez. [Sözleşme ve gerçek CV32E40P pilotu](STATE_IMPLICATIONS_VALIDATION.md).

1 Aralık güncellemesi: açık durabilen root-clock olay modeli ve Liberty statetable tabanlı ICG alt profili, genel F4-B/ölçüm sınırından ayrı uygulanmıştır. CG-D/E yalnız sleep + gated kayıt probunda PASS; CG-C/tam-core PARTIAL. [Sözleşme, gerçek kanıt ve sınırlar](ROOT_CLOCK_TECHNOLOGY_VALIDATION.md).

`root_clock_events` sürümlü zaman sözleşmesi/miter/bağımsız trace denetimini; `liberty_icg` kaynak SHA'ya bağlı hücre tablosu modelini; `event_validation` mevcut EDARunner/SBY sınıflandırıcısı üzerinden first-binding/proof/özgün replay işlemlerini sağlar. Bunların içinde CV32E40P port/instance adları yoktur. IP'ye özgü kaynak, parametre, cover ve probe bağlantıları `scripts/run_cv32e40p_clock_extension.py` ve `platforms/cv32e40p/` altındadır. Özel generated-clock ölçümü `scripts/cv32e40p_icg_measurement.py` içinde pilot olarak tutulur; genel ölçüm backend'inin kapsamı/SDC politikası değişmez. Model PASS'i otomatik kaynak/core kabulüne veya best seçimine taşınmaz.

Bu dosya çalışan bileşenleri ve planlanan teknik ayrımları açıklar. Kapsamın kaynağı [PROJECT_SCOPE](PROJECT_SCOPE.md), bilimsel kabulün kaynağı [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md), kod temelli multicore boşluk analizi [MULTICORE_FEASIBILITY](MULTICORE_FEASIBILITY.md) belgesidir.

## Çalışan bileşenler

| Dosya | Görevi |
|---|---|
| `rtl_engine/__main__.py` | evaluate, list, show ve compare komutları |
| `rtl_engine/configuration.py` | v1/v2 manifest, kaynak kümeleri, include/define, override ve parametre doğrulama |
| `rtl_engine/source_snapshot.py` | Sıralı kaynak/header kümesini kopyalama, dosya ve küme SHA-256 kaydı |
| `rtl_engine/project_export.py` | Göreli manifest ve SHA ile kaynak setini yeni bir dizine aktarma, bağımsız elaborasyon/sentez ile tekrar okuma |
| `rtl_engine/hierarchy.py` | Flatten öncesi modül/instance grafiği ve dosya bazlı tanım-instance eşlemesi |
| `rtl_engine/eda_runner.py` | Lint, RTL analizi, eşdeğerlik, karşı örnek tekrarı ve sentez |
| `rtl_engine/equivalence_results.py` | EQY durum/log/karşı örnek kanıtlarının sınıflandırılması |
| `rtl_engine/execution.py` | Süre sınırları, araç süreçleri ve komut kayıtları |
| `rtl_engine/experiment_manager.py` | Deney sırası, kaynak karmaları, referansı koruma ve rapor üretimi |
| `rtl_engine/experiment_store.py` | SQLite deney/aday geçmişi ve karşılaştırma |
| `rtl_engine/sequential_contract.py` | Ayrı sıralı giriş sözleşmesi ve gerçek RTL saat/durum modeli sınırları |
| `rtl_engine/sequential_runner.py` | Reset/cover/SBY ispatı, özgün RTL çok çevrimli tekrarı; senkron kipte isteğe bağlı ortak ölçüm |
| `rtl_engine/sequential_results.py` | Base case/tümevarım ayrımı ve tam girişli VCD sınıflandırması |
| `rtl_engine/native_formal.py` | EDARunner üzerinden doğrudan Yosys JSON/global-FF model proof'u; ilk SHA/kopya bağları ve özgün RTL kabulünden ayrı model kapsamı |
| `rtl_engine/native_preparation.py` | Kapalı kaynak snapshot'ından native model üretimi, ilk kaynak/araç/tarif bağı ve ayrı kaynak-model davranışsal köprüsü; özgün kaynak/native model replay'i |
| `rtl_engine/proof_diagnostics.py` | Native SBY loglarından aşama/induction tanısı, varsayım korunumu, konservatif ardışıl çıkış konileri ve eksiksiz yükümlülük kapsamı; kabul politikasından ayrı |
| `rtl_engine/asynchronous_timing.py` | Açık dört fazlı global olay modeli, reset/veri faz kısıtları ve iz doğrulama |
| `rtl_engine/technology_config.py` | Sabit Liberty/PVT/birim ve SDC/clock/mapping/amaç sözleşmesi; ölçüm snapshot karmaları |
| `rtl_engine/technology_measurement.py` | Mevcut EDARunner ile Yosys/ABC eşleme, alan tutarlılığı ve OpenSTA; faz kanıtları |
| `rtl_engine/postmap_verification.py` | Gerçek mapped Verilog/JSON/alan/port ve model kapsamı; RTL snapshot'ına stateless/senkron SMT ispatı, replay ve hash bağları |
| `rtl_engine/measurement_policy.py` | Kombinasyonel/senkron akışlarda ortak formal kapısı, bağlam, fizibilite ve alan seçimi |
| `rtl_engine/lint_policy.py` | Kaynak/kod/SHA/sayı/gerekçeye bağlı UNUSEDPARAM kabulü; bütün tanıları koruma ve açık PASS_WITH_WARNINGS |
| `rtl_engine/clock_gate_contract.py` | Ayrı clock-gate giriş v1 sözleşmesi; üç scalar giriş/tek çıkış, keyfî latch durumu, dar yapısal kapsam ve referansa bağlı COMBDLY kabulü |
| `rtl_engine/clock_gate_runner.py` | Dört fazlı kaynak-model safety/cover ispatı, native girdi karmaları, özgün model replay ve mevcut deney deposuna ölçümsüz kayıt |
| `scripts/cv32e40p_sleep_profile.py` | CG-B'ye özgü interface/parametre, yapısal kapsam, lint ve safety/cover adaptörü; ortak sıralı proof/replay yardımcılarını kullanır |

Çekirdeğe özgü ithalat pilotu [run_cv32e40p_pilot.py](../scripts/run_cv32e40p_pilot.py) adaptöründe, sabit kaynaklar `third_party/cv32e40p/`, yerel modeller/kontrol varyantları `platforms/cv32e40p/` altındadır. Adaptör SourceSet/snapshot/hiyerarşi/sentez yardımcılarını kullanır; sıralı çekirdeği genel `evaluate` proof kapısından geçirmez. Blok deneyi mevcut motorla yürür. Bu adım motorun kombinasyonel sınırını veya sonuç şemasını değiştirmedi.

## Değerlendirme sırası

1. Yapılandırma doğrulanır; v1 tek dosyalar veya v2 kaynak kümesi manifestin dizinine göre çözülür. Beyan edilmemiş literal include reddedilir.
2. Derleme sırası, kaynak/header dosyaları, include dizinleri ve define'lar yeni deney dizininde saklanır; dosya ve küme karmaları kaydedilir.
3. Araçlar kontrol edilir. Eksik araçla genel başarı üretilmez.
4. Referans lint/analiz/sentezden geçirilir; başlangıç seçeneği olarak korunur.
5. Adayın lint/analizi, flatten öncesi hiyerarşisi ve arayüz uyumu denetlenir; aynı kaynak/parametre/ön yüz koşullarıyla EQY çalıştırılır.
6. FAIL ise karşı örnek gerçek RTL snapshot'larında yeniden çalıştırılır. İz yetersizse UNKNOWN tutulur.
7. Yalnız PASS kaynak adayı sentezlenir. Ölçümsüz kombinasyonel kipte daha az generic hücre seçilir. `measurement` varsa referans ve PASS aday için mapping, gerçek Verilog/JSON kontrolü, kendi RTL'sine post-map proof ve ilk hash bağı gerekir; sonra STA/alan hedefiyle seçim yapılır. Eşit/kötü adayda referans korunur.
8. Sonuç dosyaları yazılır ve SQLite kaydı tamamlanır.

Manifestteki `expected_equivalence`, bilinen doğrulama örneğinin beklenen sonucudur. Gerçek formal sonucu değiştirmez; beklenen FAIL elde edilen aday yine seçim dışındadır. Deneyin kabul sonucu ile adayın gerçek formal durumu ayrı alanlarda tutulur.

Lint varsayılanı korunur. İsteğe bağlı `lint_policy` kendi sürümünü taşır; yalnız sabit dosya/SHA ve adet sınırıyla UNUSEDPARAM kabul eder. Ham tanılar bastırılmaz; kabul edilen lint `PASS_WITH_WARNINGS/lint_clean=false` olarak kaydedilir ve analiz kapısı bunu açıkça tanır. Başka tanı veya araç hatası kabul edilmez. Politika karşılaştırma koşuluna dahildir.

Kombinasyonel replay, tam `__pi_` giriş vektörünü ister. EQY partition'ı girişi dilimlediğinde VCD'de hem `gold.<port>` hem `gate.<port>` tam genişlikte, bilinen ve eşit vektörler varsa bunlar yalnız **aday giriş** olarak kullanılabilir. Özgün iki RTL snapshot'ında bütün çıkışlar yeniden değerlendirilir; gerçek fark yoksa FAIL kabul edilmez. Eksik/bilinmeyen/çelişen vektör veya yanlış genişlik UNKNOWN kalır; eksik bit sıfırla doldurulmaz. Giriş vektörünün kaynağı karşı örnek kaydındadır. Bu, sıralı iz/başlangıç kurallarını değiştirmez.

## Desteklenen kapsam

EC-13, gerçek bağımsız UART'ta açılabilir senkron başlangıç durumu sözleşmesini ve ABC PDR RTL→mapped ispatını doğruladı. Slang port tip çözümü ve generate yolları signed parametreli çok dosyalı projede denetlendi. Lint içermeyen import/reimport yolunda uygulanmış top parametreleri doğrudan Slang AST'den kontrol edilir. Portable export kaynak ve bağımlılıkları SHA bağlı yeni manifestte taşır. Sabit elaborasyondan üretilen instance-specific çıktı, kendi parametre kapsamıyla kaydedilir. [Gerçek RTL/IP kanıtları](EC13_GENERAL_PURPOSE_IP_VALIDATION.md).

Tek veya çok dosyalı küçük kombinasyonel Verilog/SystemVerilog; sıralı kaynaklar, beyan edilmiş literal header bağımlılıkları, include dizinleri, basit define'lar ve tam sayı parametreleri desteklenir. Yosys yerleşik ön yüzü korunur; açıkça seçilen Slang ön yüzüyle paket/import ve generate hiyerarşisi örneği doğrulanmıştır. Bu, bütün SystemVerilog dilinin veya gerçek işlemci IP'lerinin desteklendiği iddiası değildir.

Dosya başına 1 MiB, küme başına en fazla 1024 dosya/64 MiB ve deney başına 32 aday sınırı vardır. Kaynak kümesindeki göreli yollar güvenli ASCII/POSIX biçimindedir; kaynak kökü farklı konumda olabilir. Genel `evaluate` akışında makroyla üretilen/dinamik include, dış köke çıkan symlink, bellek, sıralı devre ve inout desteklenmez. Literal include'lar koşullu pasif dallarda olsa da beyan edilmelidir; bu muhafazakâr bağımlılık sözleşmesidir.

27 Ekim F4-A ekinde ayrı `verify-sequential` komutu tek ortak yükselen kenarlı saat ve senkron resetle eklendi. Sözleşme ve gerçek `$dff` bağlantıları denetlenir; başlangıç reseti harness varsayımıdır, DUT ilk durumu keyfîdir. Cover erişimi ve SBY başlangıç/tümevarım kanıtı gerekir; gerçek base-case FAIL özgün RTL snapshot'larında Icarus ile tekrarlanır. Asenkron/türetilmiş/çoklu saat, latch/bellek ve çevrim kayması reddedilir. [Tam kapsam](SEQUENTIAL_VALIDATION.md).

F4-B ekinde asenkron giriş sürüm 2 ile açık `0011` saat fazları ve reset bırakma/veri değişim koşulları eklendi. SBY `multiclock on`/`clk2fflogic` kullanır; async2sync ile senkrona indirgeme yoktur. `$adff` kaynağı/kutbu denetlenir; replay saat dahil bütün girişleri olaylar yerleştikten sonra uygular. Asenkron sayaç ve gerçek CV32E40P OBI bloğunda PASS/kenar dışı FAIL/replay doğrulandı. Türetilmiş/çoklu DUT saati, clock-gating, latch/bellek ve çevrim kayması kapsam dışıdır. [Güncel asenkron kapsam](ASYNCHRONOUS_VALIDATION.md). Yukarıdaki F4-A reddi, yalnız sürüm 1 modelinin sınırıdır.

Hiyerarşi JSON'u, elaborasyon ve process dönüşümü sonrasında, flatten öncesinde üretilir. Generate instance yolları, uzmanlaşmış modüller, kaynak konumları ve port genişlikleri tutulur. Üst parametre ayarları kaydedilir; ön yüz child parametre metadatasını vermiyorsa null olarak kalır. Dosya-instance eşlemesi yalnız modül tanım yerlerini gösterir; header/paket değişikliğinin tam transitif etki analizini veya tek instance'a patch uygulamayı henüz sağlamaz.

Çalışma dizinleri birbirinden ayrıdır; bu bir container sandbox'ı değildir. Subprocess çağrıları `shell=False` kullanır; süre aşımında süreç grubu sonlandırılır. Kaynak RTL dosyalarına yazılmaz ve deney sonunda kaynak karmaları yeniden denetlenir.

31 Ekim CG-A: ayrı `verify-clock-gate` komutu, reset içermeyen transparent-low modelde üç scalar giriş ve tek saat çıkışını karşılaştırır. Düzenli parent `0011`, sabit fazlarda enable/scan değişimi, ilk düşük gözlem sonrası settled karşılaştırma, keyfî DUT latch başlangıcı ve fairness olmaması sürümlüdür. Bu, genel sıralı akışın latch/çok-saat reddini kaldırmaz; sleep/core, root-clock duruşu ve teknoloji gated-clock STA'sını açmaz. [Gerçek kanıtlar ve sınırlar](CLOCK_GATE_VALIDATION.md).

Akış mevcut SourceSet/snapshot, EDARunner, SBY sınıflandırıcısı, kaynak/veri karmaları ve ExperimentStore'u kullanır; ayrı veri tabanı altyapısı eklemez. Kind `clock_gate_event_equivalence` ve sonuç sürümü 1'dir; ölçümlü sonuç v6 değişmedi. Kaynak modeli hazırlamak ASIC sentezi değildir; synthesis/measurement NOT_RUN, best null, optimization_success false ve comparison_key null kalır. SBY girdi kopyaları ve replay girdileri de ilk karmalara bağlanır. Bu sonuç PPA karşılaştırması olarak kullanılamaz.

Upstream nonblocking latch için gerçek COMBDLY tanısı korunur. Yalnız yeni clock-gate manifestinin `reference_lint_acceptance` v1 alanı, tam kaynak dosyası/SHA, tek COMBDLY ve açık gerekçeyle bunu PASS_WITH_WARNINGS olarak kabul edebilir. Verilator yalnız lint'tir; olay replay'i Icarus'tadır. Genel kombinasyonel UNUSEDPARAM politikası veya varsayılan katılık genişletilmedi. Platforma özgü source-lock ve gerçek generic dosya bağı `scripts/run_cv32e40p_clock_gate.py` adaptöründedir.

31 Ekim CG-B devamı: `scripts/run_cv32e40p_sleep.py` source-lock ve taze CG-A dosya bağı altında izole `COREV_CLUSTER=0` sleep+gate bileşimini çalıştırır. Platform isimleri/portları `cv32e40p_sleep_profile.py` içindedir; genel motor CV32E40P'ye bağlanmaz. `evaluate_sequential` için açık Python adaptör kancaları, ortak run_formal/özgün RTL replay, SourceSet ve ExperimentStore kullanılır; ikinci deney yöneticisi veya veritabanı eklenmez. Genel CLI v1/v2 sıralı latch/saat reddi sürer; özel adaptör bu sınırı yalnız kendi v1 kontratı ve entrypoint'i için açar.

Model girdisi mevcut F4-B schema 2 saat/reset dilidir; frontend seçimi ve lint kabulü ayrı source-pinned pilot v1 manifestindedir. Sonuç `kind=gated_control_event_equivalence/schema_version=1` ve adapter/proof-context karması taşır; ölçümlü v6 veya geçmiş sonuçlar yeniden yazılmaz. Başlangıçtaki iki reset çevrimi, faz 1/3 giriş değişimi ve düşük fazda reset release korunur. `opt_dff`, Slang'ın sabit asenkron yükünü gerçek `$adff` biçimine indirger; `async2sync` kullanılmaz. İki ungated async FF biti ve bir root-low gate latch'i açıkça denetlenir; derived-clock FF, başka state/init/bellek reddedilir.

Referansın üç çıkışı (`clk_gated_o/core_sleep_o/fetch_enable_o`) her gözlemde doğrudan karşılaştırılır. İç clock_en'e faz/sabitlik varsayımı konmaz; CG-A'nın dış enable varsayımı buraya taşınmaz. Ek durmuş-saat reset negatif hedefi ana proof'u daraltmaz. Pozitif cover replay mismatch gerektirmez; gerçek negatif replay ve ek hedef erişilebilir fark gerektirir. Native SBY src ve replay kaynak/TB/binary karmaları ilk okumadan sona bağlanır. Lint istisnaları yalnız CG-B pilotunda trial/dosya/SHA/sayı/gerekçe bağlı UNUSEDPARAM/UNUSEDSIGNAL/COMBDLY'dir; genel lint politikası değişmedi.

Bu kip PPA/seçim yapmaz. Parent hâlâ serbest çalışır; gerçek WFI/controller/ISA veya downstream çekirdek FF resetleri ispatlanmış sayılmaz. Scan override sırasında sleep=1/gated clock=1, reset sırasında başlamış yüksek pulse'ın bitmesi geçerli yerel davranışlardır. [Gerçek sleep/gate sonuçları](SLEEP_UNIT_VALIDATION.md). Ardından [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) uygulandı; CG-C PARTIAL kalır. Bütün core çıkışlarının olay ispatı ve varsayım kapanışı, CG-D ve teknoloji ICG/STA açık işlerdir.

## Kayıt ve kanıtlar

Her deney `artifacts/experiments/runs/<kimlik>/` altında girdilerini, komut kayıtlarını, araç sürümlerini, loglarını, JSON istatistiklerini, netlistlerini ve raporunu saklar. SQLite indeksi `artifacts/experiments/index.sqlite3` dosyasındadır.

Bir deney RUNNING olarak açılır, transaction ile bir kez tamamlanır. Yarım kalan deney başarı gibi sunulmaz. Karşılaştırma için referans karması, üst modül, parametreler, sentez tarifi ve araç koşulları uyuşmalıdır.

Yeni sonuç kayıtları şema v2'dir. Her trial tam `source_manifest`, değişen dosyalar ve derleme ayarlarını taşır; `comparison_context` ön yüzün gerçek okuma tarifini de içerir. Eski kayıtlar değişmeden okunur; yeni kaynak-kümesi/ölçüm bağlamıyla eşleşmeyen tarihsel koşular `compare` tarafından reddedilir. Çok dosyalı en iyi seçeneğin girişi `best_source_set.json` dosyasıdır; `best.sv` yalnız headersız tek dosya için kolaylık kopyasıdır.

Bu v2 anlatımı generic kombinasyonel akışındır. Ölçümsüz sıralı proof sonuçları senkron için v3, asenkron için v4/`kind=sequential_equivalence` kullanır; `proof_context`/karması ve kaynak/araç kanıtlarını taşır. O kipte sentez/seçim NOT_RUN, `best=null` ve karşılaştırma anahtarı yoktur. İlk isteğe bağlı teknoloji ölçümü v5'ti; post-map zorunlu güncel sonuç **v6**, backend bağlamı v2 ve iç post-map sözleşmesi v1'dir. Generic sayaç sentezi yapılmaz; ayrı technology mapping kaydı ve ortak alan seçimi kullanılır. Mevcut SQLite JSON alanları kullanılır; ikinci tablo/depo eklenmez. Tarihsel kayıtlar yeni proof almış gibi değiştirilmez, v5/v6 bağlamları compare ile karıştırılmaz.

Dosya düzenlemesinden önceki dört kayıt korunmuştur. Veritabanındaki dosya işaretçileri taşınmış; `show` komutu bu eski kayıtların deney içi yollarını güncel konuma çözer. Tarihsel ham JSON/log dosyaları değiştirilmemiştir; eski çalışma yolları bu dosyalarda görülebilir. İlk halleri [arşivde](../artifacts/README.md) bulunur.

## Ölçüm sınırı

Generic Yosys/ABC hücre sayısı korunur. İsteğe bağlı [teknoloji ölçümü](PPA_MEASUREMENT_CONTRACT.md), Nangate45 Liberty ile FF/kombinasyonel eşleme ve OpenSTA alan/STA sağlar; dört gerçek blok [raporda](PPA_VALIDATION.md). Hücre alanı fiziksel çip alanı değildir; `delay_ns` SDC giriş gecikmesi dahil max data arrival'dır. Critical-path span, setup/hold slack ve yol/endpoint sayıları ayrıca kaydedilir. Parazitik, post-route/sign-off ve güç sonucu yoktur.

Ölçüm bağlamı Liberty/PVT/SDC/clock/mapping/amaç, post-map sözleşmesi ve araç/adaptör kimliğini içerir. Kaynak formal PASS olmayan aday mapping'e alınmaz; mapped proof/binding PASS olmadan STA/ana metrikler üretilmez. `status=PASS` kontrol akışının kabulüdür; `optimization_success` yalnız fizibil, kesin düşük alanlı aday seçildiğinde true'dur. Geçerli fakat kötü/sınır dışı adayda referans kalır. CPU user/system ve max RSS ölçümlü koşulardaki motor komutlarında kaydedilir; ölçülemeyen değer uydurulmaz.

Post-map modelleri aynı Liberty'den üretilir; kullanılmayan eksik fonksiyonlu hücre atlanabilir, kullanılan eksik/blackbox/tri-state model reddedilir. Stateless kombinasyonel ve F4-A senkron harness aynı SBY/Bitwuzla/classification/replay yardımcılarını kullanır. Kaynak RTL ↔ aday RTL ve her RTL ↔ kendi netlisti ayrı alanlardır. İlk mapping karması üzerine yazılmaz; proof/STA boyunca ve ölçüm sonunda girdiler denetlenir. [Kanıtlar](POSTMAP_VALIDATION.md). Yosys ön yüz/importer ortak güven sınırıdır; araç qualification'ı veya IEEE dört değerli/timing simülasyon ispatı yoktur.

OpenROAD veya başka ölçüm seviyesi, `TechnologyMeasurement` arayüzüne yeni adaptör/recipe ve sürümlü bağlamla eklenebilir. Strateji ve aday üretici bu adaptörü değiştirmek zorunda kalmamalıdır. Fiziksel sonuçlar post-synthesis bağlamıyla karşılaştırılamaz.

## IP ve çekirdek ölçeğine genişleme

Nihai hedef ve kabul aşamaları [proje özetinde](overview.md) tanımlıdır. CV32E40P ölçeğine geçişte katmanların durumu şöyledir:

- **Kaynak kümesi:** Sıralı dosya listesi, paket/include/define ve byte düzeyinde snapshot var. CV32E40P adaptörü gerçek Git/sürüm ve dosya karmalarını denetler; genel manifestte revision hâlâ beyan etiketidir. Genel dış bağımlılık çözümü henüz yoktur.
- **Proje analizi:** Seçilen HDL ön yüzüyle elaborasyon, korunmuş hiyerarşi ve tanım-instance haritası var. Gerçek IP uyumluluğu ve transitif etki analizi ayrıca geliştirilecek. Eksik bağımlılık geçerli analiz sayılmaz.
- **İspat sözleşmesi:** F4-A senkron ve F4-B koşullu asenkron blok modelleri, özgün RTL olay/zaman izi tekrarı var. Çekirdek clock-gating ve daha genel çevre/çevrim ilişkileri ayrıca geliştirilecek.
- **Hiyerarşik doğrulama:** Yerel ispatın varsayımları ve üst modüle etkisi ayrı değerlendirilecek. Tam çekirdek kanıtı alınmadan bu kapsamda PASS iddiası yapılmayacak.
- **Ölçüm sözleşmesi:** Nangate45 alan/STA, sabit Liberty/PVT/SDC ve güncel v6 post-map/hash kapısıyla çalışır. Asenkron/gated-clock ve fiziksel akış açık; generic/post-synthesis/fiziksel seviyeler ayrıdır.
- **Entegrasyon regresyonu:** Referans eşdeğerliği ile mimari/specification testleri ayrı sonuçlar taşıyacak; biri diğerinin yerine kullanılmayacak.

Kaynak kümesi ve flatten öncesi hiyerarşi kontrollü örneklerde ve sabit CV32E40P hedefinde çalıştırılmıştır. [CV32E40P pilotunda](CV32E40P_PILOT.md) çekirdek elaborasyon/generic sentez ve kombinasyonel blok kontrolü var; çekirdek lint uyarıları açıktır. F4-B izole gerçek OBI bloğunda koşullu asenkron proof sağlar; tam çekirdek/clock-gating, fiziksel ölçüm ve sistem regresyonu hâlâ planlanan genişlemelerdir.

[Sıkıştırılmış komut çözücüsü pilotu](CV32E40P_DECODER_PILOT.md), paketli gerçek blok için üç parametre ayarını aynı motorla değerlendirir. `scripts/run_cv32e40p_decoder.py` mevcut `run_pilot`/SourceSet/override/snapshot yardımcılarını kullanır; FPU kapalı çekirdekte yalnız kanıtlanmış kontrol dosyasını değiştirip instance, port ve adlandırılmış bağlantıları denetler. Çekirdeğe verilen referans/aday karmaları gerçek blok proof snapshot'larına işlem öncesi/sonrası bağlanır; yalnız dosya adının veya tek dosya değişmiş olmasının uyuşması yeterli değildir. Çekirdek kaynağına yazmaz. Bu kanıt kaynak değişimi ve derleme fizibilitesidir; blok PASS'i tam çekirdek proof'una yükseltmez. Genel instance patch veya compositional proof sistemi uygulanmış değildir.

## Algoritma ve sistem değerlendirmesinin ayrımı

EC-14 `ObjectivePlan` sabit metrikleri, birimleri, yönleri, kapsamı, aşamayı, yol sınıfını ve hard constraint’leri açıkça tanımlar. `decide`, mevcut native kanıtları karşılaştırır ve karar üretir. Eski `ConstrainedMinimum` akışı kullanılmaya devam eder. Yapılandırılabilir hedef süreci modelden bağımsızdır. Yetkilendirilmiş API profillerinde istek bütçeyi azaltabilir ve kullanıcı hedefi belirleyebilir. Operatör kısıtları ve native proof geçitleri korunur. [EC-14 sözleşmesi ve deneyler](EC14_MULTI_OBJECTIVE_OPTIMIZATION.md).

Planlanan görev sınırları:

| Bileşen | Sorumluluk | Bugünkü durum |
|---|---|---|
| Project/SourceSet ve hiyerarşi analizi | Çok dosya, bağımlılık ve instance haritası; ISA'dan bağımsız proje modeli | v2 kaynak kümesi ve tanım-instance haritası var; dış IP/dependency resolver ve instance bazlı patch yok |
| Hardware Knowledge Layer | Kaynağı izlenebilir IP/yapı/kısıt/proof/ölçüm/deney bağlamı | HKL V1 kaynak–hiyerarşi görünümü ve hedef planı üretir. Diğer sorgu arayüzleri taslak. |
| CandidateProvider | Dosya ya da yerel/sunucu/bulut adaptöründen aday ve köken bilgisi | Dosya sağlayıcısı ve yerel Ollama adaptörü mevcut. Canlı model çalıştırma açık. |
| SearchStrategy / RankingPolicy | Sonraki istek, duruş ve kısıt altında sıralama | Bağımsız aday stratejisi ve kısıtlı minimum politikası çalışıyor. |
| Model/deployment kataloğu ve görev/yetenek profilleri | Model/sağlayıcı/rol kimlikleri, izinli yetenekler ve kanıta bağlı görev/geçmiş görünümü | AMO-01 taslağı; registry veya profiler uygulanmadı |
| İş birliği, sağlayıcı adaptörleri ve yürütme scheduler'ı | Yapılandırılmış rol/bağlam aktarımı; LOCAL/SERVER/CLOUD çağrıları, seri yükleme/boşaltma veya izinli paralellik | AMO-01 taslağı; gerçek model çağrısı/yaşam döngüsü yok |
| ProofContext ve EDARunner | Doğrulama kapsamı/varsayımları ve araç çağrıları | Kombinasyonel EDARunner, senkron F4-A ve dört fazlı asenkron F4-B blok modeli var; çoklu DUT saati/clock-gating/çekirdek proof yok |
| MeasurementRecipe | Generic/teknoloji/fiziksel ölçüm tarifi; birimler ve koşul kimliği | Generic ve isteğe bağlı Nangate45 alan/STA tarifleri var; genel fiziksel adaptör yok |
| SystemEvaluation | Single-core ve multicore PPA/workload/protokol sonuçlarını ayrı ölçme | EC-11 kontrollü bağımsız ve ortak veri çift çekirdek, reset kapsamlı kaynak ispatı, mapped ve yerleşim/CTS tanısı. Workload ve tam RTL→mapped açık. |
| Instance optimization | Elabore yola, tanıma, parametreye ve kaynak SHA’ya bağlı etki önizlemesi ve native RTL specialization | Shared, instance-specific ve hybrid pilotta çalışır. Katalog ve etki önizlemesi yerel kimlik doğrulamalı API’dedir. |
| ExperimentStore | Tekrarlanabilir kayıt, konfigürasyon/seed/tekrar ve karşılaştırma | SQLite var; araştırma/sistem alanları genişletilecek |

CV32E40P ilk adaptör/test platformudur; ISA'ya özgü doğrulama veya uygulama kuralları genel EDARunner'a gömülmeyecek. Birden çok instance'a uygulanan patch'in hedefleri ve etki kapsamı kayıt altında tutulacak. Paylaşımlı kaynak değişikliklerinin protokol/veri/ilerleme değerlendirmesi çekirdek içi eşdeğerlikten ayrı olacak.

## Hardware Knowledge Layer

V1 `inspect-design`, `optimize` ve CV32E40P pilotunun ürettiği Yosys JSON ve hiyerarşiyi kaynak snapshot'ına bağlar. Plan hedef dosyanın gözlenen tanım yollarını ve portlarını gösterir. Bütçeli optimizasyonda referans ölçüm ve mapped proof kayıtlarına da bağlanır. Üretici yalnız arayüz ve gerekli kontrol adımlarını alır. [V1 sözleşmesi](HARDWARE_KNOWLEDGE_LAYER.md).

26 Ekim 2026 kararı ve beş başlıklı kısa değerlendirme [HARDWARE_KNOWLEDGE_LAYER](HARDWARE_KNOWLEDGE_LAYER.md) içindedir. SourceSnapshot, hiyerarşi ve EDARunner/ExperimentStore artefaktlarından sürümlü, kanıta bağlı bir görünüm türetilecek; asıl kaynak ve sonuçlar bu bileşenlerde kalacak. Gelecekte CandidateGenerator/Strategy hedef instance için kapsamı sınırlı ContextBundle isteyebilecek. Bu taslak mevcut çalışma sırasını veya sonuç şemasını değiştirmez.

Kesin/yapısal sorgunun arkasına ileride isteğe bağlı RetrievalProvider eklenebilir; RAG, embedding, graf/veri tabanı seçimi yapılmadı. Eksik parametre, bağlantı, protokol veya clock/reset bilgisi tahminle doğrulanmış bilgiye dönüştürülmez. Erişim sonucu proof/ölçüm kabulünün yerine geçmez. Sekiz haftalık kapsam korunur; gerçek IP, formal ve karşılaştırılabilir PPA önceliği devam eder.

## Adaptif çoklu LLM — planlanan genişleme

28 Ekim 2026 [AMO-01 araştırma/mimari planı](research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md), dokuz mantıksal sorumluluğun arayüzlerini, veri akışını, efor tahminini ve kabul sırasını tanımlar; bunlar çalışan kod modülleri veya zorunlu ayrı servisler değildir. Registry/profiller ve iş birliği/context builder küçük modüllerde birleştirilebilir.

Karar politikası genel OptimizationStrategy içinde hedef bölge, dönüşüm/üretici, model, sağlayıcı, rol, iş birliği ve devam/dur kararını verecek. Collaboration Manager yapılandırılmış FeedbackEnvelope ve sınırlı ContextBundle hazırlayacak. Scheduler bağımlılık, izin, RAM/VRAM, model residency ve kotaya göre bu planı yürütecek. Model seçim algoritması local seri çalışma veya tek sağlayıcı protokolüne bağlanmayacak. LOCAL/SERVER/CLOUD ortak adaptör sözleşmesine, HIBRID izinli çağrı bileşimine karşılık gelir. Aynı model farklı rol/sağlayıcıda kullanılabilir; model/deployment/sağlayıcı kimlikleri ayrı tutulur.

CandidateGenerator patch/snapshot ve köken üretir; model adaptörü yalnız inference/usage ve destekleniyorsa load/unload/cancel sağlar. Planner/reviewer çıktısı aday olmayabilir. Native EDA sonucu mevcut EDARunner, sequential runner ve technology/post-map/binding kapılarından gelir; çoklu model görüşü kabul politikasına müdahale etmez. Her yeni aday yeniden doğrulanır; referans dosyaları korunur. Çağrı/karar/feedback olayları ileride sürümlenip mevcut run/trial ve artefakt karmalarına bağlanacak; bugün v6 veya SQLite migration değişikliği yoktur.

İlk yerel scheduler profili aynı anda tek GPU modeli ve gözlenebilir yükleme/boşaltma maliyetidir; 4 GB VRAM'e sığma garantisi verilmez. Desteklenmeyen unload veya sunucu kaynak ölçümü eksik olarak kaydedilir. İzinli sunucu/bulut paralelliği ayrı yürütme profilidir. Model çıktısı, karşı örnek ve EDA özeti aktarımı da veri politikasından geçer; yerel/kurum içinden otomatik bulut fallback yoktur.

Öncelik mevcut teknoloji alan/STA ve proof sınırlarıdır. AMO-01 kararında sıradaki küçük kapı CG-A idi; 31 Ekim'de CG-A ve ardından izole CG-B tamamlandı. CG-C envanter ve core-elaborated decoder fizibilitesi uygulandı; bütün-top olay sözleşmesi/bütçesi ardından denendi, sınırsız proof TIMEOUT kaldı. Sıradaki iş tümevarım darboğazı ve verification backend fizibilitesidir. Seçilen hedefin kabulünden sonra registry/adaptör → kaynak scheduler'ı → feedback/benchmark → sabit iş birliği ve router baseline'ları → boşluk/hipotez pilotu sırası izlenir. Özgün algoritma seçilmedi; model indirme/fine-tuning, gerçek API çağrısı, UI/RAG veya multicore uygulaması başlatılmaz.

## CG-C envanter ve core-elaborated decoder fizibilitesi

Genel `clock_inventory` modül/port ve eşit genişlikli buffer aliaslarını çözer; mantık üzerinden clock eşitlemez. Desteklenmeyen state/primitive, bellek veya eksik giriş fail-closed reddedilir. Adlar JSON vektörlerinin sıfır tabanlı bit konumlarını gösterir. IP tüketici/polarite/instance kabulü ve yerel decoder proof/uçları platform profilindedir. Üç tam core snapshot gerçek Slang elaborasyonundan geçer; processed ve normalized state ayrı raporlanır. Gerçek child modül native JSON üzerinden çıkarılır; parent parametresinden child metadata uydurulmaz.

Stateless leaf bütün 32 giriş/34 çıkış biti için SBY prove ile sınanır; negatifin erişilebilir vektörü özgün RTL’de doğrulanır. Mevcut ExperimentStore şeması kullanılır; CG-C sonuç v1, best/comparison_key null, optimization_success false. CG-B dosya bağı varsayım kapanışı değildir. Bu ilk leaf kapısında CG-C PARTIAL ve core_equivalence NOT_RUN kalır; sonraki bütün-top olay deneyi CORE_EVENT_VALIDATION içinde ayrı TIMEOUT kaydı taşır. Genel sıralı/generic/ölçümlü şemalar değişmez. [Kanıtlar](CORE_INTEGRATION_FEASIBILITY.md).

## Deneysel tam-top olay doğrulayıcısı

`cv32e40p_core_event_profile` ve `run_cv32e40p_core_event` yalnız platform katmanındadır. Fiziksel top arayüzü native CG-C bağlamından alınır; 13 çıkışın 113 biti ve dört salt gözlem karşılaştırılır. Hiyerarşik observer için Slang keep-hierarchy yalnız bu yerel tarifte kapatılır; derived clock/latch/reset korunur. Ek state portları gerçek Q bitlerine bağlı gözlemdir, eşitlikleri assert edilir; iç feedback varsayımı değildir. Yeni genel strateji/LLM arayüzü veya araştırma politikası yoktur.

Özgün snapshot bağımsız sv2v frontend'inden geçip dört-değerli Icarus ile replay edilir. Slang/Yosys formal netlisti özgün kaynak replay'i diye kullanılmaz. Ayrı sürüm/SHA kilitli sv2v PATH'e eklenmez. Her komut/girdi/araç/iz/binary ilk karması saklanır; post-hoc src karması ilk modelin yerini alamaz. Core event sonuç v1 mevcut SQLite'ta seçim dışıdır; positive TIMEOUT ile gerçek fiziksel negatif FAIL ayrıdır.

Ek tam-kontrol bayrağında `baseline_summary/latest` temel regresyon kabulü, `summary/latest_attempt` native core deneyi dahil sonuçtur; TIMEOUT/UNKNOWN kod 2 ve CG-C PARTIAL kalır. Measurement v6/backend v2/post-map v1 veya genel F4 latch/saat reddi değiştirilmedi. [Kapsam ve gerçek engeller](CORE_EVENT_VALIDATION.md).

1 Kasım core-event v2: cover history yalnız erişim koşulunu güçlendirir; v1 ile safety assume listesi aynıdır. Normal-fetch kabulü, kaynak replay'inde bütün scan prefix'ini ve gerçek gated kenar öncesi fetch kaydını ayrıca denetler; yalnız cover etiketi yeterli değildir. V1 kabulü altı cover ile okunabilir, yeni normal-fetch yükümlülüğü v2'ye aittir. Runtime progress native log/ilk SHA'ya bağlı gözlemdir; verdict değiştirmez. Frozen --syn/PDR tanıları development artefaktıdır; ana engine/DB/PPA şeması ve kabul backend'i değişmedi. [Kaynak ve sınırlar](CORE_EVENT_NORMAL_FETCH.md).

## CG-C koşullu durum sınırı

`rtl_engine/state_boundary.py`, native JSON'daki bütün desteklenen state hücrelerini ve ortak özgün Q alias'larını denetler; yalnız ayrı kesit modellerinde Q'yu ortak giriş yapar. Veri, saat/reset/enable ve fiziksel çıkış fonksiyonları yerel lemalardır. Latch D yalnız transparent fazda karşılaştırılır; özgün state/DUT'a yazılmaz. Genel `run_formal(flatten=False)` varsayılan tarifi korur; yalnız yeni pozitif kesit çağrıları açık düzleştirme kullanır. Çekirdek isimleri, bozuk kontrol mutasyonları ve bağımlılık yürütme platform script'indedir.

Bağımsız başlangıçlı, state hücreleri korunan iki modelde reset sonrası Q/kontrol eşitliği BMC prefix'inde assert edilir. Bu bounded kabul ve ortak-Q yerel leması ayrı alanlardır; unbounded event-history/latch bileşimi açık öncüldür. Yeni `cv32e40p_state_boundary_feasibility/v1` sonucu ve mevcut SQLite kaydı ölçümsüz/seçim dışıdır. Yerel negatifin cut-state sürülen replay'i, özgün erişilebilir core FAIL olarak saklanmaz. [Tam sözleşme ve kanıtlar](STATE_BOUNDARY_VALIDATION.md).

## Native JSON model backend'i

`EDARunner.verify_native_models` internal API'si, normalize edilmiş tek-flat modülleri Verilog'a geri aktarmadan doğrudan SBY'ye verir. İlk kapsam bilinen kombinasyonel hücreler ve global-clock `$ff` hücreleridir. Native init nitelikleri korunur; bellek/process/formal-DUT/blackbox veya farklı arayüz reddedilir. İlk source/private-copy/miter/config/native-src SHA'ları proof öncesi ayrı input_binding.json ile kaydedilir; eski proof dizini yeniden yazılmaz.

`native_model_formal/v1` phase sonucu native model ve explicit harness kapsamındadır. Source_equivalence NOT_RUN kalır; model PASS'i kaynak RTL kabulüne, best seçimine veya CG-C'ye taşınmaz. Kaynak/normalizasyon qualification'ı, erişilebilir kaynak replay'i ve üst-seviye ExperimentStore kabulü çağıranın ayrı sorumluluğudur. Genel evaluate/F4/ölçüm tarifleri değişmez; yeni CLI manifesti veya üretici/strateji yoktur. [API, gerçek testler ve CV32E40P deneyi](NATIVE_MODEL_VALIDATION.md).

## Kaynak ile native model arasındaki bağ — 8 Kasım 2026

`EDARunner.prepare_native_model` kapalı SourceSnapshot kümesini, parametre/define/include bilgisini, gerçek Yosys binary'sini ve kullanılıyorsa Slang plugin'ini ilk SHA'larıyla bağlar. Optimizasyon öncesi elaborasyon da saklanır; source init, bellek, formal DUT hücresi ve izlenmeyen dosya/çalışma-zamanı girdileri reddedilir. İşlenmiş kaynak Verilog'u ile `clk2fflogic` sonrası JSON ayrı artefaktlardır. `source_native_preparation/v1` PASS yalnız provenance kabulüdür; davranışsal eşdeğerlik değildir.

`EDARunner.qualify_native_model`, aynı bağlanmış kaynak ve F4-B sözleşmesi altında bütün fiziksel çıkışları karşılaştıran sabit miter'la ayrı SBY prove/cover çalıştırır. Base+tümevarım, iki reset cover'ı ve özgün kaynak/native model replay'i olmadan PASS yoktur. Replay'deki model-step clock yalnız native global FF'lerin simülasyon görünümünü ilerletir; donanım kaynağına bağlanmaz, DUT iç state'i zorlanmaz. İlk origin/qualification/proof kayıtları sonradan dönen metadata ile değiştirilemez.

`source_native_qualification/v1` sonucunun normalization_equivalence alanı bu temsil ilişkisine aittir. Source_equivalence NOT_RUN kalır: referans/adayı karşılaştıran üst deney, tam core/ISA kabulü ve aday seçimi ayrı yükümlülüklerdir. Genel evaluate/F4/post-map/ölçüm tarifleri ve SQLite şeması değişmedi. [Gerçek küçük örnekler, core fizibilitesi ve sınırlar](NATIVE_ORIGIN_VALIDATION.md).

## EC-01 çıktı yükümlülükleri ve native ilerleme tanısı

8 Kasım 2026: `proof_diagnostics.py` gözlenen SBY aşamalarını ve konservatif ardışıl çıkış konilerini raporlar. `qualify_native_model(..., diagnostic_outputs=True)` tam aynı modeller/varsayımlar altında çıkış başına bağımsız prove çalıştırır; state cutpoint veya Q-equality assume eklemez. Alt liste yalnız kısmi kapsamdır. Tanı monolithic kabulü değiştirmez; nested progress/plan/diagnostics v1, eski dış sonuçlar ve ölçüm/SQLite şeması korunur. Bilinmeyen source-native context alanları ERROR ile reddedilir. [EC-01 kanıtları ve yöntem sınırı](EC01_CORE_FORMAL_DIAGNOSTICS.md).

## Native saat ve latch geçmişi assert lemaları

`native_history.py` ilk SHA bağlı JSON'a yalnız output alias'ları ekler; örnekleme kayıtlarını gerçek D bağlantılarından bulur. Native hücre/bağlantı/init değişmez. Dört ayrı tek-model ispat ve cover, ardından kanıt/miter/model/evidence SHA denetimiyle mevcut kaynak/native miter'ına yalnız ek assert uygulanır. Çevre assume listesi ve fiziksel output assertion'ları korunur; varsayılan qualification tarifi/kabulü, PPA ve veri tabanı şeması değişmez. Bu iç faz çapraz-model state hizalaması veya otomatik assume-guarantee yöntemi değildir. Alias'lar platform sürücüsündedir. [Kapsam ve gerçek sonuçlar](NATIVE_HISTORY_VALIDATION.md).

## Kaynak/native bütün-state hizalaması

`state_alignment.verify_state_alignment` kapalı source-preparation bağını yeniden denetler; bit başına bütün görünür ortak alias'ları tutarlı bir native hedefe çözer. Modeller yalnız ek output alias'ı alır; Q ortak girişe çevrilmez. Aynı F4-B altında bütün state ve fiziksel çıkışlar assert, reset-prefix sayaç sınırları da ek assert yükümlülükleridir. İlk türetme ve log/VCD kanıt ledger'ları ayrıdır; `verify_alignment_binding` mutable dönüş metadata'sını ilk mühürle karşılaştırır. Phase sonucu v1, source/normalization kabulü NOT_RUN ve seçim dışıdır; orijinal replay/üst kabul platform çağıranındadır. IP adı motora konulmadı. [Kanıt ve açık induction sınırı](STATE_ALIGNMENT_VALIDATION.md).

## Bağımlılık kapanışlı state yükümlülükleri

`alignment_partitions` gerçek source Q sınırında D ve clock/reset/enable fan-in'ini toplar; sınırlı eşit-width routing dışında konservatif whole-cell bağımlılığı kullanır. Domain ve SCC grafiği türetilmiş, ilk modele bağlı analizdir; bağımsızlık teoremi değildir. Her proof aynı tam source/native modelleri, aynı F4-B varsayımlarını ve yalnız seçilmiş state assertion'larını kullanır. Destekler aynı parent/model/context ve gerçek native PASS doğrulamasından sonra yeniden assert edilir; state cutpoint veya Q equality assume eklenmez. Kapanmayan bağımlılık NOT_RUN kalır. Aggregate bit kapsamını yinelenmeden sayar; state conjunction PASS bile physical/full-core kabulü değildir. [Sözleşme ve kanıt](ALIGNMENT_PARTITIONS_VALIDATION.md).

## Native state olay kuralları

`state_event_laws` aynı ilk SHA bağlı kaynak/native hazırlığında bütün state bağlantılarını alias üzerinden çözer ve yalnız native gözlem output'ları ekler. Reset, kenarda veri örnekleme, kenarsız hold ve latch kuralları tek-model/base+tümevarımlı ayrı yükümlülüklerdir. Bunların ortam assume listesi boştur; çapraz-model Q ilişkisi kurulmaz. Native sonuç/ilk input/log ve canonical miter denetiminden sonra aynı kurallar tam alignment miter'ına yalnız ek assert olarak taşınır. F4-B varsayımları ve bütün state/fiziksel çıkış karşılaştırmaları korunur. Yerel law PASS ile kaynak/native veya tam-core kabulü ayrıdır; mevcut qualification/PPA/DB sözleşmeleri değişmez. [Gerçek sonuç ve açık bileşim sınırı](STATE_EVENT_LAWS_VALIDATION.md).

## Kaynak/native D ve kontrol geçmişi

`cross_model_history` iki tam modelde yalnız eş arayüzlü output gözlemleri ekler. Kontrol projection'ları ve D vektörü mevcut/önceki örnekte ayrı assert yükümlülükleridir; joint bütün eski Q/fiziksel assert'lerini korur. Latch D, iki taraftan en az biri açıkken karşılaştırılır; kapalı uçtaki gözlem maskesi state/RTL/VCD değiştirmez. Source/native Q cutpoint veya yeni iç assume yoktur. Kaynak export'u, ilk request/private-copy zinciri, canonical miter ve native verdict/tanık ilk SHA ile bağlanır; mutable scope/model metadata'sından kaynak kabulü üretilmez. [Gerçek sonuçlar](CROSS_MODEL_HISTORY_VALIDATION.md).

## Kaynak kontrolü log dizininin sahipliği

`verify_checkout` ilk Git çağrısından önce canonical log dizininde kalıcı bir claim dosyasını exclusive oluşturur. Boş-dizin kontrolündeki eş zamanlı yazma yarışı böyle kapanır; mevcut kanıtlar veya yarıda kalmış deneme dizinleri yeniden kullanılmaz. Yaprak symlink reddedilir; üst yol alias'ı aynı claim'e çözülür. Kaynak kontrolünün dönen alanları ve EDA kabulü değişmez. Bu koruma önceki kayıp metadata byte'larını geri yüklemez. [Gerçek yeniden üretim ve doğrulama](EVIDENCE_PRESERVATION_VALIDATION.md).

## Ortak primary-input FF örnekleri

`shared_samples` iki normalize flat DUT'nin parent primary input bağlantılarından doğrudan/ters giriş örneği ilişkilerini çıkarır. Çocuk adı veya iç Q/D eşitliği eşleştirme öncülü değildir. Dondurulmuş input/uygulama/projection planı ve deterministik türetim yeniden doğrulanır. Bağımsız property projection'ı eski assert/cover'ları açıkça listeler; bütün assume'lar ve DUT state/init/bağlantıları korunur. İlk global örnekten sonra seçilmiş yardımcı Q'lar assert edilir; negatif yalnız yeni gözlem karşılaştırmasını bozar. Bu internal API kaynak qualification, mimari state kabulü veya yeni ölçüm backend'i değildir. Tam joint deneyi eski yükümlülükleri ayrıca geri koyar; seçilmiş helper PASS'i parent kabulünü yükseltmez. [Gerçek IP sonuçları ve gate olay öncülleri](SHARED_SAMPLE_VALIDATION.md).
