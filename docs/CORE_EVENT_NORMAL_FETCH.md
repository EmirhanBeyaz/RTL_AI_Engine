# CG-C v2: scan'den bağımsız fetch erişimi ve native aşama tanısı

1 Kasım 2026. Bu adım algoritma öncesi doğrulama altyapısıdır. [Önceki bütün-top v1 deneyi](CORE_EVENT_VALIDATION.md) sınırlı base case PASS, induction TIMEOUT ve scan etkisi taşıyan fetch cover'ı üretmişti. Yeni v2, bu erişim boşluğunu ayrı bir kaynak replay'iyle kapatır; sınırsız core eşdeğerliği ayrı yükümlülüktür. SCI-E algoritması seçilmedi.

## Yeni erişim yükümlülüğü

V1'deki `fetch_clock`, yalnız gözlem anında scan=0/fetch=1/gated=1 koşuluydu. Önceki scan=1 örneğinden kalan yüksek pulse bu koşulu sağlayabiliyordu. V1 koşulu ve tarihsel kanıtı değiştirilmedi; v2'ye `normal_fetch_no_scan` adlı yedinci zorunlu cover eklendi.

`__event_scan_seen` başlangıçta 0 olan bir harness geçmiş bitidir; herhangi bir scan=1 örneğinde kalıcı 1 olur ve resetle temizlenmez. Yeni cover, bu geçmiş biti ve mevcut scan=0 iken fetch-enable kaydı/gated clock=1 ister. Bu bir **erişim hedefidir**; scan=0 varsayımı veya iç DUT state'ine yazma değildir. Güvenlik ispatının dış giriş varsayımları v1 ile aynıdır; scan override ve iç busy/wake davranışı güvenlik uzayında serbest kalır.

Native cover etiketi tek başına yeterli sayılmaz. `validate_normal_fetch`, sv2v→Icarus ile tekrar edilmiş özgün kaynak örneklerinde ayrıca şunları denetler:

- Başlangıç örneğinden hedefe kadar bütün scan girişleri 0'dır; reset sırasındaki scan pulse'ı da dışlanır.
- Her iki kaynakta fetch kaydı gated yükselen kenardan önce 1'dir.
- Parent düşük/gated düşük örneğini gerçek parent yükselen/gated yükselen örneği izler; sonraki sabit-yüksek fazda pulse görülür.
- Replay PASS olmalıdır; iç başlangıç değerleri zorlanmış veya eksik/bilinmeyen giriş doldurulmuş olamaz.

Bu sonlu startup erişim kanıtıdır; tüm programlarda boot/ISA/protokol/WFI veya liveness garantisi değildir. Dış root clock hâlâ düzenli 0011'dir; CG-D duruş modeli ve CG-E ICG/STA ayrı kalır. Fiziksel tüm 13 çıkış/113 bit, dört gözlem, reset ve sabit-parametre kapsamı önceki modelle aynıdır.

## Sürüm ve kanıt korunması

[Manifest](../configs/cv32e40p_core_event_validation.json) v2 ve yeni sonuç v2, yedinci cover ile bağımsız kaynak izinin kabulünü zorunlu tutar. V1 girişleri kendi altı-cover sözleşmesiyle okunabilir; v1 çalışması yeni normal-fetch hedefini sağlamış sayılmaz. Native dosyalar ve eski sonuçlar yeniden yazılmaz.

Eski canonical manifest'in tam byte'ları, önceki deneyde kaydedilmiş SHA ile eşleştirilerek [v1 arşivine](../artifacts/platforms/cv32e40p_core_event/development/20261101_contract_migration/core_event_v1.json) taşındı; [bağ kaydı](../artifacts/platforms/cv32e40p_core_event/development/20261101_contract_migration/archive.json). Bu yeni bir geçmiş proof değildir. Yeni koşular raw `input_manifest.json` kopyası ve SHA'sını da korur. Core-event kapsamındaki bu sürüm artışı measurement v6/backend v2/post-map v1 veya SQLite şemasını değiştirmez.

## TIMEOUT'un nerede oluştuğu

`proof_progress` yalnız native loglardan gözlenen aşamayı ekler. Base-case ve induction logları, son raporlanan assertion adımı, denenmiş induction adımları ve log SHA'ları sonuçla bağlıdır. `Checking assertions` satırı o sorgunun tamamlandığı anlamına gelmez; `basecase_passed` ayrıca gerçek native tamamlanma kanıtından gelir. Aşama metadatası PASS/FAIL/UNKNOWN/TIMEOUT/ERROR hükmünü değiştirmez ve kök neden ispatı değildir.

Üç ek tanı, önceki v1 deneyinin aynı dondurulmuş gold/gate/miter byte'ları üzerinde yapıldı:

| Deneme | Duvar bütçesi | Gerçek sonuç | Gözlenen aşama |
|---|---:|---|---|
| `smtbmc --syn bitwuzla` | 30 s | TIMEOUT | Yosys model hazırlama; solver başlamamıştı |
| `abc pdr -d` | 30 s | TIMEOUT | Solver başlamıştı; global proof tamamlanmadı |
| `abc pdr -d` | 120 s | TIMEOUT | Solver çalıştı; global proof tamamlanmadı |

[Native tanı özeti](../artifacts/platforms/cv32e40p_core_event/development/20261101_backend_probe/diagnostic_summary.json), [SMT-syn logu](../artifacts/platforms/cv32e40p_core_event/development/20261101_backend_probe/synthesized_smt/proof.log), [PDR 30 s](../artifacts/platforms/cv32e40p_core_event/development/20261101_backend_probe/pdr/proof.log), [PDR 120 s](../artifacts/platforms/cv32e40p_core_event/development/20261101_backend_probe/pdr_120s/proof.log). Native girdi/src kopyaları ilk karmalarla eşleşir; çalıştırılmış sürücü metinleri SHA ile development dizininde korunur.

SBY `--syn` gate-level mantık hazırlığı ekler; `prove` modunda depth, smtbmc'nin k-induction parametresidir ve PDR için kullanılmaz. [Resmî SBY başvurusu](https://yosyshq.readthedocs.io/projects/sby/en/latest/reference.html). Bu nedenle hazırlama süresi, solver süresi ve k-derinliği birbirinin yerine karşılaştırılmadı. Denemeler yeni bir algoritma, adaptif backend seçimi veya yöntem üstünlüğü değildir. Üretim akışının kabul backend'i Bitwuzla'dır; PDR kayıtları tanı kapsamındadır.

## Değişen dosyalar ve doğrulama

[Platform profili](../scripts/cv32e40p_core_event_profile.py), [runner](../scripts/run_cv32e40p_core_event.py), [v2 manifest](../configs/cv32e40p_core_event_validation.json) ve [testler](../tests/test_cv32e40p_core_event.py) güncellendi. Referans/upstream RTL, generic gate, genel F4 kuralları ve sentez/STA tarifleri korundu. Yeni native ilerleme logları ilk SHA ile kaydedilir; sonradan metadata karması değiştirilerek kaynak girdisi onaylanamaz.

İlk [hedefli koşu](../artifacts/platforms/cv32e40p_core_event/development/20261101_targeted.log) 24 PASS/1 FAIL verdi: testin fazla geniş `assume(scan...)` kontrolü, her iki sözleşmede de bulunan meşru saat-fazı kararlılığını reddediyordu. Test yalnız constant-zero scan dayatmasını reddedecek şekilde düzeltildi; native kaynak/RTL veya güvenlik varsayımları değiştirilmedi. Bu hata geçmişten silinmedi. [Tam kontrol logu](../artifacts/platforms/cv32e40p_core_event/development/20261101_full_validation.log) bütün eski/yeni testleri ve taze EDA akışlarını içerir.

```bash
bash scripts/run_checks.sh --include-experimental-core
```

Temel regresyon kabulü ile deneysel core proof durumu ayrı kaydedilir. TIMEOUT/UNKNOWN ek deneyde kod 2 verir; CG-C sınırsız proof tamamlanmadan PARTIAL kalır. Sonraki temel iş, native tümevarım ve ölçeklenebilir verification backend fizibilitesini incelemektir; iç state eşitliğini varsayarak veya çevreyi daraltarak PASS üretmek değildir. Algoritma/LLM/UI/RAG/multicore uygulamasına geçilmedi.

## Tamamlanan gerçek koşu — 1 Kasım 2026

**313 test geçti; failures/errors/skipped=0** (307 önceki +6 yeni). Temel regresyonlar PASS_WITH_WARNINGS; ek bütün-top deney TIMEOUT, CG-C PARTIAL. Ek bayraklı tam komutun çıkış kodu 2; sınırsız proof PASS sayılmadı.

[pytest](../artifacts/validation/20261101T152842Z_5/pytest.log) / [JUnit](../artifacts/validation/20261101T152842Z_5/pytest.xml) / [temel kabul](../artifacts/validation/20261101T152842Z_5/baseline_summary.json) / [bütün deneme](../artifacts/validation/20261101T152842Z_5/summary.json) / [kaynak/ölçüm denetimi](../artifacts/validation/20261101T152842Z_5/normal_fetch_regression_verification.json). Pytest: 313 passed in 427.46s (0:07:07).

[native core v2 sonucu](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/results.json) / [native özet](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/REPORT.md). Deney `20261101T153842Z_4328b9ea`; aynı tam kontrolün taze CG-C kaydıyla bağlı.

**7 required cover ve 6 özgün kaynak replay PASS.** Bir trace birden fazla cover taşıyabilir. Normal fetch bağımsız kaynak denetimi PASS; scan 0..15 aralığında hep 0, yükselen gated kenar adım 14 ve sabit-yüksek gözlem 15. [native normal-fetch VCD](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/proofs/candidate/cover/engine_0/trace5.vcd).

| Mikro-adım | Faz | Parent | Scan | Fetch ref/aday | Gated ref/aday |
|---:|---:|---:|---:|---|---|
| 13 | 1 | 0 | 0 | 1/1 | 0/0 |
| 14 | 2 | 1 | 0 | 1/1 | 1/1 |
| 15 | 3 | 1 | 0 | 1/1 | 1/1 |

[Özgün-source normal-fetch replay](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/replays/candidate_cover_5/replay.json) / [native cover logu](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/proofs/candidate/cover.log).

| İspat/tanı | Native sonuç | Base / induction | Wall s | Aşama | Log |
|---|---|---|---:|---|---|
| output_only | TIMEOUT | True / False | 30.001878 | induction | [SBY](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/diagnostics/output_only/prove.log) |
| reflexive_output_only | TIMEOUT | True / False | 30.001803 | induction | [SBY](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/diagnostics/reflexive_output_only/prove.log) |
| candidate_state_assert | TIMEOUT | True / False | 30.001908 | induction | [SBY](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/proofs/candidate/strengthened/prove.log) |
| output_fault_physical | FAIL | False / False | 11.340872 | completed | [SBY](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/proofs/output_fault/output_only/prove.log) |

Base-case sınırlı 24 mikro-adım prefix içinde geçti; tümevarım tamamlanmadı. Son raporlanan assertion adımı 23; bu alan tek başına sorgu tamamlanması veya sınırsız güvenlik değildir. Native core verdict TIMEOUT kaldı.

Kasıtlı fiziksel core_sleep_o inversion kontrolü gerçek erişilebilir FAIL ve özgün kaynak replay PASS verdi. [Karşı örnek](../artifacts/platforms/cv32e40p_core_event/20261101T153842Z_4328b9ea/replays/output_fault/counterexample.json). Bu test kontrolü upstream hata veya optimizasyon değildir.

İlk input/manifest/model/SBY-src/log/converter/TB/vvp girdisi 583 SHA ile doğrulandı. 341 upstream ve 995 tarihsel dosya korundu; eski v1 manifest byte'ları kaydedilmiş ilk hash ile eşleşti. Önceki v1 kaynaklarının normal-fetch v2 proof'u aldığı iddia edilmedi.

| Yapılandırma | Alan ref/aday µm² | Arrival ref/aday ns | Native Yosys/ABC ve sonuç |
|---|---:|---:|---|
| alu4_ppa_validation | 86.450/80.066 | 0.615191/0.634165 | [mapping](../artifacts/experiments/runs/20261101T153634Z_2c64334c/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153634Z_2c64334c/results.json) |
| mux8_ppa_validation | 15.694/15.694 | 0.334096/0.334096 | [mapping](../artifacts/experiments/runs/20261101T153638Z_900a4641/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153638Z_900a4641/results.json) |
| sequential_counter_ppa_validation | 30.324/36.974 | 0.344221/0.314022 | [mapping](../artifacts/experiments/runs/20261101T153641Z_b2d78787/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153641Z_b2d78787/results.json) |
| cv32e40p_popcnt_ppa_validation | 157.206/157.206 | 1.071197/1.071197 | [mapping](../artifacts/experiments/runs/20261101T153646Z_574cd796/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153646Z_574cd796/results.json) |
| cv32e40p_compressed_decoder_rv32imc | 258.020/258.020 | 0.636938/0.669009 | [mapping](../artifacts/experiments/runs/20261101T153742Z_bc51627b/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153742Z_bc51627b/results.json) |
| cv32e40p_compressed_decoder_rv32imfc | 249.774/253.232 | 0.719303/0.669309 | [mapping](../artifacts/experiments/runs/20261101T153749Z_b34c1db1/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153749Z_b34c1db1/results.json) |
| cv32e40p_compressed_decoder_zfinx | 258.020/258.020 | 0.636938/0.669009 | [mapping](../artifacts/experiments/runs/20261101T153756Z_fd4abc90/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261101T153756Z_fd4abc90/results.json) |

Yedi v6 compare kabul edildi; seçilen alan/arrival farkları sıfır, her referans/pozitif adayın teknoloji metrikleri önceki kayıtla aynı. 14 mapped/binding PASS ve gerçek negatif kontroller korundu. Core generic 24795/24938 ve 236 lint tanısı değişmedi. Ölçüm Nangate45 typical 1.1V/25°C standard-cell alanı ve ideal-clock/parazitiksiz STA; yeni core/gated-clock PPA/güç sonucu veya kazanç değildir.

Core v2 wall 207.912948 s; komut 57, kaynak izlenen 43. İzlenen native child user/system CPU 126.880/8.700 s, max komut RSS 479852 KiB. RSS toplanmaz; Python/Git/dependency ve eksik timeout monitor verisi tüm-sistem toplamına katılmış sayılmaz. Offline backend probları ayrı kayıtlardır; adil maliyet/üstünlük iddiası yoktur.

Araçlar aynı yerel Python 3.12.3/pytest 8.4.2, Yosys 0.70+219, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Icarus 14 ve sv2v 0.0.13; yeni araç/model indirme veya sistem kurulumu yapılmadı. Slang/ABC/EQY/Verilator/OpenSTA ve Liberty/SDC tarifleri korundu.
