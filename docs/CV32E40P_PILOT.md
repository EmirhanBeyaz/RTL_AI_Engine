# CV32E40P — sabit kaynak ve gerçek EDA pilotu

Tarih: 26 Ekim 2026. **F3 ithalat/EDA tabanı tamamlandı; genel sonuç `PASS_WITH_WARNINGS`.** Bu, sınırlandırılmış araç uyumluluğu ve blok kontrolüdür. Çekirdek eşdeğerliği, ISA doğrulaması veya fiziksel PPA tamamlanmadı.

## Kaynak ve yeniden çalıştırma

Kaynak klasörü [third_party/cv32e40p](../third_party/cv32e40p/); resmî [depo](https://github.com/openhwfoundation/cv32e40p), etiket `cv32e40p_v1.8.3`, commit `360d272898d81806be3377193870dbf83a3ea79f`. [Kilitte](../configs/cv32e40p_source.lock.json) Git tree ve 341 takip edilen dosyanın SHA-256 değeri bulunur. Koşudan önce/sonra gerçek HEAD, etiket, tree, origin, temiz çalışma ağacı, dosya listesi ve bütün dosya karmaları doğrulandı. Upstream RTL değiştirilmedi.

```bash
# Yalnız sabit gerçek IP pilotu
bash scripts/run_cv32e40p_pilot.sh
# Bütün testler, üç küçük RTL deneyi ve CV32E40P pilotu
bash scripts/run_checks.sh
```

[Pilot betiği](../scripts/run_cv32e40p_pilot.py), [pilot konfigürasyonu](../configs/cv32e40p_pilot.json), [blok konfigürasyonu](../configs/cv32e40p_popcnt_validation.json). Pilot konfigürasyonu ayrı bir ithalat tarifidir; `rtl_engine evaluate` için yeni bir sıralı-devre manifesti değildir. Motorun kombinasyonel proof koruması değiştirilmedi.

## Bağımlılık ve teknoloji modeli

Üst modül `cv32e40p_top`; `FPU=0`, `ZFINX=0`, `COREV_PULP=0`, `COREV_CLUSTER=0`, `NUM_MHPMCOUNTERS=1`, iki FPU latency parametresi `0`. Assertions makrosu etkin değil. Resmî `cv32e40p_manifest.flist` sırasındaki 28 RTL kaynağı kullanıldı; testbench/tracer ve upstream simülasyon clock-gate dosyası sentez listesinden çıkarıldı. Yerel generic clock-gate modeliyle toplam 29 kaynak snapshot'a alındı. FPU kapalı bu hedefte haricî FPU bağımlılığı gerekmedi; FPU/PULP/cluster parametre matrisi test edilmedi.

Bu etiketin `Bender.yml` dosyası mevcut olmayan `rtl/cv32e40p_hwloop_controller.sv` ve `rtl/cv32e40p_fetch_fifo.sv` dosyalarına işaret ediyor. Bu nedenle Bender tabanlı otomatik çözüm çalıştırılmadı; doğrulanan resmî flist alt kümesi açık manifest olarak sabitlendi. Genel amaçlı IP dependency resolver henüz yok.

Resmî belgeler sağlanan clock-gate dosyasının yalnız simülasyon için olduğunu, ASIC/FPGA hedefi için teknoloji hücresi gerektiğini belirtir. [Entegrasyon belgesi](https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/latest/integration.html). Pilotun [ayrı modeli](../platforms/cv32e40p/cv32e40p_clock_gate.sv), düşük seviyede geçirgen latch ve AND davranışını generic karakterizasyon için temsil eder; teknoloji ICG hücresi değildir. Modelin çekirdekle eşdeğerliğine ilişkin ayrı bir sıralı proof yapılmadı. Hücre sayıları bu modeli içerir; saat ağacı, fiziksel alan, frekans, gecikme ve güç çıkarımı yapılamaz.

Lisanslar dosya düzeyinde korunmuştur; depo kökü SHL 0.51, top kaynağı farklı lisans başlığı taşır. [Dış kaynak açıklaması](../third_party/README.md).

## Gerçek araç sürümleri

OSS CAD Suite `2026-10-25`; Python `3.12.3`, pytest `8.4.2`.

| Araç | Gerçek sürüm |
|---|---|
| Yosys | `0.70+219`, git `5053d0e26` |
| Verilator | `5.053 devel`, `v5.052-586-g1838b6ed0 (mod)` |
| EQY | `v0.70-1-gfb8b211` |
| ABC | `1.01`, derleme `Oct 24 2026 05:00:00` |
| Slang plugin SHA-256 | `f694505fa76cdca574465c165f2fbf11887abed994c7231bd9dc1e3428e0a48f` |

Bu pilotun blok ispatı Yosys SAT stratejisini kullandı. SBY/Bitwuzla ayrı tam kontrol testinde çalıştı; çekirdekte sıralı proof yapmış sayılmaz. [Ham sürüm kayıtları](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/tool_versions.json).

## Tam kontrol ve çekirdek sonuçları

`bash scripts/run_checks.sh`: **104 test geçti**, sıfır hata/atlama. [Pytest logu](../artifacts/validation/20261026T160407Z_2/pytest.log), [JUnit](../artifacts/validation/20261026T160407Z_2/pytest.xml), [tam akış özeti](../artifacts/validation/20261026T160407Z_2/summary.json). Pytest başarısı lint uyarılarının çözüldüğü anlamına gelmez.

| Aşama | Sonuç | Kanıt |
|---|---|---|
| Kaynak/sürüm doğrulaması | PASS, 341 dosya | [Önce/sonra kayıtları ve sonuç](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/results.json) |
| Verilator lint | WARNINGS, çıkış kodu 0; 236 uyarı | [Tam log](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/core/lint.log) |
| Slang/Yosys elaborasyon | PASS; 24 alt instance, 25 uzmanlaşmış tanım, derinlik 4 | [Log](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/core/elaboration.log), [hiyerarşi](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/core/hierarchy.json) |
| Yosys/ABC generic sentez | PASS, 24.795 hücre | [Log](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/trials/core/synthesis/yosys.log), [istatistik](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/trials/core/synthesis/stat.json) |
| Tam çekirdek formel/ISA/workload/PPA | NOT_RUN | Blok ispatı veya sentez başarısıyla tamamlanmış kabul edilmedi |

Lint `-Wall -Wno-fatal` ile bütün tanıları kaydeder; warning türleri bastırılmaz. Dönüş kodu süreç başarısı, `WARNINGS` lint tanı durumudur. Mevcut genel EDARunner lint kabulü gevşetilmedi. Pilot komutunun sıfır çıkış kodu, tanımlı pilot adımlarının uyarılar kaydedilerek tamamlandığını gösterir. Eksik araç veya başarısız adım `ERROR` ve sıfırdan farklı çıkış kodu üretir.

| Lint türü | Sayı |
|---|---:|
| UNUSEDSIGNAL | 124 |
| UNUSEDPARAM | 29 |
| WIDTHTRUNC | 28 |
| WIDTHEXPAND | 26 |
| VARHIDDEN | 9 |
| CASEINCOMPLETE | 7 |
| GENUNNAMED | 5 |
| PINCONNECTEMPTY | 5 |
| UNOPTFLAT | 2 |
| DECLFILENAME | 1 |

Özellikle iki UNOPTFLAT, 54 genişlik ve yedi eksik case tanısı sonraki doğrulama için açık inceleme konularıdır; zararsız oldukları varsayılmadı. Yosys `check -assert` kontrollerinin geçmesi bu tanıları çözmez. Slang hiyerarşi koruma desteğinin deneysel niteliği de sürer.

Sentez tarifi, mevcut genel ölçüm tarifidir: `read_slang` ve sabit parametreler; `hierarchy -check`; `proc`; `flatten -noscopeinfo`; `opt`; `check -assert`; ara istatistik/RTLIL; `synth -top cv32e40p_top`; `check -assert`; final istatistik/netlist. [Gerçek komut dosyası](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/trials/core/synthesis/synthesis.ys), [ara istatistik](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/trials/core/synthesis/intermediate_stat.json), [netlist](../artifacts/platforms/cv32e40p/20261026T160422Z_a00b26a0/trials/core/synthesis/netlist.v). Her çağrının `.command.json` kaydı komut, sürücü, süre, limit ve dönüş kodunu tutar.

| Generic hücre türü | Sayı |
|---|---:|
| `$_ANDNOT_` | 729 |
| `$_AND_` | 5474 |
| `$_DFFE_PN0N_` | 4 |
| `$_DFFE_PN0P_` | 2014 |
| `$_DFFE_PN1P_` | 7 |
| `$_DFF_PN0_` | 110 |
| `$_DFF_PN1_` | 2 |
| `$_DLATCH_N_` | 1 |
| `$_MUX_` | 3732 |
| `$_NAND_` | 6810 |
| `$_NOR_` | 763 |
| `$_NOT_` | 413 |
| `$_ORNOT_` | 612 |
| `$_OR_` | 1516 |
| `$_XNOR_` | 787 |
| `$_XOR_` | 1821 |

## Seçilen gerçek alt modül ve EQY kanıtları

`cv32e40p_popcnt`: 32-bit girişte 1 sayan, 6-bit çıkışlı kombinasyonel modül. Elaborasyon yolu `cv32e40p_top/core_i/ex_stage_i/alu_i/popcnt_i`. Bu yolun bulunması her ISA/parametre koşulunda aktif kaldığı veya çekirdek entegrasyonunun ispatlandığı anlamına gelmez. Kontroller blok düzeyinde tüm tanımlı ikili girişler içindir.

| Kontrol | Gerçek formal sonuç | Generic sentez |
|---|---|---|
| Upstream referans | Başlangıç tasarımı | PASS, 141 hücre |
| Son toplayıcının operand sırasını değiştiren kontrol | PASS | PASS, 141 hücre |
| Sonuç LSB'sini tersleyen kasıtlı hatalı kontrol | FAIL, gerçek VCD + RTL replay | SKIPPED |

Bunlar doğrulama kontrolleridir; yeni optimizasyon algoritması veya PPA iyileştirmesi değildir. Eşit sayıda hücre nedeniyle referans korundu. Orijinalin lisans başlığı varyantlarda tutuldu.

Deney `20261026T160430Z_8626b215`: [rapor](../artifacts/experiments/runs/20261026T160430Z_8626b215/REPORT.md), [sonuç](../artifacts/experiments/runs/20261026T160430Z_8626b215/results.json), [EQY PASS logu](../artifacts/experiments/runs/20261026T160430Z_8626b215/trials/operand_order_control/equivalence.log), [EQY FAIL logu](../artifacts/experiments/runs/20261026T160430Z_8626b215/trials/incorrect_lsb_control/equivalence.log), [VCD](../artifacts/experiments/runs/20261026T160430Z_8626b215/trials/incorrect_lsb_control/eqy/strategies/cv32e40p_popcnt.result_o/simple/trace.vcd), [gerçek RTL replay sonucu](../artifacts/experiments/runs/20261026T160430Z_8626b215/trials/incorrect_lsb_control/counterexample.json), [referans istatistiği](../artifacts/experiments/runs/20261026T160430Z_8626b215/trials/reference/synthesis/stat.json).

Karşı örnek: `in_i=0`; referans `result_o=0`, hatalı kontrol `result_o=1`. İki gerçek snapshot Yosys eval ile yeniden çalıştırıldı ve fark doğrulandı.

## Tespit edilen sorunlar ve açık işler

İlk blok koşusunda ortak iç sinyal adları EQY cutpoint'leri oluşturdu; başarısız partition VCD'si bütün birincil girişleri taşımadı. [İlk sonuç](../artifacts/experiments/runs/20261026T160149Z_c914166a/results.json) ham partition FAIL'ini koruyup nihai durumu `UNKNOWN` tuttu; pilot `ERROR` oldu. Negatif fixture'ın iç adları ayrılarak tam giriş konisi ve tekrar edilebilir VCD elde edildi. Motorun UNKNOWN/FAIL politikası değiştirilmedi; genel cutpoint karşı örneklerini birincil girişlere taşıma yeteneği hâlâ yoktur. İlk loglar yeniden yazılmadı. [Geliştirme koşuları](../artifacts/platforms/cv32e40p/development/).

Yeni testler gerçek checkout/kilit, yanlış revision/karmalar, değiştirilmiş upstream dosyası, eksik checkout/EDA aracı ve lint süreç/tanı ayrımını denetler. Eski 94 test de aynı tam akışta geçti.

Sonraki kapı **F4**: küçük sıralı pozitif/negatif kontrollerde reset/başlangıç/çevre/çevrim sözleşmesi ve çok çevrimli karşı örnek tekrarı; ardından seçilen gerçek IP hedefine taşıma. Teknoloji hücresi/liberty/kısıtlarla karşılaştırılabilir alan/zamanlama akışı ayrıca kurulmalı. Tam çekirdek proof, entegrasyon regresyonu, CORE-V-VERIF/workload, diğer parametreler, multicore, LLM, özgün algoritma ve HKL/RAG bu görevde uygulanmadı. Sekiz haftalık kapsam ve SCI-E hedefi değişmedi.
