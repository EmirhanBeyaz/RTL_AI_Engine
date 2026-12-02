# Kaynak RTL → native model: origin bağı ve davranışsal kontrol

8 Kasım 2026. [Native JSON backend'inden](NATIVE_MODEL_VALIDATION.md) sonraki ana motor işi, kullanılan modelin hangi kaynaklardan üretildiğini ve kaynak davranışını koruyup korumadığını ayrı ayrı denetlemektir. **CV32E40P kaynak-model köprüsü TIMEOUT; CG-C PARTIAL kalır.** Küçük kontroller PASS verdi. Bu çalışma bir optimizasyon algoritması seçmez.

## Motor değişikliği ve kabul ölçütü

[EDARunner](../rtl_engine/eda_runner.py) iki internal API sunar; [uygulama](../rtl_engine/native_preparation.py) IP adlarına bağlı değildir:

1. `prepare_native_model(snapshot, relative=...)`: kapalı SourceSnapshot, kaynak sırası/include/define/parametreler, Yosys binary ve Slang plugin'i ilk SHA'larıyla bağlanır. Kopya, özgün kaynak, manifest veya tarif değişirse kabul edilmez. Hazırlama PASS yalnız **origin_binding PASS** demektir; normalization_equivalence/source_equivalence NOT_RUN'dur.
2. `qualify_native_model(prepared, snapshot, relative=..., converter=None)`: işlenmiş kaynak Verilog'u ile gerçek normalize JSON ayrı girişler olarak SBY'ye verilir. Aynı sözleşmede bütün fiziksel çıkışlar karşılaştırılır. PASS için base+tümevarım, iki reset cover'ı ve özgün kaynak/native model replay'leri gerekir.

İlk origin kaydı `origin_binding.json`, qualification girdileri `qualification_binding.json`, her prove/cover girdisi `input_binding.json` ile sabitlenir; kayıt SHA'ları sonuçta tutulur. Dönen metadata ilk kaydın yerine geçemez. Kaynak/model/tarif/araç/ilk native kopyalar işlem sonunda yeniden denetlenir. Aynı çalışma dizinine yeniden yazılmaz. Native arayüz/init/state metadata'sı dosyadan yeniden çıkarılır; yalnız sonuç JSON'una güvenilmez.

Kaynak kümesi bildirilen source/dependency dosyaları ve manifestten oluşmalıdır; ek include dosyası, yanlış rol/üye, farklı kopya veya eksik SHA reddedilir. Bu dar akış source init, bellek ve formal-DUT hücresi kabul etmez. Dosya/process/runtime girdileri için `$readmemh/b`, dosya I/O, `$system` ve plusargs tokenları reddedilir; kontrol muhafazakârdır, yorum/inaktif metin de reddedilebilir. Genel RTL desteğinin bütün dil alt kümeleri için qualification iddia edilmez.

## Gerçek hazırlama tarifi

Kaynak frontend/parametre komutları ardından:

```text
hierarchy -check -top <top>
proc
flatten -noscopeinfo
check -assert
write_json elaborated.json
opt_dff -nodffe -nosdff -keepdc
opt_clean
bwmuxmap
check -assert
write_json processed.json
rename <top> gold_dut
write_verilog -noattr processed.v
```

`elaborated.json` temizlikten önce saklanır; init veya desteklenmeyen hücrenin optimizasyonda kaybolması kaynak kabulünü aşamaz. İkinci gerçek Yosys çağrısı:

```text
read_json processed.json
clk2fflogic
opt_clean
check -assert
write_json native.json
```

`async2sync` kullanılmaz. `-nodffe/-nosdff` enable/senkron-reset hücresi türetimini engeller; `-keepdc` don't-care çözümlemelerini sınırlar. Bunlar yeni optimizasyon yöntemi değildir; [Yosys sentez anlatımı](https://yosyshq.readthedocs.io/projects/yosys/en/latest/getting_started/example_synth.html) ve kurulu sürümün [gerçek komut yardımı](../artifacts/native_origin/development/20261108/yosys_help.log) esas alınmıştır. `clk2fflogic` implicit global-clock FF üretir; [resmî formal komut başvurusu](https://yosyshq.readthedocs.io/projects/yosys/en/latest/cmd/index_formal.html). İlk native init metadata'sı değiştirilmez.

İlk prototipte unrestricted `opt_dff` sayaçta `$adffe` üretti ve akış ERROR verdi. `opt_dff` tamamen çıkarıldığında Slang'ın sleep RTL'sinde ürettiği `$aldff` destek dışı kaldı. Yukarıdaki açık bayraklar iki gerçek örnekte de desteklenen FF türlerine ulaşır; önceki [sayaç hatası](../artifacts/native_origin/development/20261101/counter_probe.log) ve [sleep hatası](../artifacts/native_origin/development/20261101/sleep_probe.log) silinmedi.

## Davranışsal köprü ve özgün kaynak replay'i

Sabit miter F4-B sözleşmesini kullanır: root clock 0011, iki ilk reset çevrimi, bağımsız DUT ilk durumları, faz 1/3 dış veri hareketi, düşük sabit fazda reset bırakılması, sıfır gecikme ve reset sonrası her yerleşmiş mikro-adımda bütün fiziksel çıkışlar. Fairness yoktur; iç Q eşitliği, clock_en sabitlemesi veya DUT state init varsayılmaz. Her görev `multiclock on`, SMTBMC/Bitwuzla ve açık depth/bütçeyle yürür. `origin_post_reset` ve `origin_reset_reassert` cover'ları aynı reset sözleşmesinde erişimi kontrol eder; genel boot/liveness ispatı değildir.

Özgün kaynak replay'i normalize Verilog'u kaynak yerine kullanmaz. Asıl SourceSnapshot Icarus'a verilir; gerekli SV alt kümesinde **açık path/SHA'lı mevcut sv2v** kullanılır. Dönüşüm çıktısı, kaynaklar ve derlenen binary kaydedilir. Native JSON'un yalnız simülasyon kopyasında `$ff` hücreleri ek model-step clock tüketen `$dff` olur. Bu pulse **önceki formal kare gözlendikten sonra, sonraki fiziksel girişler uygulanmadan önce** üretilir; hardware kaynak bu clock'a bağlanmaz. Helper init aynen korunur, hardware FF başlangıcı zorlanmaz.

Tam bilinen giriş vektörleri ve bütün replay çıkışları formal iz ile denetlenir. Eksik/bilinmeyen giriş doldurulmaz; post-reset X veya yetersiz replay UNKNOWN kalır. Native base-case FAIL ancak bağımsız özgün kaynak/native replay'de gerçek farkla normalization FAIL olabilir. Induction izi kaynak karşı örneği değildir. TIMEOUT/UNKNOWN/ERROR ayrı kalır.

Bu kontrol işlenmiş kaynak ile normalize modeli karşılaştırır; frontend'in bağımsız araç qualification'ı değildir. Sonlu dört değerli replay bütün zamanlarda IEEE dört değerli veya timing eşitliği ispatı vermez. `source_native_qualification/v1` kaydında normalization_equivalence ayrı, source_equivalence NOT_RUN, best/comparison_key null ve optimization_success false kalır: iki RTL alternatifini karşılaştıran üst deneyin yükümlülüğü değişmez.

## Küçük gerçek kontroller

Yeni [25 test](../tests/test_native_preparation.py), asenkron sayaç ve upstream sleep/gate bileşimini gerçek Yosys/SBY/Bitwuzla/Icarus ile sınar. Önceki native model testine JSON port/net alias tutarlılığı reddi eklendi; [native_formal](../tests/test_native_formal.py) artık 26 testtir. Korunan [hedefli log](../artifacts/native_origin/development/20261101/final.log) ve [JUnit](../artifacts/native_origin/development/20261101/final.xml): 51 passed, 7.87 s; aşağıdaki yeni tam koşunun yerine geçmez.

| Kaynak | Origin | Kaynak-model prove | Reset cover/replay | Kasıtlı fiziksel çıkış hatası |
|---|---|---|---|---|
| Asenkron 4-bit sayaç | PASS | Base+tümevarım PASS | 2/2 PASS | FAIL, count_o; özgün/native replay PASS |
| CV32E40P izole sleep + generic gate, cluster=0 | PASS | Base+tümevarım PASS | 2/2 PASS | FAIL, clk_gated_o; özgün/native replay PASS |

Sayaçta 1 kaynak state hücresi/4 bit, normalize modelde 4 global FF/10 bit; sleep'te 3 kaynak state hücresi/3 bit, normalize modelde 14 global FF/14 bit vardır. Farklar örnekleme yardımcılarından gelir; alan veya optimizasyon kazancı değildir.

Negatif kontrol geliştirilirken yalnız JSON port bitini değiştirip aynı isimli neti güncellememek geçersiz model oluşturdu; ilk test koşusu başarısız oldu ve [logu](../artifacts/native_origin/development/20261101/targeted.log) korundu. Yosys import davranışına güvenmek yerine motor bu port/net tutarsızlığını şimdi ERROR ile reddeder; gerçek mutant her iki bağı birlikte değiştirir. Testler ayrıca kaynak/kopya/manifest/SHA/metadata bozulmasını, ek gölge include dosyasını, initialized source'u, dosya I/O'yu, yanlış sözleşmeyi, eksik iz girişini ve eski sonuca yazmayı denetler.

## Yeni gerçek CV32E40P deneyi

[Sonuç](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/results.json), [çalıştırılmış sürücü](../artifacts/native_origin/development/20261108/run_cv32e40p_native_origin.py), [üst log](../artifacts/native_origin/development/20261108/cv32e40p.log). Pinned v1.8.3 kaynağı, mevcut yedi parametre (FPU/COREV_PULP/COREV_CLUSTER/ZFINX=0, NUM_MHPMCOUNTERS=1), 29 gerçek dosya ve generic gate kullanıldı. Observer wrapper eklenmedi. Önceki core-event sözleşmesinin dört monitor çıkışı çıkarılarak gerçek top'un **13 fiziksel çıkışı/113 biti** karşılaştırıldı; giriş varsayımları daraltılmadı.

| Kontrol | Sonuç | Gerçek kapsam / süre |
|---|---|---|
| Kaynak → işlenmiş görünüm → native JSON origin bağı | PASS | 73 bağlı dosya, kaynak/araç/tarif/artefaktlar |
| İşlenmiş kaynak ↔ üretilmiş native model | TIMEOUT | Depth24, 60.001871 s; base PASS, induction tamamlanmadı |
| İki reset cover'ı | PASS | 15.550234 s; iki cover ve iki bağımsız özgün/native replay |
| Native core_sleep_o inversion kontrolü | FAIL | 10.537584 s; erişilebilir base-case karşı örneği |
| Negatifin özgün kaynak/native replay'i | PASS | Adım8/faz0, core_sleep_o gerçek farkı |
| Upstream Git/dosya kilidi, işlem öncesi/sonrası | PASS | 341 dosya; kaynak değiştirilmedi |

Doğrudan kanıt: [origin ilk kaydı](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/preparation/origin_binding.json), [prepare komutu](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/preparation/prepare.ys), [pozitif ispat logu](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/positive/proof/prove.log), [cover logu](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/positive/cover/cover.log), [negatif ispat logu](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/negative/proof/prove.log), [gerçek karşı örnek](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/negative/proof/prove/engine_0/trace.vcd), [özgün/native replay](../artifacts/native_origin/cv32e40p/20261108T162141Z_a463350b/negative/failure_replay/replay_result.json).

Bu tarifte işlenmiş model 180 `$adff` +1 latch =181 hücre/2438 state bitidir; normalize model 726 global FF/5240 bit, 2801 bitte init metadata taşır. Önceki 176/2388 veya 706/5130 modelleri farklı tarif/kapsama aittir; eski sonuçlar yeni değerlerle yeniden yazılmaz. Hiçbiri fiziksel alan/güç ölçümü değildir.

Yeni deneyin genel durumu TIMEOUT'tur; başarılı negatif kontrol bütün paketi PASS'e çevirmez. Pozitif cover'ların her biri 12 mikro-adımlık özgün/native kaynak izinde doğrulandı; bu sonlu kontroller unbounded core proof'u tamamlamaz. Kaynak/model SHA bağı davranışsal öncülü kapatmaz. CG-C PARTIAL, CG-D/E, ISA/protokol ve core teknoloji PPA açık kalır.

## Araçlar ve çalıştırılan komutlar

Mevcut yerel kurulum kullanıldı; sistem paketi, PATH veya model indirme değişikliği yoktur. Yosys 0.70+219 (5053d0e26), SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Icarus/vvp 14 devel, sv2v v0.0.13; Python 3.12.3 / Pytest 8.4.2. Gerçek sürüm logları her qualification sonucundaki tools alanındadır; kullanılan executable ve Slang plugin karmaları ilk input kaydında bulunur. Önceki PPA akışı kendi EQY/Verilator/ABC/OpenSTA sürüm ve ölçüm bağlarını korur.

```bash
.venv/bin/python -m pytest -q tests/test_native_preparation.py tests/test_native_formal.py \
  --basetemp=artifacts/native_origin/development/20261101/final_workspace \
  --junitxml=artifacts/native_origin/development/20261101/final.xml
bash scripts/run_checks.sh
.venv/bin/python -m artifacts.native_origin.development.20261108.run_cv32e40p_native_origin
```

İlk komut korunmuş hedefli koşuya aittir; aynı basetemp'i tekrar kullanmak eski kanıtı silebilir. Tekrar için yeni, boş bir basetemp seçilmelidir. CV32E40P sürücüsü her seferinde yeni timestamp/UUID dizinine yazar; sabit 60 s/depth24 bir fizibilite deneyidir, yöntem üstünlüğü veya adaptif backend seçimi değildir.


## Yeni tam regresyon ve geçmişin korunması

`bash scripts/run_checks.sh` gerçek çıkış kodu 0; temel durum **PASS_WITH_WARNINGS**. **392 test geçti, failures/errors/skipped=0**, 514.65 s (önceki 366 +25 yeni origin testi +1 port/net reddi). Bu temel komutta dış ek core-event/state-boundary pilotları NOT_RUN; pytest bunların mevcut gerçek araç fixture'larını ve yeni source/native kontrollerini çalıştırdı. Ayrı yeni CV32E40P source/native deneyi TIMEOUT'tur; temel regresyon kabulü tam core PASS anlamına gelmez.

[Pytest](../artifacts/validation/20261108T162110Z_5/pytest.log), [JUnit](../artifacts/validation/20261108T162110Z_5/pytest.xml), [tam komut logu](../artifacts/native_origin/development/20261108/full_checks.log), [temel özet](../artifacts/validation/20261108T162110Z_5/summary.json), [salt-okunur kabul denetimi](../artifacts/validation/20261108T162110Z_5/native_origin_completion_audit.json), [çalıştırılmış denetim sürücüsü](../artifacts/validation/20261108T162110Z_5/verify_completion.py), [son belge/kod kontrolü](../artifacts/validation/20261108T162110Z_5/completion_checks.json).

Tam koşunun gerçek küçük kontrolleri: [sayaç pozitif](../artifacts/validation/20261108T162110Z_5/workspace/native_origin_counter0/positive/qualification_result.json), [sayaç negatif](../artifacts/validation/20261108T162110Z_5/workspace/native_origin_counter0/negative/qualification_result.json), [sleep pozitif](../artifacts/validation/20261108T162110Z_5/workspace/native_origin_sleep0/positive/qualification_result.json), [sleep negatif](../artifacts/validation/20261108T162110Z_5/workspace/native_origin_sleep0/negative/qualification_result.json). Her pozitif için base+tümevarım PASS, iki cover/iki özgün-native replay; her negatif için gerçek FAIL ve özgün-native replay PASS. İlk origin/qualification/proof ve replay kaynak/artefakt karmaları yeniden doğrulandı.

Yedi yeni teknoloji deneyi, 1 Kasım 366-test temel koşusuyla ExperimentStore.compare üzerinden karşılaştırılabilir bulundu. Referans/geçerli adayların bütün metrik sözlükleri aynı; **14 mapped-netlist/binding PASS** ve yedi gerçek negatif/özgün replay korundu. Aşağıdaki değerler yeni ölçümden alınmıştır; bu geliştirme yeni bir optimizasyon kazancı üretmedi. Aynı Nangate45/SDC/Yosys-ABC/OpenSTA sözleşmesinin standard-cell alanı ve data arrival ölçümleridir; çip alanı, sign-off/gecikme garantisi veya güç değildir.

| Deney / yeni kayıt | Referans/aday alanı (µm²) | Referans/aday data arrival (ns) | Önceki aynı örneğe fark |
|---|---|---|---|
| alu4_ppa_validation / [20261108T163029Z_378b7972](../artifacts/experiments/runs/20261108T163029Z_378b7972/REPORT.md) | 86.450 / 80.066 | 0.615191 / 0.634165 | 0 µm² / 0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_rv32imc / [20261108T163137Z_389a55d4](../artifacts/experiments/runs/20261108T163137Z_389a55d4/REPORT.md) | 258.020 / 258.020 | 0.636938 / 0.669009 | 0 µm² / 0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_rv32imfc / [20261108T163144Z_d8c9c243](../artifacts/experiments/runs/20261108T163144Z_d8c9c243/REPORT.md) | 249.774 / 253.232 | 0.719303 / 0.669309 | 0 µm² / 0 ns; tüm metrikler aynı |
| cv32e40p_compressed_decoder_zfinx / [20261108T163151Z_8a405441](../artifacts/experiments/runs/20261108T163151Z_8a405441/REPORT.md) | 258.020 / 258.020 | 0.636938 / 0.669009 | 0 µm² / 0 ns; tüm metrikler aynı |
| cv32e40p_popcnt_ppa_validation / [20261108T163040Z_1ee0efaa](../artifacts/experiments/runs/20261108T163040Z_1ee0efaa/REPORT.md) | 157.206 / 157.206 | 1.071197 / 1.071197 | 0 µm² / 0 ns; tüm metrikler aynı |
| mux8_ppa_validation / [20261108T163032Z_3cd20e20](../artifacts/experiments/runs/20261108T163032Z_3cd20e20/REPORT.md) | 15.694 / 15.694 | 0.334096 / 0.334096 | 0 µm² / 0 ns; tüm metrikler aynı |
| sequential_counter_ppa_validation / [20261108T163036Z_01833c4e](../artifacts/experiments/runs/20261108T163036Z_01833c4e/REPORT.md) | 30.324 / 36.974 | 0.344221 / 0.314022 | 0 µm² / 0 ns; tüm metrikler aynı |

Core generic 24795/24938 ve 236 lint tanısı değişmedi. Tamamlanma denetimi **5118 tarihsel dosyayı** [koşu öncesi SHA listesine](../artifacts/native_origin/development/20261108/historical_inputs_sha256.json), 341 upstream dosyayı gerçek Git/tag/tree ve kaynak kilidine göre doğruladı. Referans RTL, upstream, generic gate, Liberty/SDC, ölçüm v6/backend v2/post-map v1 ve SQLite şeması değiştirilmedi. Deney geçmişi yeniden yazılmadı.

## Değişen dosyalar ve kalan kapı

Çalışan kod: [native_preparation.py](../rtl_engine/native_preparation.py), [EDARunner](../rtl_engine/eda_runner.py), [native_formal.py](../rtl_engine/native_formal.py), [yeni 25 test](../tests/test_native_preparation.py), [26 testli mevcut native test dosyası](../tests/test_native_formal.py). Ana değişiklik kaynak/model üretimi ve temsil doğrulaması; native_formal değişikliği port/net tutarlılık reddidir. Belgeler: bu rapor, NATIVE_MODEL_VALIDATION, architecture, development, PROJECT_SCOPE, RESEARCH_CONTRACT, overview, validation_results, README ve AGENTS. Dated deney/denetim sürücüleri ve önemli loglar artifacts altında korunur.

Origin üretimi/ilk bağ ve küçük pozitif-negatif qualification kontrolleri tamamlandı. **Gerçek core için source/native unbounded qualification, sınırsız event-history/latch bileşimi ve ardından referans/adayı core eşdeğerliği hâlâ açık.** Bir sonraki iş bu öncülleri açıkça kapatabilecek ölçeklenebilir proof/bölümleme fizibilitesidir; iç state veya enable varsayımı ekleyerek PASS üretilmez. CG-C PARTIAL; CG-D/E, teknoloji ICG/gated-clock STA, ISA/protokol/full-core PPA açık. SCI-E algoritması seçilmedi; LLM/UI/RAG/araştırma politikası/multicore uygulamasına geçilmedi.

8 Kasım sonraki [EC-01 çalışması](EC01_CORE_FORMAL_DIAGNOSTICS.md), bu baseline'ı taze kaynaklarla tekrarladı ve output/progress tanılarını ekledi. Bu belgedeki 392-test native kanıtları korunur; eski yardımcı Git metadata dosyalarındaki altı bütünlük istisnası EC-01 raporundadır; yeni tam koşu 428 testtir, core ispatı TIMEOUT kalır.

Sonraki [native history çalışması](NATIVE_HISTORY_VALIDATION.md) dört tek-model lemma PASS'ini ve kaynak/native köprüde yalnız assert güçlendirmesini ekledi. Köprü TIMEOUT kaldı; burada kaydedilen eski koşular yeniden çalışmış veya tam çekirdek kabulü kazanmış sayılmaz.

26 Kasım [bütün-state hizalama akışı](STATE_ALIGNMENT_VALIDATION.md), aynı ilk hazırlık üzerine gözlem alias'ları ekleyerek tüm Q ilişkisini de assert eder. Sayaç/sleep PASS; core state+physical base 24 PASS/induction TIMEOUT. 8 Kasım tarihli bu belge ve deneyler yeni hazırlanmış veya tam core kabulü kazanmış sayılmaz.
