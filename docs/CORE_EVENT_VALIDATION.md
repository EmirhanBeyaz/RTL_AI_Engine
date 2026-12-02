# CG-C: bütün çekirdek çıkışları için olay modeli ve ispat bütçesi

31 Ekim 2026. Bu adım gerçek tam-top kaynakları üzerinde ispat **fizibilitesi** deneyidir. İlk uçtan uca koşularda temel durum kontrolü geçerken tümevarım TIMEOUT kaldı. Bu eşdeğerlik ihlali değildir; CG-C PARTIAL kalır. ISA/protokol/WFI doğruluğu, durmuş dış root clock, teknoloji ICG/STA, güç ve core PPA kapsam dışıdır.

## Girdi, gözlem ve sözleşme

Kaynak CV32E40P v1.8.3, commit `360d272898d81806be3377193870dbf83a3ea79f`; 341 dosya önce/sonra Git ve SHA ile doğrulanır. [Önceki CG-C](CORE_INTEGRATION_FEASIBILITY.md) kaynak/instance bağı yeniden denetlenir. Referansın 29 dosyasına yalnız gözlem wrapper'ı eklenir. Adayda sadece önceki boolean-control decoder dosyası değişir. Negatif kontrolde core aynı kalır; wrapper'ın core_sleep_o çıkışına kasıtlı inversion eklenir. Bu upstream hatası veya optimizasyon değildir.

FPU/ZFINX/COREV_PULP/COREV_CLUSTER=0, NUM_MHPMCOUNTERS=1, FPU latency parametreleri=0. Fiziksel top'un **13 çıkışının 113 biti** karşılaştırılır. Gated clock, fetch-enable, wake ve ungated sticky debug kaydı dört ek gözlem çıkışıdır. Wrapper iç state'e veya çevreye değer sürmez. Formal kopyaların eşit başlangıç değeri olduğu varsayılmaz; FF/latch başlangıcı keyfîdir.

Parent düzenli `0011`; dış veri/scan/IRQ/debug/cevap girişleri faz 1/3'te değişebilir, kenarlarda sabittir. Reset aktif düşük/asenkron: ilk iki parent çevrimi (8 mikro-adım) aktiftir; sonra faz 1/3 assertion, yalnız düşük faz 1'de release mümkündür. Her settled mikro-adımda reset penceresi sonrasında zero-latency karşılaştırma yapılır. Harness faz/sayaç başlangıcı zaman tanımıdır; DUT init değeri değildir.

boot_addr_i, mtvec_addr_i, dm_halt_addr_i, hart_id_i, dm_exception_addr_i ve cluster=0'da kullanılmayan pulp_clock_en_i açıkça 0'dır. Diğer dış girişler binary/serbesttir. Bellek/protokol response geçerliliği veya fairness varsayımı eklenmez. Dolayısıyla bu bir workload veya ISA test ortamı değildir. **İç busy/wake/clock_en sinyallerine faz ya da değer varsayımı konmaz.** CG-B dış-port varsayımlarının core feedback'te sağlandığı kabul edilmez; gerçek tam tasarım doğrudan modellenir.

## Native model ve ispat yükümlülüğü

Slang'ın keep-hierarchy seçeneği, wrapper'ın hiyerarşik gözlemlerini engellediği için yalnız bu platform girişinde kaldırılır. `proc; flatten -noscopeinfo; opt_dff; opt_clean; bwmuxmap; check` tarifi ve bütün ara JSON/Verilog saklanır. bwmuxmap, Verilog tekrar okumasında çözülemeyen iki `$bwmux` hücresini normal mantığa indirir; FF, latch, asenkron reset veya derived clock kaldırılmaz. Genel EDARunner/F4/PPA tarifleri değişmez.

Bu modelde 175 async FF hücresi/2387 bit ve bir transparent-low gate latch'i, toplam **176 state hücresi/2388 bit** vardır. Önceki hiyerarşi temizlemesindeki 190/2563 sayısından fark, flatten sonrası ölü/birleşen mantık ve farklı temsil aşamasıdır; alan/PPA kazancı değildir. Root/gated clock bağlantıları, reset kaynağı/polaritesi, latch fazı ve DUT init yokluğu denetlenir.

İstenen safety özelliği, ortam E altında her t≥8 için bütün fiziksel çıkışların eşitliğidir: `E ⇒ y_ref(t)=y_candidate(t)`. Çıktı-only miter ve aynı RTL↔kendisi tanısı kapasite kontrolleridir. Temel durumun sınırlı derinlikte geçmesi sınırsız PASS değildir.

Ek bir standart proof-strengthening deneyi, gerçek FF/latch Q bitlerini ortak orijinal alias'larıyla eşleştirip `I(t): Q_ref(t)=Q_candidate(t)` ilişkisini **assert** eder. I varsayılmaz; aynı base-case+tümevarım yükümlülüğünün parçasıdır. Formal JSON'a yalnız gerçek Q bitlerine bağlı ek output/netname eklenir; hücre veya fiziksel port bağlantısı değiştirilmez. Bütün fiziksel çıkış eşitlikleri de korunur. Böylece iç durumu eşit kabul ederek kanıt kolaylaştırılmaz. Tümevarım TIMEOUT iken I veya çıktı eşdeğerliği ispatlanmış sayılamaz. Yalnız yardımcı state farkı fiziksel karşı örnek olarak kabul edilmez.

SBY `multiclock on`/clk2fflogic ve Bitwuzla kullanılır. [Kurulu clk2fflogic yardımı](../artifacts/platforms/cv32e40p_core_event/development/clk2fflogic_help.log) negatif hold-time varsayımını açıklar; clock/reset birlikte kenarda değiştirilmeyerek bu dijital profil sınırı kayda bağlanır. Fiziksel hold/recovery/removal veya metastabilite iddia edilmez.

## Erişim ve özgün kaynak tekrarı

Gerekli cover'lar: post_reset_observation, async_reassert_high, startup_stopped, fetch_clock, scan_startup, sticky_debug_stopped. Başlangıç duruşu, gerçek gated kenar, scan ve saat durmuşken ungated debug pulse'ının tutulması kapsanır. Cover sonlu erişim kanıtıdır; ilerleme/liveness değildir. `fetch_clock` yalnız gözlem anında fetch=1/gated=1/scan=0 koşuludur. Elde edilen trace3 izinde önceki scan=1, sonraki scan=0 idi; bu pulse önceki scan örneğinden sürebilir. Dolayısıyla scan hiç açılmadan normal fetch başlangıcının bağımsız kanıtı sayılmaz; o senaryo ayrı açık hedeftir. Eksik cover veya timeout başarı sayılmaz; tamamlanmış kısmi izler de saklanıp ayrı replay edilir.

Doğrudan Icarus derlemesi özgün kaynaklardaki named assignment pattern ve case-inside yapılarını reddetti. Referansı düzenlemek yerine, özgün snapshot'ların tamamı **sv2v→Icarus** zincirinden geçirilir. Bu Slang/Yosys formal netlistinin simülasyonu değildir. Orijinal dosyalar, converted Verilog, araç kilidi, testbench, VCD ve vvp ilk SHA'ları bağlıdır. Testbench gecikmeleri yalnız yerleşmiş olay örneklemesi içindir; fiziksel clock period/STA kısıtı değildir. Icarus dört-değerli simülasyonda DUT'yi X başlangıçtan gerçek resetle çıkarır; iç kayıt veya eksik girdi sıfırlanmaz. Formalin bütün gözlemlerle uyuşması ve fiziksel çıkış farkı, gerçek FAIL kabulü için gereklidir.

sv2v v0.0.13 yalnız `.tools/sv2v/v0.0.13/` içine kuruldu; PATH, sistem paketleri ve önceki sentez/STA ortamı değiştirilmedi. [Resmî kurulum belgesi](https://github.com/zachjs/sv2v#installation), [resmî sürüm](https://github.com/zachjs/sv2v/releases/tag/v0.0.13), [yerel kilit](../configs/sv2v_source.lock.json), [indirme metadata'sı](../artifacts/environment/sv2v_v0.0.13/release_metadata.json). Archive SHA `552799a1d76cd177b9b4cc63a3e77823a3d2a6eb4ec006569288abeff28e1ff8`; binary SHA `b80a8ac6212aa72a196d9d6129cda35f16dbfa799ec61848c46321f845b6b635`. Bunlar gözlenen indirme karmalarıdır; GitHub metadata'sında publisher digest null'dır, imza/qualification iddia edilmez. Lisans/NOTICE araç yanında korunur.

Kaynak dönüşümü bağımsız bir frontend kullanır fakat tam dil/araç qualification'ı yapılmış değildir. Formal binary/zero-delay safety, dört-değerli simülasyonla yalnız elde edilmiş izlerde kontrol edilir; IEEE timing veya bütün X/Z davranışlarının eşitliği iddia edilmez.

## Komut, durum ve kayıt sözleşmesi

```bash
bash scripts/run_cv32e40p_core_event.sh
bash scripts/run_checks.sh --include-experimental-core
```

Bağımsız komut varsayılan taze CG-C/decoder/sleep bağımlılıkları çalıştırır; `--integration-result <results.json>` açık ve hash-verified kaydı kullanır. Native core PASS için base+tümevarım, bütün cover'lar/özgün kaynak replay'leri, gerçek negatif kontrol ve değişmeyen girdiler birlikte gerekir. TIMEOUT/UNKNOWN çıkış kodu 2, ERROR/FAIL kodu 1'dir. Negatif kontrolün FAIL'i pozitif adayın ispatı değildir; best/comparison_key null, optimization_success false.

`run_checks.sh` varsayılanı kabul edilmiş temel regresyonları ve gerçek yeni test kontrollerini korur. Ek bayrak bütün core deneyini ayrıca çalıştırır. `baseline_summary.json` ve `latest.json` yalnız temel regresyon kabulüdür; `summary.json`/`latest_attempt.json` ek deneyin TIMEOUT/UNKNOWN sonucunu saklar ve komut 2 ile döner. Eski kabul kayıtları yeniden yazılmaz. Testlerin geçmesiyle çekirdek proof durumunu karıştırma.

Yeni [profil](../scripts/cv32e40p_core_event_profile.py), [runner](../scripts/run_cv32e40p_core_event.py), [manifest](../configs/cv32e40p_core_event_validation.json), [shell girişi](../scripts/run_cv32e40p_core_event.sh) ve [kontroller](../tests/test_cv32e40p_core_event.py) eklendi. Mevcut ExperimentStore şeması, referanslar ve measurement v6/backend v2/post-map v1 korunur. Core olay sonucu ayrı v1 kind ile seçim dışı kaydedilir.

## Geliştirme kanıtları ve maliyet

[İlk probe](../artifacts/platforms/cv32e40p_core_event/development/probe.log) keep-hierarchy/özgün Icarus engellerini; [ikinci probe](../artifacts/platforms/cv32e40p_core_event/development/probe_2.log) eksik bwmux lowering nedeniyle gerçek SBY ERROR'u; [üçüncü probe](../artifacts/platforms/cv32e40p_core_event/development/probe_3.log) düzelen native modeli, gerçek FAIL ve pozitif TIMEOUT'u korur. [Özgün sv2v replay](../artifacts/platforms/cv32e40p_core_event/development/sv2v_probe.log) fiziksel kontrol farkını ve iki ilk cover izini teyit eder.

State-relation deneylerindeki basename/export hatası ve farklı k denemeleri development altında silinmedi; yalnız base-case başarısı veya induction-only iz PASS/işlevsel FAIL'e çevrilmedi. [İlk pilot](../artifacts/platforms/cv32e40p_core_event/development/first_pilot.log) ortak 30 saniyede 5/6 cover ve UNKNOWN kaldı. Sonraki manifest cover için ayrı 90 s, safety proof için 30 s, replay için 60 s ve depth=24 tanımlar. Bütçeler ve varsayımlar her sonuçla saklanır; maliyet üstünlüğü iddia edilmez.

CPU/RAM yalnız izlenen native çocuk süreçler içindir; RSS max alınır, toplanmaz. İzlenmeyen/timeout monitor verisi, Python ve ayrı dependency maliyeti tüm-sistem maliyeti diye sunulmaz. Başarısız ve timeout denemeleri kendi command.json/loglarında kalır.

## Açık kalan kapı

CG-C, sınırsız bütün-çıkış ispatı tamamlanmadan PARTIAL kalır. Sonraki iş, kaydedilmiş tümevarım darboğazını ve gerçek clock/reset/state ilişkisini inceleyip ölçeklenebilir verification backend fizibilitesini sınamaktır; varsayım ekleyip sonucu PASS'e çevirmek değildir. Compositional yaklaşım denenirse başlangıç ilişkisi ve feedback öncülleri ayrı kapatılmalıdır. Bunlar doğrulama mühendisliğidir; özgün SCI-E algoritması seçilmedi. CG-D/E, tam ISA/protokol/workload ve multicore açık; LLM/UI/RAG/optimizasyon politikası uygulamasına geçilmedi.

Hedefli kontroller: [ilk 17 kontrol](../artifacts/platforms/cv32e40p_core_event/development/targeted.log) 143.73 s; ilk native-src karma denetimi genişletildikten sonraki [19 kontrol](../artifacts/platforms/cv32e40p_core_event/development/targeted_2.log) 143.43 s. Tam kontrol sonucu ve yeni deney kimlikleri aşağıda ayrıca kaydedilir.

## Son tamamlanan tam koşu — 31 Ekim 2026

**307 test geçti; failures/errors/skipped=0** (288 önceki +19 yeni). Temel regresyonlar PASS_WITH_WARNINGS. Ek çekirdek deneyi **TIMEOUT**, CG-C **PARTIAL** ve ek bayraklı komutun çıkış kodu **2**; bütün akış PASS diye etiketlenmedi.

[pytest](../artifacts/validation/20261031T195931Z_3/pytest.log) / [JUnit](../artifacts/validation/20261031T195931Z_3/pytest.xml) / [temel kabul](../artifacts/validation/20261031T195931Z_3/baseline_summary.json) / [bütün deneme sonucu](../artifacts/validation/20261031T195931Z_3/summary.json) / [kaynak/ölçüm denetimi](../artifacts/validation/20261031T195931Z_3/core_event_regression_verification.json). Pytest: 307 passed in 431.15s (0:07:11).

[native core deneyi](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/results.json) / [native özet](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/REPORT.md). Deney `20261031T200941Z_d7867ec5`; aynı tam koşunun taze CG-C kaydına bağlıdır.

| İspat/tanı | Depth | Bütçe s | Native sonuç | Base / induction | Wall s | Log |
|---|---:|---:|---|---|---:|---|
| output_only | 24 | 30 | TIMEOUT | True / False | 30.001646 | [SBY](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/diagnostics/output_only/prove.log) |
| reflexive_output_only | 24 | 30 | TIMEOUT | True / False | 30.001676 | [SBY](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/diagnostics/reflexive_output_only/prove.log) |
| candidate_state_assert | 24 | 30 | TIMEOUT | True / False | 30.001661 | [SBY](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/proofs/candidate/strengthened/prove.log) |
| output_fault_state_assert | 24 | 30 | FAIL | False / False | 13.491226 | [SBY](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/proofs/output_fault/strengthened/prove.log) |
| output_fault_physical | 24 | 30 | FAIL | False / False | 12.290131 | [SBY](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/proofs/output_fault/output_only/prove.log) |

Aday için base case 24 mikro-adımlık sınırlı prefix içinde geçti; sınırsız safety/tümevarım tamamlanmadı. Yardımcı Q invariant'ı da bu nedenle ispatlanmış sayılmaz. Aynı RTL↔kendisi çıktı-only tanısı da bütçede tamamlanmadı; tasarımın eşdeğer olmadığı sonucu çıkarılamaz.

Altı named cover ve altı native VCD özgün-source sv2v→Icarus zincirinde replay PASS verdi. [cover logu](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/proofs/candidate/cover.log) / [ilk kaynak replay](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/replays/candidate_cover_0/replay.json).

Fiziksel negatifin ilk gerçek farkı step 8, phase 0: ref core_sleep_o=0, kontrol=1. Diğer çıkışlar da formal/source örnekleriyle denetlendi. [native FAIL](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/proofs/output_fault/output_only/prove.log) / [özgün-source karşı örnek](../artifacts/platforms/cv32e40p_core_event/20261031T200941Z_d7867ec5/replays/output_fault/counterexample.json). Bu kasıtlı wrapper hatasıdır; gerçek upstream core bug'ı değildir.

Fetch cover izinin önceki scan=1/current scan=0 ayrımı korunur; bağımsız normal-fetch başlangıcı henüz ayrıca kapsanmış değildir. Hiçbir replay DUT state'ini veya eksik girdiyi doldurmadı.

Doğrulanan ilk source/model/miter/SBY-src/converter/TB/vvp girdisi 570 SHA. 341 upstream ve 962 tarihsel dosya değişmedi. Değişen native src'nin dönen metadata karması güncellense bile ilk model/miter karması üstün tutulur; yeni iki gerçek artefakt mutasyonu bunu sınar.

| Yapılandırma | Alan ref / aday µm² | Arrival ref / aday ns | Yosys/ABC ve sonuç |
|---|---:|---:|---|
| alu4_ppa_validation | 86.450 / 80.066 | 0.615191 / 0.634165 | [mapping](../artifacts/experiments/runs/20261031T200728Z_2b47925b/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200728Z_2b47925b/results.json) |
| mux8_ppa_validation | 15.694 / 15.694 | 0.334096 / 0.334096 | [mapping](../artifacts/experiments/runs/20261031T200732Z_d11f9ff1/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200732Z_d11f9ff1/results.json) |
| sequential_counter_ppa_validation | 30.324 / 36.974 | 0.344221 / 0.314022 | [mapping](../artifacts/experiments/runs/20261031T200736Z_efc8a29b/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200736Z_efc8a29b/results.json) |
| cv32e40p_popcnt_ppa_validation | 157.206 / 157.206 | 1.071197 / 1.071197 | [mapping](../artifacts/experiments/runs/20261031T200740Z_9fa5c669/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200740Z_9fa5c669/results.json) |
| cv32e40p_compressed_decoder_rv32imc | 258.020 / 258.020 | 0.636938 / 0.669009 | [mapping](../artifacts/experiments/runs/20261031T200838Z_26837e83/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200838Z_26837e83/results.json) |
| cv32e40p_compressed_decoder_rv32imfc | 249.774 / 253.232 | 0.719303 / 0.669309 | [mapping](../artifacts/experiments/runs/20261031T200846Z_b1cf39ae/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200846Z_b1cf39ae/results.json) |
| cv32e40p_compressed_decoder_zfinx | 258.020 / 258.020 | 0.636938 / 0.669009 | [mapping](../artifacts/experiments/runs/20261031T200853Z_516a1109/trials/reference/technology/mapping.log) / [JSON](../artifacts/experiments/runs/20261031T200853Z_516a1109/results.json) |

Yedi gerçek compare kabul edildi; seçilen alan/arrival farkları sıfır, her referans/pozitif adayın bütün teknoloji metrikleri önceki v6 koşuyla aynı. 14 mapped/binding PASS ve negatif kontroller tekrarlandı. Core generic 24795/24938, lint 236 tanı korundu. Bunlar Nangate45 typical 1.1 V/25 °C standard-cell alanı ve parazitiksiz post-synthesis STA'dır; yeni core/gated-clock PPA/güç sonucu veya kazanç yoktur.

Core olay deneyi gözlenen wall 202.694015 s; komut 57, kaynak izlenen 43. İzlenen native child user/system CPU 121.000/8.340 s, max komut RSS 481228 KiB. RSS toplam değildir. Eksik timeout monitor verisi, Python/Git ve ayrı prerequisite maliyeti bu toplamın parçası değildir; sıfır diye doldurulmadı. Bütçeler her komutta saklıdır.

Aynı Python 3.12.3/pytest 8.4.2, Yosys 0.70+219, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Icarus 14 devel ve sabit Slang plugin kullanıldı. Tek yeni araç sv2v v0.0.13 replay frontend'idir. Önceki EQY/Verilator/ABC/OpenSTA ve mapping/SDC değişmedi. Araç ve tarifler native tools/*.log, command.json, prepare.ys ve .sby dosyalarındadır.

1 Kasım 2026 kayıt tamamlaması: yukarıdaki native deneyler 31 Ekim koşusudur; kesinti sonrası yalnız belge/bağlantı ve kanıt bütünlüğü denetlendi. Yeni test/EDA koşusu yapılmış sayılmadı. Converted reference Verilog'deki 18 `initial _sv2v_0 = 0;` ifadesinin tamamı dönüştürücünün kombinasyonel süreç tetikleme yardımcılarına aittir; hardware FF başlangıcı veya testbench'in DUT state'ine force/assign vermesiyle karıştırılmaz. Dil/araç qualification sınırı yine korunur.

1 Kasım sonraki [core-event v2 devamı](CORE_EVENT_NORMAL_FETCH.md), eski `fetch_clock` koşulunu değiştirmeden ayrı scan-independent normal-fetch cover ve bağımsız kaynak replay kenar denetimini ekledi. Taze 313 test / 7 cover ve 6 kaynak replay koşusunda bu yeni erişim hedefi PASS verdi; eski v1 koşusunun altı cover'ı bu hedefi geçmişte sağlamış sayılmadı. Core induction TIMEOUT/CG-C PARTIAL kalır.
