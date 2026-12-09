# EC-09-R1 — CV32E40P tam çekirdek ispatı ve zamanlama

9 Aralık 2026. **Genel sonuç `PARTIAL`.** FPU=0 profilinde geçerli resetten sonra tam çekirdek kaynak RTL eşdeğerliği ve 10 ns yerleşim/CTS zamanlama profili geçti. Referans ve aday için uçtan uca RTL→mapped formel zinciri açık. Sağlayıcıya, c01 adayına, upstream RTL'ye ve önceki deney kararlarına müdahale edilmedi. [EC-09](EC09_FULL_CORE_INTEGRATION.md) · [EC-09-R1 bağımsız kanıt denetimi](../artifacts/ec09_r1/20261209-c01-closure/evidence-audit.json).

## Kabul tablosu

| Kriter | Sonuç | Kanıt kapsamı |
|---|---|---|
| A · FPU=0 decoder eşdeğerliği | **PASS** | EC-09'daki SHA bağlı EQY, mapped/binding ve özgün karşı örnek tekrarının geçerliliği denetlendi. |
| B · Referans çekirdek RTL → c01 çekirdek RTL | **PASS, tanımlı reset profili** | Keyfî ve birbirinden bağımsız başlangıçlar reset altında birleşiyor. Gözlem ortak, yerleşmiş düşük saat fazından sonra başlıyor. Tek ifade dönüşümü iki çekirdeğin aynı geçiş sistemini koruyor. |
| Keyfî ve bağımsız başlangıç, reset yok | **AÇIK** | B'nin reset profili bu durumu kapsamaz. Önceki EC-09 monolithic sonucu kayıtlarda `TIMEOUT`. |
| C · Referans RTL → referans mapped | **PARTIAL** | Önce referans incelendi. ICG, FF/DFF eşleme, ABC ve flatten alt kanıtları var. Tam durumlu kaynak→generic köprüsü açık. |
| D · Aday RTL → aday mapped | **PARTIAL** | C ile aynı protokol bağımsız çalıştırıldı. Tam durumlu kaynak→generic köprüsü açık. |
| İlk artefakt bağı ve mapped → fiziksel netlist | **PASS** | Tarihsel netlist byte düzeyinde yeniden üretildi. CTS ve onarım sonrası fiziksel netlistler Yosys'te tekrar okundu ve bağlantı eşdeğerliği geçti. |
| Saat/reset, zamanlama kapsamı ve 10 ns setup/hold | **PASS, yerleşim RC profili** | Her profilde 3 root ve 2.346 gated FF saat kapsamına girdi. Propagated-clock setup ve hold WNS/TNS 0. Güzergâh çıkarımı, çok köşe ve ICG timing arc qualification açık. |
| Kaynak→normalize state köprüsü, CG-C | **PARTIAL** | 83 bitin tek bağımsız stickiness yükümlülüğü geçti. Kalan 82 bit ve latch ilişkisi bu köprü için açık. |

## Kaynak, saat ve reset sözleşmesi

CV32E40P v1.8.3 sabit upstream kaynak envanteri kullanıldı. FPU=0, ZFINX=0, COREV_CLUSTER=0, COREV_PULP=0, NUM_MHPMCOUNTERS=1. Register file, manifestteki `cv32e40p_register_file_ff.sv` olduğundan register dosyasının veri durumu pozitif kenarlı, aktif-düşük asenkron resetli FF'lerdedir. `x0` sabittir. COREV_CLUSTER=0 sleep ünitesi `fetch_enable_q` ve `core_busy_q` kayıtlarını ana saatten örnekler. Controller'ın `debug_req_q` kaydı, çekirdek saati dururken debug isteğini yakalamak için ana saattedir. Kalan FF'ler sleep gate çıkışını kullanır. İlk fetch enable reset bırakıldıktan sonra bir çevrim verilerek başlatılır. [Upstream entegrasyon](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/cv32e40p_v1.8.3/integration.html) · [Sleep ünitesi](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/cv32e40p_v1.8.3/sleep.html) · [Register file](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/cv32e40p_v1.8.3/register_file.html) · [Clock kaynakları](../third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv).

Upstream simülasyon clock gate'i düşük fazda nonblocking latch ile enable/scan örnekler. Projenin generic modeli aynı settled davranışı blocking latch ile verir. ASIC reçetesi aynı port arayüzünden gerçek Nangate45 `CLKGATETST_X1` hücresini bağlar. Liberty state tablosu düşük CK'de enable/scan örnekleme ve yüksek CK'de state tutma, `GCK` fonksiyonu CK ve saklanan enable olarak çözüldü. İki ayrı küçük SBY miter'i upstream→generic ve generic→Liberty için base ve tümevarım PASS verdi. Her ikisinde düşük/yüksek park ve scan yoluyla kapı açılması cover edildi. Split proof girişleri bağımsız latch başlangıçları, sabit fazda girdiler, iki reset çevrimi ve fairness olmaması koşullarını korur. Sonuç sıfır gecikmeli ikili mantık için geçerlidir. Fiziksel glitch, metastabilite veya dört değerli hücre zamanlama modeli için ayrı sonuç gerekir. [ICG sözleşmesi ve native loglar](../artifacts/ec09_r1/20261209-c01-closure/icg-v2/results.json).

### Tam kaynak bileşimi

EC-09 kanıtı iki elaborated tasarım arasında yalnız c01 ile değişen tek stateless decoder ifadesini bağlar. Diğer 28 kaynak hash'i, parametre ve tanımlar, include ve kaynak sırası, portların özellikleri ve parent bağlantıları eşleşir. İfadenin sekiz girdisi için 65.536 dört değerli vektör geçti. Bu kanıt ortak başlangıçlı geçiş ilişkisini taşır. R1'in ayrı doğruladığı başlangıç lemması, bağımsız durumların neden birleştiğini gösterir.

Her iki byte düzeyinde yeniden üretilmiş kaynak modelde 174 `$adff` hücresi, toplam 2.386 bit, ve tek düşük-seviyede şeffaf clock-gate latch'i var. FF'lerin tamamında doğrudan aynı aktif-düşük asenkron reset mevcut ve her Q biti için gerçek reset değeri çıkarıldı. Latch girişinin kapalı konisinde bu değerler yerine kondu, bağımsız SAT ile bütün diğer ortak dış veriler serbestken latch D'nin scan girişine eşitliği ispatlandı. Her iki tarafta terslenen eşitlik SAT verdi ve tanık saklandı. Önceki c01 bağlamındaki elabore kaynak SHA'ları yeniden denetlendi. İç Q eşitliği çevre varsayımı yapılmadı.

İspat, aktif asenkron reset ve ilk yerleşmiş düşük root fazından sonra başlar. Projede kullanılan iki çevrim reset ve sabit düşük fazda reset bırakma sözleşmesi bu önkoşulu karşılar. Bu ortak fazda bağımsız FF ve latch başlangıçlarının etkisi kapanır. Aynı geçiş sistemi bundan sonra aynı ortak girdiler için bütün fiziksel çıkışlarda eşitlik verir. Reset öncesi gözlemler, hiç reset uygulanmayan bağımsız başlangıç ve fiziksel zamanlama bu sonucun kapsamında değildir. Tarihsel source→normalize miter'i farklı bir ilişkiyi ve farklı state kırılımını ölçer. [Kaynak bağlamı ve c01 delta](../artifacts/ec09/20261208-c01-core/composition-v2/results.json) · [Reset koni SAT, negatifler ve durum envanteri](../artifacts/ec09_r1/20261209-c01-closure/reset-v2/results.json).

## 83 bitlik tarihsel kaynak→normalize feedback

Mevcut kapalı D/CLK/ARST/EN kesitinden tam state grafiği çıkarıldı. Latch D öncülünün sahiplerinden sekizi 175 state hücreli muhafazakâr yapısal SCC'de. `fetch_enable_q` sadece kendi sticky döngüsünde. Latch-Q üzerinden gated-CLK öncülü ayrı. Her hedefi, iki modelin aynı zamanlanmış dış girdiler aldığı, iç Q varsayımı olmayan ayrı depth12 ve 24 s bütçeli k-induction işine ayırdım. Base case dokuzunda geçti. [Rol başına kaynak, koni, reset değeri, SCC, araç maliyeti ve native log SHA bilgisi](../artifacts/ec09_r1/20261209-c01-closure/feedback-v2/results.json).

| Kaynak sinyali | Bit aralığı | Saat | Bağımsız k-induction |
|---|---:|---|---|
| `cs_registers.mie_q` | 31:0 | Gated | TIMEOUT |
| `id_stage.alu_operand_a_ex_o` | 31:0 | Gated | TIMEOUT |
| `id_stage.alu_operand_b_ex_o` | Alt 12 Q biti | Gated | TIMEOUT |
| `id_stage.csr_access_ex_o` | 0 | Gated | TIMEOUT |
| `id_stage.csr_op_ex_o` | 1:0 | Gated | TIMEOUT |
| `controller.debug_mode_q` | 0 | Gated | TIMEOUT |
| `controller.debug_req_q` | 0 | Root | TIMEOUT |
| `sleep_unit.core_busy_q` | 0 | Root | TIMEOUT |
| `sleep_unit.fetch_enable_q` | 0 | Root | PASS |

`fetch_enable_q` 10,09 s ve 148.164 KiB tepe RSS ile geçti. Diğer sekiz işlem 24 s sınırında durduğundan native kaynak izleyici RSS tamamlamadı. Geniş SCC'de saat ve veri ilişkilerinin birlikte gerekmesi güçlü bir teknik engel. Ulaşılan sonuçlar eksik invariant ile solver kapasitesi arasında kesin nedensellik kurmaz ve erişilebilir RTL karşı örneği üretmedi. EQY partition, clocks ve state eşlemesi doğrulanmış yerel sınır varsa uygulanabilir. Bu feedback grafiğinde varsayılabilir bir ortak state kesiti üretmediği için doğrudan tam çekirdek EQY kapısı uygulanmadı. R1'de gerçek yapısal bileşim, Q-kesit/SAT, k-induction ve ABC AIG tabanlı `iprove` ayrı yöntemler olarak denendi.

## Referans ve adayın eşleme zinciri

Referans önce, aday sonra çalıştırıldı. Yosys `synth -noabc` sonrası, DFF eşleme sonrası ve ABC sonrası tasarımlar `design -save` ile saklandı. İlk denemede ara `write_json` komutları aktif sıralamayı değiştirdi. Son reçete ara tasarımları yalnız final export tamamlandıktan sonra yazdı. Final Verilog, JSON, stat, kaynak-model JSON ve Verilog'u iki rolde de eski EC-09 kayıtlarıyla byte düzeyinde eşleşti.

| Aşama | Referans | Aday |
|---|---:|---:|
| Slang RTL → generic, dört seçili stateless bölüm | 3 PASS, popcount TIMEOUT | 3 PASS, popcount TIMEOUT |
| Generic → DFF eşleme geçiş ilişkisi | 25/25 PASS | 25/25 PASS |
| DFF eşleme → ABC teknoloji ağı | 25/25 PASS | 25/25 PASS |
| ABC sonrası flatten/clean bağlantı kontrolü | PASS | PASS |
| Liberty'deki DFFR_X1/DFFS_X1 FF, Q ve QN modeli | 2/2 PASS | 2/2 PASS |

Stateless PASS bölümleri compressed decoder, decoder ve ff_one. Popcount için doğrudan SAT 25 s, ABC ikinci yöntem en çok 35 s. DFF ve ABC'de ilk ortak-Q/instance port kesitinde 23/25 PASS. ALU DFF kesiti birebir aynıydı. Multiplier DFF kesiti ortak primitifleri Yosys ile birleştirince SAT geçti. ABC tarafındaki ALU ve multiplier, yalnız tanımlı girdi ve X/Z içermeyen bağlı AIG'de ABC `iprove` UNSAT verdi. İlk timeout'lar tutuldu. Eşleme lemaları aynı FF türü/reset, çocuk arabirimleri ve her kesitin clock, reset, next state ve çıkış sinyallerini denetledi. Bunlar tam durumlu Slang→generic adımını kapatmaz. Fiziksel netlist denetimi gerçek export'u kullandı. Raw JSON ile tekrar okunan export arasında literal instance adı testi, Yosys'in anonim hücreleri yeniden adlandırması nedeniyle kendi kapsamı dışında kaldı. [Referans DFF](../artifacts/ec09_r1/20261209-c01-closure/proof/reference-v2/dff-proof/results.json) · [Referans ABC ve ikinci yöntem](../artifacts/ec09_r1/20261209-c01-closure/proof/reference-v2/partition-alternates/results.json) · [Aday ABC ve ikinci yöntem](../artifacts/ec09_r1/20261209-c01-closure/proof/candidate/partition-alternates/results.json) · [Referans flatten ve FF denetimi](../artifacts/ec09_r1/20261209-c01-closure/proof/reference-v2/mapping-audit-v2/results.json) · [Aday flatten ve FF denetimi](../artifacts/ec09_r1/20261209-c01-closure/proof/candidate/mapping-audit-v2/results.json).

## Zamanlama ve fiziksel doğrulama

Önceki en kötü hold yolu referansta `_60657_/Q → _60656_/D`, adayda `_60668_/Q → _60667_/D`. Launch yükselen `root_clk`, capture aynı çevrimde yükselen `core_clk`. Referans clock latencysi launch 0, capture 5,518867 ns. ICG latch'i root düşükken şeffaf ve root yüksekken kapalı. En kötü FF hold yolunda veri varışı 0,179076 ns ve required time 5,664233 ns. İki tasarımda hold WNS −5,485157 ns. OpenSTA JSON'unda GCK yükü yaklaşık 2,29 pF, Liberty GCK maksimum kapasitansı 60,73 fF. Kütüphane sınırını aşan, tek çıkıştan sürülen 2.346 sink ve aşırı capture latency birlikte gözlendi. İdeal saat duyarlılık koşusunda hold WNS 0 oldu. Bu koşu yalnız gecikme bileşenini ayırmak için kullanıldı. SDC'ye false path, multicycle veya başka timing exception eklenmedi. [Referans tam saat izi](../artifacts/ec09_r1/20261209-c01-closure/timing/reference-v3/register_register_min.log) · [Aday tam saat izi](../artifacts/ec09_r1/20261209-c01-closure/timing/candidate-v2/register_register_min.log).

| Ön yerleşim yol sınıfı | Referans en kötü setup / hold slack (ns) | Aday en kötü setup / hold slack (ns) |
|---|---:|---:|
| Giriş → çıkış | +0,683806 / +2,592551 | +0,683806 / +2,592551 |
| Giriş → kayıt | +1,967870 / −3,189289 | +1,967870 / −3,189289 |
| Kayıt → kayıt | +3,065910 / −5,485157 | +3,065910 / −5,485157 |
| Kayıt → çıkış | +1,263994 / +0,116964 | +1,265374 / +0,116964 |

OpenROAD 26Q2-1164-g08f67ee5ec, sabit Nangate45 LEF/Liberty/RC, aynı 400×400 µm die, 10 ns SDC ve dört thread ile çalıştırıldı. Başta fiziksel Verilog'da sürücüsüz sabit hatlar görüldü ve eşdeğerlik kapısı geçmedi. Çözüm gerçek Liberty LOGIC0/LOGIC1 hücreleri ve fiziksel tie fanout idi. Sonraki CTS + hold repair hold sorununu kaldırdı. Referansta reset recovery −0,051274 ns kaldı ve genel setup repair bunu kaldıramadı. Aynı profilde iki tasarıma da `rst_ni` üzerinde gerçek tampon ve tel uzunluğu sınırlı fiziksel onarım uygulandı. İki netlist de aynı setup/hold onarım reçetesiyle yeniden değerlendirildi. SDC'deki reset serbest bırakma zamanı veya clock ilişkisi değiştirilmedi.

| Metrik | Referans | c01 |
|---|---:|---:|
| Son koşuda CTS sonrası, hold onarımından önce hold WNS/TNS (ns) | −0,062020 / −0,234320 | −0,074942 / −0,339107 |
| Son hold onarım tamponu | 6 | 7 |
| Setup WNS/TNS (ns) | 0 / 0 | 0 / 0 |
| Hold WNS/TNS (ns) | 0 / 0 | 0 / 0 |
| En düşük gözlenen FF hold slack (ns) | +0,001874 | +0,002000 |
| Fiziksel hücre alanı, OpenROAD yuvarlanmış (µm²) | 55.334 | 55.381 |
| Fiziksel koşu duvar süresi | 45,57 s | 45,27 s |
| Tepe RSS | 454.536 KiB | 454.476 KiB |

Propagated-clock denetiminde her netlistte 3 root ve 2.346 gated FF'nin tamamı beklenen tek clock'a bağlı. `check_setup` geçti. Raporlanan recovery, removal ve pulse-width kontrollerinde açık ihlal yok. CTS'nin `CTS-0179` uyarıları birikerek 1.000 kayıt sınırına ulaştı. Son STA port/saat kapsamı ayrıca tekrar doğrulandı. Araç, 120 µm hedefinin kablo gecikmesini artırabileceği uyarısını da verdi. ICG pin timing arc'ı için bağımsız qualification ve ayrıntılı routing/çıkarılmış parazitik yok. Yaklaşık 2 ps hold payı bu tek mühendislik profilinin bir sonucudur. Saat frekansı, sign-off, güç veya genel çekirdek PPA üstünlüğü sonucu çıkarılmadı. [Referans OpenROAD](../artifacts/ec09_r1/20261209-c01-closure/physical/reference-reset/openroad.log) · [Aday OpenROAD](../artifacts/ec09_r1/20261209-c01-closure/physical/candidate-reset/openroad.log) · [Referans ek zamanlama kontrolleri](../artifacts/ec09_r1/20261209-c01-closure/physical/reference-reset/checks.log) · [Aday ek zamanlama kontrolleri](../artifacts/ec09_r1/20261209-c01-closure/physical/candidate-reset/checks.log).

CTS sonrası ve onarım sonrası Verilog dosyaları tekrar okundu. Gerçek Liberty modellerinden işlevi identity olan tamponlar, açık sabit sürücüler ve çıkışı bağlanmamış CTS yük hücreleri sıfır gecikmeli bağlantı ispatında ele alındı. Kalan her instance ve pin için aynı terminal kümeleri doğrulandı. Böylece onarılmış netlistler kendi başlangıç mapped netlist'lerine bağlandı. Bu bağımsız kontrol açık RTL→mapped zincirini kapatmaz. [Referans fiziksel artefakt denetimi](../artifacts/ec09_r1/20261209-c01-closure/physical/reference-reset/formal_and_timing_audit.json) · [Aday fiziksel artefakt denetimi](../artifacts/ec09_r1/20261209-c01-closure/physical/candidate-reset/formal_and_timing_audit.json).

## Tekrarlama, regresyon ve sıradaki kapı

Yeni betikler `scripts/*ec09_r1*.py` altında. Taze dizinde önce `run_ec09_r1_proof` ile her rolün kesin EDA girdileri bağlanır, ardından `run_ec09_r1_mapping_stages`, `retry_ec09_r1_partitions`, `run_ec09_r1_source_stages` ve `audit_ec09_r1_mapping` çalıştırılır. Kanonik EC-09 yolları `technology/reference-v2` ve `technology/candidate-v3`. Reset ve feedback işinin argümanları ve araç komutları proof dosyalarındadır. Fiziksel koşu `run_ec09_r1_physical --repair-setup --repair-reset` ve ardından `audit_ec09_r1_physical` ile yeni dizinde çalışır. OpenROAD resmi paketi proje önbelleğinde açıldı, sistem paketleri değiştirilmedi. Sabit LEF/RC dosyaları ve gerçek komutlar run klasöründeki SHA kayıtlarına bağlı. [Fiziksel reçete](../artifacts/ec09_r1/20261209-c01-closure/physical/reference-reset/physical.tcl) · [Araç indirme kaynağı](https://openroad.readthedocs.io/en/latest/user/Build.html).

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS`. 799 Python testinde hata, atlama veya başarısızlık yok. 15 JavaScript testi ve 22 Chromium rota denetimi geçti. İlk Chromium denemesi sandbox'ın localhost bind kısıtı nedeniyle tarayıcı denetimlerine ulaşamadı. Loopback izniyle tekrar geçti. EC-09'daki önceki klavye odağı kararsızlığı bu koşuda tekrarlanmadı. Yedi PPA çifti EC-09 ile birebir aynı, 14 mapped/binding PASS, yedi negatif kaynak replay PASS. 341 upstream dosya ve 8.150 tarihsel dosya kontrol edildi. Yalnız bilinen altı metadata `ERROR` açık. CG-C `PARTIAL`. [Tam regresyon](../artifacts/validation/20261209T131130Z_3/summary.json) · [Tarihsel denetim](../artifacts/validation/20261209T131130Z_3/ec09_r1_regression_audit.json) · [JavaScript](../artifacts/ec09_r1/20261209-c01-closure/js.log) · [Chromium ilk koşu](../artifacts/ec09_r1/20261209-c01-closure/browser.log) · [Chromium tekrar](../artifacts/ec09_r1/20261209-c01-closure/browser-retry/browser-summary.json).

Sıradaki kapı durumlu source→generic köprüsünü, önce değişmemiş referans için, açık state ve reset eşlemeleriyle kapatmaktır. Kaynak→normalize SCC'nin kapanmayan 82 biti ve latch örnekleme sınırı için mevcut açık yükümlülükler ayrı tutulur. İlk öncelik yeni RTL adayı üretmeden bu kanıtların kapanmasıdır.
