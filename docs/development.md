# Geliştirme ve kullanım

## Asenkron EDA API

Yerel `serve` komutu aşama profillerini, iş durumunu, iptali ve kayıtlı EDA kanıtlarını HTTP üzerinden sunar. Kullanım ve test edilmiş uç noktalar backend API sözleşmesinde yer alır. [API sözleşmesi](ACADEMIC_DEMO_BACKEND_API.md).

## Görev bazlı modeller

`optimize --model-routes model_routes.json` ile üretim, isteğe bağlı onarım ve inceleme sağlayıcıları seçilir. İzinli uzak uç noktalar için `--allow-remote-source` gerekir. Yerel çift model demosu `scripts.run_local_model_demo` komutuna `--review` eklenerek çalıştırılır. [Manifest örneği ve canlı kanıtlar](ACADEMIC_DEMO_PHASE_C.md).

## Kaynağa bağlı modül analizi

```bash
bash scripts/run_engine.sh inspect-design configs/hierarchical_datapath_validation.json \
  --target-file rtl/bitwise_unit.sv
```

Komut referansı gerçek Yosys/Slang ile elaborate eder. Stdout'taki JSON, her koşunun yeni dizinini ve `hardware_knowledge.json` ile isteğe bağlı `analysis_plan.json` dosyalarının SHA-256 kayıtlarını içerir. Bu komut için formel ve ölçüm `NOT_RUN` kalır. `optimize` aynı yapısal bilgiyle kanıta bağlı `READY` planı oluşturur. [Veri modeli ve kapsam](HARDWARE_KNOWLEDGE_LAYER.md).

## Yerel modelle üretim ve onarım

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode generation --candidates 3
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode repair --candidates 4
```

Bu komutlar `configs/demo_local_model.lock.json` girdilerini doğrular ve geçici çevrimdışı CPU servisini kullanır. `optimize` mevcut bir yerel servis için `--llama-model` ve `--llama-port` kabul eder. Model sağlayıcıları varsayılan olarak `--strategy iterative` çalışır. SERVER veya CLOUD kipi için `--provider-endpoint` ve `--allow-remote-source` gerekir. Anahtarın değeri ortamdan okunur, komuta yalnız `--provider-key-env` ile değişken adı verilir. [Canlı deneyler ve sağlayıcı sınırları](ACADEMIC_DEMO_PHASE_B.md).

## Akademik demo Faz A

```bash
bash scripts/run_engine.sh optimize configs/alu4_ppa_validation.json --target-file reference.sv
bash scripts/run_engine.sh optimize configs/cv32e40p_compressed_decoder_rv32imfc.json \
  --target-file rtl/cv32e40p_compressed_decoder.sv --objective timing --max-area-um2 255
```

Varsayılan alan hedefi manifestteki varış süresi, setup ve hold koşullarını kullanır. Zamanlama hedefi bunlara bir alan üst sınırı ekler. `--max-candidates`, `--runtime-seconds` ve `--candidate-seconds` bütçeyi belirler. Ctrl+C iptal isteği verir. Komut stdout'a JSON, benzersiz koşu klasörüne log ve snapshot, mevcut SQLite'a deney kaydı yazar. Bir iyileşme bulunmazsa `NO_IMPROVEMENT` ile referansı korur. [Komutlar, sağlayıcı ve kanıt ayrıntıları](ACADEMIC_DEMO_PHASE_A.md).

## Koşullu state-port ispatı

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_role_implications
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_state_implications.py
```

Pilot `configs/cv32e40p_role_implications.json` içindeki dondurulmuş ilk normalizasyon/cross-history SHA'larını denetler ve yeni `artifacts/transition_closure/pilot/<UTC_UUID>/` dizinine yazar. Bu deney yeni tam-core RTL elaborasyonu değildir; önceki kaynak/araç zincirine bağlı frozen native modellerde yeni gerçek SBY koşularıdır. Pozitif proof, aktif/değer/reset cover'ları ve bilinen gözlem negatifleri olmadan pilot PASS vermez. PASS yalnız koşullu ilişkiyi ispatlar;83 Q bitinin eşitliğini veya tam-core kabulünü kapatmaz. [API, negatiflerin kapsamı ve açık işler](STATE_IMPLICATIONS_VALIDATION.md).

## Root-clock ve gerçek ICG pilotu — 1 Aralık 2026

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_clock_extension
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_clock_extension --root-only
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_clock_extension.py
bash scripts/run_checks.sh
```

Tam pilot yeni `artifacts/clock_extension/runs/<UTC_UUID>/` dizininde kaynak/proof/cover/özgün replay, gerçek mapped netlist/Liberty ve generated-clock STA sonuçlarını saklar. `--root-only` teknoloji kapısını NOT_RUN bırakır. Başarılı exit0 **yalnız COREV_CLUSTER=0 izole sleep + 8-bit gated kayıt probunu** kabul eder; CG-C PARTIAL, full_core_acceptance/source_equivalence NOT_RUN kalır. Eksik araç/hatalı kütüphane/eksik generated clock başarı değildir. Genel `verify-sequential`, v6 ölçüm ve SQLite şeması aynı kalır. Yeni 21 test tam pytest kontrolüne dahildir; güncel 645-test koşusu geçti. [Gerçek sonuçlar ve açık tam-core işi](ROOT_CLOCK_TECHNOLOGY_VALIDATION.md).

## Günlük kullanım

Proje kökünde sanal ortamı etkinleştir:

```bash
source .venv/bin/activate
```

Bir örneği değerlendir veya geçmişi görüntüle:

```bash
python -m rtl_engine evaluate configs/alu4_validation.json
python -m rtl_engine evaluate configs/mux8_validation.json
python -m rtl_engine evaluate configs/hierarchical_datapath_validation.json
python -m rtl_engine list
python -m rtl_engine show <deney_kimliği>
python -m rtl_engine compare <ilk_kimlik> <ikinci_kimlik>
```

Sanal ortamı elle etkinleştirmeden giriş:

```bash
bash scripts/run_engine.sh evaluate configs/alu4_validation.json
```

Bütün testler ve gerçek ALU/seçici/çok dosyalı deneyler ile sabit CV32E40P pilotu:

```bash
bash scripts/run_checks.sh
```

Son toplu kontrolün konumu `artifacts/validation/latest.json` içindedir. Aday sonucu, ham loglar ve sentez istatistikleri ilgili deneyin `REPORT.md` ve `results.json` dosyalarından açılır.

Yalnız Python testleri için `python -m pytest -q` kullanılabilir. Araçlar eksikse entegrasyon testleri açıkça SKIPPED gösterebilir; bu EDA kanıtı değildir. Tam kontrol betiği atlanan testleri başarı olarak kabul etmez.

## CV32E40P pilotu

Sabit dış kaynak [third_party/cv32e40p](../third_party/cv32e40p/) altındadır; klonlama ve lisans açıklaması [third_party/README](../third_party/README.md) içindedir. Yeni makinede tam kontrolden önce bu checkout gerekir. Bütün dosyalar ve gerçek Git commit'i kilitle karşılaştırılır; upstream üzerinde değişiklik yapma.

```bash
bash scripts/run_cv32e40p_pilot.sh
```

Bu komut kaynak doğrulama → araç kontrolü → çekirdek lint/elaborasyon/generic sentez → popcount blok EQY pozitif/negatif/replay adımlarını çalıştırır. Son pilot `artifacts/platforms/cv32e40p/latest.json` içindedir. `PASS_WITH_WARNINGS`, süreçlerin tamamlandığını ve lint tanılarının açık olduğunu gösterir; temiz lint, çekirdek proof'u veya fiziksel PPA değildir. Eksik kaynak/araç veya başarısız aşama ERROR üretir. Sonuçların ve ölçüm modelinin ayrıntısı [CV32E40P_PILOT](CV32E40P_PILOT.md) belgesindedir.

## Sıralı formel doğrulama — F4-A

```bash
bash scripts/run_engine.sh verify-sequential configs/sequential_counter_validation.json
```

Bu ayrı komut; tek yükselen kenarlı saat, senkron başlangıç reset dizisi, keyfî ilk DUT durumu, çevre sabitleri ve karşılaştırılacak çıkışları açıkça tanımlayan sözleşme ister. SBY/Bitwuzla başlangıç kontrolü ve tümevarım, ayrı reset-sonrası cover ve FAIL halinde özgün RTL snapshot'ları üzerinde Icarus/vvp tekrarı kullanılır. Asenkron/türetilmiş saat, bellek/latch ve çevrim kayması desteklenmez. Genel `evaluate` kombinasyonel kalır.

Ölçümsüz sıralı manifestin `kind` alanı `sequential_equivalence`, giriş sürümü 1, sonuç sürümü 3'tür. `proof_context` ve karması kaydedilir; ölçüm/aday seçimi NOT_RUN, `best=null` kalır. Sıralı proof'u generic hücre karşılaştırması gibi `compare` ile kullanma. İsteğe bağlı senkron teknoloji ölçümü aşağıdaki güncel v6 akışıdır. Komut bütün kontrollerin gerçek beklentileri karşılanırsa 0 döner; UNKNOWN/TIMEOUT/ERROR veya yanlış beklentide başarısız olur. Alanlar, sınırlar ve gerçek loglar [SEQUENTIAL_VALIDATION](SEQUENTIAL_VALIDATION.md) içindedir.

## Asenkron reset ve gerçek IP — F4-B

```bash
bash scripts/run_engine.sh verify-sequential configs/asynchronous_counter_validation.json
bash scripts/run_cv32e40p_sequential.sh
```

Asenkron giriş sürümü 2/sonuç sürümü 4, açık dört fazlı `proof_context.timing` ve `after_settle_each_microstep` örneklemesini zorunlu tutar. `initial_cycles` tam saat çevrimi sayısıdır; depth global adım sayısıdır. Reset düşük sabit fazda bırakılır, veri/reset kenarlarda sabit tutulur. Eski senkron girişe yalnız `kind=asynchronous` yazmak bu desteği açmaz. SBY clk2fflogic kullanır; Icarus replay saat dahil bütün girdileri denetler. [Tam zaman koşulları ve gerçek kanıtlar](ASYNCHRONOUS_VALIDATION.md).

Gerçek OBI kontrolünde platform komutu kaynak kilidini önce/sonra doğrular; `artifacts/platforms/cv32e40p_sequential/latest.json` son girişime işaret eder. Blok sonucu SQLite geçmişinde `cv32e40p_obi_sequential_validation` adındadır. Bu komut tam kontrol akışına dahildir. Clock-gating/tam çekirdek/protokol ispatı veya fiziksel ölçüm değildir; senkron/asenkron proof koşuları ölçüm gibi karşılaştırılamaz.

## Teknoloji eşlenmiş alan ve zamanlama

```bash
bash scripts/run_engine.sh evaluate configs/alu4_ppa_validation.json
bash scripts/run_engine.sh evaluate configs/mux8_ppa_validation.json
bash scripts/run_engine.sh verify-sequential configs/sequential_counter_ppa_validation.json
bash scripts/run_engine.sh evaluate configs/cv32e40p_popcnt_ppa_validation.json
```

Dördünü kaynak doğrulamasıyla birlikte çalıştırmak için:

```bash
bash scripts/run_ppa_checks.sh
```

Bu komut `run_checks.sh` içinde de çalışır. `artifacts/ppa/latest.json` toplu rapora, rapor mevcut SQLite deneylerinin `REPORT.md/results.json` dosyalarına işaret eder. CV32E40P'nin kilitli 341 dosyası önce/sonra doğrulanır. Yeni deney/depo altyapısı kurulmadı.

Manifestin isteğe bağlı `measurement` alanı teknoloji JSON'u, SDC, clock, ABC sürücü/yük/hedef ve alan/timing amacı ister. [ALU manifesti](../configs/alu4_ppa_validation.json), [teknoloji profili](../configs/technology/nangate45_typical.json) ve [sözleşme](PPA_MEASUREMENT_CONTRACT.md) örnektir. Güncel kayıt v6 olur; generic metrikler ayrı kalır. Senkron sayaçta generic sentez NOT_RUN, teknoloji mapping ve FF alanı ayrıca kaydedilir. Asenkron/gated-clock STA bu aşamada reddedilir.

Formal FAIL/UNKNOWN/TIMEOUT/ERROR adayı ölçülmez. Başarılı fakat kötü aday veya eşitlikte referans kalır; `status=PASS` kontrol akışının kabulü, `optimization_success` iyileşme kararıdır. `delay_ns` giriş gecikmesi dahil max data arrival'dır. İlk 10 ns/ideal clock SDC ve 5 ns arrival sınırı deney varsayımlarıdır; hedef donanım için açıkça güncelle. Koşulu değiştirince eski/yeni `compare` reddedilir. Gerçek alan/zamanlama ve hata kontrolleri [PPA_VALIDATION](PPA_VALIDATION.md) içindedir.

Her trial'ın `technology/` dizininde mapping/STA scriptleri, ham loglar, hücre istatistikleri, netlist, setup yolları, metrikler ve CPU/RAM kayıtları bulunur. Yerel OpenSTA/Nangate45 kurulum tarifi [TECHNOLOGY_TOOLCHAIN](TECHNOLOGY_TOOLCHAIN.md) belgesindedir. Güç, fiziksel alan ve post-route/sign-off ölçülmez.

Güncel ölçümde `technology/postmap/` zorunludur: gerçek netlist.v/JSON/alan/port tutarlılığı, aynı Liberty'den kullanılan hücre modelleri ve her RTL snapshot'ının kendi netlistine SBY/Bitwuzla ispatı yapılır. Kaynak adayı RTL proof'u bundan ayrıdır. Referans baseline da post-map kapısından geçer. Eksik/blackbox/tri-state model, UNKNOWN/TIMEOUT/ERROR veya ilk mapping/proof hash farkı STA/ana PPA üretmez. Sabit dosya sonradan değişirse ölçüm geçersiz olur; ilk hash üzerine yazılmaz. [Gerçek olumlu/olumsuz kayıtlar](POSTMAP_VALIDATION.md). Başlatma komutları değişmedi; ek flag veya opt-out yoktur. v5 geçmişi v6 ile aynı bağlam sayılmaz ve yeniden yazılmaz.

Mevcut tek-saat/latch kısıtları sürer. Çekirdek clock-gating/reset genişlemesi [CG-01 sözleşmesinde](CORE_INTEGRATION_PROOF_CONTRACT.md) kapılara ayrıldı. 31 Ekim'de `verify-clock-gate` ile CG-A modeli, ardından özel pilotla CG-B izole sleep/gate doğrulandı; genel gated-clock/core proof'u uygulanmadı. Ardından CG-C envanter/decoder fizibilitesi uygulandı; CG-C PARTIAL kalır. Bütün-top olay/bütçe deneyi ardından yapıldı; sınırsız proof TIMEOUT kaldı. Sonraki iş tümevarım/backend fizibilitesidir.

## Yeni RTL deneyi

### Kaynağa bağlı lint tanılarının kabulü

Varsayılan lint kuralı değişmedi: mevcut `DECLFILENAME` istisnası dışındaki uyarılar analizi durdurur. Kombinasyonel v1/v2 manifestlerinde ortak IP paketindeki kullanılmayan sabitler için isteğe bağlı, kendi `schema_version=1` alanını taşıyan `lint_policy` eklendi. İlk sürüm yalnız `UNUSEDPARAM` kabul eder; kural açık kaynak dosyası, SHA-256, azami tanı sayısı ve gerekçe ister. Sıralı manifestlere bu alan eklenmedi. [Gerçek çözücü manifesti](../configs/cv32e40p_compressed_decoder_rv32imc.json) örnektir. Kütüphanenin bütün uyarılarını kapatan `-Wno-UNUSEDPARAM` kullanılmaz; ham Verilator tanıları korunur.

Kuralın kapsadığı dosyanın değişmesi, sayı sınırının aşılması, başka dosyadaki tanı veya yeni mantık uyarısı `ERROR` üretir. Başarılı süreçte kabul edilmiş tanı varsa `PASS_WITH_WARNINGS`, `lint_clean=false` yazılır. Bu, temiz lint değildir. Tanılar, kabul gerekçeleri ve reddedilen tanılar sonuç JSON'unda ayrıdır. Araç hata/timeout'u kabul kuralıyla başarıya çevrilemez. Politika config/ölçüm/karşılaştırma bağlamına dahildir; eşdeğerlik ispatı yerine geçmez.

### Gerçek sıkıştırılmış komut çözücüsü ve çekirdek entegrasyon denemesi

```bash
bash scripts/run_cv32e40p_decoder.sh
```

Bu komut üç FPU/ZFINX ayarında mevcut `evaluate` akışını çalıştırır; blok formal ve alan/STA kontrolleri geçerse FPU kapalı çekirdek snapshot'ında tek çözücü dosyasını kontrol adayıyla değiştirir. Upstream kaynaklar değiştirilmez. Mevcut F3 adaptörüyle referans/adayı lint/elaborasyon/generic sentezden geçirir; hedef instance ve isimlendirilmiş üst bağlantıları karşılaştırır. Diğer 28 dosya ve bütün upstream kilidi denetlenir. `run_checks.sh` bu pilotu da içerir.

Son girişim `artifacts/platforms/cv32e40p_decoder/latest.json` içindedir. Bu bir entegrasyon fizibilite kontrolüdür: tam çekirdek eşdeğerliği, ISA doğrulaması ve çekirdek teknoloji PPA'sı `NOT_RUN` kalır. Çekirdek snapshot'ındaki dosya karmaları, blokta gerçekten kanıtlanan referans/aday karmalarına önce/sonra bağlanır. Adayın kaynak değişimi kontrolünden geçmesi optimizasyon olarak seçildiği anlamına gelmez. [Gerçek sonuç raporu](CV32E40P_DECODER_PILOT.md).

`benchmarks/` altında referans ve adayları sakla. `configs/` altındaki örnek manifesti kopyalayıp ad, üst modül, kaynaklar ve parametreleri değiştir. Kaynak yolları JSON dosyasının dizinine göre çözülür. Manifestte shell veya EDA komutu tanımlanmaz. Yeni deney için Python kodunu değiştirmek gerekmez.

Tek dosyalı v1 JSON'ları geçerlidir. Çok dosyalı v2 örneği [hierarchical_datapath_validation.json](../configs/hierarchical_datapath_validation.json) dosyasındadır:

| Alan | Anlamı |
|---|---|
| `reference.root` | Manifest dizinine göre kaynak kökü |
| `reference.files` | Derleyiciye aynı sırayla verilen `.sv/.v` dosyaları |
| `reference.dependencies` | Derlenmeyen ama snapshot'a alınan header dosyaları |
| `reference.include_dirs` | Kaynak köküne göre include arama dizinleri |
| `reference.defines` | Komut içermeyen basit makro token'ları veya tamsayılar; null değerde yalnız makro adı |
| `reference.revision` | Kullanıcının bildirdiği sürüm etiketi; gerçek git commit doğrulaması değildir |
| `candidates[].overrides` | Referansta beyan edilmiş dosya → alternatif dosya; kalan dosyalar korunur |
| `candidates[].source_set` | Override yerine tam aday kaynak kümesi; ikisi aynı adayda birlikte kullanılmaz |
| `frontend` | `yosys` veya `slang`; otomatik fallback uygulanmaz |

Tüm literal include bağımlılıklarını, iç içe include'lar dahil beyan et. Pasif preprocessor dalında bulunan literal include da bu ilk sözleşmede beyan edilmelidir. Dinamik/makro include ve göreli dosya adlarında boşluk henüz desteklenmez. Kök dizinin yolu ise boşluk içerebilir; araçlara snapshot içindeki güvenli göreli yollar verilir.

Slang, kurulu OSS CAD Suite içinden yüklenir; paket/import örneği bu ön yüzle test edilmiştir. `--keep-hierarchy` seçeneği kurulu araç yardımında deneysel olarak işaretlidir; gerçek IP'de uyumluluk ayrıca ölçülecek. Plugin yoksa deney ERROR olur. Ön yüz komutu, plugin karması ve araç sürümleri loglarda tutulur. [Ön yüzün birincil kaynağı](https://github.com/povik/sv-elab).

Bir trial'ın `hierarchy.json` dosyası grafiği, `source_manifest.json` kaynak karmalarını, `results.json` değişen dosya ve tanım-instance eşlemesini gösterir. `best_source_set.json` kazanan tam kaynak kümesine işaret eder; çok dosyalı sonucu tek bir `.sv` dosyası gibi kullanma. Resolve edilmiş konfigürasyon dosyası denetim kaydıdır; doğrudan girdi manifesti şemasıyla aynı nesne değildir.

Sonuç kayıtları v2'ye geçti; mevcut SQLite tabloları JSON alanlarıyla uyumludur. Tarihsel v1 sonuçlar değiştirilmedi. Kaynak-kümesi kimliği ve okuma/sentez tarifi değiştiğinden eski/yeni ölçüm bağlamları uyuşmuyorsa karşılaştırma açıkça reddedilir.

Desteklenen kapsam ve kabul kuralları [mimari belgesinde](architecture.md) açıklanır.

## Araç ortamı

Kurulu paket: YosysHQ OSS CAD Suite 2026-10-25, linux-x64. Araçlar `.tools/oss-cad-suite/`, Python ortamı `.venv/` altındadır. `scripts/environment.sh`, yalnız başlatılan süreçler için araç yolunu ayarlar; sistem paketleri ve kabuk başlangıç dosyaları değişmez.

[Sabit paket sürümü ve indirme adresi](../configs/eda_toolchain.lock.json), [kurulum kaydı](../artifacts/environment/toolchain_installation.json), [Python bağımlılıkları](../requirements-dev.txt).

Yeni Linux x64 makinede: lock dosyasındaki resmî arşivi indir, boyut/SHA-256 değerini doğrula ve `.tools/` dizinine aç. Tam kontrolün teknoloji aşaması için [OpenSTA/Nangate45 ek ortamını](TECHNOLOGY_TOOLCHAIN.md) ve sabit CV32E40P checkout'unu da hazırla. Ardından:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -r requirements-dev.txt
bash scripts/run_checks.sh
```

Paket SHA-256 değeri: `4de9b4fe89a368f765aa7fc25b9f71ec9b337a54d76166eafd9e810da90f781e`. Kurulumdan kalan indirme kopyası disk temizliği sırasında kaldırıldı; sabit URL, doğrulama değeri ve kurulu araçlar korunuyor. Lisans dosyaları araç dağıtımında tutulur.

## Clock-gate model doğrulaması — CG-A

```bash
bash scripts/run_cv32e40p_clock_gate.sh
bash scripts/run_engine.sh verify-clock-gate configs/cv32e40p_clock_gate_validation.json
```

İlk komut sabit upstream Git/dosya kaynaklarını önce/sonra denetler ve genel model doğrulayıcısını çağırır; ikincisi manifesti doğrudan çalıştırır. İkisi de mevcut SQLite/run kayıtlarını kullanır. Tam `bash scripts/run_checks.sh` artık kaynak kilitli CG-A pilotunu da içerir. Ayrı clock-gate giriş/sonuç v1, mevcut kombinasyonel veya sıralı sözleşmeleri genişletmez.

Olumlu model için base+tümevarım, sekiz cover ve özgün kaynak event replay gerekir; üç kasıtlı hatalı kontrol seçim dışıdır. COMBDLY tanısı SHA/dosya/tek-tanı/gerekçe bağlı referans kabulüyle saklanır; PASS_WITH_WARNINGS temiz lint değildir. Genel lint politikasına yeni waiver eklenmez. Bu kipte sentez/ölçüm/seçim yoktur; CG-B sleep/reset, tam çekirdek veya teknoloji ICG/STA kapsamı değildir. [Sonuç ve loglar](CLOCK_GATE_VALIDATION.md).

## Sleep unit + clock-gate doğrulaması — CG-B

```bash
bash scripts/run_cv32e40p_sleep.sh
bash scripts/run_checks.sh
```

Pilot sabit 341 upstream dosyasını önce/sonra doğrular, taze CG-A bağımlılığını çalıştırır ve mevcut SQLite'a sleep/gate deneyini ekler. `configs/cv32e40p_sleep_pilot.json` v1 frontend/lint/source bağlamını; model manifesti F4-B reset/zaman girdisini tanımlar. Model manifestini tek başına genel `verify-sequential` ile çalıştırmak gated-clock desteği açmaz; dar CG-B yapısal kabulü özel adaptöre aittir.

15 named cover ve bütün native cover izleri replay edilmelidir. Orijinal sleep/gate kaynakları ve generic model korunur; ayrı üç bozuk RTL kontrolü source+replay FAIL verir. Senkron-reset bozulması ayrıca en az iki çevrim durmuş gated saat sırasında kenarsız resetle doğrulanır. Lint tanıları trial/dosya/SHA/adet/gerekçe ile saklanır; temiz lint, teknoloji mapping veya güç sonucu üretilmez. [Kanıtlar ve sınırlar](SLEEP_UNIT_VALIDATION.md).

## Çekirdek saat/reset envanteri ve decoder fizibilitesi — CG-C

```bash
bash scripts/run_cv32e40p_integration.sh
```

Bu komut taze decoder/sleep bağımlılıklarını çalıştırır; `--decoder-result` ve `--sleep-result` açık sonuç dosyalarıyla bunları yeniden kullanabilir. Tam `run_checks.sh` kendi taze bağımlılıklarını geçirir. Gerçek core elaborasyonunda bütün desteklenen state hücrelerinin saat/reset bağlantıları çıkarılır; decoder leaf'i native JSON'dan alınıp bütün girdilerde ispatlanır ve negatif özgün RTL'de replay edilir. SQLite kaydı karşılaştırma/seçim dışıdır.

CG-C PARTIAL, core_equivalence NOT_RUN kalır: bu komut tam core olay ispatı veya CG-B varsayımlarının feedback'te kapanışı değildir. [Kanıt ve sınırlar](CORE_INTEGRATION_FEASIBILITY.md).

## Bütün çekirdek çıkışlarında deneysel olay proof'u

```bash
bash scripts/run_cv32e40p_core_event.sh
bash scripts/run_checks.sh --include-experimental-core
```

İlk komut varsayılan taze bağımlılıkları çalıştırır; `--integration-result` hash-verified açık CG-C kaydını kullanabilir. sv2v proje içinde sürüm/SHA kilitlidir; özgün snapshot'ların Verilog dönüşümü dört-değerli Icarus replay'ine gider. Genel sentez/F4 tarifi veya PATH değişmez. Eksik araç, bozuk karma veya kaynak ERROR kalır.

TIMEOUT/UNKNOWN kod 2'dir; sınırsız ispat tamamlanmış veya tasarım çürütülmüş sayılmaz. Ek bayraklı tam kontrolde temel regresyon kabulü `baseline_summary.json`/`latest.json`, bütün deney durumu `summary.json`/`latest_attempt.json` içinde ayrıdır. Bayraksız temel kontrol davranışı korunur; pytest yeni gerçek native kontrolleri de çalıştırır. [Gerçek engeller ve proof sınırları](CORE_EVENT_VALIDATION.md).

## Dosya düzeni değişikliği — tarihsel açıklama

Eski haftaya özel paket, mükerrer belgeler ve komut kopyaları etkin yapıdan kaldırıldı. RTL içerikleri korundu; yanıltıcı `alu8_*` adları `benchmarks/alu4/` altındaki açıklayıcı adlarla değiştirildi. Testler tek dizinde toplandı; SBY/Bitwuzla ve hata durumu kontrolleri entegrasyon testlerine taşındı.

Önceki kod ve bütün eski kanıtlar SHA-256 kaydı bulunan tek arşivde saklanıyor. Taşıma/silme listesi [düzenleme manifestinde](../artifacts/archive/reorganization_manifest.json); tarihsel dosyalar [arşiv açıklamasında](../artifacts/README.md).

1 Kasım v2 notu: aynı core-event komutları artık scan-independent `normal_fetch_no_scan` cover ve bağımsız özgün kaynak kenar denetimini içerir. V1 girdileri eski kapsamlarıyla okunur; raw manifest snapshot'ı korunur. İlerleme alanı TIMEOUT'un gözlenen native aşamasını kaydeder ve başarı yerine geçmez. [V2 sonuçları ve version sınırı](CORE_EVENT_NORMAL_FETCH.md).

## Durum sınırı ve reset prefix kontrolleri

```bash
bash scripts/run_cv32e40p_state_boundary.sh
bash scripts/run_cv32e40p_state_boundary.sh --event-result /tam/yol/v2/results.json
bash scripts/run_checks.sh --include-state-boundary
```

İlk komut taze core-event/ön koşulları çalıştırır; ikinci yalnız açık, ilk SHA'ları yeniden denetlenen bağımlılığı kullanır. Son komut bütün mevcut kontrollerin ardından taze core-event ve yerel paketi birlikte kaydeder. Yerel paket PASS olsa bile core TIMEOUT ise birleşik komut kod 2 verir. Yerel ortak-Q leması, sonlu reset prefix'i ve erişilebilir core karşı örneği ayrı kanıtlardır. [Sözleşme, komutlar ve native loglar](STATE_BOUNDARY_VALIDATION.md).

## Internal native-model API'si

`EDARunner.verify_native_models(models, mode, relative=..., miter_builder=...)`, ilk SHA/top/path belirtilmiş gold/gate JSON modelleriyle çalışır. Bu low-level backend için yeni kullanıcı manifesti yoktur; kaynak RTL'nin modelle ilişkisini ve güvenilen miter'ı platform/üst akış sağlar. Init metadata'sı korunur, kaynak eşdeğerliği otomatik kabul edilmez. [Kapsam ve kullanım](NATIVE_MODEL_VALIDATION.md).

```bash
.venv/bin/python -m pytest -q tests/test_native_formal.py
bash scripts/run_checks.sh
```

İlk komut native JSON, global FF, gerçek source replay ve hata kontrollerini; ikinci bütün mevcut regresyonları çalıştırır. Dated CV32E40P demo sürücüsü belirli beyan edilmiş IR girdilerine ait deney kaydıdır; genel bir source-normalization/çekirdek kabul komutu değildir.

## Internal kaynak → native model akışı

8 Kasım 2026: [EDARunner](../rtl_engine/eda_runner.py) iç API'si kapalı kaynak üretimi ile davranışsal kontrolü ayrı çağrılarda sunar:

```python
snapshot = create_snapshot(config.reference, run_directory, 'reference')
prepared = runner.prepare_native_model(snapshot, relative='preparation')
qualified = runner.qualify_native_model(prepared, snapshot, relative='qualification')
```

Runner aynı kaynak, frontend, top, parametre ve proof_context bilgisini taşımalıdır. İlk kapsam F4-B dört fazlı, posedge/asenkron-reset, bağımsız başlangıçlı ve sıfır gecikmeli tüm fiziksel çıkış karşılaştırmasıdır. Source init/bellek/dosya I/O veya runtime girdileri kabul edilmez. Hazırlama PASS davranışsal PASS değildir. Qualification sonucu referans/adayı RTL düzeyinde eşdeğer veya optimizasyon kabul etmez.

```bash
.venv/bin/python -m pytest -q tests/test_native_preparation.py tests/test_native_formal.py
bash scripts/run_checks.sh
```

SV replay'i dönüştürücü gerektiriyorsa `converter={'path': absolute_binary, 'sha256': first_binary_sha}` açıkça verilir; örtük fallback yoktur. CV32E40P deneyinde mevcut kilitli sv2v kullanılır; kurulumu veya PATH değişikliği yapılmaz. Dated [CV32E40P sürücüsü](../artifacts/native_origin/development/20261108/run_cv32e40p_native_origin.py) sabit kaynak/sözleşme/bütçeli deney kaydıdır; genel CLI veya tam çekirdek kabul komutu değildir. [Kanıtlar ve tekrar kapsamı](NATIVE_ORIGIN_VALIDATION.md).

## EC-01 çekirdek doğrulama tanısı

```bash
.venv/bin/python -m scripts.run_cv32e40p_ec01 \
  --baseline-result artifacts/ec01/baseline/20261108T174000Z_8805be98/results.json \
  --timeout-seconds 60 --depth 24
```

Bu komut aynı kilitli kaynaktan taze model üretir, monolithic qualification ile bütün fiziksel çıkış yükümlülüklerini ve gerçek negatif kontrolü çalıştırır. Her görev ayrı 60 s bütçe kullanır; toplamı tek 60 s karşılaştırması değildir. TIMEOUT/UNKNOWN çıkış kodu2'dir. Belirtilen baseline ilk SHA'larıyla doğrulanır; çıktı yeni timestamp/UUID dizinine gider. Native phase API'sindeki `diagnostic_outputs=True` tümünü, bir çıkış listesi yalnız o altkümeyi çalıştırır; varsayılan None tanıları kapalı tutar. Tanımsız sözleşme alanı ve boş/tekrarlı/bilinmeyen çıkış seçimi kabul edilmez. [Sonuçlar ve kalan yükümlülükler](EC01_CORE_FORMAL_DIAGNOSTICS.md).

## Native history lemma ve çekirdek köprü deneyi

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_history --baseline-result artifacts/ec01/runs/20261108T174903Z_aaf23ad3/results.json --timeout-seconds 60 --depth 24
```

Mevcut bağlı hazırlığı salt okunur kullanır, yeni UUID dizininde dört bağımsız assert/cover ve iki native yardımcı kayıt negatifini çalıştırır. Yalnız gerçek lemma PASS'lerinden sonra bütün fiziksel çıkışları koruyan ek assert köprüsü çalışır. Native negatif kaynak RTL FAIL değildir; tam source qualification kabulü bu sürücüde NOT_RUN kalır. TIMEOUT/UNKNOWN kod2, hata kod1'dir. [Kanıt, başlangıç öncülü ve sınırlar](NATIVE_HISTORY_VALIDATION.md).

## Tüm-state kaynak/native deneyi

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_alignment --baseline-result artifacts/ec01/runs/20261108T174903Z_aaf23ad3/results.json --timeout-seconds 120 --depth 24
```

Kaynak hazırlığı ilk SHA'larıyla mevcut olmalıdır. Komut taze snapshot ve UUID dizininde tüm-state/physical proof, iki reset cover/özgün kaynak replay ve fiziksel negatif/replay çalıştırır. TIMEOUT/UNKNOWN kod 2; ERROR veya doğrulanamayan negatif kod 1. Bir state assertion FAIL'i özgün replay olmadan fiziksel eşdeğerlik FAIL'i sayılmaz. [Model/sözleşme/sonuçlar](STATE_ALIGNMENT_VALIDATION.md).

## Bağımlılık kapanışlı bölüm deneyi

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_partitions --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --depth 24 --max-proofs 2
```

Önceki alignment phase ve outer kayıtları/ilk SHA'ları sağlam olmalıdır. Taze UUID dizininde dependency graph, bütçeli gerçek native proof bankası ve açık scope'lu gözlem negatifi saklanır. Bağımlılıklar kapanmadan solver çağrılmaz; destekler varsayım yapılmaz. TIMEOUT/UNKNOWN kod 2; ERROR/FAIL kod 1. [Gerçek sonuç ve tekrar sınırları](ALIGNMENT_PARTITIONS_VALIDATION.md).

## Native state olay kuralları

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_event_laws --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --depth 24 --lemma-depth 4
```

Mevcut bağlı alignment/preparation salt okunur kullanılır. Yeni UUID dizininde tek-model reset/sample/hold/latch base+tümevarım ispatları, etkinleşme cover'ları ve gözlem negatifinin bağımsız VCD kontrolü saklanır. `lemma-depth` yerel ispatların base/induction derinliğidir; `depth` tam hizalama deneyi içindir. Yalnız yerel bankanın ve cover'ların PASS'inden sonra aynı tam modellerde ek assert deneyi çalışır. Kaynak replay'i veya tam core kabulü otomatik üretilmez. TIMEOUT/UNKNOWN kod2, ERROR/FAIL kod1; eksik yerel kanıtta üst deney NOT_RUN kalır. [Sonuçlar ve kabul sınırları](STATE_EVENT_LAWS_VALIDATION.md).

## Kaynak/native D ve kontrol geçmişi

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_cross_history --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --joint-timeout-seconds 120 --depth 24
```

Kontrol grupları/veri için bağımsız mevcut+önceki gözlem yükümlülükleri, bütün fiziksel/Q assert'lerini koruyan ortak ispat, iki reset cover'ı ve ek ARST gözlemi negatifi taze UUID dizinine yazılır. Latch D yalnız en az bir taraf açıkken karşılaştırılır. Her faz gerçek native log/tanıkla ve ilk private-copy zinciriyle denetlenir; negatif gözlem sonucu RTL bug'ı sayılmaz. Bağımsız projection PASS'leri üst kabulü değiştirmez. TIMEOUT/UNKNOWN kod2, ERROR/FAIL kod1. [Sözleşme ve sonuçlar](CROSS_MODEL_HISTORY_VALIDATION.md).

## Kaynak kontrolü kanıtlarını koruma

`verify_checkout` için yeni/boş, symlink olmayan ayrı bir log dizini verilir. İlk çağrı `.source_verification.claim.json` ile sahiplik alır; eş zamanlı ikinci çağrı, başarısız/kesilmiş denemenin tekrarı ve dolu dizin reddedilir. Her tekrar için yeni UUID kullan; claim'i silerek eski dizini tekrar kullanma. Beklenen hata mesajı `Refusing to overwrite ... use a fresh log directory` şeklindedir. Eski altı metadata dosyasına ilişkin tarihsel ERROR, bugünkü tekrarın PASS'iyle giderilmiş sayılmaz. [Kanıt ve kurtarma sınırı](EVIDENCE_PRESERVATION_VALIDATION.md).

## Ortak primary-input örnekleri

Ortak giriş örnekleme ilişkilerinin yeni iç API/testleri ve dondurulmuş CV32E40P tekrar komutları [SHARED_SAMPLE_VALIDATION](SHARED_SAMPLE_VALIDATION.md) belgesindedir. `pytest tests/test_shared_samples.py` tam kontrol tarafından da toplanır. Bu helper projection'ı tam core kabul komutu değildir; eski genel formal/ölçüm komutlarının kapsamı değişmez.
