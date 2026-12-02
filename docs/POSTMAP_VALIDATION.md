# Gerçek RTL → mapped netlist doğrulama sonuçları

27 Ekim 2026. Ölçülen mapped Verilog, her referans/kanıtlanmış kaynak adayı için kendi RTL snapshot’ına karşı ayrı doğrulanıyor. **209 test geçti; hata ve atlama yok.** Önceki 196 teste 13 yeni regresyon eklendi. Genel akış, mevcut çekirdek ve paket lint tanıları nedeniyle `PASS_WITH_WARNINGS`; yeni post-map blok kontrolleri PASS.

Pytest: `209 passed in 171.99s (0:02:51)`. [log](../artifacts/validation/20261027T184444Z_3/pytest.log), [JUnit](../artifacts/validation/20261027T184444Z_3/pytest.xml), [tam akış özeti](../artifacts/validation/20261027T184444Z_3/summary.json).

## 1. Ne değişti ve ne kanıtlandı?

Akış: kaynak adayı RTL eşdeğerliği PASS → Yosys/ABC mapping → gerçek netlist.v/JSON/alan/port tutarlılığı → kullanılan hücrelerin işlevsel model kapsamı → kendi RTL’si ile mapped netlist proof’u → ilk mapping/proof hash bağı → OpenSTA → alan/timing hedefiyle seçim. Referans baseline da kendi RTL → netlist kapısından geçer.

Liberty aynıdır: Nangate45 typical 1.1 V/25 °C, SHA-256 `8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`. Mapping ve SDC ayarları değiştirilmedi; [güncel ölçüm sözleşmesi](PPA_MEASUREMENT_CONTRACT.md). Alan standard-cell toplamı, arrival SDC giriş gecikmesi dahil post-synthesis değerdir. Fiziksel çip alanı, parazitik, post-route/sign-off veya güç sonucu yoktur.

Kombinasyonelde stateless bütün-çıkış miter’i SBY/Bitwuzla `mode prove, depth 1` ile ispatlanır. State olmadığı için bütün ikili girişler üzerinde anlık eşitlik sınanır; bir çevrimlik sıralı test denmez. Senkron sayaçta mevcut iki başlangıç reset çevrimi, keyfî ilk DUT state’i, posedge/çevre sözleşmesi, cover ve base case+induction korunur. Post-map proof bütün çıkışları kapsar.

Yosys 0.70+219/5053d0e26, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, ABC 1.01, Verilator 5.053 devel, OpenSTA 3.1.0 kullanıldı; sıralı FAIL replay’i Icarus/vvp 14.0 devel ile çalışır. Aynı OSS CAD Suite 2026-10-25 ve yerel OpenSTA kullanıldı; yeni araç/sistem kurulumu yok. Her deneyin araç/komut kayıtları korunur.

Bu ayrı bir netlist doğrulama aşamasıdır; bütünüyle bağımsız araç qualification’ı değildir. RTL ön yüzü ve Liberty importer’ı Yosys ortak güven sınırıdır. İşlevsel modeller aynı Liberty’den üretilir; üretici karakterizasyonunu doğrulama veya IEEE dört değerli/timing simülasyon eşitliği iddiası yoktur.

## 2. Gerçek olumlu sonuçlar

Aşağıdaki yedi yapılandırmada **14 ayrı RTL → mapped netlist PASS** alındı. Kaynak adayının referansa önceki RTL proof’u bundan ayrı tutuldu. Decoder’ın iki core fizibilite koşusunda aynı FPU kapalı blok kontrolü ayrıca tekrarlandı; bunlar ayrı benchmark veya çekirdek proof’u sayılmaz.

| Deney / ayar | Şema | Ref / aday post-map | SBY proof wall time s ref / aday | Seçilen | Ham proof logları |
|---|---:|---|---:|---|---|
| alu4_ppa_validation | 6 | PASS / PASS | 0.264 / 0.264 | shared_arithmetic | [ref](../artifacts/experiments/runs/20261027T184759Z_4d300545/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184759Z_4d300545/trials/shared_arithmetic/technology/postmap/proof.log) |
| mux8_ppa_validation | 6 | PASS / PASS | 0.264 / 0.264 | reference | [ref](../artifacts/experiments/runs/20261027T184802Z_510bca29/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184802Z_510bca29/trials/bitmask/technology/postmap/proof.log) |
| sequential_counter_ppa_validation | 6 | PASS / PASS | 0.265 / 0.264 | reference | [ref](../artifacts/experiments/runs/20261027T184806Z_c60e0ef3/trials/reference/technology/postmap/prove.log) / [aday](../artifacts/experiments/runs/20261027T184806Z_c60e0ef3/trials/complemented_state/technology/postmap/prove.log) |
| cv32e40p_popcnt_ppa_validation | 6 | PASS / PASS | 20.660 / 31.132 | reference | [ref](../artifacts/experiments/runs/20261027T184810Z_15f4953a/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184810Z_15f4953a/trials/operand_order_control/technology/postmap/proof.log) |
| cv32e40p_compressed_decoder_rv32imc | 6 | PASS / PASS | 0.565 / 0.565 | reference | [ref](../artifacts/experiments/runs/20261027T184907Z_c35b18e1/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184907Z_c35b18e1/trials/boolean_control/technology/postmap/proof.log) |
| cv32e40p_compressed_decoder_rv32imfc | 6 | PASS / PASS | 0.565 / 0.565 | reference | [ref](../artifacts/experiments/runs/20261027T184915Z_735dee0b/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184915Z_735dee0b/trials/boolean_control/technology/postmap/proof.log) |
| cv32e40p_compressed_decoder_zfinx | 6 | PASS / PASS | 0.565 / 0.565 | reference | [ref](../artifacts/experiments/runs/20261027T184922Z_5d0ee64a/trials/reference/technology/postmap/proof.log) / [aday](../artifacts/experiments/runs/20261027T184922Z_5d0ee64a/trials/boolean_control/technology/postmap/proof.log) |

Süre sütunu yalnız native SBY proof komutunun wall-time ölçümüdür; model import/ara kontroller, kaynak proof’u ve STA ayrıca kayıtlıdır. Popcount bu koşularda en pahalı post-map bloktur; başarısız denemeler ve CPU/RAM maliyetleri de saklanır. Bu tek koşular istatistiksel üstünlük veya genellenmiş hızlanma değildir.

Alan/arrival değerleri önceki mapping tarifiyle aynıdır. ALU’da 86.450 → 80.066 µm² alan ve 0.615191 → 0.634165 ns arrival sonucu korunur; alan azalırken arrival artar. Mux ve popcount eşit; sayaç/decoder alan hedefinde referans korunur. Yeni proof kapısı yeni bir optimizasyon algoritması veya ek PPA kazancı üretmedi.

## 3. Gerçek bozulmuş netlist kontrolleri

Bu deneylerde gerçek mapping çıktıları ayrı test dizinine kopyalandı ve kontrollü bozuldu. Bu bir Yosys/ABC hatası bulunduğu iddiası değildir. Mux’ta tek hücrenin A/B bağlantıları değiştirildi; sayaçta bir DFF_X1 D girişi 0’a bağlandı. Hücre türü/adedi ve toplam alan aynı kaldı, representation check PASS aldı; davranış hatası yeni proof kapısında yakalandı.

| Kontrol | Native proof | Özgün RTL ↔ mapped replay | Kanıt |
|---|---|---|---|
| Kombinasyonel mux bağlantısı | FAIL, base-case VCD | PASS | [JSON](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h0/run/trials/reference/technology/postmap/results.json) / [SBY](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h0/run/trials/reference/technology/postmap/proof.log) / [replay](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h0/run/trials/reference/technology/postmap/counterexample.json) |
| Senkron DFF bağlantısı | FAIL, base-case VCD | PASS | [JSON](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h1/run/trials/reference/technology/postmap/results.json) / [SBY](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h1/run/trials/reference/technology/postmap/prove.log) / [replay](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_corruption_h1/run/trials/reference/technology/postmap/counterexample.json) |

Mux: gerçek VCD girdileri `{'a': 0, 'b': 1, 'sel': 1}`, RTL/mapped çıkışları `{'reference': {'y': 1}, 'candidate': {'y': 0}}`. Bütün birincil girişler ve genişlikleri izden alındı; eksik bit doldurulmadı.


Sayaç: ilk fark step 3; gerçek RTL/mapped çıkışları `{'reference': {'count_o': 1}, 'candidate': {'count_o': 0}}`. Başlangıç/reset sözleşmesi izde doğrulandı; DUT iç state’i zorlanmadı.


[Kaynak-RTL PASS / mapped FAIL / STA SKIPPED tam-akış kaydı](../artifacts/validation/20261027T184444Z_3/workspace/test_failed_mapping_equivalenc0/runs/20261027T184728Z_ebb63818/results.json).

Ek tam-akış bozulma kontrolünde kaynak adayının RTL eşdeğerliği PASS kaldı, fakat mapped proof FAIL verdi. Ana ölçüm FAIL, timing SKIPPED, ana metrics yok ve aday seçilemez oldu; deney kontrolü ERROR olarak kaydedildi, referans korundu. Böylece kaynak-RTL PASS ile post-map FAIL aynı alana karıştırılmadı.

## 4. ERROR / UNKNOWN / TIMEOUT ve hash bağı

Yeni regresyonlar eksik/blackbox kullanılan modelin reddini; gerçek tri-state özelliğinin kapsam dışında kalmasını; eksik Yosys ve gerçek kısa süreç süre aşımını; üst seviye sabit X çıkışının UNKNOWN kalmasını; bozulmuş mapping’in STA/seçime ulaşmamasını ve proof sonrası dosya değişimini kapsar. Model kapsama unit kontrolleri native üretilmiş modellerden türetilir; bunlar ayrı EDA PASS iddiası değildir.

İlk mapping V/JSON/stat SHA’ları saklanır. Proof’un gördüğü byte karmaları bunları değiştiremez. Fonksiyon değişmese bile mapping ile proof arasında dosya değişmesi artifact_binding ERROR üretir. Post-map proof’un matematiksel sonucu o yeni byte’lar için PASS olsa da bu ölçüm kabul edilmez. Proof sonrası netlist, model veya proof konfigürasyonu değişimi de backend.unchanged() tarafından reddedilir.

[Mapping/proof ilk hash regresyonu](../artifacts/validation/20261027T184444Z_3/workspace/test_proof_cannot_replace_the_0/run/trials/reference/technology/results.json).

- Gerçek UNKNOWN kontrolü: **UNKNOWN**, [ham kayıt](../artifacts/validation/20261027T184444Z_3/workspace/test_undefined_mapped_output_r0/run/trials/reference/technology/postmap/results.json).
- Gerçek araç ERROR/TIMEOUT kontrolü: **ERROR**, [ham kayıt](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_tool_failure0/run/trials/reference/technology/postmap/results.json).
- Gerçek araç ERROR/TIMEOUT kontrolü: **TIMEOUT**, [ham kayıt](../artifacts/validation/20261027T184444Z_3/workspace/test_real_postmap_tool_failure1/run/trials/reference/technology/postmap/results.json).

## 5. Modeller, çözülen sorunlar ve korunan başarısızlıklar

Liberty’nin düz importu CLKGATETST_X1 iç IQ pininde eksik fonksiyon nedeniyle hata verdi. `-ignore_miss_func` yalnız kullanılmayan bu tür hücrelerin import dışında kalmasını sağlar. Kullanılan her hücre/pin/genişlik ayrıca kapsanmalı; blackbox/whitebox veya tri-state kabul edilmez. Gerçek model listesi ve SHA’lar her postmap/results.json içindedir; [ilk native import hatası](../artifacts/postmap/development/library_probe/import.log) korundu. Clock-gate hücresini modelsiz kullanma izni verilmedi.

İlk bütün-çıkış Yosys SAT prototipi popcount’ta 120 s sınırına ulaştı. EQY bu netlist için tek büyük partition oluşturdu; bölümleme tek başına sorunu çözmedi. Araştırma denemesi bitmeyince kesildi. ABC CEC denemeleri eşitliği kanıtladı ancak yaklaşık 61–97 s sürdü; yerleşik yaklaşık süre sınırı kesin wall-clock bütçesi sayılmadı. Son akış mevcut SBY/Bitwuzla backend’i kullanır; native süreç grubu timeout’u korunur. Alternatif koşuların logları [geliştirme dizinindedir](../artifacts/postmap/development/partition_probe). Bunlar yeni optimizasyon yöntemi veya üstünlük iddiası değildir.

İlk ALU prototipinde üretilmiş Verilog süreçleri miter öncesinde dönüştürülmediği için SAT izi özgün RTL replay’de fark göstermedi; sonuç doğru biçimde UNKNOWN kaldı. Süreç hazırlama sırası düzeltildi; son SBY miter’inde uygun prep ve bütün çıkış karşılaştırması kullanılır. [Eski UNKNOWN/replay kaydı](../artifacts/experiments/runs/20261027T181332Z_5a72388c/trials/reference/technology/postmap/counterexample.json) değiştirilmedi.

İlk hedefli kontrolde 27/30 geçti: popcount TIMEOUT, el ile verilen portlarda signed=0 normalleştirmesi ve FF hata testinde D pininin ilk port olduğu yanlış beklentisi yakalandı. Normalleştirme ve port sırasından bağımsız test düzeltildi. [İlk hedefli sonuç](../artifacts/postmap/development/targeted_tests.xml), [30/30 düzeltilmiş kontrol](../artifacts/postmap/development/targeted_tests_2.xml). Sonra tri-state/UNKNOWN ve ilk hash bağı regresyonları eklendi; nihai tam kontrol 209/209.

## 6. Değişen dosyalar ve komutlar

- `rtl_engine/postmap_verification.py`: actual Verilog/JSON tutarlılığı, Liberty model kapsamı, stateless/senkron SMT proof, native verdict/VCD/replay ve girdi karmaları.
- `rtl_engine/technology_measurement.py`, `measurement_policy.py`: zorunlu post-map ve artifact-binding kapıları, ilk hash koruması, son değişmezlik denetimi, şema v6/backend v2 ve raporlama.
- `rtl_engine/eda_runner.py`, `technology_config.py`: ölçümlü kombinasyonel akış için SBY/Bitwuzla probe’ları ve tri-state metadata’sı.
- `rtl_engine/sequential_runner.py`: aynı proof/replay yardımcılarının özel dizin/dosya yollarıyla yeniden kullanımı; mapped replay’de parametresi bake edilmiş netlist, gerçek model dosyaları ve aynı reset/örnekleme sözleşmesi.
- `tests/test_technology_measurement.py`, `test_cv32e40p_decoder.py`: 13 yeni regresyon, mevcut ölçüm testlerinde post-map/binding PASS ve sonuç v6 denetimleri. Eski 196 test aynı tam akışta çalışır.
- Kapsam/mimari/araştırma/kullanım belgeleri ve [CORE_INTEGRATION_PROOF_CONTRACT](CORE_INTEGRATION_PROOF_CONTRACT.md): sonraki gated-clock/reset kapılarının uygulanmamış sözleşmesi.

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_technology_measurement.py
bash scripts/run_checks.sh
```

Normal `evaluate ..._ppa_validation.json` ve senkron ölçümlü `verify-sequential` çağrıları bu kapıyı otomatik çalıştırır; opt-out eklenmedi. Aynı SQLite deney/trial JSON alanları kullanılır; ikinci deney/EDA altyapısı yoktur. v5 geçmişi korunur; post-map içermeyen eski sonuçlar yeni PASS sayılmaz ve v6 bağlamıyla compare reddedilir.

## 7. Kalan kapsam

Tam çekirdek/gated-clock proof, teknoloji ICG modeli, asenkron/gated-clock STA, root-clock duruşu, ISA/protokol/workload, fiziksel tasarım/parazitik/güç ve multicore doğrulaması açık. [CG-01 sözleşmesi](CORE_INTEGRATION_PROOF_CONTRACT.md) latch/gate modeli → sleep unit → çekirdek → dış clock duruşu → teknoloji hücresi için ayrı kapılar koyar. Bu raporun 27 Ekim tarihinde hepsi NOT_RUN idi. 31 Ekim'de [CG-A küçük modeli](CLOCK_GATE_VALIDATION.md) ve ardından [CG-B izole sleep/gate](SLEEP_UNIT_VALIDATION.md) tamamlandı; CG-B tam kontrolü 264 test ve taze 14 mapped PASS verdi. Ardından [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) ve 288 testlik tam kontrolde aynı yedi ayar/14 mapped PASS tekrarlandı. Eski native kanıtlar değiştirilmedi; CG-C PARTIAL ve CG-D/E NOT_RUN kalır.

Kaynak incelemesi ungated clk_i’nin ID-stage üzerinden controller debug isteği kaydına da gittiğini gösterdi; yalnız sleep unit’e bakarak tek saat sözleşmesi kurulamaz. Bu sözleşme taslak düzeyindedir; yeni latch/gated-clock proof desteği veya tam core PASS uygulanmadı. LLM/UI/HKL/RAG ve özgün araştırma algoritması başlatılmadı. SCI-E hedefi korunur; bu teslim doğrulama altyapısıdır.

Birincil yöntem belgeleri: [SBY kullanım ve proof örnekleri](https://yosyshq.readthedocs.io/projects/sby/en/latest/quickstart.html), native Yosys/ABC help ve deney komut/log kayıtları. Kilitli IP kaynakları CG-01 belgesinde dosya bağlantılarıyla gösterilir.
