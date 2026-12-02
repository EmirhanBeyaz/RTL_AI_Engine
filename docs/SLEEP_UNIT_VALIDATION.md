# CG-B sleep unit + clock-gate: gerçek doğrulama ve PPA regresyonu

31 Ekim 2026. **264 test geçti; hata/error/skip yok.** Önceki 237 test ve 27 yeni kontrol birlikte çalıştı. Tam akış, kaynak bağlı lint tanıları nedeniyle **PASS_WITH_WARNINGS**; temiz lint değildir. CG-B yalnız izole COREV_CLUSTER=0 sleep/gate bileşimidir, tam core/ISA veya teknoloji PPA kabulü değildir.

Kanıtlar: [pytest logu](../artifacts/validation/20261031T153831Z_3/pytest.log), [JUnit](../artifacts/validation/20261031T153831Z_3/pytest.xml), [tam özet](../artifacts/validation/20261031T153831Z_3/summary.json), [karşılaştırma/hash kontrolü](../artifacts/validation/20261031T153831Z_3/sleep_regression_verification.json). Pytest: `264 passed in 207.29s (0:03:27)`.

## 1. Ne uygulandı?

Upstream v1.8.3 paket+sleep unit+simülasyon gate referansı, aynı orijinal paket/sleep unit ve mevcut yerel generic gate ile karşılaştırıldı. Referans ve generic dosyalar değiştirilmedi; üç negatif kontrol ayrı dosyalardadır. Source-lock commit `360d272898d81806be3377193870dbf83a3ea79f`; 341 dosya, Git/tag/tree/origin ve gerçek SHA'lar önce/sonra doğrulandı. Taze CG-A bağımlılığı ve generic gate dosya bağı da saklandı.

[Kaynak kilitli pilot](../artifacts/platforms/cv32e40p_sleep/20261031T154226Z_540ab8f3/results.json); [mevcut SQLite model deneyi](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/results.json); [aday raporu](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/REPORT.md). Aynı paket, sleep ve generic gate SHA'ları taze core pilotu ile decoder'ın iki core snapshot'ında da eşleşir. Bu dosya kimliği, blok instance'ının tam çekirdekte ispatlandığı anlamına gelmez.

## 2. Zaman, reset ve çevre sözleşmesi

Parent clock düzenli `0011`; dış veri/reset/scan/wake/busy değişimleri yalnız sabit faz 1/3'te, kenarlarda sabittir. Reset aktif düşük/asenkron; ilk iki parent çevrimi (8 mikro-adım) aktif, daha sonra tekrar assertion serbest ve release yalnız düşük faz 1'dedir. DUT FF/latch başlangıcı keyfî kalır; state veya eksik iz bitleri sıfırla doldurulmaz. Karşılaştırma ilk reset penceresinden sonra her settled mikro-adımdadır; bütün üç çıkış kapsanır.

COREV_CLUSTER=0 sabittir. Kullanılmayan dört cluster girişi (`pulp_clock_en_i`, `p_elw_start_i`, `p_elw_finish_i`, `debug_p_elw_no_sleep_i`) açıkça 0'a bağlıdır. İşlevsel fetch, dört busy, wake ve scan portları bu faz koşulları içinde serbesttir. Parent clock durmaz; fairness/liveness veya tam WFI/controller/IRQ/protokol doğrulaması yoktur. Upstream CV32E40P_ASSERT_ON SVA'ları controller hiyerarşisine başvurduğundan burada etkin değildir; yerel sözleşme ayrı harness'tedir.

Native modelde iki ungated async FF biti ve bir transparent-low gate latch'i vardır. Cluster=0'da kullanılmayan p_elw_busy_q alt mantığı ön yüz/temizleme sırasında düşer. Slang'ın sabit async-load hücreleri `opt_dff` ile `$adff` biçimine normalleştirilir; `async2sync` kullanılmaz. FF root/reset kutupları, latch fazı, state boyutu ve portlar denetlenir; derived-clock FF, memory, DUT init ve başka formal hücre reddedilir.

## 3. İspat sınırındaki önemli ayrımlar

CG-A enable girişine uygulanan faz varsayımı, sleep unit içindeki clock_en'e taşınmaz. Clock_en ungated FF'lerden parent kenarında değişebilir. Burada upstream sleep+upstream gate ile orijinal sleep+generic gate doğrudan birlikte ispatlanır; CG-A bir compositional varsayım-kapanışı teoremi olarak kullanılmaz. İç enable veya busy state'e varsayım konmaz.

Reset sleep FF'lerini parent/gated kenarı olmadan temizler. Gate latch'i resetlenmediği için başlamış yüksek gated pulse reset sırasında tamamlanabilir; anında gated=0 iddiası yapılmaz. Scan override açıkken core_sleep_o=1 ve gated clock=1 birlikte mümkündür. Cover ve özgün RTL replay bu iki gerçek davranışı da gösterir. Downstream işlemci FF'leri bu izole DUT içinde bulunmaz; onların reset/clock bağlantıları CG-C işidir.

## 4. Native safety ve gerçek negatifler

Her pozitif PASS base case+tümevarım ve gerekli cover/replay ile verildi. Her gerçek FAIL erişilebilir base-case VCD ve özgün çok dosyalı RTL'nin Icarus replay farkıyla teyit edildi. Referansın lokal safety özellikleri de kontrol edilir; hiçbir model beyanı proof yerine geçmez.

| Aday | Cover | Formal | Proof wall s | Proof max RSS KiB | Kanıt |
|---|---|---|---:|---:|---|
| generic_gate | PASS, 15/15 | PASS | 0.865463 | 22172 | [SBY](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/generic_gate/prove.log) / 14 cover replay PASS |
| synchronous_reset | PASS, 15/15 | FAIL | 0.514946 | 21684 | [SBY](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/synchronous_reset/prove.log) / [özgün RTL replay](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/synchronous_reset/counterexample.json) |
| nonsticky_fetch | PASS, 15/15 | FAIL | 0.564940 | 21940 | [SBY](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/nonsticky_fetch/prove.log) / [özgün RTL replay](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/nonsticky_fetch/counterexample.json) |
| wake_requires_busy | PASS, 15/15 | FAIL | 0.464921 | 22164 | [SBY](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/wake_requires_busy/prove.log) / [özgün RTL replay](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/wake_requires_busy/counterexample.json) |


| Hatalı kontrol | İlk gerçek fark | Faz / root kenarı | RTL çıkışları |
|---|---|---|---|
| synchronous_reset | step 11 | 3 / yok | `{'reference': {'clk_gated_o': 1, 'core_sleep_o': 0, 'fetch_enable_o': 0}, 'candidate': {'clk_gated_o': 1, 'core_sleep_o': 1, 'fetch_enable_o': 1}}` |
| nonsticky_fetch | step 14 | 2 / var | `{'reference': {'clk_gated_o': 1, 'core_sleep_o': 1, 'fetch_enable_o': 1}, 'candidate': {'clk_gated_o': 1, 'core_sleep_o': 0, 'fetch_enable_o': 0}}` |
| wake_requires_busy | step 10 | 2 / var | `{'reference': {'clk_gated_o': 1, 'core_sleep_o': 0, 'fetch_enable_o': 1}, 'candidate': {'clk_gated_o': 1, 'core_sleep_o': 1, 'fetch_enable_o': 1}}` |


Negatifler sırasıyla asenkron reset duyarlılığını kaldırır, fetch'in sticky özelliğini kaldırır ve wake OR busy ifadesini AND yapar. Bunlar kasıtlı doğrulama kontrolleridir; upstream hatası veya seçilmiş optimizasyon adayı değildir. Kontrol kabulü PASS olsa da negatiflerin gerçek formal sonucu FAIL olarak kalır; best/comparison_key null ve optimization_success false'tur.

## 5. İki çevrim durmuş saatte özel reset karşı örneği

Ana karşılaştırma tüm adımlarda/tüm çıkışlarda aynen korunur. Buna ek olarak senkron-reset bozulması için, en az 8 mikro-adım durmuş gated çıkış ve önceki sleep/fetch durumu altında faz 3 reset assertion hedefi ayrı bir native proof'ta sınanır. Ek hedef yalnız bu hata kontrolünün belirli ortamda gerçek karşı örneğini doğrular; ana equivalence PASS için koşulları daraltmaz. Kontratı ve native input karmaları sonuçta ayrı taşınır.

Ek hedef proof **FAIL**, özgün kaynak replay **PASS**: step 19, faz 3, root kenarı yok; `{'reference': {'clk_gated_o': 0, 'core_sleep_o': 0, 'fetch_enable_o': 0}, 'candidate': {'clk_gated_o': 0, 'core_sleep_o': 0, 'fetch_enable_o': 1}}`. İki gated çıkış da 0 kalırken referans fetch_enable_o temizlenir, senkron-reset adayında 1 kalır. [native proof](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/synchronous_reset/reset_stopped_diagnostic/prove.log) / [replay](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/synchronous_reset/reset_stopped_diagnostic/replay/counterexample.json).

## 6. Erişim kapsamı ve özgün kaynak replay

`post_reset_observation`, `async_reassert_high`, `startup_wait`, `sticky_fetch`, `active_clock`, `stopped_two_cycles`, `wake_while_stopped`, `resume_after_stop`, `scan_override_sleep`, `reset_while_stopped`, `reset_during_high_pulse`, `busy_if`, `busy_ctrl`, `busy_lsu`, `busy_apu`.

15 named cover, 14 ayrı native VCD izinde karşılandı; tek iz birden fazla cover taşıyabilir. Pozitif bütün 14 iz orijinal paket+sleep+gate kaynaklarında replay PASS verdi. Birimlerin busy girişleri, startup/sticky fetch, uyku ve en az iki çevrim saat duruşu, wake/resume, scan override, durmuş saatte reset ve süren yüksek pulse sırasında reset kapsanır. Bu sonlu erişim kanıtları liveness veya ISA/WFI ispatı değildir. [Cover logu](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/generic_gate/cover.log) / [ilk replay](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/trials/generic_gate/cover_replay_0/replay.json).

## 7. Lint, format ve hata kontrolleri

Verilator ham tanıları saklanır: her modelde 155 UNUSEDPARAM ve 5 UNUSEDSIGNAL; upstream simülasyon gate'inde ek bir COMBDLY. Beş unused sinyal dört cluster portu ve p_elw_busy_q'dur. Bu üç tanı türünün istisnaları CG-B pilotunda trial/dosya/SHA/max_count/gerekçe ile bağlıdır; genel kombinasyonel UNUSEDPARAM politikası değişmedi. Mevcut lint sınıflandırıcısının DECLFILENAME ayrımı korunur; yeni pilot bu kuralı genişletmez. Bunun dışındaki uyarılar ve araç hataları kabul edilmez. PASS_WITH_WARNINGS temiz lint değildir. Verilator burada lint, Icarus özgün event replay aracıdır.

İlk pilot, cover replay alt dizini ve ham manifest SHA/resolved config fingerprint ayrımındaki kayıt hatalarıyla ERROR olarak korunmuştur; RTL ispatı bu sırada PASS olsa da genel kabul verilmedi. Kayıt yolu ve kimlik kontrolleri düzeltildi. İlk hedefli testte X mutasyonu aynı adlı iç wake sinyaline yazılmıştı; top-level VCD scope'u seçilerek test düzeltildi. İlk 25 PASS/1 FAIL logu ile sonraki 27 PASS kaydı silinmedi; bu teknik test hatası işlevsel RTL başarısı diye sayılmadı.

[İlk pilot](../artifacts/platforms/cv32e40p_sleep/development/first_pilot.log) / [ilk hedefli test](../artifacts/platforms/cv32e40p_sleep/development/targeted_tests.log) / [27 hedefli kontrol](../artifacts/platforms/cv32e40p_sleep/development/targeted_tests_2.log).

Regresyonlar eksik/unknown gerçek giriş, scope/reset/zaman/parametre sınırları, yanlış latch/derived FF clock/init, stale source lock ve sınırsız lint kabulünü reddeder. Eksik gerçek araç ERROR, gerçek 0.001 s bütçe TIMEOUT kalır. Native proof PASS sonrası SBY src değişimi ve replay binary'sinin execution sonrası byte değişimi artifact/replay ERROR üretir. Kaynak/proof/replay ilk SHA'ları sona kadar korunur; eksik girdiler doldurulmaz. Basit bounded başarı veya induction-only başarısızlık gerçek PASS/FAIL'e çevrilmez.

## 8. PPA ve gerçek CV32E40P regresyonu

[Dört teknoloji deneyi](../artifacts/ppa/20261031T154245Z_52b674c5/results.json) ve [üç decoder ayarı](../artifacts/platforms/cv32e40p_decoder/20261031T154355Z_a95aadb4/results.json) yeniden çalıştı. Yedi konfigürasyonda 14 RTL→mapped/binding PASS ve gerçek alan/STA elde edildi. Önceki 237 testlik v6 koşularla gerçek SQLite compare yapıldı; yedi çift karşılaştırılabilir, seçilen alan/arrival farkı sıfır. Ayrıca her referans ve pozitif adayın bütün teknoloji metrikleri önceki kayıtla eşit. Bu yeni PPA kazancı değil regresyon kanıtıdır; v5 geçmişi yeni proof almış sayılmadı.

| Deney | Alan ref / aday µm² | Arrival ref / aday ns | Seçim | Taze sonuç |
|---|---:|---:|---|---|
| alu4_ppa_validation | 86.450 / 80.066 | 0.615191 / 0.634165 | shared_arithmetic | [JSON](../artifacts/experiments/runs/20261031T154246Z_bc6192a3/results.json) |
| mux8_ppa_validation | 15.694 / 15.694 | 0.334096 / 0.334096 | reference | [JSON](../artifacts/experiments/runs/20261031T154250Z_7730057a/results.json) |
| sequential_counter_ppa_validation | 30.324 / 36.974 | 0.344221 / 0.314022 | reference | [JSON](../artifacts/experiments/runs/20261031T154253Z_03ac5155/results.json) |
| cv32e40p_popcnt_ppa_validation | 157.206 / 157.206 | 1.071197 / 1.071197 | reference | [JSON](../artifacts/experiments/runs/20261031T154258Z_7059ed7f/results.json) |
| cv32e40p_compressed_decoder_rv32imc | 258.020 / 258.020 | 0.636938 / 0.669009 | reference | [JSON](../artifacts/experiments/runs/20261031T154356Z_5e14f7c9/results.json) |
| cv32e40p_compressed_decoder_rv32imfc | 249.774 / 253.232 | 0.719303 / 0.669309 | reference | [JSON](../artifacts/experiments/runs/20261031T154404Z_56351153/results.json) |
| cv32e40p_compressed_decoder_zfinx | 258.020 / 258.020 | 0.636938 / 0.669009 | reference | [JSON](../artifacts/experiments/runs/20261031T154411Z_81682fa9/results.json) |


Nangate45 typical 1.1 V/25 °C, Liberty/SDC/mapping/araç/amaç bağlamları korundu. Alan standard-cell toplamı; arrival SDC input delay dahil post-synthesis max data arrival'dır. Generic hücre, critical-path span, fiziksel çip alanı ve güç birbirinin yerine kullanılmaz. Parazitik/post-route/sign-off veya güç ölçülmedi; CG-B'ye gated-clock STA eklenmedi. Decoder core snapshot'larında 24795/24938 generic hücre ve 236 lint tanısı korundu; üç blok ayarı tam core/ISA/PPA kabulü değildir. Tarihsel 891 sonuç/upstream dosyası SHA kontrolünde değişmedi.

## 9. Kaynak maliyeti ve sürümler

Sleep model deneyi rapor başlangıcından itibaren 13.106123 s gözlendi. 98 komutun 86'sı kaynak izlenen, 12'si izlenmeyen komuttur. İzlenen native çocuk süreçlerde user CPU 10.170 s, system CPU 2.120 s; en yüksek gözlenen komut RSS 29476 KiB. RSS max alınır, toplanmaz. Snapshot/Python ve izlenmeyen lint/version CPU/RAM toplamı iddia edilmez. CG-A bağımlılığının ayrı koşu maliyeti ve başarısız denemeler kendi kayıtlarında tutulur.

Aynı yerel Python 3.12.3 / pytest 8.4.2; Yosys 0.70+219, Slang plugin SHA, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Verilator 5.053 devel ve Icarus/vvp 14 devel kullanıldı. PPA'da aynı ABC 1.01, EQY v0.70-1-gfb8b211 ve OpenSTA 3.1.0 vardır. Yeni araç/model indirme veya sistem kurulumu yapılmadı. [Slang probe](../artifacts/experiments/runs/20261031T154231Z_0a2dd8c6/tools/slang.log) ve [kurulu opt_dff yardımı](../artifacts/platforms/cv32e40p_sleep/development/opt_dff_help.log).

## 10. Değişen akış ve yeniden çalıştırma

Yeni cv32e40p_sleep_profile/run_cv32e40p_sleep adaptörleri, iki manifest ve üç ayrı negatif RTL kontrolü eklendi. Ortak sequential runner'a yalnız açık adaptör kancaları, named cover/native input binding ve isteğe bağlı pozitif cover replay/input capture ekleri yapıldı; varsayılan F4 ve post-map çağrıları sınırlarını korur. Mevcut SourceSet, EDARunner, sınıflandırma, replay ve ExperimentStore kullanılır. Sonuç kind=gated_control_event_equivalence/v1; input F4-B v2 ve pilot/adapter v1'dir. SQLite şeması ve ölçümlü v6 değiştirilmedi.

İncelenecek uygulama dosyaları: [platform adaptörü](../scripts/cv32e40p_sleep_profile.py), [pilot](../scripts/run_cv32e40p_sleep.py), [tek komut girişi](../scripts/run_cv32e40p_sleep.sh), [model manifesti](../configs/cv32e40p_sleep_event_validation.json), [pilot manifesti](../configs/cv32e40p_sleep_pilot.json), [ortak sıralı runner](../rtl_engine/sequential_runner.py), [27 yeni test](../tests/test_cv32e40p_sleep.py) ve [tam kontrol](../scripts/run_checks.sh). Üç negatif kaynak: [senkron reset](../platforms/cv32e40p/variants/sleep_synchronous_reset.sv), [sticky olmayan fetch](../platforms/cv32e40p/variants/sleep_nonsticky_fetch.sv), [wake AND busy](../platforms/cv32e40p/variants/sleep_wake_requires_busy.sv). Kapsam, mimari, kullanım, araştırma sözleşmesi ve sonuç belgeleri bu kanıtlarla güncellendi.

```bash
bash scripts/run_cv32e40p_sleep.sh
bash scripts/run_checks.sh
```

İki komut gerçek çalıştırıldı; tam kontrol artık CG-B'yi de içerir. Model manifesti tek başına genel verify-sequential'de latch desteği açmaz; özel platform entrypoint'i gerekir. [Tam kontrol logu](../artifacts/platforms/cv32e40p_sleep/development/full_validation.log).

## 11. Tamamlanmayan işler

CG-C: gerçek core gated/ungated saat ve reset tüketicileri, instance/parametre/kaynak bağları ve seçilmiş blok entegrasyon proof fizibilitesi. Controller sticky debug kaydı gibi ungated tüketiciler göz ardı edilmez. Tam core/compositional yöntem henüz seçilmedi. CG-D dış root-clock duruşu, CG-E gerçek teknoloji ICG modeli/generated-clock STA, tam çekirdek/ISA/protokol/workload ve multicore açık kalır. CG-B blok PASS'i bunlara yükseltilmez.

SCI-E hedefi ve algoritmanın seçilmediği kararı korunur. Bu iş bilinen formal yöntemlerle doğrulama altyapısıdır; H1/H2/H3, optimizasyon algoritması veya bilimsel üstünlük seçimi değildir. LLM/arayüz/RAG veya multicore uygulaması başlatılmadı.

Birincil yerel kaynaklar: [sleep RTL](../third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv), [sleep belgesi](../third_party/cv32e40p/docs/source/sleep.rst), [upstream gate](../third_party/cv32e40p/bhv/cv32e40p_sim_clock_gate.sv), [generic gate](../platforms/cv32e40p/cv32e40p_clock_gate.sv), [sözleşme](CORE_INTEGRATION_PROOF_CONTRACT.md).

Bu rapordaki 264 testlik CG-B koşusundan sonra [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) ve 288 testlik tam kontrol tamamlandı. CG-B dosyalarının core kaynaklarıyla eşleşmesi, dış busy/wake faz varsayımlarının çekirdek içinde kapanışı olarak kabul edilmedi; CG-C PARTIAL kalır.
