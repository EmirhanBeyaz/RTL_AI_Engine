# Ana motor: doğrudan native Yosys model ispatı

1 Kasım 2026. [Durum sınırı paketinden](STATE_BOUNDARY_VALIDATION.md) sonraki geliştirme, saat geçmişi modellerinin ana EDA motoruna kayıpsız verilmesidir. **Native model sonucu, özgün RTL eşdeğerliği veya CG-C kabulü değildir.** SCI-E algoritması seçilmedi.

8 Kasım devamı ayrı [kaynak/native origin ve davranışsal köprü raporundadır](NATIVE_ORIGIN_VALIDATION.md). Bu belgedeki 1 Kasım koşuları ve süreleri tarihsel kapsamlarıyla korunur; yeni koşu gibi sunulmaz.

## Çözülen motor problemi

Saat dönüşümünden sonraki `$ff` hücreleri implicit global clock kullanır. Bunları mevcut `write_verilog -noattr` → `read_verilog -formal` yolundan geçirmek, `Module \$ff ... is not part of the design` hatası verdi. Aynı hata küçük gerçek sayaçta regresyon testiyle tekrarlandı. [Resmî Yosys formal komutları](https://yosyshq.readthedocs.io/projects/yosys/en/latest/cmd/index_formal.html), `clk2fflogic` dönüşümünün global-clock hücreleri ürettiğini ve asenkron girişler için kullanılan zaman modelini açıklar.

Yeni [native_formal.py](../rtl_engine/native_formal.py), JSON'u doğrudan `read_json` ile SBY/Yosys'e verir. Böylece Verilog'a ihracat gerekmez; FF, bağlantı ve `init` metadata'sı byte düzeyinde korunur. [Yosys read_json başvurusu](https://yosyshq.readthedocs.io/projects/yosys/en/v0.54/cmd/read_json.html). Bu, bilinen araçların doğru kullanılmasıyla yapılan mühendislik geliştirmesidir; yeni bir araştırma yöntemi değildir.

Ana [EDARunner](../rtl_engine/eda_runner.py) artık `verify_native_models` API'sini sunar:

```python
models = {
    'gold': {'path': reference_json, 'sha256': reference_first_sha, 'top': top},
    'gate': {'path': candidate_json, 'sha256': candidate_first_sha, 'top': top},
}
result = runner.verify_native_models(
    models, 'prove', relative='proofs/native', miter_builder=build_miter,
)
```

`runner.config` zaman/proof sözleşmesini ve bütçesini taşır; miter builder güvenilen motor/adaptör kodudur. Native JSON'u özgün RTL kaynağına bağlama ve o kaynağın sözleşmesini onaylama çağıranın ayrı yükümlülüğüdür. Yeni API iç EDA katmanındadır; yeni kullanıcı manifesti veya RTL üretici/strateji/LLM arayüzü eklenmedi.

## Kabul ve kapsam sınırları

- İlk kapsam: tek flatten edilmiş, process/bellek içermeyen modül; bilinen kombinasyonel primitifler ve `$ff`. Henüz normalize edilmemiş `$adff/$dlatch` veya başka state hücreleri bu girişte reddedilir. Genel RTL girişlerinin önceki sınırları değişmez.
- Kaynak JSON için ilk SHA-256 zorunludur. Her iki arayüz karşılaştırılır; global FF genişliği/yönü, bağımsız Q bitleri ve init alias'ları denetlenir. DUT içindeki `$assume`, `$assert`, `$anyseq`, bilinmeyen hücre veya blackbox/whitebox kabul edilmez; proof miter'ı ayrı okunur.
- Yalnız ayrı çalışma dizinine byte-identical kopyalar yazılır. SBY başlamadan `input_binding.json` ilk kaynak/özel kopya/miter/config/native-src karmalarını kaydeder; kaydın SHA'sı sonuçta saklanır. Sonradan dönen native kopya karması ilk kaynak karmasının yerine geçemez. Var olan proof dizini veya sonucu yeniden yazılmaz.
- Native init değerleri aynen korunur; X sıfıra çevrilmez. `initialized_bits` alanı **init niteliği bulunan bit sayısıdır**, tümünün bilinen başlangıç değeri olduğu iddiası değildir. Bu modele ait init, özgün donanım FF başlangıcını onaylama anlamına gelmez; sonuçta initialization_policy açıkça belirtilir.
- `prove` kabulü mevcut SMTBMC base+tümevarım sınıflandırıcısını kullanır. `cover` erişimi ve varsa istenen named cover'ların tamamı denetlenir. TIMEOUT, ERROR, UNKNOWN ve native FAIL ayrıdır. Literal X/Z top çıkışı equality veya işlevsel çürütme olarak kabul edilmez; UNKNOWN kalır.
- Sonuç `native_model_formal/v1` ve `proof_scope=native_yosys_json_models_and_explicit_harness` taşır. `source_equivalence=NOT_RUN`, optimization_success=false kalır. Native FAIL özgün kaynağın erişilebilir karşı örneği sayılmaz; bağımsız kaynak replay'i gerekir. Native PASS tek başına aday seçimine veya tam core kabulüne aktarılmaz.

Araç sürüm komutları, native script/log/status dosyaları, ilk input kaydı ve engine kanıt karmaları sonuçta bulunur. Bu API tek başına bir üst-seviye deney deposu değildir; mevcut ExperimentStore ve üst akışın kabul sorumlulukları korunur. PPA/SQLite şeması, default Verilog proof tarifi, generic `evaluate`, genel F4 latch/clock sınırları ve seçim politikası değiştirilmedi.

## Gerçek testler

[25 yeni test](../tests/test_native_formal.py) şu durumları kapsar:

- Gerçek asenkron sayaç RTL'si → Yosys `clk2fflogic` → native JSON → gerçek SBY base+tümevarım PASS ve iki cover.
- Senkron-reset bozulmasında native FAIL ve özgün RTL'nin Icarus tekrarında saat kenarı dışındaki reset farkı; iç DUT state forcing yok.
- Native FF başlangıç 0/1 farkının gerçek FAIL ile görülmesi; X init metadata'sının korunması.
- Literal bilinmeyen çıkış, eksik named cover, eksik gerçek araç, gerçek süre aşımı, yanlış SHA, formal/blackbox/bellek/process/unsupported-cell reddi.
- Var olan proof sonucunun korunması, çalışma kökü dışına yazmanın reddi ve native kopya karması değiştirilerek ilk kaynak kaydının aşılamaması.

[Hedefli log](../artifacts/native_formal/development/20261101/targeted_final.log) / [JUnit](../artifacts/native_formal/development/20261101/targeted_final.xml): **25 passed, 3.28 s**. Bu sonuç tam regresyonun yerine geçmez. Tam mevcut kontrol `bash scripts/run_checks.sh`; [tam log](../artifacts/native_formal/development/20261101/full_validation.log) ayrı yeni koşudur.

Araçlar mevcut yerel kurulumdur: Yosys 0.70+219 (`5053d0e26`), SBY `v0.70-9-g79fc9ed`, Bitwuzla 0.9.1, Python 3.12.3/Pytest 8.4.2; kaynak replay'inde Icarus/vvp 14 devel ve mevcut sv2v v0.0.13 kullanılır. Araç indirme veya sistem değişikliği yapılmadı.

## Gerçek CV32E40P native-model deneyi

[Deney sonucu](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/results.json) ve [çalıştırılmış sürücü](../artifacts/native_formal/development/20261101/run_cv32e40p_native_demo.py), sabit önceki core-event kaydına dayanan **açıkça beyan edilmiş IR girdilerini** yeni API ile sınar. JSON'ların doğrudan içeri alınması onaylandı; normalizasyonun özgün kaynağa genel bir qualification ispatı verildiği iddia edilmez.

| Kontrol | Gerçek sonuç | Süre / kapsam |
|---|---|---|
| Referans ↔ boolean decoder kontrolü, native global-clock modelleri | TIMEOUT; base PASS, induction tamamlanmadı | 60.001778 s, depth12 |
| Aynı native referansta fiziksel core_sleep_o inversion | FAIL | 13.094785 s; native model kapsamı |
| Bu izde özgün reference/output-fault kaynak replay'i | PASS | Adım8/faz0, core_sleep_o gerçek farkı |
| Native input binding | İki koşuda PASS | Her proof'ta 11 ilk girdi bağı |

Modellerde 706 `$ff` hücresi ve 5130 durum biti; 2741 bitte init niteliği vardır. Bunlar clock/reset/data örnekleme yardımcılarını içerir; özgün 2388 Q bitinin fiziksel donanım sayısı veya alan/güç ölçümü değildir. Kaynak replay'i daha önceki hash-verified özgün snapshot'ların sv2v dönüşümünü kullanır; yeni dönüşüm yapılmış gibi raporlanmaz, hardware state zorlanmaz. Dış safety assumption satırlarının önceki core-event sözleşmesiyle aynı olduğu ayrıca denetlendi.

Doğrudan kanıtlar: [pozitif native log](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/positive/prove.log), [negatif native log](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/negative/prove.log), [ilk input kaydı](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/positive/input_binding.json), [kaynak replay reference](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/source_replay/replay_reference.log), [kaynak replay candidate](../artifacts/native_formal/cv32e40p/20261101T175806Z_6b76fc7c/source_replay/replay_candidate.log).

Bu deneyin `status=PASS` alanı backend/negatif kontrol kabulüdür; içindeki pozitif proof açıkça TIMEOUT'tur. Source equivalence NOT_RUN, CG-C PARTIAL, CG-D/E NOT_RUN kalır. Yeni optimizasyon veya tam çekirdek PPA sonucu yoktur.

## Saat-geçmişi fizibilitesi ve kalan iş

Keşif çalışmaları ayrı development dizinlerinde saklandı. Ham JSON bit numaraları dönüşümde değiştiği ve aynı root clock için birden çok sampled kayıt bulunduğu için ilk eşleme denemeleri durduruldu. Native `$ff` Verilog round-trip hatası yeni ana motor API'siyle giderildi.

Tüm yardımcı durumların koşulsuz eşitliği, kapalı latch D örneklerini gereksiz yere karşılaştırır. Care koşullu yardımcı state assertion'larıyla gerçek modelde depth12 base PASS/induction TIMEOUT alındı. İlişkiyi mikro-adım2'den başlatma denemesi, yalnız yardımcı history assertion'ında base-case FAIL verdi; bu fiziksel core ihlali değildir, source hükmü UNKNOWN kalır. Mikro-adım4 denemesi base PASS/induction TIMEOUT verdi. Bu tanılar açık öncülü kapatmış veya yeni bilimsel yöntemi seçmiş sayılmaz.

Sıradaki temel kapı, init ve latch care ilişkileri qualification'ını ve sınırsız event-history bileşimini motorun kaynak/proof sınırlarını koruyarak tamamlamaktır. SCI-E araştırma algoritması, LLM adaptörleri, UI/RAG veya multicore uygulaması başlatılmadı.

## Tamamlanan tam regresyon

**366 test geçti; failures/errors/skipped=0** (önceki 341 +25 yeni), Pytest süresi 511.36 s. `bash scripts/run_checks.sh` gerçek çıkış kodu **0**, temel durum PASS_WITH_WARNINGS. Bu komutun dış kapsamındaki ek core-event/state-boundary pilotları NOT_RUN'dur; eski bayraklı 341-test deneyi veya ayrı native-model TIMEOUT sonucu yeni core PASS'e çevrilmedi. Test fixture'ları kendi gerçek araç/proof/replay kontrollerini çalıştırdı.

[pytest](../artifacts/validation/20261101T175506Z_4/pytest.log), [JUnit](../artifacts/validation/20261101T175506Z_4/pytest.xml), [tam özet](../artifacts/validation/20261101T175506Z_4/summary.json), [karşılaştırma/kaynak denetimi](../artifacts/validation/20261101T175506Z_4/native_completion_audit.json), [çalıştırılmış denetim sürücüsü](../artifacts/validation/20261101T175506Z_4/verify_native_completion.py).

Tam koşunun native-model kanıtları: [gerçek PASS](../artifacts/validation/20261101T175506Z_4/workspace/native_formal0/proofs/complemented_state/native_result.json), [gerçek FAIL](../artifacts/validation/20261101T175506Z_4/workspace/native_formal0/proofs/synchronous_reset/native_result.json), [native cover](../artifacts/validation/20261101T175506Z_4/workspace/native_formal0/cover/native_result.json), [özgün kaynak reference replay](../artifacts/validation/20261101T175506Z_4/workspace/native_formal0/replay/replay_reference.log), [özgün kaynak candidate replay](../artifacts/validation/20261101T175506Z_4/workspace/native_formal0/replay/replay_candidate.log). İlk kaynak JSON ve native kopyalar kendi pre-run input_binding.json kayıtlarıyla eşleşir; model source_equivalence alanı bağımsız olarak NOT_RUN kalır.

Yedi yeni PPA deneyi 341-test aşamasındaki aynı ölçüm sözleşmesiyle ExperimentStore.compare üzerinden karşılaştırıldı. Referans ve geçerli adayların **bütün metrik sözlükleri aynı**, 14 RTL→mapped-netlist/binding PASS ve yedi gerçek negatif/özgün replay korundu. Core generic 24795/24938 ve 236 lint tanısı değişmedi; standard-cell/PPA tarifi veya seçim kararı değiştirilmedi. 2284 tarihsel dosya ve 341 upstream dosya SHA ile doğrulandı. Yeni native model backend'i ölçüm veya güç sonucu üretmedi.

Değişen çalışan kod: [native_formal.py](../rtl_engine/native_formal.py), [EDARunner API'si](../rtl_engine/eda_runner.py) ve [25 test](../tests/test_native_formal.py). Belgeler: AGENTS, README, PROJECT_SCOPE, RESEARCH_CONTRACT, architecture, development, overview, validation_results ve bu rapor. Varsayılan Verilog/EQY/F4/post-map tarifleri, referans RTL, generic gate, Liberty/SDC, SQLite şeması ve tarihsel deney dosyaları korundu.

Yeni API'nin native JSON/global-FF temsil ve ilk-input kayıt işi tamamlandı. Kaynak→normalize model qualification'ı ve latch care/saat-geçmişi sınırsız bileşimi sonraki açık işlerdir. CG-C PARTIAL; CG-D/E, ISA/protokol/full-core PPA ve SCI-E algoritma seçimi tamamlanmış değildir.


### Taze PPA kayıtları

| Deney | Yeni deney kimliği | Alan / arrival değişimi |
|---|---|---|
| alu4_ppa_validation | [20261101T180422Z_64a83809](../artifacts/experiments/runs/20261101T180422Z_64a83809/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_rv32imc | [20261101T180530Z_051fa523](../artifacts/experiments/runs/20261101T180530Z_051fa523/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_rv32imfc | [20261101T180538Z_8da30a83](../artifacts/experiments/runs/20261101T180538Z_8da30a83/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_zfinx | [20261101T180545Z_96303306](../artifacts/experiments/runs/20261101T180545Z_96303306/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| cv32e40p_popcnt_ppa_validation | [20261101T180434Z_ec2445ce](../artifacts/experiments/runs/20261101T180434Z_ec2445ce/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| mux8_ppa_validation | [20261101T180426Z_2e287b4e](../artifacts/experiments/runs/20261101T180426Z_2e287b4e/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
| sequential_counter_ppa_validation | [20261101T180430Z_9e3c23f3](../artifacts/experiments/runs/20261101T180430Z_9e3c23f3/REPORT.md) | 0 µm² /0 ns; tüm metrikler aynı |
