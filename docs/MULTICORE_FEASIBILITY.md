# Single-core ve multicore teknik fizibilite

Tarih: 26 Ekim 2026. İlk değerlendirme masa başı incelemesiydi; ardından F1/F2 örnekleri ve F3 sabit CV32E40P ithalat/EDA tabanı gerçek araçlarla çalıştırıldı. [F3 raporu](CV32E40P_PILOT.md) lint uyarılarını ve blok proof kapsamını ayırır. **İşlemcide yazılım çalıştırma, tam çekirdek proof veya multicore fizibilite ispatı yapılmadı.** Kapsam [PROJECT_SCOPE](PROJECT_SCOPE.md), akademik koşullar [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) ile bağlıdır.

## 1. Mevcut mimari ne kadar uygun?

Kaynak koruma, subprocess süre sınırı, kanıt temelli sonuç ayrımı ve kalıcı deney deposu yeniden kullanılabilir. Genel isimli EDARunner ile konfigürasyondan üst modül/parametre seçimi ISA bağımsız genişleme için uygundur. Kombinasyonel/senkron/asenkron proof sözleşmeleri ve isteğe bağlı teknoloji adaptörü ayrılmıştır; bütün backend'ler için genel arayüz/kapsam desteği henüz yoktur. Çalışan altyapının uygun bir başlangıç olması gerçek IP/cluster desteği anlamına gelmez.

| Alan | Mevcut kod kanıtı | Eksik geliştirme |
|---|---|---|
| Manifest | [configuration.py](../rtl_engine/configuration.py): v1/v2, sıralı kaynak/header/include/define; Slang paket/import örneği | Gerçek IP sürüm/bağımlılık yöneticisi, dinamik include ve tam SystemVerilog uyumluluk ölçümü |
| Snapshot/aday | [source_snapshot.py](../rtl_engine/source_snapshot.py): dosya karmaları/override; CV32E40P adaptöründe Git ve 341 dosya kilidi | Region/instance bazlı patch ve genel git/dependency doğrulaması |
| Hiyerarşi | [hierarchy.py](../rtl_engine/hierarchy.py): flatten öncesi graf, generate yolları, portlar ve tanım-instance haritası | Transitif semantik etki analizi; ön yüzün vermediği instance parametre metadatası |
| Sıralı tasarım | Genel evaluate kombinasyonel; ayrı senkron ve dört fazlı asenkron sözleşme/özgün RTL replay; gerçek OBI blok deneyi var | Clock-gating/duran saat, çoklu saat, bellek ve çekirdek çevresi |
| Formal | EQY ve SBY safety; base case/tümevarım ayrımı, açık F4-A/F4-B varsayımları | Instance/core/system entegrasyonu, daha genel zaman/protokol sözleşmeleri |
| Ölçüm | Generic ayrı; Nangate45 sabit Liberty/PVT/SDC ile standard-cell alanı ve post-synthesis STA; v5 bağlam | Asenkron/gated-clock STA, fiziksel tasarım/güç, uygulama/traffic performansı |
| Deney yönetimi | [experiment_store.py](../rtl_engine/experiment_store.py): experiments/trials, imza ve SQLite | Konfigürasyon matrisi, proof/ölçüm/workload alt kayıtları, seed/tekrar ve versiyonlu göç |
| Araştırma döngüsü | Sabit aday listesi; generic minimum veya açık timing koşullu teknoloji alanı seçimi | Ayrı Strategy/CandidateGenerator ve genel Objective; baseline'lar, bütçe ve ablation |
| LLM | Uygulama yok | Bulut/yerel/sunucu adaptörleri, köken/maliyet/prompt kaydı ve gizlilik politikası |
| Kaynak tüketimi | [execution.py](../rtl_engine/execution.py): duvar saati/timeout; ölçümlü koşularda GNU time CPU/max RSS | Sert CPU/RAM bütçesi ve bütün alt işlerde kapsamlı izleme |

İki kritik veri ayrımı: `expected_equivalence` şu an test manifestinin beklentisidir; üretim arama döngüsünün kabul kararı olarak kullanılamaz. Genel deney PASS alanı bir negatif kontrolün doğru FAIL vermesini de içerebilir. Gelecekte yürütme durumu, gerçek proof durumu, kontrol beklentisi, aday uygunluğu ve optimizasyon başarısı ayrı alanlarla sürümlenmelidir.

27 Ekim ek kanıtı: [compressed decoder pilotu](CV32E40P_DECODER_PILOT.md) paket bağımlılığı ve üç parametre ayarında blok proof/alan/STA sağlar. Yalnız tek instance bulunduğu doğrulanan çekirdek snapshot'ında dosya override, diğer 28 dosyanın değişmezliği ve isimlendirilmiş bağlantılar denetlendi. Genel instance patch/çoklu instance seçimi veya compositional proof uygulanmadı; çekirdek adayı optimizasyon olarak kabul edilmedi. Tam çekirdek/gated-clock ve multicore boşlukları sürer.

Post-map ekinde v6 ölçüm, kendi RTL'sine mapped-netlist PASS ve ilk mapping/proof hash bağını zorunlu kılar; [27 Ekim 209 test ve gerçek kanıtlar](POSTMAP_VALIDATION.md). Bu, çekirdeğin gated/ungated saatlerini veya reset/uyanma çevresini ispatlamaz. [CG-01](CORE_INTEGRATION_PROOF_CONTRACT.md) bu kapıları ayırır: generic gate modeli, sleep unit, core entegrasyonu, root-clock duruşu ve teknoloji ICG. 31 Ekim'de [CG-A küçük modeli](CLOCK_GATE_VALIDATION.md) ve ardından [izole CG-B sleep/gate](SLEEP_UNIT_VALIDATION.md) tamamlandı; CG-B tam kontrolünde 264 test geçti. Ardından [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) PARTIAL oldu; CG-D/E NOT_RUN ve genel F4 tek-saat/latch reddi sürer; bu sonuç cluster veya tam core desteği değildir.

## 2. Manifest ve konfigürasyon tasarımı önerisi

Aşağıdaki ayrım uygulanmış kısmı ve **gelecek şema taslağını** gösterir:

- Kaynak kümesi: v2 `reference` ve aday `source_set/overrides` altında sıra/include/define/header snapshot'ı uygulanmıştır. Genel manifestte `revision` beyan edilmiş etikettir; CV32E40P pilot adaptörü ayrıca gerçek Git commit/tree ve dosya kilidi doğrular. Genel dış bağımlılık yöneticisi henüz yoktur.
- Konfigürasyon: üst modül/parametre/ön yüz alanları ve v1 JSON desteği vardır; platform/adaptör kimliği ileri taslaktır.
- `target`: değiştirilen bölge/modül ve tam instance yolları; bütün aynı tip instance'lar mı, seçilmiş alt küme mi açıkça belirtilir.
- `proof_context`: kapsam, saat/reset, başlangıç, çevre varsayımları, çevrim hizası, backend ve bütçe; varsayım/kapsam karması.
- `system_configuration`: çekirdek sayısı, core sürümü, bellek/bank/kapasite, interconnect/arbitraj, adres haritası ve saat alanları.
- `measurement_context`: generic/teknoloji/fiziksel seviye, liberty/kısıt ve workload kimlikleri.

2/4 çekirdek pilotu yalnız `core_count` parametresi eklemekle tamamlanmaz. Kaynakların gerçek generate/instance yapısı, adres/hart kimlikleri, reset, ortak kaynaklar ve test ortamı birlikte doğrulanır. Rastgele shell betiği çalıştırmak yerine izinli proje/adaptör adımları kullanılmalıdır. Bellek tutarlılığı veya coherence desteği platform tarafından sağlanmadıkça varsayılmaz.

Önerilen veri göçü mevcut v1 kayıtlarını koruyarak yapılır; yeni alanları eski koşular için uydurma değerlerle doldurmaz. Kayıp alanlar ölçülmedi/uygulanmadı olarak kalır.

26 Ekim HKL-01 kararı: [Hardware Knowledge Layer taslağı](HARDWARE_KNOWLEDGE_LAYER.md), bu verilerin instance/konfigürasyon kapsamlı ve kanıta bağlı temsilini planlar. İleride interconnect uçları, arbitraj, bellek erişimi ve clock/reset ilişkilerini kapsayabilir; mevcut hiyerarşi grafiği tam bağlantı/protokol modeli değildir. Bu katmanın tasarlanması F3–F7'yi tamamlamaz veya yeni bir MVP kabul kapısı oluşturmaz; davranış değiştiren arbitrajda aşağıdaki ayrı proof sözleşmesi gereksinimi korunur.

## 3. Formal sınırlar ve sistem doğruluğu

| Kapsam | Gerekli kabul | Bu kabulün tek başına göstermediği |
|---|---|---|
| Kombinasyonel blok | Tanımlı parametre/giriş semantiğinde eşdeğerlik | Üst sistem veya ISA doğruluğu |
| Sıralı blok | Reset/başlangıç/çevrim sözleşmeli eşdeğerlik, zaman izi tekrarı | Her çevrede çalışacak sınırsız çekirdek/cluster kanıtı |
| Çekirdek entegrasyonu | Değişen blokların üst bağlam etkisi ve seçilen konfigürasyondaki kontroller | Tüm ISA/parametre/kesme/debug koşulları |
| Paylaşımlı kaynak | Seçilmiş eşdeğerlik/refinement sözleşmesi; protokol/veri/ilerleme özellikleri | Fairness varsayımı olmadan genel starvation özgürlüğü |

EQY/SBY araçlarının kabiliyeti ile genel evaluate akışının kombinasyonel sınırı farklıdır. [F4-A](SEQUENTIAL_VALIDATION.md) senkron örnekte, [F4-B](ASYNCHRONOUS_VALIDATION.md) açık zaman ızgarasıyla asenkron sayaç ve izole gerçek OBI bloğunda doğrulandı. Bunlar tam çekirdek/gated-clock proof'u değildir. Büyük tasarımda partition/cutpoint varsayımları, gerçek birincil girişle replay ve alt-üst blok ilişkisi açıkça incelenmelidir.

İlk sistem değişikliklerinde çevrim ve arayüz davranışını koruyan adaylar tercih edilir. Arbitraj sırasını değiştirip yalnız protokolde izin verilen başka sonuç üreten bir aday için çevrimsel eşdeğerlik beklemek uygun olmayabilir. Böyle bir çalışma ayrı ve açık bir araştırma/proof sözleşmesi ister; FAIL/UNKNOWN sonucunu otomatik olarak kabul edilebilir optimizasyona dönüştürmez. Simülasyon regresyonu ile matematiksel liveness kanıtı farklı sonuçlardır.

## 4. PPA ve uygulama performansı

Donanım tablosu: ölçüm seviyesi, alan, kritik yol/gecikme, saat koşulu, güç varsa etkinlik modeli, hücre/kütüphane/kısıt karmaları. Uygulama tablosu: workload/binary/compiler, çekirdek sayısı, çevrim, gerçek/simüle süre, bellek beklemesi, throughput, input/seed ve ölçüm penceresi. Ölçülmeyen alanlar null ve gerekçe taşır.

Hız değişimi iki deneyde ayrılmalıdır: aynı saat ve aynı workload altında mikro-mimari çevrim/throughput etkisi; ölçülen zamanlama izin veriyorsa farklı saatlerde süre etkisi. Bunları tek hızlanma sayısına koşulsuz birleştirme. Single-core ile 2/4-core karşılaştırmasında strong/weak scaling veya sabit iş tanımı açık seçilir.

Çekirdek kopyalarını çoğaltmanın yerel alan kazancını doğrusal büyüttüğü ancak kaba bir tahmindir. Paylaşımlı bileşen, fan-out, yönlendirme, saat ve bellek etkileri nedeniyle sistem sonucu yeniden ölçülmelidir. Bu konuda özgün boşluk veya üstünlük henüz gösterilmedi.

## 5. Gerçek platformların kaynak kontrolü

26 Ekim ilk kaynak incelemesinde aşağıdaki birincil kaynaklara erişildi. Sonraki F3 adımında yalnız CV32E40P v1.8.3 klonlanıp lint/elaborasyon/generic sentez ve blok kontrolünden geçirildi; işlemcide yazılım simülasyonu yapılmadı. PULP/Snitch kurulmadı:

- **CV32E40P:** Resmî entegrasyon belgesi üst modül/parametre ve teknolojiye bağlı clock-gating hücresi gereksinimlerini açıklıyor. Simülasyon hücresini fiziksel sentez modeli saymadan manifest/target modeli seçilmeli. [Entegrasyon](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/latest/integration.html). Ayrı doğrulama ortamı CORE-V-VERIF'tedir. [Resmî depo](https://github.com/openhwfoundation/cv32e40p#verification).
- **PULP Cluster:** Resmî depo, Bender ile IP/bağımlılık yönetimi ve QuestaSim tabanlı simülasyon yolunu belgeliyor. Açık kaynak RTL bulunması bütün akışın yalnız mevcut ücretsiz araçlarımızla çalıştığını göstermez; lisans/araç ve bağımlılık fizibilitesi ayrıca değerlendirilmeli. [Kaynak](https://github.com/pulp-platform/pulp_cluster).
- **Snitch Cluster:** Resmî depo yapılandırılabilir cluster/generator, runtime ve Verilator dahil simülasyon ortamları bildiriyor; belgeleri Bender/submodule bağımlılıklarını açıklıyor. Bu, açık araçlı pilot için incelenecek bir seçenektir; laptop performansı veya formal uyumluluk doğrulanmış değildir. [Depo](https://github.com/pulp-platform/snitch_cluster), [resmî belgeler](https://pulp-platform.github.io/snitch_cluster/).

Bu platformlar için commit, alt bağımlılıklar, 2/4 çekirdek geçerli konfigürasyonu, lisanslar, compiler/runtime ve test çıktıları sabitlenmeden benchmark seçimi kesinleşmez. İlk gerçek single-core hedefi CV32E40P olarak kalır; sonraki cluster'ın mutlaka aynı çekirdeği kullandığı varsayılmaz.

## 6. Sonraki geliştirme sırası ve karar kapıları

| Kapı | Teknik iş | Kabul kanıtı |
|---|---|---|
| F1 — Kaynak kümesi | Sürümlü çok dosya/include/define manifesti, beyan edilmiş dosyaların snapshot/karmaları | Kontrollü örnekte uygulandı; eksik modül/header negatifleri ve v1 regresyonları doğrulandı |
| F2 — Hiyerarşi | Flatten öncesi analiz ve tanım-instance haritası | Kontrollü generate/parametre örneğinde uygulandı; değişmeyen kaynaklar korundu. Instance patch ve transitif etki çözümü yok |
| F3 — Gerçek IP tabanı | Sabit CV32E40P sürümünü içe alma; frontend/clock-gate/target uyumluluğu | Sınırlı pilot tamamlandı: gerçek kaynak kilidi, elaborasyon, generic sentez ve popcount PASS/FAIL. Lint 236 uyarı; teknoloji clock-gate ve tam çekirdek proof yok |
| F4 — Sıralı sözleşme | Reset/başlangıç/çevre/çevrim alanları ve çok çevrimli replay | Senkron örnek ve dört fazlı asenkron OBI blok kontrolleri PASS/gerçek FAIL/replay; gerçek UNKNOWN regresyonu var. Tam çekirdek/clock-gating/ızgara dışı zamanlama açık |
| F5 — Araştırma altyapısı | Strategy/üretici/amaç ayrımı; provenance, seed, bütçe ve ölçüm katmanları | Baseline'ların aynı backend ve koşullarda çalışması; kaynak maliyeti kayıtları |
| F6 — Küçük sistem pilotu | Sabit 2/4 çekirdek ve paylaşımlı blok testi | Ayrı doğruluk/PPA/workload raporları; CPU/RAM/süre profili |
| F7 — Gerçek cluster | PULP/Snitch seçimi ve sınırlandırılmış entegrasyon | Araç/dependency ve kaynak bütçesinin gerçek koşuyla doğrulanması |

F3'te seçilen blok sıralı ise o blokta iyileştirme iddiasından önce F4 gerekir; sadece proje ithalatı/sentez başarısı bu zorunluluğu kaldırmaz. F5'in arayüz tasarımı daha erken yapılabilir; özgün algoritma seçimini zorlamaz. F6/F7 bu görevde uygulanmayacaktır.

Laptop üzerinde derleme/simülasyon/solver için aynı anda sınırlı iş ve ayrı wall-clock/bellek bütçesiyle pilot ölçüm önerilir. Gerçek kaynak profili olmadan tam cluster ispatının sığacağı söylenemez. Kaynak sınırı araştırmanın raporlanan koşuludur; UNKNOWN/TIMEOUT'u PASS'e çevirmek için gerekçe değildir.

## 7. Sonuç ve açık işler

Mimari ISA bağımsız EDA araştırma platformuna genişleyen bir başlangıçtır. F1/F2, sınırlı F3 ithalat/EDA tabanı, F4-A senkron ve F4-B koşullu asenkron blok proof/replay tamamlandı; single-core optimizasyon/ISA doğrulaması ve multicore desteği tamamlanmadı. 27 Ekim teknoloji ekinde [dört gerçek blok alan/STA deneyi](PPA_VALIDATION.md) ve 171 test tamamlandı. M4'ün bu alt kapsamı gerçek kanıta sahip; daha temsilî IP/entegrasyon ve clock-gating fizibilitesi açıktır. Üretici/strateji, workload ölçümü ve sistem deney şeması da eksiktir. Özgün algoritma, sistem düzeyi kazanç ve tam cluster doğrulama fizibilitesi açık konulardır.

1 Kasım kayıt notu: [31 Ekim bütün-top dört-fazlı deney](CORE_EVENT_VALIDATION.md) fiziksel bütün çıkışları doğrudan modelledi; core safety TIMEOUT, altı cover/özgün-source replay ve kasıtlı fiziksel negatif FAIL ayrı saklandı. 307 test ve mevcut PPA regresyonları geçti. Bu tek-core ve sabit parametreli fizibilitedir; multicore/ISA/ICG/STA kabulü veya LLM paralelliğini multicore sayma kararı yoktur.
