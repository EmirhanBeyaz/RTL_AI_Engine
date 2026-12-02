# CG-C: çekirdek saat/reset envanteri ve decoder ispat fizibilitesi

31 Ekim 2026. CG-C **PARTIAL**: gerçek hiyerarşi envanteri, kaynak/instance bağları ve çekirdekten çıkarılmış kombinasyonel decoder proof'u uygulandı. Tam çekirdek olay eşdeğerliği, ISA/WFI/protokol, CG-D root-clock duruşu ve CG-E teknoloji ICG/STA açık kalır.

## Kapsam ve envanter

CV32E40P v1.8.3 kaynak kilidi korunur; FPU/ZFINX/COREV_PULP/COREV_CLUSTER=0, NUM_MHPMCOUNTERS=1 ve FPU latency parametreleri=0. Git/tag/tree/origin ve 341 dosya önce/sonra doğrulanır. Üç ayrı 29-dosyalı snapshot oluşturulur: referans, önceki boolean_control adayı ve kasıtlı incorrect_flag kontrolü. Son ikisinde yalnız compressed-decoder dosyası değişir; upstream veya generic gate'e yazılmaz.

Her snapshot gerçek Slang/Yosys ile bütün çekirdek bağlamında elaborasyondan geçer. `proc; check -assert; write_json` ara sonucu ve `opt_dff; opt_clean` sonrası, hiyerarşi düzleştirilmeden ikinci JSON saklanır. Genel envanter modülü portları/eşit genişlikli `$buf` bağlantılarını izler; AND/mux mantığını bağlantı diye birleştirmez. Platform isimleri genel motorda bulunmaz. Bilinmeyen primitive, bellek/process, eksik input, çelişen sabit ve çözülemeyen sinyal reddedilir; bağlanmamış output'lar ayrı listelenir.

| Temsil | Ungated FF hücre / bit | Gated FF hücre / bit | Gate latch hücre / bit | Toplam state hücre / bit |
|---|---:|---:|---:|---:|
| `proc` sonrası | 4 / 4 | 191 / 2609 | 1 / 1 | 196 / 2614 |
| `opt_dff; opt_clean` sonrası | 3 / 3 | 186 / 2559 | 1 / 1 | 190 / 2563 |

Ungated tüketiciler sleep unit'in fetch_enable_q/core_busy_q ve controller'ın sticky debug_req_q kayıtlarıdır. İlk temsilde ayrıca cluster=0'da kullanılmayan p_elw_busy_q bulunur; temizleme bunu kaldırır. Bunlar generic mantık hücresi, standard-cell alanı veya erişilebilir durum sayısı değildir.

FF'ler gerçek root veya gated posedge'e bağlıdır. Slang `$aldff` hücrelerinin async-load girdileri sabit, aktif-düşük kontrol rst_ni'dir. Normalleştirme asenkron kontrolü korur; async2sync kullanılmaz. Tek gate latch root düşük fazında geçirgendir ve reset portu yoktur. Kaynak konumu, Q bitleri, clock/enable, reset kaynağı/polaritesi ve alias'lar JSON'dadır. Bu analiz CDC/RDC, metastabilite, recovery/removal veya glitch doğrulaması değildir.

## Gerçek core elaborasyonundan proof

Seçilen instance `cv32e40p_top/core_i/if_stage_i/compressed_decoder_i`. Gerçek child modülü `read_json; hierarchy -top <elaborated-module>; rename; prep -flatten` ile çıkarılır. Child parametre metadatası frontend'de yoktur; sayı uydurmak yerine gerçek elaborated mantık ispatlanır. Parent konfigürasyonu, kaynak SHA'ları ve orijinal parametre aktarımı ayrı saklanır.

Çıkarılan yapının belleksiz, durum hücresiz ve kapalı kombinasyonel olması denetlenir. SBY/Bitwuzla `mode prove`, depth=1 ile bütün 32 instr_i biti serbestken bütün 34 çıkış biti eşitliğini sınar. Ek assume/reset/clock kısıtı yoktur; stateless yapıda base case+tümevarım gerçek PASS için gereklidir. Boolean-control adayı PASS; incorrect-flag kontrolü erişilebilir base-case karşı örneğiyle FAIL verdi.

Negatif izdeki tam/bilinen top-level instr_i, özgün paket+decoder RTL Slang ile yeniden okunup Yosys eval üzerinde tekrar değerlendirilir; is_compressed_o farkı teyit edilir. Bu vektör yerel decoder girdisidir; tam çekirdekte erişilebilir bir instruction/PC durumu sayılmaz. Eksik/bilinmeyen veya yalnız iç scope'ta bulunan girdi doldurulmaz. İlk kaynak/JSON/Verilog/miter/SBY karmaları ve native SBY src kopyaları korunur; değişim ERROR üretir. UNKNOWN/TIMEOUT/ERROR ayrıdır; replay'siz FAIL kabul edilmez. best/comparison_key null, optimization_success false kalır.

## Sleep/gate bağı ve açık öncüller

CG-B sonucu gerçek core paket/sleep/generic-gate dosyalarının SHA'larına bağlanır; CG-B native girdileri yeniden denetlenir. Bu kaynak kimliği bağıdır. CG-B dış busy/wake girdilerinin sabit-faz değişim kısıtları, çekirdek içindeki sinyaller için ispatlanmış çevre koşulu sayılamaz. Controller debug ungated, diğer geri beslemeler gated duruma bağlıdır ve parent kenarında değişebilir. İç sinyali sabitlemek veya derived clock'u yok saymak kabul edilmez.

Bu nedenle `sleep_source_binding.assumption_closure=NOT_PROVEN`, CG-C=PARTIAL ve core_equivalence=NOT_RUN kalır. Yerel decoder eşitliği bütün core çıkışlarının olay eşdeğerliğini, ortak başlangıç/reset ilişkisini veya kapatılmış compositional öncülleri tek başına sağlamaz. Yeni araştırma algoritması veya compositional yöntem seçilmedi.

## Akış ve değişen dosyalar

```bash
bash scripts/run_cv32e40p_integration.sh
bash scripts/run_checks.sh
```

Bağımsız komut taze decoder ve sleep pilotlarını çalıştırır. `--decoder-result <results.json> --sleep-result <results.json>` açık native bağımlılıkları kullanır; bunun yeni bağımlılık koşusu olmadığı kayıtta görünür. Tam kontrol kendi decoder/sleep sonuçlarını CG-C'ye geçirir. Araç eksikliği başarı sayılmaz.

Yeni [manifest](../configs/cv32e40p_core_integration.json), [pilot](../scripts/run_cv32e40p_integration.py), [platform sözleşmesi](../scripts/cv32e40p_integration_profile.py), [genel envanter](../rtl_engine/clock_inventory.py), [24 yeni kontrol](../tests/test_cv32e40p_integration.py) ve [shell girişi](../scripts/run_cv32e40p_integration.sh) eklendi. [Tam kontrol](../scripts/run_checks.sh) genişletildi. Genel evaluate/verify-sequential kabulü, lint politikası, measurement v6/backend v2/post-map v1, SQLite şeması, Liberty/SDC ve mapping tarifleri değişmedi.

Testler gerçek kaynaklarla yanlış saat/reset/phase, desteklenmeyen state/bellek, eksik port, X/scope/eksik girdi, gerçek timeout/araç yokluğu ve native proof src değişimini sınar. Çekirdek lint tanıları korunur; PASS_WITH_WARNINGS temiz lint değildir. CG-C yeni core sentez alanı/gecikme/güç sonucu üretmez; decoder bağımlılığının generic sentezi ve blok PPA'sı kendi kapsamındadır.

## Geliştirme kayıtları

[İlk native pilot](../artifacts/platforms/cv32e40p_integration/development/20261031T160531Z_fd913f2b/results.json), son native-src ledger genişlemesinden öncedir; güncel sürümle yapılmış sayılmaz. İlk probe'da frontend'in bağlanmamış output'ları görüldü; yalnız output için açık kayıt eklendi, eksik input reddi korundu. Sabit alias'larını her bit için tekrar sıralamanın kaynak maliyeti, sabitleri sabit olarak tutup sinyal çözümünü önbelleğe alarak giderildi. Probe'lar native proof sayılmaz.

[Hedefli test logu](../artifacts/platforms/cv32e40p_integration/development/targeted.log): 24 passed in 84.26s; bağımlılıklar fixture'da taze çalıştı. [Tam kontrol logu](../artifacts/platforms/cv32e40p_integration/development/full_validation.log). Tamamlanmış güncel koşunun kesin sonuçları aşağıda kaydedilir.

## Sonraki kabul kapısı

CG-C içinde, gerçek ungated/gated consumer/reset ilişkisi ve bütün core çıkışlarını kapsayan olay ispatının bütçesi/sözleşmesi sınanmalıdır. Compositional yaklaşım seçilecekse varsayımlar, başlangıç ilişkisi ve feedback kapanışı tek tek native kanıtla gösterilmelidir. Bunlar tamamlanmadan CG-C PASS olmaz. CG-D dış root-clock duruşu ve CG-E gerçek ICG/generated-clock STA ayrıca açıktır. SCI-E algoritması seçilmedi; LLM/UI/RAG veya multicore uygulaması başlatılmadı.

## Güncel tamamlanmış koşu — 31 Ekim 2026

**288 test geçti; failures/errors/skipped=0.** Önceki 264 + 24 yeni kontrol. Genel durum PASS_WITH_WARNINGS; CG-C kabul kapısı PARTIAL kalır.

[Pytest](../artifacts/validation/20261031T160959Z_3/pytest.log) / [JUnit](../artifacts/validation/20261031T160959Z_3/pytest.xml) / [tam özet](../artifacts/validation/20261031T160959Z_3/summary.json) / [regresyon/hash denetimi](../artifacts/validation/20261031T160959Z_3/core_integration_regression_verification.json). Pytest: 288 passed in 289.45s (0:04:49).

[CG-C native sonuç ve SQLite kaydı](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/results.json). Deney kimliği `20261031T161735Z_ff71cb19`; doğrulanan ilk kaynak/proof/replay girdisi 288 SHA. Kaynak kilidinin 341 dosyası ve 922 tarihsel sonuç/upstream dosyası değişmedi.

| Kontrol | Native formal | Süre s | Max komut RSS KiB | Log |
|---|---|---:|---:|---|
| candidate | PASS | 0.366976 | 28700 | [SBY](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/proofs/candidate/proof.log) |
| negative | FAIL | 0.414816 | 28548 | [SBY](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/proofs/negative/proof.log) |

Negatif vektör instr_i=`0x8fff5bff`. Özgün RTL çıktıları `{'reference': {'illegal_instr_o': 0, 'instr_o': 2415877119, 'is_compressed_o': 0}, 'candidate': {'illegal_instr_o': 0, 'instr_o': 2415877119, 'is_compressed_o': 1}}`; fark `['is_compressed_o']`. [Replay kanıtı](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/proofs/negative/replay/counterexample.json).

[İlk native envanter](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/contexts/reference/processed_inventory.json) / [normalleştirilmiş envanter](../artifacts/platforms/cv32e40p_integration/20261031T161735Z_ff71cb19/contexts/reference/normalized_inventory.json). Diğer iki snapshot aynı state/domain sayısını verdi.

Dört PPA ve üç decoder ayarı yeniden çalıştı; yedi gerçek SQLite compare kabul edildi, seçilen alan/arrival farkları sıfır. Bütün referans ve pozitif aday teknoloji metrikleri önceki v6 koşuyla eşit; 14 mapped/binding PASS yeniden alındı. Yeni kazanç iddiası yok. Core generic sayımı 24795/24938 ve 236 lint tanısı korundu.

| Deney | Alan ref / aday µm² | Arrival ref / aday ns | Gerçek Yosys mapping raporu |
|---|---:|---:|---|
| alu4_ppa_validation | 86.450 / 80.066 | 0.615191 / 0.634165 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161534Z_9cbbc3be/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161534Z_9cbbc3be/results.json) |
| mux8_ppa_validation | 15.694 / 15.694 | 0.334096 / 0.334096 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161538Z_9a48e0e0/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161538Z_9a48e0e0/results.json) |
| sequential_counter_ppa_validation | 30.324 / 36.974 | 0.344221 / 0.314022 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161541Z_22b179ce/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161541Z_22b179ce/results.json) |
| cv32e40p_popcnt_ppa_validation | 157.206 / 157.206 | 1.071197 / 1.071197 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161546Z_1294ff0e/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161546Z_1294ff0e/results.json) |
| cv32e40p_compressed_decoder_rv32imc | 258.020 / 258.020 | 0.636938 / 0.669009 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161643Z_8db0213e/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161643Z_8db0213e/results.json) |
| cv32e40p_compressed_decoder_rv32imfc | 249.774 / 253.232 | 0.719303 / 0.669309 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161650Z_73aecc64/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161650Z_73aecc64/results.json) |
| cv32e40p_compressed_decoder_zfinx | 258.020 / 258.020 | 0.636938 / 0.669009 | [Yosys/ABC](../artifacts/experiments/runs/20261031T161657Z_46d5618a/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T161657Z_46d5618a/results.json) |

Alan Nangate45 typical 1.1 V/25 °C standard-cell toplamı; arrival SDC input-delay dahil parazitiksiz post-synthesis max data arrival. CG-C state sayısı, fiziksel çip alanı, critical-path span ve güç birbirinin yerine kullanılmaz. Bu yeni core/gated-clock PPA ölçümü değildir.

CG-C gözlenen duvar süresi 8.917930 s. Kendi native komutları 18, izlenenler 10; izlenen child user/system CPU 3.600/0.630 s, en yüksek komut RSS 168652 KiB. CPU/RSS Git, Python ve ayrı dependency koşularını kapsamaz; RSS toplanmaz. Başarısız/timeout kontrol maliyetleri testlerin native kayıtlarında saklanır.

Python 3.12.3 / pytest 8.4.2; aynı yerel Yosys 0.70+219, Slang plugin SHA, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1 kullanıldı. Önceki Verilator/Icarus/EQY/ABC/OpenSTA araçları değişmedi. Araç yolları/sürümleri ve gerçek komutlar native sonuç/command.json dosyalarındadır; araç/model indirme veya sistem kurulumu yapılmadı.

Birincil kaynaklar: [kilitli core RTL](../third_party/cv32e40p/rtl/cv32e40p_core.sv), [controller ungated debug kaydı](../third_party/cv32e40p/rtl/cv32e40p_controller.sv), [sleep RTL](../third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv), [IF-stage decoder bağlantısı](../third_party/cv32e40p/rtl/cv32e40p_if_stage.sv) ve [sleep sözleşmesi](../third_party/cv32e40p/docs/source/sleep.rst). Replay aynı frontend/Yosys zincirini kullanır; bağımsız araç qualification veya IEEE dört-değerli/timing eşitliği iddia edilmez.

Bu rapor ilk CG-C envanter/decoder koşusunu korur. Ardından [bütün-top olay fizibilitesi](CORE_EVENT_VALIDATION.md) gerçek physical-output miter ve özgün kaynak replay ile denendi; sınırlı base case geçerken tümevarım TIMEOUT kaldı. İlk kaydın core_equivalence=NOT_RUN değeri yeni deneyi temsil edecek şekilde değiştirilmedi. CG-C PARTIAL kalır.
