# CG-C: durum sınırında yerel geçiş yükümlülükleri

1 Kasım 2026. Bu iş paketi, [bütün-top olay ispatının](CORE_EVENT_NORMAL_FETCH.md) süre sınırına karşı koşullu geçiş lemalarını ve reset başlangıcını ayrı denetleyen bir doğrulama altyapısıdır. **Paket kabulü, sınırsız çekirdek eşdeğerliği kabulü değildir; CG-C PARTIAL kalır.** Bilimsel optimizasyon algoritması seçilmedi.

## Tamamlanan altyapı

Araçlar: Python 3.12.3/Pytest 8.4.2; OSS CAD Suite 2026-10-25 içinde Yosys 0.70+219 (`5053d0e26`), SBY `v0.70-9-g79fc9ed`, Bitwuzla 0.9.1, EQY `v0.70-1-gfb8b211`, ABC 1.01, Verilator 5.053 devel ve Icarus/vvp 14 devel. Kaynak replay bağımlılığı sv2v v0.0.13, teknoloji regresyonu OpenSTA 3.1.0 kullanır. Araçlar yeniden kurulmadı; her native paketin tools logları gerçek sürüm komutlarını içerir. State-boundary pilotu, v2 kaydındaki FPU/ZFINX/COREV_PULP/COREV_CLUSTER=0 ve NUM_MHPMCOUNTERS=1 elaborasyonunu kullanır; diğer parametrelerde tam core sonucu iddia edilmez.

[Genel state_boundary modülü](../rtl_engine/state_boundary.py) gerçek, işlenmiş Yosys JSON'undan durum sınırı çıkarır. Çekirdek/ISA/port adı içermez. CV32E40P kaynakları, kontrolleri, bağımlılıkları ve bütçesi [platform runner'ında](../scripts/run_cv32e40p_state_boundary.py) kalır. SQLite veya ölçümlü v6/backend v2/post-map v1 şemaları değiştirilmedi.

Sıra şöyledir:

1. Açıkça verilen v2 core-event kaydı, ilk kaynak/model/replay SHA'ları ve 341 upstream dosya doğrulanır. Açık bağımlılık verilmezse taze core-event ve onun ön koşulları çalıştırılır. Eski kanıtı kullanmak yeni kaynak elaborasyonu yapılmış gibi raporlanmaz.
2. Bütün state hücreleri, parametreler ve gerçek Q bitleri eşlenir. Hücre adı tek başına yeterli değildir; her bit için ortak özgün, görünür net alias'ı gerekir. Bellek/process, desteklenmeyen state, init, belirsiz Q sürücüsü, port/width/polarity/reset-value farkı reddedilir.
3. Yalnız ayrı **kesit modellerinden** state hücreleri kaldırılır. İki model aynı açık `boundary_state_i` Q vektörünü ve aynı birincil girişleri alır. Fiziksel/gözlem çıkışları, FF veri girişleri ve bütün state kontrol girişleri karşılaştırılır.
4. Gerçek state hücrelerini koruyan ayrı modellerde Q ve kontrol vektörleri yalnız gözlem çıkışı olarak eklenir. Başlangıç reseti altında eşitlik **assert** edilir; bağımsız DUT başlangıçları veya iç feedback eşitliği varsayılmaz.
5. Pozitif/kendisiyle karşılaştırma, üç bozuk kesit kontrolü, reset-polarity reddi, native src/sonuç bağları ve son upstream denetimi kaydedilir.

CV32E40P için 175 async FF hücresi/2387 bit ve bir root-low latch/1 bit vardır: **176 hücre, 2388 Q biti**. Veri sınırı 2388, kontrol sınırı **351 bit**tir (175 CLK +175 ARST +1 latch EN). 13 fiziksel çıkış/113 bit ve dört gözlem korunur. Toplam 19 vektör assertion'ı 2856 çıkış bitini denetler. Tek native proof bütün bu assertion'ları kapsar; hücre başına bağımsız solver koşusu veya ayrı süre iddiası yoktur. Bunlar alan ölçümleri değildir.

## Yerel önerme ve açık öncül

`q_ref = q_cand` ve ortak birincil girişler **yerel kesit lemasının girdisidir**. Aynı kesit girişlerinin fonksiyonları karşılaştırılır. Bu, bağımsız başlangıçlı iki çekirdeğin Q değerlerinin eşit olduğu varsayımıyla bir safety ispatını geçirmek değildir. Yerel PASS'in kapsamı yalnız bu koşullu kombinasyonel önermedir.

Reset kontrolü özgün state hücreleri ve mevcut dört-fazlı sözleşmeyle SBY `bmc`, depth=12 kullanır. Native `PASS`, exit=0, tamamlanmış `Status: passed` ve 0..11 sorgu kayıtları birlikte aranır. Başlangıçtaki iki parent reset çevriminden sonraki **8..11** örneklerinde Q, kontroller ve bütün çıkışlar karşılaştırılır. `unbounded=false` ve `relation_assumed=false` açık sonuç alanlarıdır. Bu sonlu başarı tümevarım sayılmaz.

**Açık kalan yükümlülük**, reset prefix'i ile koşullu Q lemasını; saat kenarı geçmişi, transparent-latch yerleşmesi ve yeniden asenkron reset olayları boyunca sınırsız bir invariantta mekanik olarak birleştirmektir. Native state/clock eşlemesi veya aynı dosya SHA'sı bu bileşimin yerine geçmez. Bu nedenle yeni kayıtta `core_equivalence=NOT_RUN`, önceki doğrudan core sonucu ayrı `inherited_core_status` alanındadır. CG-C PARTIAL; CG-D/E, ISA/protokol/liveness ve tam core teknoloji PPA ayrı açık işlerdir.

## Latch D girişindeki X ve bakım koşulu

İlk araştırma denemesinde tüm iç D girişlerinin koşulsuz karşılaştırılması, **aynı RTL'nin iki kopyasında bile** başarısız oldu. Yosys latch kapalıyken kullanılmayan D koluna `X` koyar; bu değer latch tarafından örneklenmez. `clk2fflogic` sonrası ek sampled-D durumlarını koşulsuz eşitlemek de aynı gereksiz yükümlülüğü üretir. Bu izler işlevsel core karşı örneği değildir.

Uygulanan kesit, latch D uç noktasını yalnız EN polarity'sinin belirlediği transparent fazda karşılaştırır. Kapalı faz için yalnız **proof gözlem ucuna** sabit 0 veren bir mux eklenir. Özgün DUT hücresi/D/Q, reset veya başlangıç state'i değiştirilmez; kontrol/enable eşitliği bütün koşullarda karşılaştırılır. FF D girişleri maskelenmez. İki polarity için gerçek küçük SBY/Icarus testleri, kapalı fazdaki X'in kabulünü ve açık fazdaki veri hatasının FAIL/replay ile yakalanmasını denetler.

## Native hazırlama ve karşı örnek kapsamı

Pozitif kesitlerde SBY/Bitwuzla depth=1 kullanılır. Genel `run_formal` yardımcı fonksiyonunun yeni `flatten` seçeneği varsayılan kapalıdır. Yalnız bu çağrılar `prep -flatten; opt_merge -share_all; opt_clean` kullanır; assertion veya giriş varsayımı silinmez. Önceki genel F4/CG/post-map tarifleri değişmez. Düzleştirme olmadan ilk pozitif/kendisiyle kesitler 60 s sınırında TIMEOUT verdi; düzleştirilmiş yerel proof tamamlandı. Bu bir yöntem üstünlüğü veya araştırma algoritması sonucu değildir. [YosysHQ EQY strateji başvurusu](https://yosyshq.readthedocs.io/projects/eqy/en/latest/strategies.html) SAT/SBY bölümleme seçeneklerini açıklar; keşif EQY koşuları kabul backend'i olarak kullanılmadı.

Bozuk kontrollerde hiyerarşik hazırlama korunur: düzleştirme bazı eşit/constant çıkış vektörlerini VCD'de daraltıyordu. Parser eksik vektörü genişletmek veya doldurmak yerine UNKNOWN verdi; bu başarısız tanı kayıtları saklandı. Hiyerarşik kontrol koşuları bütün giriş/çıkış vektörlerini korur. Yerel VCD'nin ilk örneğindeki her bit bilinen ve tam olmalıdır; sonraki örnekten veri taşınmaz.

Üç kontrol: fiziksel `core_sleep_o` inversion, bir gated FF'nin root clock'a bağlanması ve bir FF D bitinin inversion'ı. Bunlar ayrı JSON modellerinde yapılır; upstream/reference RTL değişmez. Native base-case FAIL ancak kesit Verilog'unda bağımsız dört-değerli Icarus tekrarıyla doğrulanır. Bu replay açık Q kesit girdisini sürer: `cut_state_forced=true`, `original_rtl_replay=false`, `core_reachability=NOT_RUN`. **Yerel FAIL, erişilebilir özgün çekirdek hatası değildir.** Fiziksel erişilebilir negatifin önceki core-event özgün-source replay kanıtı ayrı kalır.

## Çalıştırma

Geliştirmede karşılaşılan teknik durumlar saklandı:

| Problem | Son durum |
|---|---|
| İlk sürücü başlangıcında SQLite kaydı için `top` alanı eksikti | Alan eklendi; ilk stack trace development arşivinde, başarılı koşu sayılmadı |
| Kapalı latch D / ek sampled-D eşitliği aynı RTL'de yerel FAIL üretti | Transparent-faz care kuralı ve iki polarity için gerçek pozitif/negatif test eklendi |
| Düzleştirilmemiş pozitif kesitler 60 s içinde tamamlanmadı | Yalnız yeni pozitif kesitler için açık düzleştirme ve mantık birleştirme kullanıldı |
| Düzleştirme negatif VCD'nin bazı vektörlerini daralttı | Eksik replay UNKNOWN tutuldu; negatif kanıtlar tam vektör koruyan hiyerarşik tarifle çalıştırıldı |
| Yeni gözlem teli, yalnız port tablosunda bulunan kullanılmayan bit ile çakışabilirdi | Boş bit seçiminde bütün portlar da sayıldı; ayrı regresyon testi eklendi |
| Keşif EQY bölümlemeleri TIMEOUT; doğrudan Yosys SAT tanısı `$check` için model hatası verdi | Tanı kayıtları korundu; kabul yolunda kullanılmadı, SBY'nin native hazırlama/SMT kanıtı esas alındı |

Bu düzeltmeler native FAIL/UNKNOWN/TIMEOUT kayıtlarını geriye dönük PASS'e çevirmedi.

```bash
# Taze kaynak/ön koşullar dahil bağımsız paket:
bash scripts/run_cv32e40p_state_boundary.sh

# Açık, değişmez ve ilk SHA'ları denetlenen v2 bağımlılıkla:
bash scripts/run_cv32e40p_state_boundary.sh --event-result /tam/yol/results.json

# Bütün mevcut kontroller + taze core-event + yeni yerel paket:
bash scripts/run_checks.sh --include-state-boundary
```

Yerel paket başarıyla tamamlanınca kendi komutu 0 döner; bu yalnız altyapı/negatif kontrol kabulüdür. Birleşik tam komut, doğrudan core proof TIMEOUT ise yine **2** döner. Temel regresyon `baseline_summary.json` içinde, bütün deneme `summary.json` içinde ayrı saklanır. Eksik araç ERROR, eksik native kanıt UNKNOWN/TIMEOUT kalır. Paket PPA ölçmez, aday seçmez; best/comparison_key null, optimization_success false'tur.

## Gerçek sonuç kayıtları

Hedefli geliştirme koşusunda yeni 25 test geçti; daha sonra eksik/bilinmeyen yerel VCD vektörü için iki test daha eklendi. [Hedefli log](../artifacts/platforms/cv32e40p_state_boundary/development/20261101/targeted.log), [JUnit](../artifacts/platforms/cv32e40p_state_boundary/development/20261101/targeted.xml). Bunlar tam regresyon sonucu yerine geçmez.

[Hedefli native paket](../artifacts/platforms/cv32e40p_state_boundary/20261101T170214Z_587cc5b2/results.json): aday PASS, reflexive PASS, üç gerçek yerel FAIL/kesit replay PASS, polarity kontrolünde beklenen ERROR reddi, reset prefix PASS. Bu koşunun kayıtlı girdi/proof byte'ları kendi kapsamıyla korunur. [Son kodla tam regresyon logu](../artifacts/platforms/cv32e40p_state_boundary/development/20261101/full_validation_final.log) ayrı yeni çalışmadır.

İlk tam kontrol kod incelemesinde durduruldu: yeni latch gözlem teli için boş bit seçimi, yalnız ports tablosunda bulunan kullanılmayan girişleri de hesaba katacak şekilde düzeltildi ve ayrı regresyon testi eklendi. [Durdurulmuş ilk log](../artifacts/platforms/cv32e40p_state_boundary/development/20261101/full_validation.log) PASS sayılmaz. İlk 25-test koşusundan sonra iki VCD ve bir tel çakışması testi daha eklendi; yeni paket toplam 28 test içerir.

Keşif sürücüleri/logları [development arşivinde](../artifacts/platforms/cv32e40p_state_boundary/development/20261101/diagnostic_drivers/archive.json) bulunur. Bu arşiv sonradan alınmıştır; ilk koşu öncesi SHA bağının varlığı iddia edilmez. İlk ham latch-D ve sampled-D denemeleri yerel karşı örnek; ilk kesit-SMT pozitifleri TIMEOUT; ara düzleştirilmiş negatif replay'ler eksik VCD nedeniyle UNKNOWN olarak tutuldu. Tam çekirdek strengthened modelde 60 s düzleştirme tanısı da base=PASS/induction=TIMEOUT verdi: [native sonuç](../artifacts/platforms/cv32e40p_core_event/development/20261101_core_flat_probe/result.json). Yerel proof hızlanması çekirdek kapasite problemini kapatmış sayılmaz.

## Taze teknoloji regresyonu

Yedi yeni deney önceki 313-test aşamasının aynı kaynak/teknoloji/SDC/araç/amaç koşullarıyla `ExperimentStore.compare` üzerinden karşılaştırıldı. Bütün ölçüm metrik sözlükleri birebir aynı; 14 RTL→mapped-netlist ispatı ve artifact binding PASS. [Karşılaştırma denetimi](../artifacts/validation/20261101T170725Z_4/ppa_comparison_audit.json). Bu yeni optimizasyon kazancı değildir.

| Deney | Referans / aday alanı (µm²) | Referans / aday data arrival (ns) |
|---|---:|---:|
| [alu4](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/REPORT.md) | 86.450 / 80.066 | 0.615191 / 0.634165 |
| [decoder rv32imc](../artifacts/experiments/runs/20261101T171807Z_d88daff6/REPORT.md) | 258.020 / 258.020 | 0.636938 / 0.669009 |
| [decoder rv32imfc](../artifacts/experiments/runs/20261101T171815Z_987c1fb9/REPORT.md) | 249.774 / 253.232 | 0.719303 / 0.669309 |
| [decoder zfinx](../artifacts/experiments/runs/20261101T171822Z_8fc65027/REPORT.md) | 258.020 / 258.020 | 0.636938 / 0.669009 |
| [cv32e40p_popcnt](../artifacts/experiments/runs/20261101T171709Z_cc96e246/REPORT.md) | 157.206 / 157.206 | 1.071197 / 1.071197 |
| [mux8](../artifacts/experiments/runs/20261101T171701Z_cc7b1dd5/REPORT.md) | 15.694 / 15.694 | 0.334096 / 0.334096 |
| [sequential_counter](../artifacts/experiments/runs/20261101T171704Z_203de6e8/REPORT.md) | 30.324 / 36.974 | 0.344221 / 0.314022 |

Nangate45 typical 1.1 V/25 °C, Yosys/ABC standard-cell eşleme ve OpenSTA post-synthesis ideal-clock STA kullanıldı. Parazitik/post-route/sign-off, fiziksel die alanı ve güç ölçülmedi. Data arrival, giriş gecikmesini de içerir; critical-path span ile aynı metrik değildir.

Taze ALU native kanıtları: [EQY PASS](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/trials/shared_arithmetic/equivalence.log), [gerçek negatif EQY FAIL](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/trials/shift_bug/equivalence.log), [referans Yosys mapping komutları](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/trials/reference/technology/mapping.ys), [referans mapping logu](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/trials/reference/technology/mapping.log), [aday mapping logu](../artifacts/experiments/runs/20261101T171657Z_cf7a1ceb/trials/shared_arithmetic/technology/mapping.log).

## Tamamlanan son tam koşu

**341 test geçti; failures/errors/skipped=0**, Pytest süresi 524.59 s (önceki 313 +28 yeni). Komut `bash scripts/run_checks.sh --include-state-boundary`; gerçek çıkış kodu **2**, çünkü taze doğrudan core proof TIMEOUT kaldı. Temel kabul PASS_WITH_WARNINGS, yerel durum-sınırı paketi PASS; CG-C PARTIAL.

[pytest](../artifacts/validation/20261101T170725Z_4/pytest.log), [JUnit](../artifacts/validation/20261101T170725Z_4/pytest.xml), [temel kabul](../artifacts/validation/20261101T170725Z_4/baseline_summary.json), [bütün deneme](../artifacts/validation/20261101T170725Z_4/summary.json), [tamamlanma denetimi](../artifacts/validation/20261101T170725Z_4/state_boundary_completion_audit.json), [denetimin çalıştırılmış sürücüsü](../artifacts/validation/20261101T170725Z_4/verify_state_boundary_completion.py).

Taze [durum-sınırı sonucu](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/results.json) / [native rapor](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/REPORT.md), [çekirdek-olay sonucu](../artifacts/platforms/cv32e40p_core_event/20261101T171913Z_b1069028/results.json) ve [CG-C envanter bağımlılığı](../artifacts/platforms/cv32e40p_integration/20261101T171903Z_08f84dd9/results.json) ayrı kayıtlardır.

| Yeni yükümlülük | Native sonuç | Kapsam |
|---|---|---|
| Aday veri/kontrol/bütün çıkışlar | PASS | Ortak Q girdili kombinasyonel lemma; SBY base+induction |
| Referans ↔ kendisi, aynı kesit | PASS | Yerel bakım/eşleme kontrolü |
| Fiziksel çıkış inversion | FAIL + cut replay PASS | Yerel giriş uzayı; erişilebilir core ihlali değildir |
| Gated FF saat bağlantısının bozulması | FAIL + cut replay PASS | Kontrol sınırı gerçek farkı |
| FF veri bitinin bozulması | FAIL + cut replay PASS | Veri sınırı gerçek farkı |
| Reset polarity değişikliği | Beklenen ERROR reddi | State primitive semantiği eşleşmeden proof yok |
| Bağımsız başlangıçlı reset prefix 0..11 | PASS | 8..11'de state/kontrol/bütün çıkışlar; unbounded=false |
| Doğrudan bütün-core olay ispatı | TIMEOUT | Base=PASS, induction tamamlanmadı; 7 cover/6 özgün replay PASS |
| Saat-geçmişi/latch sınırsız bileşimi | NOT_RUN | CG-C'nin açık öncülü |

Doğrudan native loglar: [pozitif PASS](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/proofs/candidate/prove.log), [reflexive PASS](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/proofs/reflexive/prove.log), [saat bozulması FAIL](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/proofs/clock_fault/prove.log), [saat kontrolünün cut replay logu](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/replays/clock_fault/simulation.log), [bounded reset PASS](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/reset_prefix/prefix.log). Bütün Q alias'ları, state parametreleri ve latch care bilgisi [boundary.json](../artifacts/platforms/cv32e40p_state_boundary/20261101T172248Z_e9785bc4/boundary.json) içindedir.

Son read-only denetim 686 yerel paket girdisi/kanıtı, 583 core-event girdisi, 1584 tarihsel dosya ve 341 upstream dosyanın ilk SHA'larını doğruladı. Yedi PPA çiftinin tüm metrikleri aynı, 14 mapped/binding PASS ve yedi gerçek negatif replay korundu. Core generic sayıları 24795/24938 ve 236 lint tanısı aynı kaldı. PASS_WITH_WARNINGS temiz lint değildir.

Yeni yerel paketin gözlenen duvar süresi 73.508915 s. 34 komuttan 24'ünde tamamlanmış `/usr/bin/time` ölçümü var: child user=63.36 s, system=4.69 s, en büyük komut RSS=323164 KiB. Bunlar tüm Python/Git/bağımlılık/pipeline maliyeti veya toplam RAM değildir; ölçülmeyen maliyetlere sayı atanmadı. Negatif kontrollerin maliyeti de bu paket ölçümüne dahildir.

## Değişen dosyalar ve kalan iş

Çalışan kod: [state_boundary.py](../rtl_engine/state_boundary.py), varsayılanı korunan `flatten` kancası için [sequential_runner.py](../rtl_engine/sequential_runner.py), [platform runner](../scripts/run_cv32e40p_state_boundary.py), [shell girişi](../scripts/run_cv32e40p_state_boundary.sh), [tek komut akışı](../scripts/run_checks.sh) ve [28 yeni test](../tests/test_state_boundary.py).

Kararlar/raporlar: [AGENTS](../AGENTS.md), [README](../README.md), [PROJECT_SCOPE](PROJECT_SCOPE.md), [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md), [mimari](architecture.md), [geliştirme](development.md), [core proof sözleşmesi](CORE_INTEGRATION_PROOF_CONTRACT.md), [sonuçlar](validation_results.md), [özet](overview.md) ve bu teknik rapor. Upstream/reference/generic gate, Liberty/SDC, ölçüm ve SQLite şemaları değiştirilmedi; eski deneyler yeni proof almış gibi yazılmadı.

Bu mühendislik paketi tamamlandı. Sıradaki temel iş, reset prefix'i ile yerel Q lemasını açık saat geçmişi ve transparent-latch olayları altında mekanik bir sınırsız ispata bağlamaktır. CG-D/E, ISA/protokol/workload ve tam çekirdek teknoloji PPA ayrı açık kapılardır. Algoritma seçimi, LLM adaptörü/model indirme/API çağrısı, UI/RAG ve multicore uygulaması başlatılmadı.
