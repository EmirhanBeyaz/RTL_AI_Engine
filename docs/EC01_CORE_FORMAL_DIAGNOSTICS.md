# EC-01 — Çekirdek formal darboğazı ve çıkış yükümlülükleri

8 Kasım 2026. Bu iş çalışan motorun kaynak→normalize model kontrolünü tanılamak ve güvenli bölümleme fizibilitesini sınamak içindir. Referans/adayı tam çekirdek eşdeğerliği, ISA veya SCI-E algoritması kabulü değildir. Kaynak: kullanıcının EC-01 uygulama talimatı.

## Başlangıç kaydının doğrulanması ve yeniden üretimi

[Son tarihsel tam kontrol](../artifacts/validation/20261108T162110Z_5/pytest.log) gerçekten 392 passed / failures=errors=skipped=0 içerir. Kod/kanıt/ölçüm doğrulaması yeni [salt-okunur baseline denetiminde](../artifacts/ec01/development/20261108/baseline_audit.json) tekrarlandı: yedi aynı metrikli teknoloji karşılaştırması, 14 mapped/binding PASS, yedi negatif replay, 236 core lint tanısı ve kilitli upstream korunur. Bu denetim yeni 392-test koşusu değildir.

Eski [native-origin sürücüsü](../artifacts/native_origin/development/20261108/run_cv32e40p_native_origin.py), yalnız yeni çıktı diziniyle [yeniden çalıştırıldı](../artifacts/ec01/development/20261108/reproduce_baseline.py); eski native sonuç JSON'u veya latest işaretçisi değiştirilmedi; ancak başlangıç denetiminin altı yardımcı Git metadata dosyasına etkisi aşağıdaki bütünlük istisnasında açıkça kaydedildi. Başlangıç kodu [baseline_code](../artifacts/ec01/development/20261108/baseline_code/) altında saklandı; tekrar tamamlanmadan motor kodu değiştirilmedi.

Taze [baseline sonucu](../artifacts/ec01/baseline/20261108T174000Z_8805be98/results.json): aynı 29 kaynak/yedi parametre, 181 raw state hücresi/2438 bit, 726 global FF/5240 bit, 13 fiziksel çıkış/113 bit. Monolithic depth24/60 s prove **TIMEOUT**, base PASS/induction tamamlanmadı; gerçek süre 60.001694 s. İki cover PASS (16.203370 s), iki özgün kaynak/native replay PASS; fiziksel çıkış inversion kontrolü FAIL (11.087667 s) ve özgün/native replay adım8/faz0 core_sleep_o farkını doğruladı. [Tekrar logu](../artifacts/ec01/development/20261108/reproduce_baseline.log).

Solver SMTBMC/Bitwuzla 0.9.1, Yosys 0.70+219 (5053d0e26), SBY v0.70-9-g79fc9ed; Slang plugin'i ilk kaynak/tarif kaydına SHA ile bağlıdır. Replay mevcut kilitli sv2v v0.0.13 ve Icarus/vvp 14 devel kullanır. Native komut, yapılandırma, sürüm, kaynak/araç SHA ve zaman/bellek alanları faz sonuçlarında saklanır. Baseline cover için GNU time max RSS 220048 KiB, negatif prove için 220244 KiB; TIMEOUT sırasında monitor tamamlanmadığından baseline prove RSS/CPU **UNAVAILABLE**'dır. Boş alan veya 0 olarak raporlanmaz; runtime/bellek donanım PPA'sı değildir.

## Uygulanan değişiklik

[proof_diagnostics.py](../rtl_engine/proof_diagnostics.py), native base/induction/engine loglarından şunları çıkarır: tamamlanan base prefix'i, son bildirilen assertion adımı, denenen induction adımları, tümevarımın tüketilmesi, gözlenen aşama, native hüküm, duvar süresi, mevcut CPU/RSS ve ilk log SHA'ları. `Checking` veya `Trying` satırı tamamlanmış solver sorgusu değildir. TIMEOUT kaynak sınırı, erişilebilir base-case CEX ve base geçerken tüketilen induction ayrı tanılardır; tanı native hükmü değiştirmez.

[native_preparation.py](../rtl_engine/native_preparation.py) içindeki mevcut `qualify_native_model` isteğe bağlı `diagnostic_outputs=True` ile her fiziksel çıkışı ayrı SBY prove yükümlülüğü olarak çalıştırır. Liste verilirse yalnız o altküme çalışır ve kalan çıkışlar açıkça unresolved kalır. Varsayılan monolithic akış ve kabulü korunur. Her yükümlülükte tam kaynak ve tam native model kullanılır; state cutpoint veya iç Q eşitliği assume edilmez. Girdi varsayımları tam miter ile byte düzeyinde karşılaştırılan ifadeler/SHA üzerinden aynı kalır.

Her yükümlülükte base+tümevarım/ilk-input bağı olmadan PASS yoktur. Native FAIL ancak seçilen fiziksel çıkışta özgün-source/native replay ile kabul edilir; induction trace FAIL değildir. Eksik/bilinmeyen vektör doldurulmaz. Bir altkümenin PASS'i bütün çekirdek veya bütün çıkışlar PASS'i değildir. Tanı özetinin all_obligations_proven, unresolved_outputs, failed_outputs, timed_out_outputs ve bit sayıları ayrı tutulur; **affects_parent_acceptance=false** ve full_core_acceptance=NOT_RUN kalır.

Yeni nested progress/plan/output-diagnostics sözleşmeleri sürüm1'dir. Mevcut source-native dış sonuçları ve SQLite/ölçüm v6/backend v2/post-map v1 değişmez; geçmiş kayıtlara yeni alan veya yeni proof yazılmaz. Kullanılmayan veya uydurulmuş bir çevre varsayımı sessizce yok sayılmasın diye source-native context alanları da açık izinli anahtar kümeleriyle denetlenir; bilinmeyen alan ERROR verir.

## Doğruluk ve bölümleme sınırı

A aynı dış varsayımlar, T bağımsız başlangıçlı aynı tam geçiş sistemi ve Pj reset sonrası j fiziksel çıkış eşitliği olsun. A∧T altında her G(Pj)'nin ispatı, G(P1∧…∧P13)'ü verir. Ancak tek bir Pj'nin induction hipotezi, bütün P'lerin birleşik hipotezinden daha zayıf olabilir. Bu yüzden eşdeğer bir tasarımda bile bağımsız çıkış ispatı UNKNOWN/TIMEOUT kalabilir; diğer çıkışların ispatlanmamış eşitliğini assume ederek kapatılmaz.

Bu fark gerçek izole sleep/gate testinde gözlendi: monolithic base+tümevarım PASS; yalnız clk_gated_o yükümlülüğünde base48 PASS, induction 48…0 tüketildi ve native hüküm UNKNOWN kaldı. Bu bir kaynak RTL ihlali değildir. İlk hedefli koşudaki hatalı test beklentisi ve [başarısız log](../artifacts/ec01/development/20261108/targeted_2.log) korundu; test bu strateji sınırını doğru raporlayacak biçimde düzeltildi. Motor UNKNOWN'u PASS/FAIL'e çevirmedi.

Kaynak/native modellerin konservatif, bütün hücreyi kapsayan ardışıl fan-in konileri de raporlanır. D/control feedback izlenir; grafik bir state sınırında kesilmez. Bu sayılar gerçek optimizer sonrası SBY partition büyüklüğü, fiziksel alan veya erişilebilir state sayısı değildir.

[EQY collect/partition başvurusu](https://yosyshq.readthedocs.io/projects/eqy/en/latest/config.html) solo/group/bind/merge/sticky mekanizmaları sunar. İç eşleşme/cutpoint öncüllerini mekanik kapatmadan bunları core kabulüne taşımak uygun değildir; önceki [state-boundary](STATE_BOUNDARY_VALIDATION.md) koşullu lemaları bu öncülleri tek başına kapatmaz. EC-01 güvenli ilk ayrım olarak state kesmeden output projection kullanır; yeni bir EQY core partition teoremi iddia edilmez. [SBY referansı](https://yosyshq.readthedocs.io/projects/sby/en/latest/reference.html) prove/cover/multiclock görevlerini açıklar. [Multi-stage uygulama notundaki](https://yosyshq.readthedocs.io/projects/ap130/en/latest/) belirli bir trace sonu state'ini sonraki başlangıç yapma yöntemi bu bağımsız başlangıçlı genel eşdeğerlik kabulünün yerine kullanılmadı.

## On teknik başlıkta gözlem

| Başlık | Kanıt ve sınır |
|---|---|
| Clock/reset modeli | Root 0011, iki ilk reset çevrimi; dış veri/reset faz koşulları baseline ile aynı; yeni varsayım yok |
| Clock-gating | Root-low latch korunur; iç clock_en veya busy/wake sabitlenmez |
| Generated clock | Gerçek gated clock bağlantısı ve clk2fflogic olay geçmişi korunur; root clock duruşu ayrıca CG-D'dir |
| Latch/geçmiş | Native helper init aynen kalır; fiziksel state başlangıcı zorlanmaz; genel invariant kapanışı açık |
| Sequential correspondence | İç Q eşitliği assume edilmez; yerel ortak-Q lemaları bağımsız core başlangıcına yükseltilmez |
| Induction derinliği | Base24 sonlu kanıttır; Checking/Trying adımları başarılmış sorgu sayılmaz; tümevarımın tüketilmesi ayrıca raporlanır |
| Partition/cutpoint | Bağımsız fiziksel çıkış yükümlülükleri; state cutpoint sayısı sıfır; koniler konservatif ölçümdür |
| Reachability | İki reset cover ve özgün/native replay; genel boot/ISA/liveness değildir |
| Davranış farkı | Kontrollü çıkış inversion gerçek FAIL/replay verir; pozitif TIMEOUT fark ispatı değildir |
| Solver sınırı | Native faz logları ve bütçeler raporlanır; TIMEOUT'tan fonksiyonel fark veya tek başına bir solver kusuru çıkarılmaz |

Bu geliştirme standart doğrulama mühendisliğidir; yeni araştırma algoritması, adaptif engine seçimi veya SCI-E özgünlük iddiası yoktur.

## Koniler ve saat tüketicileriyle somut darboğaz karakterizasyonu

[Gerçek iki modelin koni kaydı](../artifacts/ec01/development/20261108/core_cones.json), 13 fiziksel çıkışın her birinde kaynak state bitlerinin 2368…2433/2438'ini (%97,1…%99,8), native helper/state bitlerinin 5087…5223/5240'ını içerir. Veri/kontrol/saat feedback'i üzerinden geniş bir bağımlılık kapanışı oluşur. Bu, bit hassasiyetli minimal cone veya mutlak bir alt sınır değildir: bütün hücreyi kapsayan analiz özellikle vektör hücrelerinde fazla bağımlılık sayabilir. Yine de çıkış adlarına göre ayırmanın otomatik olarak küçük proof problemleri oluşturmadığını gösterir; gerçek görev süreleriyle birlikte okunmalıdır.

İşlenmiş kaynakta 177 gated-clock ADFF hücresi/2434 bit, üç ungated ADFF biti ve bir root-low latch biti vardır. Controller'ın ungated tüketicisi göz ardı edilmez. SBY'nin gerçek `design_prep.ys` tarifi `clk2fflogic` ve `formalff` dönüşümlerini içerir; modelleme/preparation dosyaları native çalışma dizininde saklanır. Source/native state sayılarının farklılığı tek başına davranış farkı veya alan kazancı değildir.

Mevcut kanıtın ayırdığı durumlar: kaynak-model pozitifinde bütçe dolması; izole sleep çıkışında base geçerken induction'ın tüketilmesi; yalnız kasıtlı negatifte erişilebilir ve özgün-source replay'li işlevsel fark. Pozitifin TIMEOUT'u ne gerçek bir fonksiyonel ihlali kanıtlar ne de sınırsız eşdeğerliği kurar. Eksik çevre varsayımı veya belirli bir solver bug'ı bulunduğu iddia edilmez; bunları gerekçesiz eklemek/değiştirmek yerine açık yükümlülükler korunur.

## Tarihsel bütünlük istisnası — kabul sınırlaması

EC-01 başlangıç denetimi hazırlanırken hata yapıldı: `verify_baseline.py` yalnız son raporunu yeni dizine yönlendirdi, fakat `verify_checkout` çağrısının log dizinini eski `artifacts/validation/20261108T162110Z_5/origin_audit_upstream/` altında bıraktı. Böylece commit/tag/tree/remote/status/tracked için altı `.command.json` yardımcı metadata dosyası yeniden yazıldı. Bu dosyalar ilk çalışmanın zaman/süre bilgilerini içeriyordu. **Tarihsel artefaktları değiştirmeme koşulu bu altı dosyada karşılanmadı.**

[Olay kaydı](../artifacts/ec01/development/20261108/historical_integrity_incident.json) her dosyanın beklenen ilk SHA'sını, gözlenen yeni SHA'sını ve ayrı korunmuş yeni byte kopyasını içerir. İlk [8150 dosyalık SHA listesi](../artifacts/ec01/development/20261108/historical_inputs_sha256.json) değiştirilmedi. Exact SHA eşleşmeli özgün kopya arandı; bulunamadı. Önceki zamanlar tahmin edilerek sahte bir geri yükleme yapılmadı. Bu nedenle tarihsel bütünlük denetimi ERROR olarak raporlanır; native proof/model/replay bütünlüğü ve çalışan testlerden ayrı tutulur.

Native formal kaynakları, ilk miter/model/config kayıtları, karşı örnek/replay dosyaları, kaynak kilidi ve PPA sonuçları bu olaydan etkilenmedi; kendi ilk karmalarıyla denetlendi. 8150 girdinin 8144'ü eşleşir, altı metadata istisnası açıkça saklanır. Önceki 5118 dosyalık tarihsel küme de bu altı yolun dışındadır. Buna rağmen teslimi tüm tarihsel koşulları sağlamış gibi sunmak doğru değildir.

Tekrarını önlemek için [verify_checkout](../scripts/run_cv32e40p_pilot.py) artık dolu bir kaynak-doğrulama log dizinini ilk yazmadan önce reddeder. İki yeni gerçek Git testi eski command metadata'sının byte/SHA düzeyinde değişmediğini ve başka mevcut kayda dokunulmadığını doğrular. Sonraki denetimler yeni UUID dizinlerine gider; [güvenli baseline tekrar denetimi](../artifacts/ec01/development/20261108/verify_baseline_safe.py) eski rapor veya logların üzerine yazmaz. Hatalı ilk denetim kaynağı ve başarısız ilk bütünlük denetim logu da inceleme için korunur.

Depth24, bu dört-fazlı sözleşmede **24 mikro-adım / altı root-clock çevrimidir**; ilk iki çevrim zorunlu reset prefix'idir. Base-case bütün 0…23 prefix'ini, karşılaştırma başlangıcı ise 8…23 adımlarını kapsar. Bu sayı 24 işlemci komutu veya ISA testi anlamına gelmez. Sonraki reset bırakma/yeniden assertion hareketleri sözleşme içinde serbesttir; fairness veya genel boot varsayımı eklenmez.


## EC-01 gerçek sonuçları ve önce/sonra

[Yeni EC-01 sonucu](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/results.json), [çalıştırılan platform sürücüsü](../scripts/run_cv32e40p_ec01.py), [üst log](../artifacts/ec01/development/20261108/core_ec01.log) ve [kanıt denetimi](../artifacts/validation/20261108T181015Z_4/ec01_evidence_audit.json). Sonuç **TIMEOUT**, platform komutu kod2; negatif kontrol başarıyla yakalandığı için bu sonuç PASS'e çevrilmedi.

| Görev | Durum | Gerçek duvar süresi | Derinlik / tamamlanma | Max RSS |
|---|---|---|---|---|
| Taze başlangıç monolithic | TIMEOUT | 60.001694 s | depth24; base=PASS, induction=açık | UNAVAILABLE |
| EC-01 monolithic | TIMEOUT | 60.001833 s | depth24; base=PASS, induction=açık | UNAVAILABLE |
| Taze başlangıç negatif | FAIL | 11.087667 s | depth24; base=FAIL/CEX, induction=CEX için gerekmez | 220244.0 KiB |
| EC-01 negatif | FAIL | 10.535301 s | depth24; base=FAIL/CEX, induction=CEX için gerekmez | 220484.0 KiB |

Bağımsız **13 çıkış yükümlülüğü/113 bit** için durum sayıları `{'TIMEOUT': 13}`; kümülatif SBY prove duvar süresi **780.028128 s**. Her yükümlülük ayrı 60 s bütçe kullanır; bu toplam, monolithic 60 s koşusuyla eşit bütçeli bir hız karşılaştırması değildir. Setup/cover/original replay süreleri ayrıca faz komut kayıtlarındadır; aşağıdaki toplam yalnız çıktı prove komutlarının toplamıdır. RSS alanı 13 yükümlülükte UNAVAILABLE; sayı üretilmedi.

| Fiziksel çıkış | Bit | Durum | Prove duvar süresi (s) | Base / induction | Konservatif kaynak/native state biti |
|---|---:|---|---:|---|---|
| instr_req_o | 1 | TIMEOUT | 60.001863 | PASS / açık | 2368 / 5087 |
| instr_addr_o | 32 | TIMEOUT | 60.001991 | PASS / açık | 2433 / 5223 |
| data_req_o | 1 | TIMEOUT | 60.002577 | PASS / açık | 2368 / 5087 |
| data_we_o | 1 | TIMEOUT | 60.001737 | PASS / açık | 2368 / 5087 |
| data_be_o | 4 | TIMEOUT | 60.001717 | PASS / açık | 2368 / 5087 |
| data_addr_o | 32 | TIMEOUT | 60.001696 | PASS / açık | 2368 / 5087 |
| data_wdata_o | 32 | TIMEOUT | 60.001792 | PASS / açık | 2370 / 5093 |
| irq_ack_o | 1 | TIMEOUT | 60.002314 | PASS / açık | 2368 / 5087 |
| irq_id_o | 5 | TIMEOUT | 60.002360 | PASS / açık | 2368 / 5087 |
| debug_havereset_o | 1 | TIMEOUT | 60.001743 | PASS / açık | 2371 / 5095 |
| debug_running_o | 1 | TIMEOUT | 60.004741 | PASS / açık | 2371 / 5095 |
| debug_halted_o | 1 | TIMEOUT | 60.001644 | PASS / açık | 2371 / 5095 |
| core_sleep_o | 1 | TIMEOUT | 60.001953 | PASS / açık | 2368 / 5087 |

Proven outputs: `[]`. Açık yükümlülükler: `['instr_req_o', 'instr_addr_o', 'data_req_o', 'data_we_o', 'data_be_o', 'data_addr_o', 'data_wdata_o', 'irq_ack_o', 'irq_id_o', 'debug_havereset_o', 'debug_running_o', 'debug_halted_o', 'core_sleep_o']`. Tanılar yeni bir reachable core FAIL üretmedi; kasıtlı core_sleep_o bozulması hem monolithic hem tek-çıkış kontrolünde gerçek FAIL ve özgün kaynak/native replay PASS verdi. Bütün ilk kaynak/model/miter/config/native-src ve replay girdileri, native loglar ve assume listeleri yeniden doğrulandı. Pozitif iki reset cover ve iki özgün/native replay PASS kaldı.

Doğrudan loglar: [pozitif prove](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/positive/proof/prove.log), [induction](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/positive/proof/prove/engine_0/logfile_induction.txt), [tam çıktı tanısı](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/positive/output_diagnostics/diagnostics.json), [negatif prove](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/negative/proof/prove.log), [özgün/native negatif replay](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/negative/failure_replay/replay_result.json), [tek-çıkış negatif](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/negative/output_diagnostics/core_sleep_o/obligation_result.json). Bu kayıtlar örneklenmiş ilerlemeyi yerel aşama olarak gösterir; TIMEOUT'u işlevsel FAIL olarak kullanmaz.

## Testler ve regresyon

İlk hedefli koşu 42 passed (5.10 s); genişletilmiş ikinci koşu **83 passed/1 failed** (15.90 s) verdi. Hata, sleep/gate global PASS'inden tek-çıkış induction PASS'i bekleyen test varsayımıydı. Yerine gerçek UNKNOWN/induction-exhaustion ve kısmi kapsam kabulü denetlendi; motorun ispat koşulu daraltılmadı. Son odaklı koşu **85 passed** (15.79 s), hata/skip yok. [Ara odaklı log](../artifacts/ec01/development/20261108/targeted_3.log) / [JUnit](../artifacts/ec01/development/20261108/targeted_3.xml). Ardından tarihsel yardımcı metadata yazma hatası için source-verification dizin koruması ve iki test eklendi. Son odaklı koşu **97 passed** (17.76 s); ilk tam koşu ayrıca 426 passed (572.72 s) olarak korunur. Nihai kod aşağıdaki 428-test tam regresyonda sınandı.

Nihai tam `bash scripts/run_checks.sh`: **428 passed**, failures/errors/skipped=0, **548.17 s**, gerçek kod0/PASS_WITH_WARNINGS. Önceki 392 +36 yeni test. Temel komutun dış ek core-event/state-boundary pilotları NOT_RUN; pytest mevcut gerçek araç fixture'larını ve yeni native tanı/negatif kontrolleri çalıştırdı. Ayrı EC-01 core komutu kod2/TIMEOUT'tur. [Pytest](../artifacts/validation/20261108T181015Z_4/pytest.log), [JUnit](../artifacts/validation/20261108T181015Z_4/pytest.xml), [özet](../artifacts/validation/20261108T181015Z_4/summary.json), [tam log](../artifacts/ec01/development/20261108/full_checks_final.log), [regresyon/PPA denetimi](../artifacts/validation/20261108T181015Z_4/ec01_regression_audit.json).

Yedi teknoloji deneyinin referans/geçerli aday bütün metrik sözlükleri önceki 392-test koşusuyla aynı; 14 mapped-netlist/binding PASS ve yedi gerçek negatif replay korundu. Core generic 24795/24938 ve 236 lint tanısı aynı; uyarılar bastırılmadı. 8150 tarihsel dosyanın 8144'ü SHA ile eşleşti; altı yardımcı Git komut metadata dosyası için historical_integrity=ERROR olay kaydında açıktır. 341 upstream dosya/Git kilidi ve bütün native proof/model/replay bağları sağlamdır. Ölçüm/Liberty/SDC değiştirilmedi. [Son dosya/bağlantı denetimi](../artifacts/validation/20261108T181015Z_4/completion_checks.json).

Çalıştırılan ana komutlar:

```bash
.venv/bin/python -B -m artifacts.ec01.development.20261108.verify_baseline_safe artifacts/validation/20261108T162110Z_5
.venv/bin/python -B -m artifacts.ec01.development.20261108.reproduce_baseline
.venv/bin/python -B -m pytest -q tests/test_proof_diagnostics.py tests/test_native_preparation.py tests/test_native_formal.py tests/test_cv32e40p_pilot.py --basetemp=artifacts/ec01/development/20261108/targeted_final_workspace --junitxml=artifacts/ec01/development/20261108/targeted_final.xml
bash scripts/run_checks.sh
.venv/bin/python -B -m scripts.run_cv32e40p_ec01 --baseline-result artifacts/ec01/baseline/20261108T174000Z_8805be98/results.json --timeout-seconds 60 --depth 24
```

Tekrar için yeni basetemp/çıktı dizini seçilmelidir; tarihsel çalışma alanları üzerine yazılmaz. Ham native SBY komutları, çalışma dizini, sürüm/config ve ilk hash kaydı her faz JSON'undadır.

## Değişen dosyalar, kabul kapıları ve tek sonraki iş

Çalışan kod: [native_preparation.py](../rtl_engine/native_preparation.py) — izinli context ve değişmeyen varsayımlı output tanıları; [proof_diagnostics.py](../rtl_engine/proof_diagnostics.py) — aşama/koniler/tam kapsam özeti; [run_cv32e40p_ec01.py](../scripts/run_cv32e40p_ec01.py) — kaynak kilitli taze pilot ve negatif kontrol; [run_cv32e40p_pilot.py](../scripts/run_cv32e40p_pilot.py) — dolu source-verification log dizinine yazmayı reddeden koruma; [pilot testleri](../tests/test_cv32e40p_pilot.py) — iki yeni metadata değişmezliği testi; [native testleri](../tests/test_native_preparation.py) — 16 ek gerçek/hatalı-girdi kontrolü; [tanı testleri](../tests/test_proof_diagnostics.py) — 18 yeni test. EDARunner'ın mevcut `**options` arayüzü kullanıldı; yeni framework/strateji/multicore/LLM kodu yok.

Belgeler: bu rapor, AGENTS, PROJECT_SCOPE, RESEARCH_CONTRACT, architecture, development, NATIVE_ORIGIN_VALIDATION, overview, validation_results ve README. Upstream/referans RTL, native ispat/model/replay artefaktları, varsayılan monolithic ispat ve PPA kabulü korunur; altı yardımcı metadata istisnası teslimin tarihsel-bütünlük koşulunu eksik bırakır.

| Kapı | Güncel durum | Kabul sınırı |
|---|---|---|
| CG-A | PASS | Önceden kabul edilmiş dört-fazlı gate modeli; tam regresyonda yeniden çalıştı |
| CG-B | PASS | İzole cluster=0 sleep/gate; tam regresyonda yeniden çalıştı |
| CG-C | PARTIAL | Envanter/leaf kanıtları var; unbounded core/source-native safety açık |
| CG-D | NOT_RUN | Dış root-clock duruşu |
| CG-E | NOT_RUN | Teknoloji ICG/generated-clock STA |

Tam çekirdek eşdeğerliği/ISA/protokol/PPA veya yeni algoritma seçimi yapılmadı. Monolithic ve çıkış yükümlülükleri bu bütçede açık kaldı; daha fazla bağımsız çıkışa ayırmanın mevcut geniş feedback konilerinde ölçeklenebilirlik sağladığı gösterilemedi.

**Tek sonraki mühendislik işi:** root/gated clock ile latch/sample-history durumları arasındaki aday invariant ilişkilerini önce bağımsız, başlangıç/reset kapsamı açık **assert yükümlülükleri** olarak kanıtlamak; yalnız kapatılmış lemalarla mevcut core miter'ını güçlendirmek. İç Q/enable eşitliği assume edilmez ve önceki ortak-Q kesit PASS'i bu kapanışın yerine geçmez. Bu doğrulama işi SCI-E araştırma algoritması seçimi değildir.

## Core'da tamamlanmamış query ile tüketilmiş induction ayrımı

13 görev native olarak TIMEOUT kalsa da aynı iç olayı yaşamaz: `debug_halted_o` için [induction logu](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/positive/output_diagnostics/debug_halted_o/proof/prove/engine_0/logfile_induction.txt) 24…0 denemelerini, 41. saniyede `Temporal induction failed!` ve ardından `trace_induct.vcd` yazımını gösterir. [Görev logu](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/positive/output_diagnostics/debug_halted_o/proof/prove.log), trace yazımı sürerken dış süre sınırının süreci sonlandırdığını kaydeder. Base24 PASS'tir; bu induction izi erişilebilir başlangıçtan CEX değildir ve özgün RTL FAIL diye replay edilmez.

Yeni progress kaydı bu durumda aynı anda native_status=TIMEOUT ve induction_exhausted=true tutar; native hükmü değiştirmez. Diğer 12 yükümlülükte induction tamamlanması/tüketilmesi gözlenmeden süre dolmuştur. Bu bulgu, her TIMEOUT'u yalnız aynı tür solver gecikmesi olarak yorumlamamayı sağlar; en az bu çıkışta mevcut induction hipotezlerinin yeterli olmadığı gözlenmiştir. Genel fonksiyonel eşdeğerlik veya belirli bir invariantın yeterliliği yine kanıtlanmış değildir.

## Sonraki yerel lemma adımının sonucu

[8 Kasım native history çalışması](NATIVE_HISTORY_VALIDATION.md) dört bağımsız tek-model sample/gate/latch assert ailesini kapattı. İlk keyfî gate durumuna ilişkin açık düşük-faz geçmişi öncülü korundu. Ek assert ile tam fiziksel kaynak/native köprü base24 PASS/induction TIMEOUT kaldı; çapraz-model state hizalaması ve CG-C kabulü açık. Bu belgeye ait428-test/EC-01 denemeleri tarihsel olarak korunur.
