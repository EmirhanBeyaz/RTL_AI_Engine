# CG-A clock-gate doğrulaması ve PPA regresyon sonuçları

31 Ekim 2026. **237 test geçti; hata/atlama yok.** Önceki 209 test korundu, 28 yeni CG-A kontrolü eklendi. Native PPA ve gerçek CV32E40P pilotları da tam akışta yeniden çalıştırıldı. Genel sonuç **PASS_WITH_WARNINGS**; temiz lint değildir. Bu iş bir model/proof kalite kapısıdır; yeni optimizasyon algoritması veya yeni PPA kazancı üretmedi.

Bu CG-A koşusundan sonra [CG-B izole sleep/gate doğrulaması](SLEEP_UNIT_VALIDATION.md) tamamlandı; o aşamadaki tam kontrol 264 testti. Ardından [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) ve 288 testlik tam kontrol tamamlandı. Aşağıdaki 237 testlik native kayıtlar tarihsel olarak korunur.

Tam kontrol: [pytest logu](../artifacts/validation/20261031T133940Z_3/pytest.log), [JUnit](../artifacts/validation/20261031T133940Z_3/pytest.xml), [toplu özet](../artifacts/validation/20261031T133940Z_3/summary.json), [hash/karşılaştırma kontrolü](../artifacts/validation/20261031T133940Z_3/cga_regression_verification.json). Pytest süresi: `237 passed in 183.70s (0:03:03)`.

## 1. Kapsam ve karar

CG-A, sabit CV32E40P v1.8.3 upstream simülasyon modeli ile çekirdek pilotunun kullandığı yerel generic modeli karşılaştırır. Upstream commit `360d272898d81806be3377193870dbf83a3ea79f`; bütün 341 dosya Git/tag/tree/origin/dosya karmalarıyla önce/sonra doğrulandı. Hiçbir upstream dosya ve mevcut generic model değiştirilmedi.

Kaynak kilitli [pilot kaydı](../artifacts/platforms/cv32e40p_clock_gate/20261031T134306Z_382fc290/results.json); mevcut SQLite'a yazılan [model deneyi](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/results.json) ve [aday özeti](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/REPORT.md). Model SHA `0dee3e2193d91c589f8f01270e58b58dc5eaa758819a929fbe1dafde10753879`, yeni core pilotu ve decoder'ın iki gerçek core snapshot'ındaki generic model SHA'larıyla da eşleşti. Bu dosya bağı çekirdek eşdeğerlik ispatı değildir.

## 2. Açık dijital olay sözleşmesi

- Giriş/sonuç iç sürümü 1, kind `clock_gate_event_equivalence`; ölçümlü sonuç v6 değişmedi.
- Parent clock düzenli `0,0,1,1`; enable/scan yalnız sabit düşük/yüksek fazlarda (1/3) değişebilir, kenarlarda (0/2) sabittir. Enable/scan sabitlenmez.
- DUT latch başlangıcı keyfîdir, reset portu yoktur. İlk düşük gözlemden sonra faz 1 itibarıyla bütün settled saat çıkışı örnekleri karşılaştırılır. İç state veya eksik giriş sıfırla doldurulmaz.
- Çıkış düşük fazda sıfır olmalı; yüksek fazda önceki düşük fazın enable OR scan değerini tutmalı ve yüksek faz giriş değişimleriyle oynamamalıdır. Referans bu özelliklere de karşı kontrol edilir.
- SBY/Bitwuzla base case+tümevarım; `multiclock on`/`clk2fflogic`. `async2sync`, gated enable sabitleme veya derived clock'u yok sayma yoktur. Fairness yoktur; düzenli parent bu alt kapsamın zaman varsayımıdır.
- Pozitif sekiz cover izi ve negatiflerin erişilebilir karşı örnek izleri özgün upstream nonblocking ve yerel blocking RTL kaynaklarıyla Icarus'ta olaylar yerleştikten sonra karşılaştırılır. Simülasyon burada ispatın kapsamını genişletmez.
- Continuous-time glitch/pulse width, metastabilite, IEEE dört değerli/timing eşitliği veya bağımsız araç qualification iddiası yoktur. Yosys frontend ve event lowering ortak güven sınırıdır.

## 3. Gerçek formal sonuçlar

| Aday | Cover | Formal | Proof wall s | Proof max RSS KiB | Native log / replay |
|---|---|---|---:|---:|---|
| generic_model | PASS, 8/8 | PASS | 0.364512 | 20688 | [SBY](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/generic_model/prove.log) / 8 özgün kaynak cover replay PASS |
| unlatched_enable | PASS, 8/8 | FAIL | 0.264441 | 20952 | [SBY](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/unlatched_enable/prove.log) / [gerçek karşı örnek replay](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/unlatched_enable/counterexample/results.json) |
| scan_override_missing | PASS, 8/8 | FAIL | 0.264546 | 20580 | [SBY](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/scan_override_missing/prove.log) / [gerçek karşı örnek replay](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/scan_override_missing/counterexample/results.json) |
| transparent_high_latch | PASS, 8/8 | FAIL | 0.264405 | 21016 | [SBY](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/transparent_high_latch/prove.log) / [gerçek karşı örnek replay](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/transparent_high_latch/counterexample/results.json) |

Pozitif PASS, base case ve tümevarım tamamlandığı için verildi. Negatiflerin FAIL olması yalnız erişilebilir base-case VCD ve özgün kaynak replay farkıyla kabul edildi; beklentinin karşılanması optimizasyon başarısı değildir.

| Hatalı kontrol | İlk gerçek fark | Parent kenarı | Girişler / RTL çıkışları |
|---|---|---|---|
| unlatched_enable | step 3, faz 3 | yok | `{'cg_clock': 1, 'cg_enable': 0, 'cg_scan': 0}` → `{'reference': 1, 'candidate': 0}` |
| scan_override_missing | step 2, faz 2 | var | `{'cg_clock': 1, 'cg_enable': 1, 'cg_scan': 0}` → `{'reference': 1, 'candidate': 0}` |
| transparent_high_latch | step 3, faz 3 | yok | `{'cg_clock': 1, 'cg_enable': 0, 'cg_scan': 0}` → `{'reference': 1, 'candidate': 0}` |

`unlatched_enable` yüksek fazda giriş değişimini çıkışa kaçırır. `scan_override_missing` OR yerine AND kullandığı için enable ve scan bağımsız açamaz; solver bu koşuda functional-enable tarafındaki farkı seçti. `transparent_high_latch` yanlış seviyede saydamdır. Bunlar kasıtlı kontrol varyantlarıdır, upstream/sentezleyici hatası veya aday optimizasyon değildir.

## 4. Sekiz erişim kontrolü ve replay

`functional_enable`, `scan_override`, `disabled`, `high_enable_change`, `high_scan_change`, `low_data_change`, `stopped_two_cycles`, `restart_after_stop`.

Pozitif modelde sekiz cover'ın tamamı erişildi ve sekiz trace'in tamamı özgün kaynaklarda replay PASS verdi. [Cover logu](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/generic_model/cover.log), [ilk replay](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/generic_model/cover_replay_0/results.json). Cover'lar iki çevrim boyunca durmuş gated çıkışı ve sonra yeniden açılmayı da içerir; safety yanında erişim kanıtıdır, liveness/fairness ispatı değildir.

## 5. Lint sorunu ve kapsamlı olmayan kabul

İlk kalıcı koşu, upstream nonblocking latch için Verilator COMBDLY tanısında ERROR olarak durdu; kayıt silinmedi. Kaynak davranışı değiştirilmedi ve tanı bastırılmadı. Yeni akışın `reference_lint_acceptance` v1 alanı yalnız exact logical file + SHA + tek COMBDLY + gerekçe kabul eder. Genel kombinasyonel UNUSEDPARAM politikası ve varsayılan lint katılığı değişmedi. Verilator bu deneyde lint aracıdır; olay replay'i Icarus ile yapılır.

[İlk gerçek ret](../artifacts/experiments/runs/20261031T133444Z_72aa6d49/trials/reference/lint.log); [güncel ham tanılar](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/trials/reference/lint.log). Reference `PASS_WITH_WARNINGS/lint_clean=false`; DECLFILENAME legacy kuralı ve bir COMBDLY görünür kalır. Stale SHA, farklı tanı, fazla adet veya kaynak değişimi kabul edilmez. ASIC mapping/teknoloji hücresi uygunluğu bu kabulle verilmez.

## 6. Hata, timeout ve kanıt bütünlüğü

Yeni testler eksik/unknown giriş, eksik örnek, yanlış genişlik/faz/clock/ready ve kenarda enable değişimini reddeder; FF/başlangıç init/geniş port kapsam dışıdır. Eksik gerçek araç ERROR, gerçek 0.001 s süreç bütçesi TIMEOUT kalır. Native proof PASS sonrası model dosyasına newline ekleyen kontrol, davranış aynı olsa da artifact_binding ERROR verir. COMBDLY kabulü kaldırılınca referans lint ERROR; stale upstream lock model deneyini başlatmaz. Bunlar başarılı optimizasyon sayılmaz.

Snapshot, hazırlanan model, miter/SBY, native SBY src kopyaları ve replay girdi/çalıştırılabilirleri ilk SHA'lara bağlanır; finish'te yeniden denetlenir. Kaynak ve proof input değişimi başarı sayılmaz. Mevcut SQLite'da aynı begin/finish/trial kaydı kullanılır; comparison_key null, best null, optimization_success false; sentez ve measurement NOT_RUN. Gerçek durumlar model deneyi JSON'unda ayrı tutulur.

## 7. Taze teknoloji alan/STA regresyonu

[Dört PPA deneyi](../artifacts/ppa/20261031T134311Z_7c313616/results.json) ve [üç decoder ayarı](../artifacts/platforms/cv32e40p_decoder/20261031T134421Z_02fd290a/results.json) bu tam akışta yeniden çalıştırıldı. Her referans/pozitif adayda source kabulü, RTL→mapped proof, ilk hash bağı ve STA gerçek araçlarla tamamlandı: **14 mapped PASS**. Yedi eski/yeni v6 koşu çifti gerçek `ExperimentStore.compare` ile karşılaştırılabilir bulundu; best alan/arrival farkları 0.0. Tarihsel v5 veya farklı konfigürasyonlar bu karşılaştırmaya eklenmedi.

| Tasarım | Alan ref / aday µm² | Arrival ref / aday ns | Teknoloji hücre ref / aday | Seçim | Taze sonuç |
|---|---:|---:|---:|---|---|
| alu4_ppa_validation | 86.450 / 80.066 | 0.615191 / 0.634165 | 79 / 75 | shared_arithmetic | [JSON](../artifacts/experiments/runs/20261031T134313Z_4a926814/results.json) |
| mux8_ppa_validation | 15.694 / 15.694 | 0.334096 / 0.334096 | 9 / 9 | reference | [JSON](../artifacts/experiments/runs/20261031T134317Z_8f6c2284/results.json) |
| sequential_counter_ppa_validation | 30.324 / 36.974 | 0.344221 / 0.314022 | 16 / 23 | reference | [JSON](../artifacts/experiments/runs/20261031T134320Z_f658479d/results.json) |
| cv32e40p_popcnt_ppa_validation | 157.206 / 157.206 | 1.071197 / 1.071197 | 134 / 134 | reference | [JSON](../artifacts/experiments/runs/20261031T134325Z_0cf2fd3b/results.json) |
| cv32e40p_compressed_decoder_rv32imc | 258.020 / 258.020 | 0.636938 / 0.669009 | 259 / 259 | reference | [JSON](../artifacts/experiments/runs/20261031T134422Z_f577015c/results.json) |
| cv32e40p_compressed_decoder_rv32imfc | 249.774 / 253.232 | 0.719303 / 0.669309 | 248 / 249 | reference | [JSON](../artifacts/experiments/runs/20261031T134430Z_f34158db/results.json) |
| cv32e40p_compressed_decoder_zfinx | 258.020 / 258.020 | 0.636938 / 0.669009 | 259 / 259 | reference | [JSON](../artifacts/experiments/runs/20261031T134437Z_30774ede/results.json) |

Aynı Nangate45 typical 1.1 V/25 °C, Liberty/SDC/araç/recipe/proof/amaç bağlamları korundu. Alan standard-cell toplamıdır; arrival SDC input delay dahil post-synthesis max data arrival'dır. Critical-path span, setup/hold ve bütün hücre türleri native JSON/stat/STA dosyalarında ayrıdır. Fiziksel çip alanı, parazitik/post-route/sign-off veya güç sonucu yoktur. ALU'nun önceki alan azalması/arrival artışı tekrarlandı; diğer kontrollerde referans seçimi korundu, ek kazanç iddiası yoktur.

CV32E40P decoder core snapshot'larında generic hücre 24795 → 24938 ve 236 lint tanısı değişmedi. Diğer 28 dosya, target proof/SHA ve instance/bağlantı kontrolleri tekrarlandı; bu bir optimizasyon veya tam çekirdek proof/PPA/ISA sonucu değildir. İzole decoder'ın kaynak bağlı 145 UNUSEDPARAM tanısı da görünür kalır.

## 8. Kaynak maliyeti ve sürümler

CG-A model deneyi toplam wall `4.831012 s`; 68 native komut, 57 kaynak izlenen / 11 izlenmeyen. İzlenen komutlarda user CPU `2.110 s`, system CPU `1.150 s`; en yüksek gözlenen komut RSS `21092 KiB`. Bu, native çocuk süreç hesabıdır; komut RSS'leri toplanmaz. Python driver ve lint/version için tam CPU/RAM toplamı iddia edilmez. İlk başarısız deneme ve timeout kontrolünün maliyetleri kendi loglarında korunur.

- yosys: `Yosys 0.70+219 (git sha1 5053d0e26, Release, Clang /usr/bin/clang++ 21.1.8)`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/yosys.log).
- verilator: `Verilator 5.053 devel rev v5.052-586-g1838b6ed0 (mod)`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/verilator.log).
- sby: `SBY v0.70-9-g79fc9ed`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/sby.log).
- bitwuzla: `0.9.1`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/bitwuzla.log).
- iverilog: `Icarus Verilog version 14.0 (devel) (s20260301-670-g2b8d42dc0-dirty)`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/iverilog.log).
- vvp: `Icarus Verilog runtime version 14.0 (devel) (s20260301-670-g2b8d42dc0-dirty)`; [ham sürüm kaydı](../artifacts/experiments/runs/20261031T134307Z_ed39ca78/tools/vvp.log).

PPA kayıtlarında aynı ABC 1.01, EQY v0.70-1-gfb8b211 ve OpenSTA 3.1.0 sürümleri vardır. Gerçek yerel ortam Python 3.12.3 / pytest 8.4.2'dir; kaynak/araç otomasyon karmaları kayıtlıdır. Yeni araç/model indirme veya sistem kurulumu yapılmadı.

## 9. Değişen kod ve çalıştırma

- Yeni `clock_gate_contract.py` ve `clock_gate_runner.py`; mevcut CLI'ya `verify-clock-gate` yolu.
- Yeni kaynak kilitli CV32E40P clock-gate pilotu ve manifest; ayrı dizinde üç hatalı kontrol RTL'i.
- Tam kontrol scriptine CG-A eklendi; yeni 28 native/guard testi. Mevcut testler kaldırılmadı.
- Ölçüm backend'i, Liberty/SDC, önceki manifestler, referans/generic RTL ve SQLite şeması değiştirilmedi.

```bash
bash scripts/run_cv32e40p_clock_gate.sh
bash scripts/run_engine.sh verify-clock-gate configs/cv32e40p_clock_gate_validation.json
bash scripts/run_checks.sh
```

Üç komut gerçek çalıştırıldı. [CLI logu](../artifacts/platforms/cv32e40p_clock_gate/development/cli_validation.log), [28 hedefli test](../artifacts/platforms/cv32e40p_clock_gate/development/targeted_tests.log), [tam kontrol logu](../artifacts/platforms/cv32e40p_clock_gate/development/full_validation.log). Genel model komutu source-lock adaptörünü kendi başına çağırmaz; kaynak kilitli IP kabulü için pilot komutu kullanılır.

## 10. Açık işler ve SCI-E sınırı

Bu CG-A koşusunda sonraki küçük iş, COREV_CLUSTER=0 sleep unit + gate CG-B sözleşmesiydi; ardından CG-B tamamlandı. İç clock-enable'a CG-A giriş varsayımı taşınmadı ve doğrudan bileşim proof'u yapıldı. CG-C envanter/decoder fizibilitesi ardından uygulandı; bütün-top olay proof bütçesi ardından denendi ve TIMEOUT kaldı. Güncel sonraki iş tümevarım/backend fizibilitesidir. Tam çekirdek/compositional yöntem, CG-D dış root-clock duruşu ve CG-E teknoloji ICG/generated-clock STA ayrı açık kapılardır.

Ölçüm altyapısının bugünkü blok kapsamı güvenilir biçimde tekrarlandı; gated-clock ve tam çekirdek PPA tamamlanmadı. Bu iş özgün araştırma algoritması, H1/H2/H3 seçimi, LLM/arayüz/RAG veya multicore geliştirmesi değildir. SCI-E hedefi ve literatür/matematiksel model/gerçek deney kapısı korunur.

Birincil araç belgeleri: [SBY multiclock seçenekleri](https://symbiyosys.readthedocs.io/en/latest/reference.html), [YosysHQ saat semantiği açıklaması](https://yosyshq.readthedocs.io/projects/ap011/en/latest/unexpected.html), [clk2fflogic v0.50 belgesi](https://yosyshq.readthedocs.io/projects/yosys/en/v0.50/cmd/clk2fflogic.html). İncelenen [kurulu Yosys 0.70 yardım çıktısı](../artifacts/platforms/cv32e40p_clock_gate/development/clk2fflogic_help.log) ve gerçek prep reçeteleri esas alındı; web belgesi farklı sürüm olarak işaretlidir.
