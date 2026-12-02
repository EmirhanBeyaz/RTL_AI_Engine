# F4-B — asenkron reset ve gerçek CV32E40P blok doğrulaması

Tarih: 27 Ekim 2026. **Açık zaman ızgarası altında asenkron reset ve izole gerçek IP blok kontrolü tamamlandı.** Tam akışta 151 test geçti; hata/atlama yok. F3 çekirdek pilotunun 236 lint uyarısı sürüyor; toplu durum `PASS_WITH_WARNINGS`. Tam çekirdek/clock-gating/protokol/ISA/PPA doğrulaması yapılmadı.

## Çalıştırma ve kaynak güvenilirliği

```bash
# Küçük asenkron pozitif/negatif kontrol
bash scripts/run_engine.sh verify-sequential configs/asynchronous_counter_validation.json
# Gerçek IP: önce/sonra kaynak kilidi + blok ispatı ve özgün RTL replay
bash scripts/run_cv32e40p_sequential.sh
# Bütün testler ve gerçek deneyler
bash scripts/run_checks.sh
```

[Platform betiği](../scripts/run_cv32e40p_sequential.py), resmî `cv32e40p_v1.8.3`/`360d272898d81806be3377193870dbf83a3ea79f` checkout'unun HEAD/etiket/tree/origin, temiz ağaç, dosya listesi ve 341 dosyasının SHA-256 değerini ispat öncesi/sonrası doğrular. Referansın kilitli depo içinde ve doğru karmada olduğunu ayrıca denetler. Genel `verify-sequential` komutunda `revision` hâlâ beyan etiketidir; gerçek IP kaynak kilidi için platform komutu kullanılır.

[Kaynak kilidi](../configs/cv32e40p_source.lock.json), [platform sonuç kaydı](../artifacts/platforms/cv32e40p_sequential/20261027T123254Z_c5550065/results.json). Upstream dosyalar/lisanslar değiştirilmedi; yerel kontrol varyantları [platform dizininde](../platforms/cv32e40p/variants/) saklandı.

## Açık zaman modeli

F4-A'nın senkron giriş sürümü 1 ve sonuç sürümü 3 korunur. Asenkron giriş **sürüm 2**, sonuç **sürüm 4** kullanır. [Örnek sözleşme](../configs/asynchronous_counter_validation.json) ve [gerçek IP sözleşmesi](../configs/cv32e40p_obi_sequential_validation.json), zaman koşullarını zorunlu `proof_context.timing` alanında kaydeder.

| Faz | Yerel clk | Veri/reset değişimi |
|---|---:|---|
| 0 | 0; önceki yüksek fazdan düşüş | Veri/reset sabit |
| 1 | 0; sabit düşük | Veri değişebilir; reset etkinleştirilebilir veya bırakılabilir |
| 2 | 1; yükselen kenar | Veri/reset sabit |
| 3 | 1; sabit yüksek | Veri değişebilir; reset etkinleştirilebilir, bırakılamaz |

Bir saat çevrimi dört global adımdır; ilk iki tam çevrim/sekiz adım reset etkindir. Sonrasında reset bu faz kuralları dahilinde serbesttir. Başlangıç DUT durumu keyfîdir. Çıkışlar ilk reset dizisinden sonra **her global adımda, giriş/saat değişimi yerleştikten sonra** karşılaştırılır; yalnız yükselen kenarlar karşılaştırılmaz. Veri ortamına ek sabit veya protokol/fairness varsayımı konmadı. Sıfır çevrim hizası korunur.

SBY `multiclock on` ve `clk2fflogic` ile `$dff`/`$adff` olayları modellenir; `async2sync` kullanılmaz. Seçenek adı çoklu saat olsa da motor bu aşamada tek fiziksel DUT saatini kabul eder; global adım yardımcı modeldir. Clock-gating, latch, bellek ve başka DUT saatleri hâlâ reddedilir. Gerçek `$adff` reset kaynağı/kutbu sözleşmeyle karşılaştırılır. Negatif kontrolde `$dff` kullanımına izin verilerek asenkron duyarlılığın kaybı araç tarafından gerçek işlevsel fark olarak sınanır.

`clk2fflogic` reset bırakılmasının saat kenarıyla çakışmasına ilişkin özel bir örnekleme semantiği taşır. Reset bırakılmasını sabit düşük faza almak ve veriyi kenarlarda sabit tutmak, özgün RTL replay ile ortak, açık bir olay modeli sağlar. [Resmî pass açıklaması](https://yosyshq.readthedocs.io/projects/yosys/en/v0.50/cmd/clk2fflogic.html). Bu sonuç sabit ızgara dışındaki keyfî fazları, kısa reset darbelerini, recovery/removal sürelerini veya metastabiliteyi kapsamaz. İspat bu koşullara bağlıdır.

## Gerçek IP hedefi ve kontrol kapsamı

Hedef [cv32e40p_obi_interface.sv](../third_party/cv32e40p/rtl/cv32e40p_obi_interface.sv), `TRANS_STABLE=0`. [Prefetch buffer kaynak instantiation'ı](../third_party/cv32e40p/rtl/cv32e40p_prefetch_buffer.sv) komut getirme yolunda bu değeri açıkça kullanır; çekirdekteki yol `cv32e40p_top/core_i/if_stage_i/prefetch_buffer_i/instruction_obi_i` olarak önceki elaborasyon kayıtlarında görülür. LSU tarafının `TRANS_STABLE=1` yolu bu sıralı deney değildir.

Analizde 76 asenkron resetli durum biti, 12 giriş portu ve toplam 111 bit taşıyan 10 çıkış portu bulundu. **Bütün 10 çıkış** karşılaştırıldı: transaction ready, response valid/data/error ve OBI request/address/write/byte-enable/write-data/atop. Durum biti sayısı alan/PPA metriği değildir.

İlk kontrol FSM istek koşulunu eşdeğer Boolean ifadeyle yazar. Negatif kontrol, register bloğundan `negedge rst_n` duyarlılığını kaldırır. Bunlar doğrulama kontrolleridir; özgün optimizasyon algoritması veya PPA iyileştirmesi değildir. Yerel saat serbestçe ve düzenli çalışır varsayılmıştır; çekirdek içindeki gated clock davranışı taşınmadı. Referansa eşdeğerlik, OBI specification/fairness/liveness veya çekirdek entegrasyonu ispatı değildir.

## Gerçek sonuçlar ve önemli loglar

| Deney | Eşdeğer kontrol | Reset duyarlılığı kaldırılan kontrol | Özgün RTL replay |
|---|---|---|---|
| Asenkron sayaç | PASS | FAIL, saat kenarı dışında | PASS |
| Gerçek CV32E40P OBI, TRANS_STABLE=0 | PASS | FAIL, saat kenarı dışında | PASS |

Pozitifler SBY/Bitwuzla `prove` modunda **base case ve temporal induction** ile doğrulandı. `depth=32` global adım tümevarım bütçesidir; PASS, tanımlı zaman modelinde sınırsız adımlı safety sonucu verir. Her adayda iki ayrı cover tamamlandı: resetten çıkış ve çalışmaya başlandıktan sonra saat sabit yüksekken resetin yeniden etkinleşmesi. Cover bir kapsam yüzdesi veya liveness ispatı değildir.

- Sayaç deneyi `20261027T123243Z_88bbb015`: [sonuç](../artifacts/experiments/runs/20261027T123243Z_88bbb015/results.json), [karşı örnek](../artifacts/experiments/runs/20261027T123243Z_88bbb015/trials/synchronous_reset/counterexample.json).
- Gerçek IP deneyi `20261027T123254Z_673e982c`: [rapor](../artifacts/experiments/runs/20261027T123254Z_673e982c/REPORT.md), [tam sonuç](../artifacts/experiments/runs/20261027T123254Z_673e982c/results.json).
- Pozitif OBI: [PASS logu](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/prove.log), [base case](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/prove/engine_0/logfile_basecase.txt), [tümevarım](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/prove/engine_0/logfile_induction.txt), [iki cover](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/cover.log).
- Negatif OBI: [FAIL logu](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/synchronous_reset_control/prove.log), [VCD](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/synchronous_reset_control/prove/engine_0/trace.vcd), [RTL karşı örnek JSON](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/synchronous_reset_control/counterexample.json), [referans replay](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/synchronous_reset_control/replay_reference.log), [aday replay](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/synchronous_reset_control/replay_candidate.log).
- Gerçek araç tarifi: [harness](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/miter.sv), [SBY konfigürasyonu](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/prove.sby), [clk2fflogic hazırlığı](../artifacts/experiments/runs/20261027T123254Z_673e982c/trials/boolean_control/prove/model/design_prep.ys).

OBI karşı örneğinin özeti; değerler ilgili adımda olaylar yerleştikten sonradır:

| Global adım / faz | clk | rst_n | trans_ready_o referans / aday | obi_atop_o referans / aday |
|---|---:|---:|---|---|
| 9 / 1 | 0 | 1 | 1 / 1 | 0 / 0 |
| 10 / 2 | 1 | 1 | 0 / 0 | 0 / 0 |
| 11 / 3 | **1** | **0** | **1 / 0** | **1 / 0** |

Adım 11'de saat kenarı yoktur. Reset referans FSM'i hemen TRANSPARENT durumuna döndürür; senkronlaştırılmış hatalı kontrol REGISTERED durumunda kalır. Aynı anda `trans_atop_i=1` olur; referans bu girdiyi geçirirken aday eski 0 değerini tutar. Bütün girdiler/çıkışlar JSON'dadır; tablo yalnız farkı açıklayan kısmı gösterir.

Replay, VCD'deki **saat dahil bütün birincil girişleri** kullanır. Saat dalga şekli, kenardaki veri/reset sabitliği, reset bırakma fazı ve başlangıç dizisi ayrıca denetlenir. Özgün iki RTL snapshot'ı Icarus ile ayrı derlenir; iç durum zorlanmaz, lowered formal netlist tekrar girdisi değildir. Reset sonrası her gözlenen çıkış VCD ve iki RTL çalıştırmasıyla karşılaştırılır. Eksik/bilinmeyen giriş veya yanlış zaman dizisi FAIL kanıtına dönüştürülmez. F4-A'nın UNKNOWN/FAIL/TIMEOUT/ERROR politikası korunur.

## Testler, dosyalar ve sonraki iş

[Tam akış özeti](../artifacts/validation/20261027T123214Z_2/summary.json), [151 test logu](../artifacts/validation/20261027T123214Z_2/pytest.log), [JUnit](../artifacts/validation/20261027T123214Z_2/pytest.xml). Yeni 20 test; sayaç/gerçek IP PASS-FAIL-replay, iki cover, async2sync kullanılmaması, saat/veri/reset iz ihlalleri, eksik zaman sözleşmesi, asenkron durum içermeyen referans ve eski kaynak kilidinin reddini kapsar. Önceki 131 test de aynı koşuda geçti; gerçek UNKNOWN regresyonu korunur.

[asynchronous_timing.py](../rtl_engine/asynchronous_timing.py) eklendi; sequential contract/runner/results, CLI'nin mevcut komutu ve tam kontrol akışı genişletildi. [Platform betiği](../scripts/run_cv32e40p_sequential.py), iki yeni manifest, sayaç/varyant dosyaları ve [testler](../tests/test_asynchronous_validation.py) eklendi. Sıralı akışta hâlâ PPA/aday seçimi yoktur: `best=null`, karşılaştırma anahtarı yok, `eligible=false`. Eski JSON/SQLite sonuçları yeniden yazılmadı.

Yosys `0.70+219`/`5053d0e26`, SBY `v0.70-9-g79fc9ed`, Bitwuzla `0.9.1`, Verilator `5.053 devel`, Icarus/vvp `14.0 devel` aynı kurulu OSS CAD Suite'ten kullanıldı; yeni araç/sistem kurulumu yapılmadı. Ham sürümler ve her çağrının komut/süre/dönüş kodu deney kayıtlarındadır. Referans OBI lint'i uyarısızdır; varyantlarda izin verilen DECLFILENAME tanısı korunur. Tam çekirdeğin F3 lint uyarıları çözülmüş sayılmaz.

Bu F4-B tesliminin sonraki önceliği sabit teknoloji/kısıtlarla alan/zamanlama tabanıydı. Daha sonraki [teknoloji ölçümü](PPA_VALIDATION.md) küçük kombinasyonel/senkron bloklarda uygulandı; bu belgedeki asenkron OBI deneyine STA eklenmedi. Çekirdek/instance entegrasyonu, clock-gating/duran saat, ızgara dışı reset davranışı, diğer parametreler ve sistem/protokol doğrulaması açık kalır. Sekiz haftalık kapsam ve SCI-E özgün algoritma hedefi değişmedi; algoritma henüz seçilmedi, LLM/HKL/RAG/frontend geliştirmesi başlatılmadı.
