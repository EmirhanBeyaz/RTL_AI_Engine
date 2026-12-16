# Proje kapsamı ve kabul hedefleri

Tarih: 26 Ekim 2026. Bu belge, kullanıcı tarafından verilen uzun vadeli kapsamın kalıcı kaydıdır. Çalışan yetenek, geliştirme hedefi ve doğrulanmamış araştırma varsayımı ayrı tutulur. Bilimsel kabul koşulları [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) içinde tanımlıdır.

1 Aralık 2026 doğrulama tabanı: **M2/M5–CG-C PARTIAL**. İzole sleep ve 8 bit gated kayıt probunda CG-D durabilen root clock ve CG-E Nangate45 ICG, mapped proof ve generated-clock STA PASS aldı. Tam çekirdek entegrasyonu NOT_RUN. State-port devamıyla 668 test geçti. Tam çekirdek source/native base24 PASS ve induction180 s TIMEOUT kaldı. [Root-clock kanıtları](ROOT_CLOCK_TECHNOLOGY_VALIDATION.md), [state-port kanıtları](STATE_IMPLICATIONS_VALIDATION.md).

Aynı gün state-port devamı: motora ilk kaynağa bağlı, bit düzeyinde rol fan-in çıkarımı ve koşullu D/control ispatı eklendi. Gerçek pilot latch-D için 9 hücre/83-bit öncüllü, gated CLK için 1-bit öncüllü PASS/cover/negatif aldı. İki taraflı 8 geçiş kuralı ve2 saat-tutarlılığı PASS'i tam joint'e yalnız assert olarak taşındı; base24 PASS/induction180 s TIMEOUT, CG-C PARTIAL kaldı. Bu öncüllerin kendileri kapatılmadı; yeni state kapsamı/optimizasyon veya özgün algoritma kabulü yoktur. [Gerçek sonuçlar ve API](STATE_IMPLICATIONS_VALIDATION.md).

## 27 Aralık akademik demo

15 Aralık DT-01 ile Ubuntu 24.04 yerel masaüstü ve taşınabilir `0.18.0-rc.3` teslim kapsamına girdi. Kabul mevcut kombinasyonel demo ve kullanıcı RTL iş akışlarını ayrı GTK penceresinde, otomatik kimlik ve native dosya iletişim kutularıyla doğrular. Windows x86-64 WebView2/WSL2 dağıtımı için build altyapısı hazır. Windows çalıştırma ve native EDA kabiliyeti ayrı ve açık kabul kapılarıdır. [DT-01 sonuçları ve kurulum](DT01_DESKTOP_APPLICATION.md).

2 Aralık 2026 itibarıyla birincil teslim, gerçek EDA'ya bağlı, grafik arayüzlü ve AI destekli modül optimizasyon demosudur. Tam çekirdek CV32E40P eşdeğerliği, fiziksel tasarım, multicore ve SCI-E araştırma hedefleri uzun vadeli iş olarak sürer. CG-C PARTIAL ve 83 bitlik state öncülü açık doğrulama yükümlülüğüdür. Demo kabulü, seçilen modülün gerçek RTL ve mapped-netlist proof'larına ve ölçümüne dayanır. Aşağıdaki eski plan kayıtları kendi tarihlerindeki durumu gösterir.

| Faz | Hedef zaman | Teslim |
|---|---|---|
| A | 2–6 Aralık | Mevcut RTL ithalatı ve yapısal analiz, dosya sağlayıcısı, bütçeli optimizasyon, ayrı RTL/netlist proof, alan ve zamanlama ile seçim, izlenebilir kayıt. Ortak sağlayıcı sözleşmesi ve LOCAL adaptör temeli. |
| B | 7–13 Aralık | Gerçek LLM'den yapılandırılmış üretim, LOCAL/SERVER/CLOUD adaptörlerinin erişim koşullarında doğrulanması, analiz planı, karşı örnekle onarım ve yinelemeli optimizasyon. |
| C | 14–17 Aralık | Hardware Knowledge Layer V1, görev bazında model iş birliği, kod inceleme ve açık izinle hibrit model yönlendirme. |
| D | 18–23 Aralık | Backend API, asenkron iş yönetimi, GUI, RTL farkı ve dalga şekli inceleme. |
| E | 24–27 Aralık | Entegrasyon testleri, sabit CV32E40P modül demosu, tekrar üretilebilir deneyler ve sunum. |

Her fazın kabulü, çalışan komutlar ve gerçek sonuçlarla kaydedilir. Tarih planı bir teslim hedefidir. Faz A'dan sonraki geliştirme kullanıcı değerlendirmesiyle başlar. [Faz A raporu](ACADEMIC_DEMO_PHASE_A.md).

2 Aralık kullanıcı kararıyla backend geliştirmesi devam ediyor. Faz B'de canlı LOCAL aday üretimi, karşı örnekle onarım ve ölçüm geri bildirimi doğrulandı. SERVER ve CLOUD için HTTPS adaptörü hazır, canlı uzak deneyler açık. Backend'de HKL V1 ve yönlendirme sonrasında API ile asenkron iş yönetimi tamamlanacak. Frontend backend kabulünden sonra başlar. [Faz B raporu](ACADEMIC_DEMO_PHASE_B.md).

HKL V1 ve yapılandırılmış modül planı çok dosyalı RTL, CV32E40P ve canlı ALU onarımında doğrulandı. Sıradaki backend işi görev bazlı model yönlendirme ve inceleme akışı, ardından asenkron iş yönetimi ve API. [HKL V1 sonuçları](HARDWARE_KNOWLEDGE_LAYER.md#doğrulanan-koşular).

Faz C'de açık üretim/onarım/inceleme rotaları, iki çevrimdışı model ve yerel TLS üzerinden yetkilendirilmiş hibrit CLI doğrulandı. Sıradaki backend işi asenkron iş yönetimi ve API. [Faz C gerçek sonuçları](ACADEMIC_DEMO_PHASE_C.md).

Faz D backend API, asenkron iş kuyruğu, iptal, native sonuç ve RTL farkı/VCD erişimiyle ALU ve CV32E40P decoder üzerinde doğrulandı. Yerel GPU çıkarım kabulü sürücü erişimine bağlı. Grafik arayüz sıradaki teslim kalemidir. [Backend API sonuçları](ACADEMIC_DEMO_BACKEND_API.md).

3 Aralık itibarıyla ilk Faz D arayüz dilimi gerçek API'ye bağlandı. Güvenilen profilden iş başlatma, aday/formel/ölçüm inceleme ve RTL farkı/VCD erişimi tarayıcıda çalışıyor. Model iş akışı, düzenleyici ve araştırma alanları sonraki dilimlere ayrıldı. [Arayüz kabulü](ACADEMIC_DEMO_FRONTEND.md).

3 Aralık UI-02, iki çevrimdışı CPU modeliyle tarayıcıdan gerçek ALU üretimi, karşı örnekle onarım ve danışman incelemesini doğruladı. Profil kataloğu ve iş kanıtı model rotalarını gösterir. Dosya tabanlı CV32E40P decoder demo akışı ayrı olarak doğrulandı. Sıradaki hedef canlı modeli sabit parametreli CV32E40P decoder modülüne uygulayıp tekrar üretilebilir gösterim kanıtını toplamaktır. Dış sağlayıcılar ve GPU kabulü açık. [UI-02 kapsamı ve kanıtları](ACADEMIC_DEMO_UI_02.md).

3 Aralık EC-03, sabit RV32IMFC decoder için bağımsız canlı model ve kanıttan iyileştirme kollarını gerçek tarayıcı/API üzerinden çalıştırdı. İki yapılandırılmış yanıt ailesindeki adaylar checkout'a yazılmadan yanıt veya scope kapısında elendi. Ayrı negatif kontrol EQY FAIL ve özgün RTL replay PASS verdi. Reviewer ve Repairer çağrıları süre sınırına ulaştı. Hazır dosya kazanımı önceki mühendislik karşılaştırması olarak geçerlidir. Sıradaki hedef, ölçülebilir biçimde daha çok geçerli aday üretmek için HKL'ye bağlı küçük düzenleme bölgelerini sınamaktır. [EC-03 sonuçları](EC03_CV32E40P_LIVE_OPTIMIZATION.md).

7 Aralık EC-04'te HKL ve Slang elaboration ile kaynak SHA'sına bağlı salt ifade bölgeleri eklendi. ALU, MUX ve popcount kontrollü düzenleme zinciri gerçek EDA ile sınandı. Eşit bütçeli decoder tarayıcı deneyinde bölgeli kol 2/2 scope PASS ve 2/2 referans tekrarı verdi. Aday EQY ve PPA kazanımı oluşmadı. Gözlenen ortalama giriş 6.360'tan 1.552 tokene düştü. Sonraki hedef, kapsamı ve eşdeğerlik kapılarını koruyarak farklı ifade önerisi oranını ölçmektir. [EC-04 deneyleri](EC04_STRUCTURE_AWARE_CANDIDATES.md).

7 Aralık EC-05 bu hedefi aynı RV32IMFC decoder ve altışar denemeyle ölçtü. Serbest, çekilme destekli ve rehberli model kollarında benzersiz geçerli aday 0/6. LLM'siz deterministik kolda 4/6 aday gerçek EQY ve teknoloji kapılarını geçti, biri 255 µm² kısıtında %9,86 varış kazancı verdi. Sonraki ürün deneyi, bütün model kollarına önceden uygunluğu bilinen aynı bölgeleri vererek kopyasız öneri oranını ölçer. CG-C PARTIAL ve araştırma algoritması açık. [EC-05 deneyleri](EC05_STRUCTURED_TRANSFORMATIONS.md).

8 Aralık EC-06, sabit altı decoder bölgesinin her birini gerçek EQY, mapped proof ve artefakt bağıyla önceden doğruladı. Üç canlı CPU kolunun EQY girişleri 1/6, 0/6 ve 3/6. Rehberli kolun bir adayı doğrulandı ve referansla aynı PPA ölçümünü verdi. Diğer üç kaynak adayı özgün replay ile FAIL. Deterministik kol 5/6 doğrulanmış iyileşme ve en iyi %9,86 varış sonucu verdi. Sıradaki ürün deneyi, tipli dönüşüm seçimi ile serbest ifade üretimini ayırarak model kaynaklı semantik hataları ölçebilir. [EC-06 deneyleri](EC06_FIXED_ELIGIBLE_REGIONS.md).

8 Aralık EC-07, aynı altı bölgede modelin tip denetimli motor işlemi seçmesini serbest ifade üretimiyle karşılaştırdı. Tip denetimli kol 6/6 EQY ve mapped/binding PASS, 5/6 doğrulanmış iyileşme verdi. Kaynak baytları ve PPA değerleri deterministik kolla birebir aynı. Sıradaki ürün deneyi, modelin seçim değerini birden fazla uygun çift ve bütün çiftlere yetmeyen eşit EDA bütçesiyle ölçebilir. [EC-07 deneyleri](EC07_TYPED_OPERATION_SELECTION.md).

8 Aralık EC-08, compressed decoder ve popcount kaynaklarında sabit 20 adayla kısıtlı EDA bütçesi denedi. Decoder'ın en iyi 0,648357 ns sonucunu yapısal kol K=1'de buldu, beş rastgele sıranın tamamı K=3'te ulaştı. Sekiz model çağrısı ABSTAIN. Popcount tek kısıt-içi PPA sonucu nedeniyle INCONCLUSIVE. Deney LLM sıralamasına özgü katkı göstermedi. Yeni decoder model varyasyonları yerine ilk tam çekirdek entegrasyon dilimi, seçilen adayın FPU=0 bağlamına yeniden bağlanması ve CG-C ispat yükümlülükleridir. [EC-08 deneyleri](EC08_BUDGETED_CANDIDATE_RANKING.md) · [Çekirdek entegrasyon durumu](EC08_CORE_INTEGRATION_STATUS.md).

8 Aralık EC-09, FPU=0 c01 blok kanıtını ve gerçek core bağlamını tamamladı. Tam context bileşim kontrolü PASS, bağımsız başlangıçlı tam-core ispatı TIMEOUT. Referans ve adayın iki RTL→mapped ispatı TIMEOUT, iki STA koşusunda da hold FAIL. İzole blok varış kazanımı bu tanısal eşlemede çekirdek kritik setup yoluna taşınmadı. EC-09 ve CG-C PARTIAL. Yeni model deneyleri ertelendi ve LLM isteğe bağlı sağlayıcı olarak korunuyor. [EC-09 kanıtları ve açık kapılar](EC09_FULL_CORE_INTEGRATION.md).

9 Aralık EC-09-R1 PARTIAL. Gerçek FPU=0 c01 entegrasyonunda bağımsız başlangıçlar, aktif reset altında yerleşmiş düşük root fazından sonra kaynak RTL bileşimi için doğrulandı. Referans ve aday ayrı 25 DFF ve 25 ABC alt kanıtı aldı. Tam durumlu RTL→generic ve uçtan uca RTL→mapped zinciri açık. Aynı placement/CTS/reset tamponlama ve hold onarımıyla iki çekirdekte 10 ns placement RC setup/hold WNS/TNS 0 ve mapped→fiziksel netlist bağı PASS. Ayrıntılı routing/sign-off ve tarihsel CG-C kaynak→normalize köprüsü açık. Öncelik değişmemiş referansın durumlu eşleme köprüsü. [EC-09-R1 kabul tablosu](EC09_R1_FULL_CORE_CLOSURE.md).

9 Aralık EC-09-R2 son formel revizyonu PARTIAL. Referansın exact sentez checkpoint’lerinde 125 yerel yükümlülüğün 111’i PASS. Yönlü refinement, multiplier ve tam durumlu RTL→generic açık. Aday RTL→generic NOT_RUN. Generic→mapped alt zinciri, R1 reset kapsamlı tam RTL PASS ve 10 ns placement/CTS kanıtları korunuyor. Nihai sign-off ve tarihsel CG-C açık. R2 sonrasında yeni EC-09 revizyonu otomatik başlamaz. Bir sonraki kapsam critical-path-driven multi-module teknik hazırlığıdır. [EC-09-R2 kabul tablosu](EC09_R2_BOUND_FULL_CORE_PROOF.md) · [EC-10 teknik boşluklar](EC10_CRITICAL_PATH_READINESS.md).

9 Aralık EC-10 PARTIAL. Gerçek mapped netlist ve hiyerarşi bütün pinlerde bağlandı. Kritik 17 hücrenin iki ifade ilişkisi dolaylı, 15’i açık. Sabit üç aday ve birleşik değişiklik reset kapsamlı çekirdek RTL PASS aldı. B, eşit bütçeli mapped karşılaştırmada A’yı geçemedi. B placement/CTS sonucu ve fiziksel netlist bağının PASS olması tanısal 10 ns profile aittir. Tam RTL→mapped, sign-off ve CG-C açık. Referans korunur. [EC-10 pilotu](EC10_CRITICAL_PATH_MULTIMODULE.md).

9 Aralık EC-11, bağımsız ve ortak veri yolu CV32E40P çift çekirdekleri için genel instance kapsamı, shared/instance-specific/hybrid native specialization ve reset kapsamlı kaynak ispatı ekledi. Mapped hold ihlalleri ve tam RTL→mapped yükümlülüğü seçim kapısını açık bırakır. Referans korunur. Quad-core yalnız elaboration ve etki analizi aldı. [EC-11 ölçümleri ve kabul sınırları](EC11_MULTICORE_INSTANCE_OPTIMIZATION.md).

9 Aralık EC-12 PARTIAL. S0/S1 gerçekten yönlendirildi, OpenRCX SPEF ve mapped→routed terminal bağı doğrulandı. DRC ve max capacitance ihlalleri fiziksel kabulü engelledi. D0/D4 sıfır taşmayla global routing aldı. Referans seçili. [EC-12 post-route ölçümleri](EC12_POST_ROUTE_PHYSICAL_PPA.md).

10 Aralık EC-13 PARTIAL. wbuart32 UART referansı gerçek RTL→mapped ve STA PASS aldı. PicoRV32 içe aktarıldı, native EQY ve upstream smoke doğrulandı, mapped proof UNKNOWN kaldı. İki parametreli örnekte shared ve instance-specific iş akışları, native negatif replay ile bağımsız export/reimport geçti. Ibex ALU elaboration PASS, strict lint ERROR. Referanslar seçili. HTTP instance job EC-17'ye açık. [EC-13 genel amaçlı RTL/IP doğrulaması](EC13_GENERAL_PURPOSE_IP_VALIDATION.md).

10 Aralık EC-14 PARTIAL. Kullanıcı hedefleri, sert kısıtlar ve Pareto sıralaması mevcut native kabul kapılarıyla birleşti. Gerçek decoder API işi 255 µm² alan sınırında c01 adayını seçti ve veri varışı %9,86 düştü. Aynı havuzda Area referansı seçti. Core, dual-core ve vectorless post-route sıralamaları tanısal kaldı. Aktivite tabanlı native güç ölçümü ve HTTP instance job açık. [EC-14 hedefler ve kanıtlar](EC14_MULTI_OBJECTIVE_OPTIMIZATION.md).

10 Aralık EC-15 PARTIAL. İzinli sağlayıcı rotaları, görev/çağrı bütçesi, TLS ve kaynak paylaşımı geçidi, model yükleme/boşaltma ve sınırlı fallback birleşti. Qwen2.5-Coder 0.5B gerçek CPU çıkarımı ABSTAIN verdi. GPU sürücüsüne erişilemedi, CPU fallback gözlendi. Mevcut deterministik ALU işi formel ve EC-14 hedef kapılarını geçti. Uzak ve bulut canlı kabulü açık. [EC-15 sağlayıcı kapsamı ve kanıtları](EC15_UNIFIED_AI_PROVIDERS.md).

11 Aralık EC-16 PARTIAL. İzinli görev profilleri, model başına ve ortak kaynak bütçeleri, sıralı model yaşam döngüsü ve SHA bağlı replay onarımı modül optimizasyonunda etkin. Kurulu iki Qwen CPU modeli aynı işte doğrulandı. Canlı üretim PPA kazanmadı, onarım adayını kapsam geçidi reddetti. NVIDIA’nın yerel DKMS sertifikası kayıtlı değil ve kurulu llama.cpp CPU derlemesi. GPU çıkarımı ve CPU/GPU kıyası BLOCKED. HTTP instance işi ayrı EC-17 kapsamındadır. [EC-16 kabulü](EC16_MULTI_MODEL_ORCHESTRATION.md).

11 Aralık Pre-EC17 güncellemesi. Depolama bakımı 12,73 GiB net alan açtı. Kullanıcı MOK kaydını tamamladı ve Ubuntu ana sisteminde NVIDIA 580.196.07 ile GPU erişimi doğrulandı. CUDA destekli çalışma zamanı ve gerçek GPU çıkarımı açık. EC-16’nın tarihsel sonucu kendi koşusuna aittir. EC-17 NOT_RUN. [Depolama ve GPU doğrulaması](PRE_EC17_STORAGE_AUDIT.md).

11 Aralık Pre-EC17 GPU kabulü PASS. llama.cpp b12753 CUDA 12.8 ile iki Qwen modeli tam ve kısmi offload, sıralı yerel model çalışması, hibrit fallback, iptal ve VRAM salımını geçti. EC-16’nın tarihsel GPU BLOCKED kaydı korundu. EC-17 NOT_RUN. [GPU ölçümleri ve kabulü](PRE_EC17_GPU_ACCEPTANCE.md).

12 Aralık EC-17. Akademik demo backend’i onaylı kombinasyonel modül ve instance işleri, gerçek alan/zamanlama optimizasyonu, bağımsız export/reimport ve yerel CPU/GPU orchestration kapsamıyla doğrulandı. Dual-core HTTP preview ve reset kapsamlı önceki kaynak ispatı kabul edildi. Tam RTL→mapped, fiziksel sign-off, aktivite tabanlı güç ve canlı uzak inference açık. Yeni bilimsel algoritma seçilmedi. [Nihai kabul](EC17_FINAL_BACKEND_ACCEPTANCE.md) · [Backend–frontend sözleşmesi](EC17_BACKEND_API_CONTRACT.md).

12 Aralık EC-18. 0.18.0-rc.1 yerel akademik demo paketi Ubuntu 24.04 x86-64, izole venv ve mevcut doğrulanmış EDA/upstream paylaşımıyla kabul edildi. A–G senaryolarında canlı işler ile tarihsel dual-core kanıtı ayrıldı. CPU/GPU fallback ve modellerin yokluğu için çalışma durumları kaydedildi. Enterprise dağıtım, tam çekirdek, fiziksel sign-off ve yeni araştırma algoritması için önceki kapsam koşulları geçerli. [Kurulum ve release kabulü](EC18_RELEASE_AND_DEPLOYMENT.md).

12 Aralık UI-01. EC geliştirme serisi kapandı. Mevcut Stitch Workbench, akademik demo backend’inin native amaç, instance scope, model çağrısı, ölçüm, proof, dosya, export ve iş kontrolü sözleşmelerine bağlandı. A–I gerçek tarayıcı kabulü, 22 rota ve mobil klavye kontrolü tamamlandı. Genel tarayıcı upload/RTL düzenleme, ayrı araştırma çalıştırma ve canlı uzak/üretim kabulü önceki sınırlarında. EC-18 arşivi değişmedi. [Frontend kabulü](UI01_FRONTEND_INTEGRATION.md) · [Rota kapsamı](UI01_ROUTE_API_COVERAGE.md).


12 Aralık UI-02. Tek operatörlü Workbench, yerel kombinasyonel kullanıcı RTL’inin dosya veya ZIP ile kaydını, kaynak/config hash’li revizyonu, native hiyerarşi ve tip denetimli optimizasyonu, doğrulanmış seçimin export’unu destekler. RTL Editor salt okunur. Algorithm Registry mevcut dönüşüm ailelerini, Research Lab yayınlanmış tarihsel kanıtı gösterir. Akademik demo ve bu sınırlı ürün kapsamı ayrı kabul edilir. Çekirdek ve fiziksel teknik borç, canlı uzak kabulü ve araştırma yönteminin seçimi açık. [UI-02 kabulü](UI02_FINAL_PRODUCT_ACCEPTANCE.md) · [Import sınırları](UI02_IMPORT_AND_SECURITY.md).

## 1. Ürün amacı ve mimari sınır

RTL AI Engine, gerçek dijital donanım ve işlemci IP projelerini analiz eden, optimizasyon bölgeleri belirleyen, aday tasarım üreten ve bunları formel doğrulama/ölçümden geçiren genel bir EDA araştırma platformudur. RISC-V, ilk gerçek test platformudur; çekirdek altyapının zorunlu ISA'sı değildir.

Referans kaynaklar korunur. Aday üreticisi, arama/optimizasyon stratejisi, EDA doğrulayıcıları, ölçüm katmanları ve deney deposu ayrılır. Platforma özgü üst modül, dosyalar, parametreler, saat/reset ve yazılım ortamı manifest/adaptörlerde tanımlanır. Araç/algoritma entegrasyonu tek başına bilimsel katkı olarak sunulmaz.

## 2. Bugün çalışan kapsam

Kanıt kaynağı: [doğrulama raporu](validation_results.md) ve [son tamamlanmış kontrol](../artifacts/validation/latest.json). 26 Ekim kaynak-kümesi/hiyerarşi geliştirmesinde yeni gerçek EDA koşuları ve genişletilmiş testler çalıştırıldı; güncel sayılar doğrulama raporundadır.

| Yetenek | Gerçek durum |
|---|---|
| Manifest ve CLI | v1 tek dosya ve v2 sıralı çok dosya/include/define, header snapshot ve aday override. evaluate/optimize/list/show/compare |
| Analiz | Verilator lint; isteğe bağlı kaynak/SHA/adet bağlı UNUSEDPARAM kabulü ve açık PASS_WITH_WARNINGS; Yosys/Slang, instance grafiği/port analizi; proof kapsamları ayrı |
| Formal | EQY PASS/karşı örnekli FAIL/UNKNOWN/TIMEOUT/ERROR ayrımı; tam giriş vektörü varsa gerçek RTL tekrarı |
| Sıralı formal alt kapsamı | Ayrı verify-sequential: senkron reset veya açık dört fazlı asenkron model; base case+tümevarım, cover ve özgün RTL Icarus zaman izi tekrarı; gerçek OBI blok kontrolü |
| Ek backend deneyi | Testlerde gerçek SBY/Bitwuzla ve hata/süre aşımı kontrolleri |
| Native model backend'i | EDARunner internal API'si ile tek-flat Yosys JSON/global-FF proof'u; init/ilk SHA korunur, model sonucu kaynak RTL kabulüne yükseltilmez |
| Sentez/ölçüm | Generic ayrı; Nangate45/Yosys-ABC mapping, zorunlu kendi RTL'sine post-map/binding PASS ve OpenSTA alan/STA; kombinasyonel/senkron bloklar |
| Adaylar | Dosya sağlayıcısı, ortak sağlayıcı ve strateji arayüzleri, yerel Ollama ve llama.cpp bağlantıları. Canlı LOCAL üretim ve onarım ALU'da doğrulandı. SERVER taşıması yerel TLS deneyinden geçti. Uzak SERVER ve CLOUD koşuları açık. |
| Seçim | Generic kipte daha az hücre; teknoloji kipinde formal PASS + geçerli/fizibil alan/STA + kesin küçük alan; eşit/kötü adayda referans; optimization_success ayrı |
| Kayıt | Kaynak snapshot/karmaları, tanım-instance haritası; araç/komut/süre; ölçümde Liberty/PVT/SDC/amaç, CPU/RAM; mevcut SQLite ve sürümlü sonuç JSON'u |
| Gerçek örnekler | ALU4: 106/102 hücre; seçici: 8/8; paket/include/define/generate içeren çok dosyalı örnek: 15/15; üç pozitif ve üç gerçek negatif kontrol |
| Gerçek IP pilotu | Sabit v1.8.3/341 dosya; popcount, OBI ve üç parametrede compressed decoder blok kontrolleri; decoder alan/STA ve çekirdekte tek dosya/instance-bağlantı/derleme fizibilitesi; tam çekirdek proof yok |
| Model yönlendirme | Sabit üretim, onarım ve inceleme atamaları. İki canlı LOCAL model ve loopback TLS'li hibrit CLI doğrulandı. Gerçek uzak SERVER/CLOUD koşuları açık. |
| İleri kapsam | Genel IP bağımlılık çözümleyicisi, geniş kapsamlı instance patch ve çekirdek entegrasyon proof'u, cluster ve fiziksel PPA açık. |

Bu testlerin geçmesi single-core/multicore doğrulaması değildir. Generic hücre sayıları fiziksel alan/gecikme veya uygulama performansı ölçümü değildir. [Teknoloji ölçüm sözleşmesi](PPA_MEASUREMENT_CONTRACT.md) standart hücre alanını ve parazitiksiz STA'yı sınırlar; [dört gerçek deney](PPA_VALIDATION.md) tam çip PPA'sı sayılmaz.

## 3. Üç değerlendirme seviyesi

### Seviye 1 — RTL modülü

ALU, decoder, multiplier ve kontrol mantığı gibi bileşenlerde analiz, aday üretimi, formel eşdeğerlik, sentez ve uygun ölçüm akışıyla alan/gecikme değerlendirmesi hedeflenir. Küçük kombinasyonel ve senkron bloklarda teknoloji eşlenmiş alan/STA çalışır. Canlı aday üretimi ve karşı örnekle onarım ALU'da doğrulandı. Asenkron proof desteği uygulanmış durumda, asenkron STA açık.

### Seviye 2 — Single-core

İlk gerçek işlemci platformu CV32E40P'dir. Sürümlenmiş dosya listesiyle içe alma, bağımlılık/hiyerarşi çözümü, alt modül hedefleme, aday doğrulama, entegrasyon ve işlemci bağlamında etki ölçümü hedeflenir.

Kabul birimi açıkça seçilir: blok, instance, çekirdek konfigürasyonu veya mimari regresyon. Bir bloğun PASS alması tam çekirdek doğrulaması değildir. İlk değişiklikler seçilen parametreleri, arayüzü ve çevrim davranışını korur; pipeline/ISA değişikliği ayrı doğrulama problemi gerektirir.

### Seviye 3 — Multicore

Önce 2 ve 4 çekirdekli deneysel yapılandırmalar, ileride uygunluğu incelenen PULP Cluster veya Snitch Cluster hedeflenir. Platform ve yapılandırma seçimi henüz kesinleşmedi; bu belgede cluster kurulmuş veya desteklenmiş sayılmaz.

İki ayrı deney ailesi vardır:

- **Çekirdek içi:** Aynı çekirdek değişikliğinin hangi instance'lara uygulandığı kaydedilir; toplam alan/zamanlama ve workload etkisi yeniden ölçülür.
- **Sistem düzeyi:** Paylaşımlı bellek erişimi, interconnect, arbiter gibi ortak bloklar incelenir. Protokol, veri bütünlüğü, deadlock/starvation ve ilerleme/fairness özellikleri kendi varsayımlarıyla değerlendirilir.

İlk multicore hedefi, sınırları belirlenmiş pilotun çalıştırılabilmesi ve sonuçlarının doğru ayrılmasıdır. Basit çekirdek çoğaltma, tam cluster yazılım/protokol desteği veya bütün sistem proof'u sayılmaz. Mimari fizibilite [MULTICORE_FEASIBILITY](MULTICORE_FEASIBILITY.md) içindedir.

## 4. İlk sekiz haftanın MVP kabul kapsamı

Bu kapsam hedef takvimidir; tamamlandı beyanı yalnız artefaktla yapılır. İlk hafta ara teslimi 30 Ekim 2026'dır. Tam çekirdek/cluster optimizasyonu veya SCI-E makalesi sekiz haftada garanti edilmez.

| Kabul kapısı | Gerekli somut çıktı | Durum |
|---|---|---|
| M0 — Deney temeli | Gerçek pozitif/negatif proof, sentez, kayıt ve test akışı | Sınırlı kombinasyonel örneklerde tamamlandı |
| M1 — Proje ithalatı | Dosya sırası, paket/include/define, parametre, kaynak sürümü ve snapshot; hiyerarşik lint/elaborasyon/sentez | Kontrollü örnek ve sabit CV32E40P tabanı var; çekirdek lint uyarıları ve genel dış bağımlılık çözümü açık |
| M2 — Proof kapsamı | Hedef blok/instance; gerektiğinde saat/reset/başlangıç/çevre sözleşmesi; uygun iz tekrarı | Senkron/asenkron/OBI, CG-A model ve CG-B izole cluster=0 sleep/gate kontrolleri var; core/teknoloji ICG ve entegrasyon proof'u açık |
| M3 — Otomatik aday ve temel döngü | Değiştirilebilir üretici/strateji; bütçe/durdurma; PASS ve karşılaştırılabilir ölçümle kabul | Faz A'nın dosya tabanlı kontrolcüsü çalışıyor. Canlı üretim ve yinelemeli onarım açık. |
| M4 — Ölçüm ve rapor | Aynı tarif/teknoloji/kısıtla karşılaştırma; ölçülen/ölçülmeyen seviyelerin ayrımı | Yedi ayarda 14 RTL→mapped PASS, gerçek bozulma FAIL/replay ve ilk hash bağı; post-synthesis alan/STA var. Fiziksel tasarım/güç ve gated-clock ölçüm açık |
| M5 — Gerçek IP deneyi | Sabit CV32E40P sürümünde seçilmiş modül; aday ve ilgili entegrasyon etkisinin kanıtı | Decoder blok proof ve alan/STA çalışıyor. Faz A, RV32IMFC ayarında zamanlama iyileşmesini seçti. Tam çekirdek eşdeğerliği açık. |
| M6 — Teslim | Tekrarlanabilir komutlar, koşul/kısıt/başarısızlık raporu, korunmuş kaynak ve deney geçmişi | Altyapı var; MVP kapsamı tamamlanmadı |

Küçük multicore pilotu kapasite elverirse ek hedeftir; M1/M2/M5'in yerine geçmez. Üç LLM adaptörü mimari gereksinimdir; sekiz haftada hangi bağlantıların gerçek çalıştırma ile tamamlandığı ayrı bildirilir. Sadece arayüz taslağı üç adaptörün çalıştığı anlamına gelmez.

## 5. Bahar dönemi araştırma ve genişletme

Doğrulanmış literatür boşluğuna göre özgün algoritma seçimi/geliştirmesi, gerçek IP ve multicore deneyleri, güncel yöntem karşılaştırmaları, matematiksel analiz, tekrar/güven aralığı/ablation ve makale hazırlığı hedeflenir. SCI-E başvurusu için yöntemsel yenilik ve sonuç gücü birlikte değerlendirilir.

Formal farkındalık, dönüşüm etkileşimi, sağlam/parametrik, belirsizlik farkındalıklı çok aşamalı ve sistem farkındalıklı fikirler seçilmiş algoritma değildir. Kanıt olmadan isimlendirilmiş yenilik, üstünlük, global optimum veya yayın garantisi verilmez.

## 6. LLM kullanım modelleri ve kurumsal kullanım

Bulut API anahtarı (CLOUD), yerel bilgisayar LLM'i (LOCAL) ve kullanıcı/kurum sunucusu (SERVER) ortak sağlayıcı sözleşmesine bağlanır. LOCAL llama.cpp ile gerçek üretim ve onarım doğrulandı. SERVER ve CLOUD adaptörü tamamlandı, gerçek uç nokta kabulü açık. HİBRİT, yalnız kullanıcının izin verdiği ortamları bir iş akışında birleştirir. Model, sağlayıcı ve deployment kimlikleri ayrı tutulur. Gizli RTL, API anahtarı ve EDA verisi açık veri politikasına tabidir. [Sağlayıcı durumu](ACADEMIC_DEMO_PHASE_B.md#sağlayıcı-durumları).

LLM aday üretir ve izin verilen EDA geri bildirimini kullanabilir. Doğrulayıcı sonucu, ölçüm veya başarı kararı model beyanından türetilmez. Strateji ve doğrulama katmanları sağlayıcıdan bağımsız kalır.

28 Ekim 2026 AMO-01 kararı: [adaptif çoklu LLM araştırma ve mimari planı](research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md) kalıcılaştırıldı. Göreve göre model seçimi, model/rol/iş birliği sayısı ve devam/durdurma kararının uyarlanması hedeflenir. Her görevde çoklu model zorunlu değildir; bir model birden çok rol alabilir. Motor, önceki aday, gerçek proof/replay/alan/STA ve kalan bütçeyi yapılandırılmış bağlam olarak aktaracak; her yeni RTL adayı yeniden doğrulanacak.

Kaynak kısıtlı yerel ortamda modellerin sırayla yüklenip gerektiğinde boşaltılması temel yürütme gereksinimidir; yükleme/değiştirme maliyeti ve gerçek bellek gözlemi kaydedilecek. SERVER/CLOUD izinli paralelliği destekleyebilir. Sağlayıcıdan bağımsız karar politikası ile bu işlerin yürütme scheduler'ı ayrı sorumluluklardır. Bunların hiçbiri bugün uygulanmış veya özgün algoritma olarak seçilmiş değildir.

| Görev | Durum / kabul sırası |
|---|---|
| AMO-01 — Araştırma kararı ve mimari etki | Belge düzeyinde tamamlandı; H3 hipotezi, dokuz kaynak karşılaştırması, matematiksel taslak ve A–H baseline planı var; özgünlük doğrulanmadı |
| AMO-02/03 — Registry, sağlayıcı adaptörleri ve kaynak scheduler'ı | Planlandı; seçilmiş hedefin öncelikli PPA/proof kapısından sonra küçük artımlarla; gerçek ortam/usage/bellek/hata kanıtı gerekir |
| AMO-04/05 — Feedback, benchmark ve temel iş birliği | Planlandı; sürümlü kayıt, aile bazlı split, eşit toplam bütçe ve sabit tek/çok model kontrolleri |
| AMO-06/07 — Araştırma yöntemi ve genelleme | Seçilmedi; kaynaklı boşluk/pilot/ablation, uygun single-core ve ileride gerçek multicore kapılarına bağlı |

AMO-01 M3'ü tamamlamaz, sekiz haftalık M0–M6 kabulünü veya SCI-E hedefini değiştirmez. Mevcut teknoloji alan/STA ve post-map altyapısı korunur; AMO-01 kararında sıradaki küçük kapı CG-A idi. 31 Ekim'de CG-A ve ardından izole CG-B kapısı tamamlandı; CG-C envanter/decoder fizibilitesi ardından uygulandı. CG-C PARTIAL kalır; bu sözleşme/bütçe ardından gerçek bütün-top deneyde sınandı ve proof TIMEOUT kaldı. Sonraki iş tümevarım darboğazı ve ölçeklenebilir verification backend fizibilitesidir. AMO-01 yeni algoritma, model indirme/fine-tuning, API çağrısı, UI/RAG veya multicore geliştirmesi başlatmaz.

## 7. Ölçüm ve araştırma koşulları

Single-core ve multicore deneyleri ayrı konfigürasyon/ölçüm katmanlarıdır. Donanım PPA'sı ile uygulama çevrimi, bellek beklemesi ve throughput birbirinin yerine raporlanmaz. Workload, binary/toolchain, çekirdek sayısı, bellek/interconnect ve saat koşulları sonuçla birlikte kaydedilmelidir.

Referans, standart sentez, random, greedy, standart LLM ve gelecekteki özgün yöntem aynı altyapıda karşılaştırılabilmelidir. Bu baseline yöntemlerin hepsi henüz uygulanmadı. Tam deney sözleşmesi [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) içindedir.

## 8. Hardware Knowledge Layer gereksinimi ve görev durumu

26 Ekim 2026 kullanıcı kararıyla bağımsız ve genişletilebilir Hardware Knowledge Layer mimariye eklendi. V1, referans elaborasyonuna bağlı bir JSON görünümü ve kanıt bağlantılı hedef planı üretir. [Teknik taslak ve V1](HARDWARE_KNOWLEDGE_LAYER.md) veri modelini, uygulama kapsamını, erişim genişletme noktalarını ve literatür risklerini açıklar.

Temsil hedefleri: RTL hiyerarşi/bağımlılıkları, arayüz/parametreler, protokol/bağlantı kısıtları, saat/reset, yapısal özellikler, sentez/zamanlama, kapsamı açık formal sonuçlar, optimizasyon geçmişi ve IP kaynak/sürüm/lisans bilgisi. CV32E40P ve ileride multicore interconnect/arbiter/bellek ilişkileri desteklenebilmeli. Davranış değiştiren sistem optimizasyonlarının doğrulama sözleşmesi basit RTL eşdeğerliğinden ayrı seçilmelidir.

| Görev | Durum / sonraki koşul |
|---|---|
| HKL-01 — Mimari ve literatür ön değerlendirmesi | Tamamlandı; belge düzeyinde, uygulama veya deneysel özgünlük kanıtı değil |
| HKL-02 — Kanıta bağlı veri görünümü ve modül arayüzleri | V1 uygulandı. Kaynak, hiyerarşi, portlar, hedef instance'ları ve `optimize` referans ölçüm planı mevcut. Protokol/saat/reset ve geçmiş deney sorguları açık. |
| HKL-03 — Yapısal erişim/RAG araştırması | Ertelendi; yöntem, embedding, vektör deposu ve algoritma seçilmedi |

Bu karar sekiz haftalık M0–M6 kabulünü veya SCI-E hedefini değiştirmez. Güncel öncelik çok dosyalı desteğin gerçek IP'ye taşınması, CV32E40P pilotu, formel doğrulama ve karşılaştırılabilir PPA ölçümleridir. RAG, bilgi grafiği veya kod/graf temsili tek başına özgün katkı sayılmaz; SymRTLO, CROP, LongRTL, VeriRAG ve UniRTL ile ayrım kaynaklı olarak incelenmelidir. Bu görevde vektör veritabanı, embedding veya RAG geliştirmesi yapılmaz.

## 9. Kalıcı kararların yönetimi

Bu belge kapsamın, RESEARCH_CONTRACT akademik kabulün, architecture çalışan bileşenlerin kaynağıdır. AGENTS.md sonraki geliştirmeyi bu belgelere yönlendirir. Literatür ve geçici hipotezler research_notes içinde, gerçek deneyler artifacts içinde tutulur. Karar değişirse tarih/gerekçe/kanıt ve etkilenen kabul kapısı güncellenir; tarihsel log ve sonuçlar yeni koşul altında üretilmiş gibi değiştirilmez.

26 Ekim 2026 kararı: kullanıcı metnindeki üç seviye, ISA'dan bağımsız çekirdek, 2/4 çekirdek pilot hedefi ve SCI-E araştırma koşulları kalıcılaştırıldı. Bu adımda multicore/LLM/strateji uygulaması yapılmadı.

26 Ekim geliştirme devamı: F1/F2 kaynak-kümesi ve hiyerarşi adımı kontrollü örneklerle uygulandı; v1 manifestler korunarak v2 kaynak kümeleri ve sonuç şeması v2 eklendi. Dosya bazlı modül tanım-instance haritası var; semantik transitif etki analizi ve tek instance'a patch henüz yok. Sonraki kapı, sabit CV32E40P kaynak/ön yüz/target tabanının ölçülmesidir; seçilen blok sıralıysa F4 proof sözleşmesi zorunludur.

26 Ekim F3 devamı: kullanıcı onayıyla resmî CV32E40P v1.8.3 klasörü alındı; gerçek Git ve bütün dosya karmaları kilitlendi. FPU kapalı hedefte elaborasyon/generic sentez, popcount pozitif/gerçek negatif kontrolü ve 104 test tamamlandı. Çekirdek lint'i 236 tanı içerdiği için pilot `PASS_WITH_WARNINGS`; tam çekirdek/ISA/entegrasyon/PPA kabulü yapılmadı. [Gerçek pilot raporu](CV32E40P_PILOT.md). Sıradaki kapı F4 sıralı proof sözleşmesidir; karşılaştırılabilir teknoloji ölçümü ayrıca gereklidir. HKL görevleri ve sekiz haftalık kapsam değişmedi.

27 Ekim F4-A devamı: tek-saat/senkron-reset alt sözleşmesi, SBY/Bitwuzla sınırsız safety ispatı ve Icarus özgün RTL çok çevrimli tekrarı uygulandı. Pozitif PASS, erişilebilir karşı örnekli negatif FAIL ve tümevarımı tamamlanamayan ayrı gerçek UNKNOWN kontrolü doğrulandı; 131 test geçti. [Kanıtlar ve sınırlar](SEQUENTIAL_VALIDATION.md). Sonraki F4-B, CV32E40P için gerekli asenkron reset/uygun blok çevresinin açık modellenmesidir. Tam F4/M2 veya çekirdek proof'u tamamlandı sayılmaz. Sıralı akışta PPA/aday seçimi yoktur; sekiz haftalık teslim ve seçilmemiş SCI-E algoritması kararı korunur.

27 Ekim F4-B devamı: açık dört fazlı global zaman modeliyle asenkron reset eklendi; sayaç ve CV32E40P OBI TRANS_STABLE=0 kontrolünde tümevarımlı PASS, saat kenarı dışında gerçek FAIL ve özgün RTL replay doğrulandı. Kaynak kilidinin 341 dosyası önce/sonra doğrulandı; 151 test geçti. [Koşullar ve kanıtlar](ASYNCHRONOUS_VALIDATION.md). Reset bırakılması düşük sabit faza, veri değişimleri sabit saat fazlarına bağlıdır; clock-gating/tam çekirdek veya protokol/ISA ispatı değildir. Sonraki öncelik sabit teknoloji/kısıtlarla karşılaştırılabilir alan/zamanlama tabanıdır. M2/M5'in entegrasyon işleri, sekiz haftalık kapsam ve seçilmemiş özgün algoritma hedefi korunur.

Kaynak: kullanıcının 26 Ekim 2026 tarihli “Proje kapsamı, multicore desteği ve akademik araştırma talimatları” metni. Kaynak SHA-256: `4ce39d0abb10869a8766333d9850bf8b8b86e97992bd8304d47da479abe52c5e`.

27 Ekim teknoloji ölçümü kararı: kullanıcının yeni faz talimatıyla öncelik, mevcut backend üzerinde Nangate45 + Yosys/ABC + OpenSTA olarak somutlaştırıldı. İsteğe bağlı measurement ve v5 sonuç kaydı uygulandı; 151 mevcut + 20 yeni test geçti. ALU'da alan azaldı/arrival arttı; mux ve gerçek popcount eşit, sayaç adayı alan açısından kötü olduğu için referans korundu. [Gerçek sonuç ve loglar](PPA_VALIDATION.md). Amaç, timing sınırları ve SDC ilk deney profilinde açıktır; üretim hedefi varsayılmaz. Ölçüm yalnız standard-cell alanı ve ideal-clock/parazitiksiz STA'dır; güç/fiziksel tasarım, tam çekirdek ve multicore kabulü yapılmadı. M4'ün bu alt kapısı ilerledi; M2/M5 entegrasyonu, M3 ve SCI-E algoritma seçimi tamamlanmış değildir.

27 Ekim gerçek IP devamı: kullanıcı devam talimatıyla compressed decoder seçildi. FPU/ZFINX=(0,0)/(1,0)/(1,1) için paketli blok eşdeğerliği, karşı örnekli negatif kontrol ve Nangate45 alan/STA çalıştırıldı. Eşit/kötü alanlı kontrol adayı üç ayarda da referansı değiştirmedi. FPU kapalı çekirdekte ayrı snapshot'ta yalnız bu kontrol dosyası değiştirildi; diğer 28 dosya, instance portları ve isimlendirilmiş üst bağlantılar korundu. Referans/adayı lint/elaborasyon/generic sentezden geçti; çekirdek hücre sayısı 24795 → 24938 oldu. Bu fizibilite kontrolü optimizasyon, çekirdek proof'u veya teknoloji PPA'sı değildir. [Gerçek sonuçlar](CV32E40P_DECODER_PILOT.md). Kaynağa bağlı lint politikası sürüm 1 ve bütün tanılar kaydedildi; eksik partition girişini doldurmak yerine VCD'deki tam/eşleşen port vektörleri özgün RTL'de doğrulandı. M5 kısmen ilerledi; M2 entegrasyon ispatı ve bağımsız post-map doğrulama işleri açık. Sekiz haftalık kapsam, LLM/HKL ertelemesi ve algoritma seçilmedi kararı korunur.

27 Ekim post-map devamı: kullanıcı devam talimatıyla mapping sonrası RTL/netlist kapısı v6 olarak uygulandı. 209 test geçti; yedi konfigürasyonda 14 kendi RTL'sine mapped-netlist PASS, kontrollü bozulan mux/FF'de erişilebilir FAIL ve gerçek replay alındı. Eksik model, UNKNOWN, TIMEOUT ve değişen artefakt başarı sayılmadı; ilk mapping karması korundu. [Sonuçlar ve sınırlamalar](POSTMAP_VALIDATION.md). Mapping/SDC tarifleri değiştirilmedi, yeni optimizasyon kazancı veya özgün algoritma iddia edilmedi. [CG-01](CORE_INTEGRATION_PROOF_CONTRACT.md) source-based clock-gating/reset sözleşme taslağıdır; uygulanmadı. Sıradaki küçük kapı CG-A model eşdeğerliği/olay replay fizibilitesidir; tam core/ISA/protokol/gated STA ve M2/M5 entegrasyon proof'u açık kalır.

28 Ekim AMO-01 kararı: kullanıcının yeni adaptif çoklu LLM talimatı kapsam/araştırma/mimariye işlendi; kaynak metin SHA-256 `dec4aeb26c585740bc186f99a147912c6596a084267c5f57372eeb219af981f1`. Sağlayıcıdan bağımsız optimizasyon politikası, yapılandırılmış iş birliği ve kaynak scheduler'ı gelecek sorumluluklarıdır. Etkilenen kabul M3 ve sonraki araştırma deneyleridir; native EDA kabulü, M0–M6 takvimi ve doğrulanmamış algoritma kararı gevşetilmedi. Yalnız belgeler güncellendi; yeni EDA veya LLM sonucu üretilmedi.

29 Ekim 2026 ayrım kararı: kullanıcı, ürün gereksinimlerinin korunmasını ve bilimsel algoritmanın henüz seçilmediğinin açık kalmasını istedi. Yerel/sunucu/bulut, görev tabanlı model seçimi, sıralı yürütme, modeller arası değerlendirme, gerçek formal/PPA geri bildirimi, single-core/multicore hedefi ve tekrarlanabilir deney altyapısı ürün mimarisinin parçalarıdır; bunlar tek başına SCI-E özgünlüğü değildir. Formel maliyet/adaptif optimizasyon/çoklu LLM/sistem farkındalığı ve H1/H2/H3 seçilmiş yöntem sayılmaz. Yöntem kararı öncesinde literatür karşılaştırması, matematiksel problem ve deneysel gerekçe gerekir; şimdi algoritma seçimi uygulaması geliştirilmez. [Araştırma sözleşmesindeki ayrım](RESEARCH_CONTRACT.md) ve AGENTS.md güncellendi. Geliştirme önceliği teknoloji eşlenmiş PPA'nın tamamlanması ve gerçek CV32E40P optimizasyon deneylerine hazırlıktır; CG-A ve mevcut kabul kapıları, M0–M6 kapsamı ve SCI-E hedefi korunur. Bu adımda yalnız belgeler değişir; mevcut test/kod/RTL ve deney geçmişi korunur.

31 Ekim 2026 mühendislik devamı: [CG-A küçük model kapısı](CLOCK_GATE_VALIDATION.md) uygulandı. Gerçek dört fazlı base+tümevarım PASS, sekiz cover/özgün kaynak replay ve üç bozuk kontrolün FAIL/replay kanıtları alındı; kaynak/kanıt karmaları ve mevcut SQLite kaydı kullanıldı. 237 test geçti; dört PPA ve üç decoder ayarında 14 mapped PASS/binding tekrarlandı. Yedi eski/yeni v6 çiftinin compare sonucu alan/arrival farkı sıfır; bu yeni optimizasyon kazancı değildir. Referans ve generic gate kaynakları, mapping/SDC ve tarihsel deneyler korundu. COMBDLY tanısı yalnız yeni akışta kaynak bağlı açık kabulle PASS_WITH_WARNINGS; çekirdek 236 tanı hâlâ açık. M2 dar alt kapıda ilerledi; M4'ün gated-clock/teknoloji ve M5'in core entegrasyon proof'u tamamlanmadı. Sıradaki küçük iş CG-B sleep unit + gate, sonra ayrı CG-C/D/E fizibilitesidir. SCI-E hedefi ve seçilmemiş yöntem kararı korunur; model adaptörü/arayüz/RAG veya multicore geliştirmesi başlatılmaz.

31 Ekim CG-B devamı: [izole cluster=0 sleep+gate](SLEEP_UNIT_VALIDATION.md), upstream üç dosyalı referans ve aynı sleep/paket+generic gate bileşiminde doğrudan tüm çıkış proof'u aldı. İç enable'a CG-A faz varsayımı aktarılmadı. 15 named cover/14 özgün RTL replay, üç bozuk kontrolün gerçek FAIL'i ve ayrıca iki çevrim durmuş saat sırasında kenarsız asenkron reset negatif hedefi tamamlandı. 264 test geçti; taze yedi v6 konfigürasyon/14 mapped PASS ve aynı teknoloji metrikleri korundu. Bu M2'nin başka bir dar alt kapısıdır; full core, WFI/ISA/protokol, durmuş root clock ve teknoloji ICG/STA kabulü değildir. Lint tanıları açık kaynak bağlı kabul ve ilk başarısız kayıtlar saklandı. Sonraki küçük iş CG-C saat/reset/instance tüketici envanteri ve seçilmiş blok entegrasyon proof fizibilitesidir; tam çekirdek yöntem seçimi ve CG-D/E açıktır. SCI-E algoritması seçilmedi, M3 veya LLM/arayüz/RAG/multicore uygulaması başlatılmadı.

31 Ekim CG-C devamı: [native envanter ve core-elaborated decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) uygulandı. Kaynak kilidi, üç tam core elaborasyonu, root/gated/reset tüketicileri, gerçek child modülün bütün girdilerde PASS'i ve negatif özgün RTL replay'li FAIL'i kaydedildi. 288 test geçti; yedi v6 PPA çifti/14 mapped PASS ve önceki metrikler korundu. CG-C PARTIAL; bu M2/M5'in tamamlanması değildir. CG-B kaynak bağı feedback varsayımlarının kapanışı sayılmaz. Sıradaki küçük iş bütün core çıkışları için ungated/gated/reset olay sözleşmesi ve proof bütçesidir; CG-D/E ve core teknoloji PPA açık. Bilimsel algoritma/LLM/UI/RAG/multicore uygulaması başlatılmadı.

1 Kasım kayıt tamamlaması: [31 Ekim bütün-top olay deneyi](CORE_EVENT_VALIDATION.md) 13 fiziksel çıkış/113 bit + dört gözlemi gerçek kaynaklarda sınadı. Altı cover ve özgün-source sv2v→Icarus replay ile gerçek negatif FAIL tamamlandı; base case geçerken induction TIMEOUT kaldı. 307 test, aynı yedi v6 PPA çifti/14 mapped PASS ve kaynak geçmişi korundu. CG-C PARTIAL; M2/M5 veya tam core kabulü tamamlanmış değildir. Temel kabul ile ek native TIMEOUT validation özet v2'de ayrıdır. Sonraki iş normal fetch cover'ını scan'den ayırmak ve ölçeklenebilir verification backend fizibilitesidir. Yeni bilimsel yöntem/LLM/UI/RAG/multicore uygulaması seçilmedi.

1 Kasım CG-C v2 devamı: [scan-independent normal-fetch cover ve native aşama tanısı](CORE_EVENT_NORMAL_FETCH.md) uygulandı. Safety varsayımları değişmeden normal-fetch kaynak izi bağımsız denetlendi; yeni 7 / legacy 6 cover ayrımı sürümlendi ve eski manifestin tam byte'ları hash ile arşivlendi. 313 test, 14 mapped PASS ve yedi aynı PPA metrik çifti korundu. Sınırsız core proof induction TIMEOUT, CG-C PARTIAL; M2/M5 tamamlanmadı. Offline --syn/PDR tanıları yeni üretim backend'i veya bilimsel algoritma seçimi değildir. Sonraki temel iş verification ölçeklenebilirliği/bölümleme fizibilitesidir; LLM/UI/RAG/araştırma politikası/multicore uygulaması başlatılmadı.

1 Kasım durum sınırı devamı: [yerel geçiş/reset paketi](STATE_BOUNDARY_VALIDATION.md) genel native-JSON kesit altyapısını, 2388 Q biti için açık ortak-state lemasını, tüm veri/kontrol/fiziksel çıkış kontrollerini ve state eşitliğini assert eden sonlu reset prefix'ini ekledi. Yerel kontrol kabulü ile core eşdeğerliği ayrıdır; unbounded event-history/transparent-latch bileşimi henüz kapanmadı. M2/M5 ve CG-C PARTIAL kalır. Sıradaki temel kapı bu bileşim yükümlülüğüdür; CG-D/E ve core teknoloji PPA ayrı açık işlerdir. Sekiz haftalık kapsam, üç LLM çalışma seçeneği ve seçilmemiş SCI-E algoritması kararı korunur.

1 Kasım ana motor devamı: EDARunner'a [native JSON/global-FF proof backend'i](NATIVE_MODEL_VALIDATION.md) eklendi. Bu internal model API'si ilk SHA/init metadata'sını korur; native sonuç source equivalence veya aday seçimine otomatik taşınmaz. 366 testlik temel kontrol, yedi aynı PPA çifti ve 14 mapped/binding PASS ile tamamlandı. CV32E40P model proof'u TIMEOUT, kaynak normalizasyonu qualification'ı ve sınırsız event-history bileşimi açık; CG-C/M2/M5 PARTIAL kalır. Yeni kullanıcı manifesti, araştırma algoritması, LLM/UI/RAG veya multicore uygulaması eklenmedi.

8 Kasım 2026 ana motor devamı: kapalı kaynak snapshot'ından normalize JSON üretimi ve kaynak/araç/tarif ilk SHA bağı `prepare_native_model` ile uygulanmıştır. Ayrı `qualify_native_model` işlenmiş kaynak ile modelin davranışını F4-B altında bütün fiziksel çıkışlarda prove/cover ve özgün kaynak/native replay ile sınar. Sayaç ve izole upstream sleep/gate pozitif/negatif kontrolleri gerçek araçlarla çalışır. Origin PASS davranışsal PASS değildir; temsil qualification'ı referans/adayı eşdeğerliği veya tam core kabulü değildir. [Teknik sonuç ve kabul sınırları](NATIVE_ORIGIN_VALIDATION.md). CG-C PARTIAL, CG-D/E ve sınırsız saat-geçmişi/latch bileşimi açık kalır; M2/M5, sekiz haftalık kapsam ve algoritma seçilmedi kararı değişmez.

8 Kasım kabul kaydı: yeni tam temel regresyon 392 test/kod0/PASS_WITH_WARNINGS; yedi aynı metrikli PPA çifti ve 14 mapped/binding PASS korundu. Ayrı gerçek core kaynak-model bridge TIMEOUT, iki reset cover/replay ve fiziksel negatif FAIL/replay doğrulandı. Origin kabulü veya temel regresyon başarısı M2/M5 tam-core kabulü değildir; CG-C PARTIAL ve araştırma ertelemeleri sürer. [Kanıtlar](NATIVE_ORIGIN_VALIDATION.md).

8 Kasım EC-01: kullanıcı uygulama talimatıyla native source/model proof'unda aşama/induction/cone tanısı ve varsayımları değiştirmeyen bağımsız fiziksel çıkış yükümlülükleri eklendi. Bu bir doğrulama ölçeklenebilirlik fizibilitesidir; monolithic kabulü veya CG-C gate'i tanılardan otomatik güncellenmez. Alt yükümlülük PASS'i tam core kabulü değildir. [EC-01 kanıt ve sınırlamaları](EC01_CORE_FORMAL_DIAGNOSTICS.md). LLM/UI/multicore/RAG/özgün algoritma kapsamına geçilmez.

EC-01 nihai kayıt: 428 test/kod0/PASS_WITH_WARNINGS, yedi aynı metrikli teknoloji çifti/14 mapped PASS; monolithic source-native proof ve 13 bağımsız çıkış yükümlülüğü TIMEOUT, CG-C PARTIAL. Native kanıt denetimi PASS olsa da başlangıç audit betiğinin altı eski yardımcı Git command metadata dosyasına yazması nedeniyle tarihsel bütünlük ERROR olarak saklanır; bu kabul koşulu tam karşılanmadı. Yeni source-verification dizin koruması ve iki testi tekrarını önler. [Olay ve kanıtlar](EC01_CORE_FORMAL_DIAGNOSTICS.md).

8 Kasım native saat/latch geçmişi devamı: dört tek-model native geçiş lemaları PASS; ek assert ile tüm13 fiziksel çıkış/113 bit source/native köprü base24 PASS/induction TIMEOUT. Bu yerel kanıtlar çapraz-model state hizalaması veya CG-C kabulü değildir. Yeni449-test tam kontrol/yedi aynı metrikli PPA çifti/14 mapped PASS korundu; devralınan altı metadata integrity istisnası devam eder. Öncelik bağımsız source/native reset sonrası state-history hizalaması; araştırma algoritması seçilmedi. [Gerçek kayıtlar](NATIVE_HISTORY_VALIDATION.md).

26 Kasım 2026: bütün processed-source/native state bitlerini ve fiziksel çıkışları birlikte assert eden generic iç akış eklendi. Küçük iki kontrol sınırsız PASS; gerçek CV32E40P 181 hücre/2438 bit base 24 PASS/induction 120 s TIMEOUT. Bu gözlem eşlemesi core eşdeğerliği kabulü değildir; CG-C PARTIAL. Yeni475-test regresyon ve aynı PPA kanıtları korunur. Öncelik bağımsız state-history/reset yükümlülükleridir; bilimsel algoritma seçilmedi. [Sonuçlar](STATE_ALIGNMENT_VALIDATION.md).

26 Kasım bölümleme devamı: source-state D/clock/reset bağımlılığı ve standart SCC temelli ispat planlaması uygulandı. Gerçek core 1 bit yerel hizalama PASS, 2367 bitlik büyük hedef TIMEOUT; 70 bit açık bağımlılıkla NOT_RUN. 524-test regresyon ve PPA kanıtları korundu; bu partial state bankası CG-C'yi veya tam-core kabulünü değiştirmez. Standart graph/proof mühendisliği özgün araştırma algoritması değildir. [Gerçek sonuçlar](ALIGNMENT_PARTITIONS_VALIDATION.md).

26 Kasım native olay kuralları devamı: 181 hücre/2438 state bitinin native reset/sample/hold/latch geçiş kuralları dört bağımsız tek-model base+tümevarım PASS aldı. Altı etkinleşme hedefi/dört iz ve gözlem negatifinin FAIL/VCD denetimi tamamlandı. Bu kurallar mevcut tam kaynak/native state+fiziksel çıkış miter'ına yalnız ek assert olarak taşındı; base24 PASS, induction 60 s TIMEOUT. Çapraz-model state ispat kapsamı genişlemiş sayılmaz; CG-C PARTIAL, CG-D/E ve core teknoloji PPA açık. Sonraki kapı kaynak/native D/clock/reset history hizalamasıdır. Bilimsel yöntem seçilmedi; ürün gereksinimleri/araştırma ayrımı ve ertelemeler korunur. [Kanıtlar](STATE_EVENT_LAWS_VALIDATION.md).

27 Kasım kaynak/native D/kontrol geçmişi: yeni iç akış iki tam modelin bağlantı gözlemlerini ve önceki örnek ilişkilerini sınar. Üç root/reset/latch-saydamlık kontrolü base+tümevarım PASS; gated-clock/veri ve bütün Q/fiziksel assert'lerini koruyan joint base24 PASS/induction TIMEOUT kaldı. Latch kapalıyken kullanılmayan D kolunun koşulsuz eşitliği gerçek native tanıkla çürütüldü; mevcut stateless sınırla tutarlı, iki taraftan biri açıkken karşılaştıran gözlem guard'ı eklendi. RTL/state/input varsayımı değiştirilmedi; bu native gözlem farkı işlevsel core çürütmesi değildir. CG-C PARTIAL ve sonraki gated-clock/örnekleme-geçmişi kapanışı açık. M2/M5, bilimsel yöntem seçilmedi kararı ve ertelemeler korunur. [Gerçek sonuçlar](CROSS_MODEL_HISTORY_VALIDATION.md).

27 Kasım kanıt koruma düzeltmesi: aynı boş log dizinini paylaşan eş zamanlı kaynak kontrollerinin metadata'yı yeniden yazabildiği gerçek Git çağrılarıyla yeniden üretildi; ilk kullanım atomik/kalıcı claim ile ayrıldı. Bu, önceki altı kayıp metadata'nın restorasyonu değildir; birebir yedek araması sonuç vermedi, eski ERROR korunur. Referans/ölçüm/proof varsayımları veya bilimsel kapsam değiştirilmedi. Çapraz-model ek assert fizibilitesi yine base24 PASS/induction TIMEOUT; CG-C PARTIAL. [Düzeltme ve sınırlar](EVIDENCE_PRESERVATION_VALIDATION.md).

27 Kasım ek saat/geçmiş tanısı: başlangıç sayacı–faz ilişkisi bağımsız harness projection'ında base12+tümevarım PASS, terslenen kontrol başlangıçta native FAIL/VCD denetimi aldı. Bu ilişki mevcut başlangıçtan erişilemeyen bir tümevarım dalını kapatır; yeni çevre assume'u değildir. Tam joint'e ek yardımcı FF/erken hizalama/faz assert'leri base12 PASS/induction120 s TIMEOUT kaldı. Üretim kodu veya kabul koşulu değiştirilmedi; state kapsamı1/2438 ve CG-C PARTIAL korunur. Sonraki iş gated-clock geri besleme örneklerinin gözlenebilirlik/başlangıç öncüllerinin ayrı ve tam bağlamda kapanışıdır. [Yeni kanıtlar ve sınırlar](CROSS_MODEL_HISTORY_VALIDATION.md). SCI-E algoritması seçilmedi; PPA/LLM/UI/RAG/multicore kapsamı genişletilmedi.

27 Kasım ortak giriş örnekleri devamı: generic `shared_samples` iç API'si gerçek parent-primary-input bağlantısından örneklenen global FF ilişkilerini çıkarır; state/init/assume'ları korur ve bağımsız projection kapsamını ilk SHA ile bağlar. Gerçek core'da204 yardımcı-Q karşılaştırması base+tümevarım PASS; ayrı dört gate geçiş kuralı, beş cover hedefi ve iki gözlem negatifi bilinen native tanıkla doğrulandı. Koşullu iç-D/geçmiş öncülleri kapanmış sayılmaz; tam joint base24 PASS/induction TIMEOUT ve mimari state kapsamı1/2438 kaldı. Yeni tam kontrol624 test/kod0/PASS_WITH_WARNINGS; yedi aynı teknoloji çifti/14 mapped PASS ve 236 lint korundu. **Etkin kapı M2/M5–CG-C PARTIAL**: latch açıkken iç D/enable ve reset sonrası feedback hizalaması, sonra sınırsız joint/source qualification. CG-D/E, tam-core PPA, otomatik aday/LLM adaptörleri, seçilmemiş araştırma algoritması ve gerçek multicore işleri açık. [Kanıtlar](SHARED_SAMPLE_VALIDATION.md).
