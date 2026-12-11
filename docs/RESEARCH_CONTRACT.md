# Araştırma sözleşmesi

Tarih: 26 Ekim 2026. Durum: kullanıcı tarafından tanımlanan kalıcı araştırma gereksinimleri; seçilmiş veya kanıtlanmış yeni algoritma yoktur.

27 Aralık akademik demo önceliği modül düzeyindeki uygulamayı kapsar. Bağımsız aday sırası ve kısıtlı minimum seçimi mühendislik baseline'ıdır. Bilimsel kabul, özgün yöntem seçimi ve bütün çekirdek ile multicore deneyleri ayrı yükümlülükler olarak sürer. [Demo takvimi](PROJECT_SCOPE.md#27-aralık-akademik-demo).

EC-16’daki sabit görev rotaları, kaynak bütçeleri, sıralı model çalıştırma ve advisory görüşleri ürün altyapısıdır. Canlı deneyler seçilmiş bir araştırma yöntemi veya çoklu model PPA üstünlüğü için kanıt sunmadı. [EC-16 deneyleri](EC16_MULTI_MODEL_ORCHESTRATION.md).

## 1. Hedef ve katkı ayrımı

Uzun vadeli hedef, özgün bir RTL optimizasyon yöntemini SCI-E indeksli dergiye başvuruyu destekleyebilecek bilimsel çalışmaya dönüştürmektir. Yayın kabulü garanti değildir. Çalışan prototip, single-core/multicore desteği veya daha fazla LLM bağlantısı bilimsel özgünlüğü kendiliğinden sağlamaz.

Özgünlük değerlendirmesi, yakın yöntemin açık bir sınırlılığına karşı tanımlı yeni mekanizma veya özgün araştırma sonucuna dayanmalıdır. Yeni ad, araç kombinasyonu ve bilinen yöntemi koşulları açıklanmadan taşımak yeterli değildir.

Şu yönler yalnız araştırma adaylarıdır:

| Yön | Durum | Seçimden önce gereken kanıt |
|---|---|---|
| Formal doğrulama farkındalığı | Seçilmedi | Proof maliyetinin gerçek darboğazı ve en yakın maliyet duyarlı yöntemlerden fark |
| Dönüşüm etkileşimleri | Genel fikir özgün kabul edilmiyor | Mevcut e-graph/kural/arama yöntemlerinden somut mekanizma farkı |
| Parametrik/sağlam optimizasyon | Seçilmedi | Gerçek sıralama/uygunluk değişimi, tanımlı koşul kümesi ve literatür ayrımı |
| Belirsizlik farkındalıklı çok aşamalı optimizasyon | Seçilmedi | Kalibrasyon, bütçe avantajı ve mevcut multi-fidelity çalışmalarından ayrım |
| Sistem farkındalıklı optimizasyon | Seçilmedi | Blok-sistem kazanç ilişkisi ve bunun çözülmemiş bir problem olduğuna kaynaklı kanıt |
| Sağlayıcıdan bağımsız adaptif model/rol/iş birliği ve RTL karar politikası (28 Ekim H3) | Araştırma adayı; algoritma seçilmedi | MasRouter/CODMAS/WISERouter/ARES/ASPEN ve diğer yakın yöntemlerden somut fark, gerçek görev/model heterojenliği ve switching/EDA dahil eşit toplam bütçede fayda |

Genel soru: RTL'nin yapısal ve sistem özellikleri, mevcut yöntemlerden daha etkili, güvenilir veya hesaplama açısından verimli bir yönteme dönüştürülebilir mi? Bu soru nihai makale hipotezi değildir.

### 29 Ekim 2026 — Ürün gereksinimleri ve bilimsel yöntem

Kullanıcının güncel kararıyla SCI-E hedefi korunur; **bilimsel araştırma algoritması henüz belirlenmemiştir**. Formel doğrulama maliyeti, adaptif optimizasyon, çoklu LLM yönlendirme, modeller arası iş birliği ve sistem farkındalıklı RTL optimizasyonu araştırma başlıklarıdır. Hiçbiri şu anda özgün algoritmamız, kesinleşmiş ana yöntem veya kanıtlanmış katkı olarak kabul edilmez. H1/H2/H3 etiketleri bu durumu değiştirmez.

Aşağıdaki ürün mimarisi gereksinimleri korunur; liste bunların tamamının bugün uygulandığını veya bilimsel yenilik taşıdığını belirtmez:

- Yerel, kurum/kullanıcı sunucusu ve bulut API modelleri.
- Göreve göre farklı LLM seçimi.
- Gerektiğinde birden fazla modelin sırayla yürütülmesi.
- Modellerin birbirlerinin çıktılarını yapılandırılmış bağlamla değerlendirebilmesi.
- Karar sürecine gerçek formel doğrulama geri bildirimi.
- Karşılaştırılabilir koşullarda gerçek teknoloji eşlenmiş PPA geri bildirimi; ölçülmeyen güç gibi metrikler eksik kalır.
- Single-core ve multicore RTL projelerinin ayrı doğrulama/ölçüm kapsamlarıyla desteklenmesi hedefi.
- Kaynak, konfigürasyon, araç, bütçe, başarısızlık ve kanıtları izlenebilir tekrarlanabilir bilimsel deney altyapısı.

Mimari sorumluluklar ve deney platformu geliştirilebilir; bunların varlığı bir araştırma hipotezini doğrulamaz. Yeni akademik yöntemi kesinleştirmek için önce en yakın literatürle karşılaştırma, açık matematiksel problem tanımı ve gerçek deneysel gerekçelendirme gerekir. Bunlar tamamlanmadan araştırma algoritmasını seçmeye yönelik öğrenen politika/arama/orkestrasyon uygulaması geliştirilmez. Mevcut statik aday değerlendirmesi yeni yöntem olarak yeniden adlandırılmaz.

Şimdiki öncelik teknoloji eşlenmiş PPA altyapısını tamamlamak ve gerçek CV32E40P optimizasyon deneylerine hazırlanmaktır. Native source/post-map/binding proof kapıları, timing/alan karşılaştırma koşulları ve CG-A'dan başlayan ilgili entegrasyon sınırları korunur. Bu karar bilimsel kabul koşullarını, sekiz haftalık kapsamı veya deney sonuçlarını değiştirmez. Çalışan testler ve deney kayıtları korunur; kod değişikliğinde mevcut regresyon akışı çalıştırılır, geçmiş başarısızlık/timeout veya ölçüm koşulları yeni araştırma anlatısına göre yeniden yazılmaz. Bu kararın belge güncellemesi yeni EDA ya da LLM deneyi değildir.

## 2. Literatür kapısı

Algoritma seçilmeden önce her yakın çalışma için kaynak/sürüm, problem, yöntem, varsayımlar, proof kapsamı, maliyet modeli, veri seti, EDA/teknoloji koşulları, değerlendirme seviyesi ve yeniden üretilebilirlik kaydedilir. Yeni öneri hangi sınırlılığı hangi mekanizmayla ele aldığını yan yana göstermelidir.

Öncelikli örnekler: [ROVER](https://arxiv.org/abs/2406.12421), [ASPEN yazar kaydı](https://research.nvidia.com/labs/electronic-design-automation/publication/deng2025aspen/), [ASPEN yazar PDF'i](https://www.csl.cornell.edu/~zhiruz/pdfs/aspen-mlcad2025.pdf), [Cedar yazar PDF'i](https://www.csl.cornell.edu/~zhiruz/pdfs/cedar-iccad2026.pdf). Bu çalışmaların varlığı doğrulanmıştır; burada tam replikasyon veya sistematik boşluk kanıtı tamamlanmış sayılmaz. Güncel tarama [research_notes](research_notes.md) içinde genişletilir.

Özellikle Cedar yazar nüshası gerçek IP blokları ve cluster bağlamında sonuçlar bildirir. Bu nedenle multicore bağlamına uygulanmak tek başına yeni katkı olarak kabul edilmez. Bu değerlendirme kaynağın kapsamına ilişkin ön incelemedir; bizim yöntemimizin üstünlüğü sonucu değildir. [Kaynak](https://www.csl.cornell.edu/~zhiruz/pdfs/cedar-iccad2026.pdf).

26 Ekim HKL-01 eki: Hardware Knowledge Layer mimari gereksinimdir; RAG veya yapısal erişim seçilmiş özgün algoritma değildir. SymRTLO, CROP, LongRTL, VeriRAG ve UniRTL'nin ilgili mekanizmaları ve birincil kaynakları [HKL ön değerlendirmesinde](HARDWARE_KNOWLEDGE_LAYER.md) kayıtlıdır. Genel bilgi grafiği/RAG veya kod-graf birleşimi yenilik diye sunulmaz. Erişim araştırmaya alınırsa kaynak/indeks sızıntısı, erişimsiz/yapısal/RAG baseline'ları, eşit toplam maliyet ve ablation ayrıca tanımlanır; bulunan bilgi gerçek proof yerine geçmez. Sekiz haftalık kapsam ve bu sözleşmenin SCI-E hedefi değişmez.

28 Ekim AMO-01 eki: [adaptif çoklu LLM planındaki](research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md) dokuz birincil kaynak tablosu, model/rol/iş birliği seçimi ile EDA/arama/hafıza örtüşmesini inceler. Bu ön inceleme sistematik boşluk kanıtı veya replikasyon değildir. H3'ün araştırma konusu, yalnız yerel model yönlendirmesi değil bölge/strateji/model/sağlayıcı/rol/iş birliği ve durdurmayı kapsayan kanıta dayalı politikadır. Bandit/BO veya bilinen çok ajan yöntemini RTL'ye bağlamak tek başına özgünlük sağlamaz; yerel seri model yürütme mühendislik gereksinimidir. Yeni algoritma seçimi mevcut literatür kapısına tabi kalır.

## 3. Matematiksel model ve garanti sınırı

Yöntem tanımlanınca karar değişkenleri, durum/gözlem, dönüşüm uzayı, amaç fonksiyonu, fizibilite koşulları, bütçe, seçim/durdurma mekanizması ve rastgelelik açıkça yazılır. Algoritma henüz seçilmediği için aşağıdaki ifade yalnız ortak araştırma şablonudur:

`x ∈ X(P, c)`, `min J(x; c, w)`; `Proof(P, x, c, assumptions)=PASS`, `g_i(x,c,w)≤0`, toplam bütçe `≤B`.

Burada `P` sürümlü referans proje, `c` konfigürasyon/teknoloji/proof koşulları, `w` varsa workload'dur. `J`, `g_i` ve `X` gerçek araştırma problemine göre seçilecektir. PPA ile uygulama performansı ayrı çıktılardır; amaçta birleştirilecekse birimler, normalizasyon ve fizibilite önceden tanımlanır. Ölçülmemiş güç/alan/gecikme hedefe sayı olarak eklenmez.

Mümkün olduğunda doğruluk koşulları, geçerli çözüm üretimi, sonlanma, kaynak üst sınırı ve uygun varsayımlar altında optimalite/yakınsama incelenir. Her önerme varsayımları ve ispatıyla sunulur. Sonlu deneme bütçesiyle durmak global optimum garantisi değildir. Yalnız PASS ve daha iyi ölçüm kabulünde mevcut en iyi değerin kötüleşmemesi basit bir değişmezdir; tek başına akademik yenilik veya diğer yöntemlere üstünlük değildir.

Matematiksel özellikler ile deneysel üstünlük ayrı iddialardır. Evrensel üstünlük ispatı zorunlu değildir; ispatlanmamış garanti verilemez.

## 4. Baseline ve deney sözleşmesi

| Karşılaştırma | Kaydedilecek esas koşul |
|---|---|
| Referans RTL | Kaynak/sürüm, konfigürasyon ve ham tasarım kimliği |
| Standart sentez | Aynı referansa uygulanan sabit araç tarifi ve ölçüm noktası |
| Rastgele dönüşüm araması | Aynı aday/dönüşüm uzayı, açık seed ve bütçe |
| Açgözlü arama | Aynı amaç, fizibilite, başlangıç ve durdurma koşulu |
| Standart LLM optimizasyonu | Aynı sağlayıcı/model sürümü, bağlam, örnekleme ve maliyet sınırı |
| Önerilen yöntem | Yeni mekanizma ve diğer tüm eşleştirilmiş koşullar |
| Uygun güncel akademik yöntem | Asıl replikasyon veya açıkça etiketlenen uyarlama |

Referans RTL bir başlangıç girdisidir; mevcut sayısal sentez tabanı, o girdinin sabit tarifle sentezlenmiş sonucudur. Aynı sonucu iki bağımsız baseline başarısı gibi sayma. Her yöntem aynı EDA/teknoloji ve proof sözleşmesine tabi olur. Eşit süre, eşit LLM maliyeti ve eşit çağrı sayısı farklı bütçe deneyleridir; aynı oldukları varsayılmaz.

Tasarım aileleri ve mümkün olduğunda gerçek IP'ler kullanılır. Ayar/eğitim ve değerlendirme kümeleri ayrılır; aynı devrenin genişlik varyantları kontrolsüz biçimde iki kümeye dağıtılmaz. Kamu veri setlerinin model tarafından daha önce görülmüş olabileceği sınırlılığı kaydedilir.

Tekrar/seed sayısı pilot varyans ve hesaplama bütçesine göre seçilir. Tasarım bazlı eşleştirilmiş analiz, uygun güven aralıkları ve etki büyüklükleri raporlanır; ilişkili adaylar bağımsız örnek sayılmaz. En iyi koşu tek başına genel sonuç değildir. Başarısız, UNKNOWN, timeout ve araç hatalı koşuların maliyeti/gerekçesi korunur.

Ablation'da önerilen bileşenler tek tek devre dışı bırakılır; aday üreticisi ve bütçe mümkün olduğunca eşit tutulur. Kazancın mekanizmadan mı, daha çok ölçüm/LLM çağrısından mı geldiği ayrıştırılır. Farklı model ve teknoloji koşulları ayrıca değerlendirilir.

28 Ekim H3 deney eki: A tek sabit model, B önceden belirlenmiş görev/model tablosu, C rastgele yönlendirme, D standart router, E sabit sıralı çoklu model, F bilinen/basit adaptif iş birliği, G deterministik optimizasyon ve H ileride önerilecek özgün yöntem [ayrıntılı protokolde](research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md) tanımlanır; hepsi planlıdır. Aynı modelle çok rol ile farklı model iş birliği ayrılır. Model havuzu/üretim/EDA koşulları eşleştirilir; eğitim/profil/kalibrasyon, routing, model yükleme/boşaltma, cache, başarısız çağrı ve doğrulama maliyetleri kaydedilir. Eşit wall time, ücret ve çağrı bütçeleri ayrı deneylerdir. Görev özellikleri/EDA geçmişi/model-rol-sayı adaptasyonu/switching maliyeti/durdurma ablation'ları ve tasarım bazlı eşleştirilmiş güven aralıkları gerekir. Testte tüm modelleri deneme maliyeti ücretsiz oracle bilgisi olarak kullanılamaz.

Her yeni aday uygun kapsamda referansa karşı yeniden doğrulanır. Modelin reviewer/repairer görüşü EDA kanıtı değildir; UNKNOWN/TIMEOUT gerçek karşı örnekli FAIL'e dönüştürülmez. Alan/arrival/critical-path span ayrı metriklerdir; güç ölçülmeden PPA skoru oluşturulmaz. Sunucu/yerel kaynakları görülmüyorsa ölçüm eksikliği gerekçeyle korunur. EDA karşılaştırma anahtarı aynı olsa bile farklı model/bütçe/scheduler koşulları tek başına adil yöntem karşılaştırması sayılmaz.

## 5. Deney kaydı ve ölçüm seviyeleri

Gelecekte her deneme şu alanları taşımalıdır; henüz uygulanan alanlar fizibilite raporunda ayrılmıştır:

- Referans dosya kümesi, commit/sürüm ve karmalar; konfigürasyon/bağımlılık kimliği.
- Değiştirilen RTL bölgesi, instance yolu/kapsamı, patch/dönüşüm ve adayın kökeni.
- Yöntem/versiyon; LLM sağlayıcı/model sürümü, prompt karması, örnekleme/seed, token/ücret bilgisi varsa.
- Proof durumu, kapsamı, varsayımları, süre sınırı, gerçek karşı örnek ve tekrar sonucu.
- Sentez/zamanlama tarifi, araç sürümleri, teknoloji/liberty/köşe/kısıt karmaları; metrik birimi ve ölçüm seviyesi.
- Süre, uygulanabilir CPU zamanı/tepe RAM ölçümü, zaman aşımı ve başarısızlık nedeni. Ölçülmeyen kaynak alanı `null` ve gerekçe taşır; sıfır tüketim gibi yazılmaz.
- Workload/binary/toolchain/seed, sistem konfigürasyonu ve performans sayaçlarının tanımı.

Ölçümler üç grupta tutulur: generic yapısal istatistikler; uygun teknoloji/etkinlik koşulundaki donanım alan-gecikme-güç sonuçları; uygulama çevrimi, bekleme, throughput gibi performans sonuçları. Sentez iyileşmesi uygulama hızlanması anlamına gelmez. Single-core ve multicore sonuçları ayrı konfigürasyon/katman kayıtlarıdır.

27 Ekim ölçüm eki: [PPA_MEASUREMENT_CONTRACT](PPA_MEASUREMENT_CONTRACT.md), mevcut backend'de Nangate45 standard-cell alanı ve OpenSTA post-synthesis STA'yı tanımlar. Kaynak/aday/proof, statik aday-listesi stratejisi, alan/arrival/slack, Liberty/PVT/SDC/araç karmaları, konfigürasyon ve wall/CPU/max-RSS kanıtları mevcut SQLite JSON kayıtlarında v5 ile tutulur. Güç ve fiziksel çip alanı ölçülmez. Bu altyapı yeni araştırma algoritması veya yayınlanabilir üstünlük değildir.

İlk alan hedefi açık arrival/setup/hold sınırlarıyla değerlendirilir. Eşdeğer fakat kötü/sınır dışı aday da deney sonucunda korunur; pozitif/negatif kontrol kabulü `optimization_success` yerine geçmez. SDC/PVT/araç/amaç değişirse karşılaştırma reddedilir. Başlangıç profilindeki 0 ns hold uncertainty yalnız ideal-clock deney varsayımıdır; gerçek sistem gereksinimi veya daha önceki ihlalin giderildiği iddiası değildir. Tek ölçümdeki alan azalması, farklı teknoloji/tasarım/seed'lerde genelleme veya istatistiksel üstünlük kanıtı olmaz. [Gerçek deney tablosu](PPA_VALIDATION.md) eşit ve kötü sonuçları da içerir.

27 Ekim decoder eki: [gerçek paketli blok ve entegrasyon fizibilitesi](CV32E40P_DECODER_PILOT.md), üç sabit parametre ayarını ayrı koşul kabul eder; ayarlar arası aynı-bağlam karşılaştırması reddedilir. Kapsamı/gerekçesi/SHA/adet sınırı açık lint kabul politikası da deney girdisidir; temiz lint veya formal PASS yerine kullanılmaz. EQY partition'ındaki tam/eşleşen gold-gate port vektörleri ancak özgün RTL replay farkıyla karşı örnek sayılır; eksik bit/başlangıç varsayımı üretilmez.

Blok alanı ve adayın çekirdeğe yerleştirilmesinden sonraki generic hücre farkı ayrı ölçüm seviyeleridir. Bu pilotta çekirdek teknoloji alanı/STA ve tam çekirdek eşdeğerliği ölçülmedi/ispatlanmadı. Aynı alanlı bir blok kontrolünün çekirdek generic sayımını artırdığı olumsuz sonuç korunur; yerel kazancın sisteme taşındığı varsayılmaz. Boolean kontrol değişikliği seçilmiş özgün optimizasyon yöntemi veya yeni bilimsel mekanizma değildir.

27 Ekim post-map eki: [RTL→netlist kapısı](POSTMAP_VALIDATION.md), ölçümlü referans ve PASS kaynak adaylarında zorunludur. Gerçek Verilog/JSON/alan/model kapsamı ve ilk mapping/proof SHA bağı doğrulanır; post-map/binding PASS olmadan STA/PPA kabul edilmez. Sonuç v6 ve post-map sözleşme/uygulama kimliği geçmiş v5 koşullarından ayrılır. Mapping/SDC ayarları proof'u kolaylaştırmak için değiştirilmedi; kaynak adayı ve kendi netlisti proof'ları ayrı raporlanır.

SAT süre aşımı, EQY bölümleme sınırı ve alternatif CEC/SMT maliyetleri olumsuz sonuç olarak saklanır. Nihai SBY/Bitwuzla seçimi bilinen formal altyapı tercihidir; yeni algoritma, formal-farkındalıklı optimizasyon veya üstünlük iddiası değildir. Aynı kaynak/teknoloji ve proof bütçeleriyle karşılaştırma, maliyet ve başarısızlık raporlama koşulları korunur. Yosys ön yüz/Liberty modelleri ortak güven sınırıdır; bağımsız araç qualification'ı veya IEEE dört değerli/timing eşitliği sağlandığı iddia edilmez.

[CG-01 çekirdek sözleşmesi](CORE_INTEGRATION_PROOF_CONTRACT.md) 27 Ekim'de yalnız taslak olarak kaydedildi. Latch/gate → sleep → çekirdek entegrasyonu, root clock duruşu ve teknoloji hücresi ayrı kapılardır; bir sözleşme yazılması kapıyı PASS yapmaz. Safety, cover ve fairness gerektiren ilerleme ayrı değerlendirilir; SCI-E algoritma seçimi ve çok çekirdek hedefi değişmez.

31 Ekim CG-A eki: [küçük clock-gate modelinde](CLOCK_GATE_VALIDATION.md) mevcut SBY/Bitwuzla ile dört fazlı settled gözlem safety/cover ve özgün RTL replay uygulanmıştır. Bu bilinen formal yöntemlerle mühendislik doğrulamasıdır; yeni araştırma algoritması, model yönlendirme politikası veya SCI-E özgünlük kanıtı değildir. COMBDLY kabulü yalnız sabit simülasyon kaynağı/tek tanı ve olay replay bağlamındadır. Sleep/reset/core, dış parent duruşu ve teknoloji ICG/STA hâlâ ayrı açık kapılardır; yerel model PASS'i bunların veya tam PPA'nın yerine geçmez.

31 Ekim CG-B eki: [izole cluster=0 sleep/gate bileşimi](SLEEP_UNIT_VALIDATION.md) doğrudan proof, 15 cover/14 özgün replay ve gerçek negatiflerle doğrulandı; 264 testlik kontrol PPA metriklerini korudu. İç clock_en, CG-A'nın dış enable varsayımıyla kısıtlanmadı. Ek durmuş-saat reset hedefi yalnız negatif kontrol kanıtıdır; ana proof tüm çıkış/adımlarda kalır. Bu bilinen doğrulama altyapısı ve regresyon çalışmasıdır; özgün optimizasyon/öğrenme algoritması veya H1/H2/H3 seçimi değildir. Gerçek WFI/controller/ISA, downstream core FF'leri, root-clock duruşu ve teknoloji ICG/STA açık kapsam olarak ayrılır. Daha güçlü garanti veya yöntem seçimi literatür, matematiksel tanım ve deneysel gerekçe olmadan verilmez.

## 6. Multicore araştırma sınırı

Çekirdek içi değişikliğin çoğaltılmış sisteme etkisi ve paylaşımlı kaynak/interconnect değişikliği ayrı deney aileleridir. 2/4 çekirdek konfigürasyonları ileri pilot hedefleridir. Toplam alan `çekirdek sayısı × blok kazancı` diye ölçülmüş sayı olarak türetilemez; bu en fazla açıkça etiketlenen bir tahmindir. Gerçek sentez/yerleşim ve workload sonucu ayrıca gerekir.

Arbitraj sırasını değiştiren bir aday çevrimsel eşdeğer olmayabilir. Protokol doğruluğu, veri bütünlüğü, deadlock/starvation/ilerleme ve çevre-fairness varsayımları uygun doğrulama sözleşmesinde ayrıca ele alınır. Sınırlı bir simülasyon genel liveness ispatı değildir. Hangi doğrulama türü sağlandıysa yalnız o kapsam raporlanır.

## 7. Varsayımlar ve karar kaydı

Henüz doğrulanmadı: hangi araştırma boşluğunun seçileceği, aday yöntemin yeniliği/üstünlüğü, yerel kazancın sisteme aktarımı, 2/4 çekirdek pilotunun laptop bütçesine sığması, tam işlemci/cluster proof ölçeği ve kapsamlı teknoloji/workload akışının erişilebilirliği.

Algoritma seçme kapısı: kaynaklı boşluk ve en yakın yöntem tablosu → gerçek pilot darboğaz → açık mekanizma/model → baseline ve ablation protokolü → uygulanabilirlik kararı. Sonuç olumsuzsa aday elenir; yeni isimle kesinleştirilmez.

Bu sözleşmenin kabul koşulları açık kullanıcı kararı olmadan gevşetilmez. Araştırma yönü değişebilir; tarih, gerekçe, incelenen kaynak, karşı kanıt ve sonraki deney research_notes içine kaydedilir. Kapsam [PROJECT_SCOPE](PROJECT_SCOPE.md), uygulama boşlukları [MULTICORE_FEASIBILITY](MULTICORE_FEASIBILITY.md) ile birlikte okunur.

31 Ekim CG-C mühendislik kaydı: [gerçek clock/reset envanteri ve core-elaborated decoder proof/replay](CORE_INTEGRATION_FEASIBILITY.md), bilinen EDA analiz/ispat yöntemleriyle altyapı fizibilitesidir. 288 test, aynı yedi v6 PPA çiftinin 14 mapped PASS'i ve değişmeyen metrikler regresyon kanıtıdır; yeni algoritma/üstünlük veya istatistiksel PPA kazancı değildir. CG-C PARTIAL; feedback varsayım kapanışı, bütün core çıkışlarının olay ispatı ve CG-D/E açık kalır. H1/H2/H3 veya başka bir araştırma yönü seçilmedi; sekiz haftalık kapsam ve SCI-E hedefi korunur.

31 Ekim bütün-top olay proof bütçesi: [deney](CORE_EVENT_VALIDATION.md) FPU/cluster kapalı kaynaklarda bütün fiziksel çıkışları doğrudan karşılaştırır. İç Q ilişkisi ek bir assert yükümlülüğüdür; eşitlik/feedback varsayımı değildir. Native sınırlı temel kontrol geçerken tümevarım TIMEOUT kalmıştır; garanti veya karşı örnekli işlevsel çürütme çıkarılamaz. Aynı RTL↔kendisi kapasite tanısı da çıktı-only biçimde bu bütçede tamamlanmadı. Bu doğrulama mühendisliğidir; formal maliyet/H1/H2/H3 veya yeni optimizasyon algoritması seçilmedi. Tek bütçe ve birkaç izden yöntem üstünlüğü/istatistiksel sonuç çıkarılmaz. SCI-E algoritma kararı öncesi kaynaklı boşluk, matematiksel problem, baseline ve deneysel gerekçelendirme gereği korunur.

1 Kasım CG-C v2 altyapı kaydı: [scan-independent normal-fetch erişimi](CORE_EVENT_NORMAL_FETCH.md) güvenlik varsayımı eklenmeden kaynak replay'iyle doğrulandı. 313 test ve aynı yedi PPA çiftinin 14 mapped PASS'i regresyon kanıtıdır; yeni optimizasyon veya istatistiksel üstünlük değildir. Output/induction progress ve sabit --syn/PDR bütçe denemeleri doğrulama mühendisliğidir; H1/H2/H3, özgün algoritma veya adaptif backend politikası seçilmedi. Native core induction TIMEOUT, CG-C PARTIAL kalır.

1 Kasım durum sınırı paketi: [ortak-Q koşullu geçiş lemaları ve sonlu reset kapanışı](STATE_BOUNDARY_VALIDATION.md), bilinen state-cut, kombinasyonel eşdeğerlik ve BMC teknikleriyle doğrulama mühendisliğidir. Yerel modelin tüm girişlerde eşitliği, çekirdeğin bağımsız başlangıcından sınırsız eşitliğine dair teorem yerine geçmez; açık event-history/latch bileşim öncülü saklanır. Cut-state sürülen negatif replay, erişilebilir özgün RTL ihlali veya optimizasyon başarısı değildir. Düzleştirme ile yerel proof'un tamamlanması yöntem üstünlüğü, özgün optimizasyon algoritması veya H1/H2/H3 seçimi sayılmaz. SCI-E için kaynaklı boşluk, matematiksel tanım ve gerçek karşılaştırmalı deney kapıları korunur.

1 Kasım native-model backend'i: [doğrudan JSON/global-FF desteği](NATIVE_MODEL_VALIDATION.md) standart Yosys/SBY kullanımına ait temsil/kanıt-bağı mühendisliğidir. Native init metadata'sının korunması özgün RTL ilk durumunun qualification'ı değildir; native PASS/FAIL kaynak kabulüne otomatik taşınmaz. Yardımcı history assertion'ının erken başlatılmasındaki FAIL, fiziksel core çürütmesi veya araştırma sonucu değildir. Gerçek CV32E40P model deneyi base PASS/induction TIMEOUT, fiziksel negatif kontrol özgün replay ile doğrulandı; SCI-E algoritması, H1/H2/H3 veya adaptif backend politikası seçilmedi. Çalışan ölçüm ve önceki native kanıtlar korunur.

8 Kasım 2026 kaynak/native model bağı: [origin kaydı ve davranışsal temsil kontrolü](NATIVE_ORIGIN_VALIDATION.md), standart Yosys/SBY dönüşümlerini denetlenebilir kullanmaya yönelik mühendisliktir. SHA ile kaynağa bağlamak davranışsal ispat değildir; küçük kontrol PASS'leri veya dört değerli sonlu replay, bütün core'a sınırsız dönüşüm garantisi vermez. Yosys frontend/normalizasyonunun bağımsız araç qualification'ı veya IEEE dört değerli/timing eşitliği iddia edilmez. Core bütçesi dolarsa TIMEOUT korunur; ispatı kolaylaştırmak için iç Q eşitliği/başlangıç veya enable varsayımı eklenmez. H1/H2/H3, optimizasyon algoritması veya adaptif politika seçilmedi; SCI-E araştırma kararının literatür, matematiksel tanım ve deneysel gerekçe kapıları değişmez.

8 Kasım EC-01: [native proof tanıları ve çıkış yükümlülükleri](EC01_CORE_FORMAL_DIAGNOSTICS.md) standart SBY/propositional conjunction tabanlı doğrulama mühendisliğidir. Küçük sleep örneğinde birleşik proof PASS iken bağımsız clock çıkışının induction UNKNOWN kalması, strateji sınırı olarak saklanır; algoritma üstünlüğü veya işlevsel bug sayılmaz. Çıkış başına ek bütçeler toplam maliyete dahildir; aynı toplam bütçede hızlanma veya SCI-E katkısı iddia edilmez. H1/H2/H3 ve özgün yöntem seçilmedi; matematiksel/literatür/deney kapıları değişmez.

EC-01 bütünlük olayı: başlangıç audit'inin altı tarihsel yardımcı Git komut metadata dosyasını yeniden yazması, native kanıtlar sağlam kalsa da yeniden üretilebilirlik istisnasıdır. İlk SHA listesi korunur; doğrulanmış birebir yedek bulunmadığından tarihsel bütünlük ERROR olarak raporlanır. Test/PPA başarısı bu hatayı giderilmiş saydırmaz ve genel geçmiş-değişmezliği iddiasına izin vermez. Ayrıntılar [EC-01 raporunda](EC01_CORE_FORMAL_DIAGNOSTICS.md) kalıcıdır.

26 Kasım native olay kuralları: [state reset/sample/hold/latch lemaları](STATE_EVENT_LAWS_VALIDATION.md) standart model denetimi ve doğrulama mühendisliğidir. Dört tek-model universal PASS, tam kaynak/native hizalaması veya SCI-E özgünlüğü değildir; üst deney TIMEOUT olarak korunur. Ayrı lemma derinliği ve faz bütçeleri kaydedilir; önceki toplam bütçeyle hızlanma/üstünlük iddia edilmez. İç state eşitliği assume edilmez. H1/H2/H3 veya yeni bir araştırma algoritması seçilmedi; mevcut literatür/matematiksel tanım/gerçek deney kapıları değişmez.

27 Kasım [çapraz-model D/kontrol geçmişi](CROSS_MODEL_HISTORY_VALIDATION.md) ve kullanılmayan latch D gözlem koşulu standart doğrulama mühendisliğidir. Bağımsız kontrol PASS'leri veya sonlu tanıkta fiziksel/Q eşitliği, tam core garantisi değildir. Ek fazlar ve başarısız denemelerin maliyeti ayrı kaydedilir; eşit toplam bütçeli hızlanma/üstünlük iddia edilmez. SCI-E algoritması/H1/H2/H3 seçilmedi; native TIMEOUT ve tarihsel bütünlük istisnası test başarısıyla kapatılmaz.
