# F4 — sıralı proof sözleşmesi ve çok çevrimli RTL tekrarı

Tarih: 27 Ekim 2026. **F4-A tek-saat/senkron-reset alt kapsamı gerçek araçlarla doğrulandı.** Tam kontrolde 131 test geçti; hata/atlama yok. CV32E40P pilotunun mevcut 236 lint uyarısı nedeniyle toplu sonuç `PASS_WITH_WARNINGS` olarak kaldı. F4-A, çekirdek proof'u veya F4'ün bütün gerçek IP gereksinimlerinin tamamlandığı anlamına gelmez.

Bu belge F4-A koşusunun tarihsel kapsam/kanıt kaydıdır. Sonraki [F4-B geliştirmesi](ASYNCHRONOUS_VALIDATION.md) ayrı sürümlü zaman modeliyle asenkron sayaç ve gerçek OBI blok kontrolünü ekledi; güncel tam test sayısı 151'dir. Aşağıdaki senkron sürüm 1 sınırları korunur.

## Çalıştırma ve veri akışı

```bash
bash scripts/run_engine.sh verify-sequential configs/sequential_counter_validation.json
# Bütün testler, kombinasyonel deneyler, sıralı deney ve CV32E40P pilotu
bash scripts/run_checks.sh
```

Giriş [sequential_counter_validation.json](../configs/sequential_counter_validation.json). Yeni komut, genel `evaluate` komutunun kombinasyonel korumasını kaldırmaz. Akış: açık sözleşme → kaynak snapshot'ları → araç/lint → RTL saat/durum modeli kontrolü → resetten çıkış için cover → SBY/Bitwuzla `prove` → FAIL durumunda özgün RTL'de Icarus replay → SQLite/rapor. Sıralı akış optimizasyon seçimi veya PPA sentezi yapmaz.

| Dosya | Eklenen sorumluluk |
|---|---|
| [sequential_contract.py](../rtl_engine/sequential_contract.py) | Sözleşme, arayüz ve izin verilen durum/saat modelini doğrulama |
| [sequential_runner.py](../rtl_engine/sequential_runner.py) | Miter/cover/prove üretimi, araç çağrıları, özgün RTL tekrarı ve kayıt |
| [sequential_results.py](../rtl_engine/sequential_results.py) | SBY kanıt sınıflandırması ve tam birincil girişli VCD okuma |
| [test_sequential_validation.py](../tests/test_sequential_validation.py) | 27 yeni test; gerçek PASS/FAIL/UNKNOWN, RTL tekrar ve olumsuz kontroller |

CLI ve tam kontrol betiği genişletildi. [Üç RTL kontrolü](../benchmarks/sequential_counter/) yeni dosyalardır; mevcut referanslar ve CV32E40P upstream kaynakları değiştirilmedi.

## Uygulanan sözleşme

| Alan | Bu deneydeki açık koşul |
|---|---|
| Saat | `clk_i`, tek ortak yükselen kenar; saat veri olarak kullanılmaz |
| Reset | `rst_ni`, senkron ve aktif 0; ilk iki örnekleme çevriminde etkin |
| Sonraki resetler | Kısıtsız ikili giriş; tekrar reset mümkündür |
| İlk DUT durumu | Keyfî; sıfır varsayılmaz veya zorlanmaz |
| Karşılaştırma | `count_o`, aynı çevrim; ilk iki reset kenarından sonra, yükselen kenardan hemen önce |
| Çevre | `enable_i` her çevrimde kısıtsız 0/1; sabit veri girdisi yok; fairness yok |
| Parametre | `WIDTH=4` |
| Proof | SBY `mode prove`, `smtbmc bitwuzla`, tümevarım derinliği 12, çağrı başına 60 saniye |
| Reachability | Başlangıç resetinden sonra resetin kalktığı karşılaştırma noktasına erişim; ayrı bounded cover |

Sözleşme hiçbir alanı gizli bir varsayılanla doldurmaz. Senkron aktif 0/1 reset tanımlanabilir; veri girdilerine yalnız açık, genişliği doğrulanmış sabitler konabilir. İfade/shell/serbest SVA çalıştırma arayüzü eklenmedi. Her kayıt sözleşmeyi, parametreleri, kaynak karmalarını ve `proof_context_sha256` değerini taşır. Örnekte bütün gözlenebilir çıkış olan `count_o` karşılaştırılır; başka manifestte seçilmeyen çıkışlar için PASS kapsamı genişletilemez.

Asenkron reset, türetilmiş/birden çok/negatif kenarlı saat, clock-gating veya saatin veri olarak kullanımı bu akışta reddedilir. Bellek, latch, blackbox, başlangıç değeri atanmış DUT durumu ve DUT içindeki formel/nondeterministik hücreler de bu ilk modele dahil değildir. Model denetimi gerçek Yosys hücre ve bağlantıları üzerinde yapılır; yalnız manifest beyanına güvenilmez. İlk ön yüz Yosys'tir; genel Slang/SystemVerilog veya bütün sıralı RTL desteği iddia edilmez.

SBY reseti kendiliğinden özel kabul etmez. Başlangıç reset dizisi üretilen harness içinde açık `assume` ifadeleridir; sonraki reset kısıtsızdır. Tek-saat modelinin sınırları resmî belgeler esas alınarak belirlendi. [YosysHQ başlangıç/saat açıklaması](https://yosyshq.readthedocs.io/projects/ap011/en/latest/unexpected.html).

## Gerçek sonuçlar ve kanıtlar

Deney: `20261027T120144Z_2a298589`. [Rapor](../artifacts/experiments/runs/20261027T120144Z_2a298589/REPORT.md), [tam sonuç](../artifacts/experiments/runs/20261027T120144Z_2a298589/results.json), [tam kontrol özeti](../artifacts/validation/20261027T120123Z_2/summary.json), [131 testin logu](../artifacts/validation/20261027T120123Z_2/pytest.log), [JUnit](../artifacts/validation/20261027T120123Z_2/pytest.xml).

| Kontrol | Gerçek sonuç | Dayanak |
|---|---|---|
| Kompleman durum kodlaması kullanan alternatif | PASS | Reset sonrası cover PASS; base case ve temporal induction başarılı |
| Üçüncü etkin sayımı kaybeden kontrol | FAIL | Reset başlangıcından erişilen base-case ihlali, VCD ve özgün RTL tekrarı |
| Gizli durumun yalnız üst bitini gözleyen ayrı kontrol | UNKNOWN | Base case başarılı; derinlik 4'te tümevarım tamamlanamadı |
| Desteklenmeyen asenkron/türetilmiş saat/saat-veri örnekleri | ERROR | Gerçek RTL analizinde reddedildi; formal başlatılmadı |
| Eksik araç | ERROR | İspat/tekrar SKIPPED; başarı üretilmedi |
| Sıralı sentez/PPA/aday seçimi | NOT_RUN | `best=null`, bütün adaylar `eligible=false` |

Pozitif kontrol için [SBY logu](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/complemented_state/prove.log), [base case](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/complemented_state/prove/engine_0/logfile_basecase.txt), [tümevarım](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/complemented_state/prove/engine_0/logfile_induction.txt), [üretilen harness](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/complemented_state/miter.sv), [SBY tarifi](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/complemented_state/prove.sby).

`depth=12`, PASS'in yalnız 12 çevrim geçerli olduğu anlamına gelmez: burada başlangıç kontrolü ve tümevarım birlikte tamamlandı; sonuç tanımlı sözleşmedeki safety özelliği için sınırsız zamana uzanır. Bounded BMC başarısı böyle raporlanmaz. Liveness/fairness veya ISA doğruluğu kanıtlanmadı. [SBY modlarının resmî tanımı](https://yosyshq.readthedocs.io/projects/sby/en/latest/reference.html).

## Çok çevrimli karşı örnek ve özgün RTL tekrarı

Hatalı kontrolün [SBY FAIL logu](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/incorrect_hold/prove.log), [VCD](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/incorrect_hold/prove/engine_0/trace.vcd), [karşı örnek JSON](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/incorrect_hold/counterexample.json), [referans replay](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/incorrect_hold/replay_reference.log), [aday replay](../artifacts/experiments/runs/20261027T120144Z_2a298589/trials/incorrect_hold/replay_candidate.log).

| Sıfır tabanlı adım | rst_ni | enable_i | Referans, kenardan önce | Hatalı kontrol, kenardan önce |
|---|---:|---:|---:|---:|
| 0 | 0 | 0 | X, karşılaştırma kapalı | X, karşılaştırma kapalı |
| 1 | 0 | 0 | 0, karşılaştırma kapalı | 0, karşılaştırma kapalı |
| 2 | 1 | 1 | 0 | 0 |
| 3 | 1 | 1 | 1 | 1 |
| 4 | 1 | 1 | 2 | 2 |
| 5 | 0 | 0 | **3** | **2** |
| 6 | 0 | 0 | 0 | 0 |

Adım 4'ün yükselen kenarında referans 3'e ilerlerken aday 2'de kalır. Adım 5'te reset yeniden etkin olsa da senkron olduğundan, kenar öncesi çıkışlar henüz sıfırlanmamıştır. Fark bu örneklemede görülür; sonraki kenar ikisini sıfırlar. Clocked assert monitorü nedeniyle SBY ihlali adım 6'da bildirir; bu, DUT'a bir çevrim tolerans verildiği anlamına gelmez.

VCD'den bütün veri/reset girdilerinin tam dizisi çıkarılır; eksik/X girdiler tahminle doldurulmaz. Icarus, iki özgün RTL snapshot'ını aynı testbench ile ayrı ayrı derleyip çalıştırır. Lowered formal netlist tekrar girdisi değildir; iç register değerleri zorlanmaz. İlk resetten sonraki her seçili çıkış hem VCD hem iki simülasyonla karşılaştırılır. Başlangıç X'leri saklanır; reset sonrası bilinmeyen değerler FAIL kanıtı sayılmaz. Her araç çağrısı `.command.json` ile kaydedilir.

## UNKNOWN ve hata ayrımı

[Gerçek UNKNOWN kontrolü](../artifacts/validation/20261027T120123Z_2/workspace/test_actual_induction_only_fai0/runs/20261027T120136Z_f5a84754/results.json) başlangıç testini geçti; `trace_induct.vcd` üretmesine rağmen tümevarım tamamlanamadı ve SBY çıkış kodu 4 oldu. Aday `UNKNOWN`, kontrolün genel kabulü `ERROR` olarak kaldı. İndüksiyon izi erişilebilir bir başlangıçtan gelmek zorunda değildir; sırf bir VCD veya FAIL yazısı bulundu diye eşdeğersizlik iddia edilmez.

PASS için başarılı `prove` tamamlanması ile base case/tümevarım kanıtları ve ayrıca cover gerekir. FAIL için erişilebilir base-case ihlali, ona ait VCD ve başarılı özgün RTL tekrarı gerekir. Süre aşımı TIMEOUT, araç/analiz bozukluğu ERROR, eksik ispat UNKNOWN'dır. Beklenen sonucun değiştirilmesi gerçek formal durumu değiştirmez. Durum sınıflandırması ve clock/reset riskleri için [resmî SBY açıklaması](https://yosyshq.readthedocs.io/projects/ap011/en/latest/unexpected.html) kullanıldı.

## Sürümler, kayıtlar ve sonraki kapı

Yosys `0.70+219`/`5053d0e26`, Verilator `5.053 devel`, SBY `v0.70-9-g79fc9ed`, Bitwuzla `0.9.1`, Icarus/vvp `14.0 devel` (`s20260301-670-g2b8d42dc0-dirty`), mevcut OSS CAD Suite `2026-10-25` kullanıldı. Yeni paket veya sistem değişikliği yapılmadı. Ham sürümler deneyin `tools/` logları ve `results.json` içindedir.

Yeni sıralı giriş şeması kendi `kind=sequential_equivalence` ayrımıyla sürüm 1'dir; sonuç kaydı şema 3'tür. Kombinasyonel giriş v1/v2 ve sonuç v2 değişmedi. SQLite tabloları/göçü değiştirilmedi; eski kayıtlar yeniden yazılmadı. Sıralı koşunun ölçüm karşılaştırma anahtarı yoktur; `compare` ile generic PPA deneyi gibi karşılaştırılamaz.

Sonraki **F4-B** işi: CV32E40P'nin gerçek asenkron reset ve uygun blok çevre/saat sözleşmesini açık biçimde modellemek, onu bilinen pozitif/negatif ve RTL replay kontrolleriyle doğrulamak; ardından sabit gerçek IP hedefine geçmek. Mevcut CV32E40P clock-gating modeli bu yeni akıştan geçirilmedi. Çoklu saat, çevrim hizası değişimi, bellek, protokol/refinement/liveness ve tam çekirdek/cluster proof ayrı işlerdir. Karşılaştırılabilir teknoloji alan/zamanlama akışı da açık kalır; algoritma, LLM, HKL/RAG veya frontend geliştirmesi başlatılmadı.
