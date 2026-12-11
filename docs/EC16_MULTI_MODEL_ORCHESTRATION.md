# EC-16 — Kaynak duyarlı model orkestrasyonu ve yerel GPU

**11 Aralık 2026 · PARTIAL.** Kimlik doğrulamalı yerel API, iki gerçek Qwen modelini aynı işte sırayla yükledi, çalıştırdı ve boşalttı. Gerçek CUDA çıkarımı ve CPU/GPU hız kıyası GPU sürücü erişiminde durdu. Canlı modellerin ürettiği kabul edilebilir RTL adayı veya PPA kazancı gözlenmedi. Kaynak, formel doğrulama ve ölçüm kapsamı modül düzeyindedir.

## NVIDIA tanısı

RTX 3050 Ti Mobile `0000:01:00.0 [10de:25a0]` PCI’da görünüyor. Hem sandbox’ta hem Ubuntu 24.04.4 LTS ana sisteminde bağlanmış bir PCI sürücüsü ve `/dev/nvidiactl`, `/dev/nvidia0`, `/dev/nvidia-uvm` yok. İki ortamda da `nvidia-smi` aynı sürücü iletişim hatasıyla kod 9 döndürdü. Linux `7.0.0-44-generic` için derlenmiş DKMS modülü diskte mevcut. [Ana sistem çıktısı](../artifacts/ec16/20261211-orchestration/gpu-host.log) · [Sandbox çıktısı](../artifacts/ec16/20261211-orchestration/gpu-sandbox.log)

Secure Boot etkin. Modül imzasının anahtar kimliği, `/var/lib/shim-signed/mok/MOK.der` sertifikasının seri numarasıyla eşleşiyor. Ana sistemde `mokutil --test-key` **`Required key not available`** ve **`is not enrolled`** döndürdü. Firmware listesinde yalnız Canonical kaydı göründü. Bu bulgular DKMS imza güven zincirinde eksik MOK kaydını saptar. Gerçek modül yükleme denemesi operatör yetkisi gerektirdiği için NOT_RUN, tanıdaki `modprobe` yalnız dry-run. [GPU tanı kaydı](../artifacts/ec16/20261211-orchestration/gpu-diagnostic.json) · [Ubuntu Secure Boot ve DKMS belgeleri](https://documentation.ubuntu.com/security/security-features/platform-protections/secure-boot/)

İkinci engel llama.cpp b12753 (`679d8677b`) CPU arşivi. Paket CPU ggml kütüphanelerini içeriyor ve `--list-devices` boş. Sistem NVIDIA `libcuda.so` kitaplığını listeliyor. `nvcc`, CUDA toolkit ve llama.cpp CUDA backend’i bulunamadı. GPU tanısı salt okunur yürütüldü. [Runtime paket kaydı](../artifacts/ec16/20261211-orchestration/runtime-build.log) · [llama.cpp CUDA derleme belgesi](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)

Operatör müdahalesi onaylanırsa yerel sertifikanın SHA-256 parmak izini doğrula, sertifikayı MOK’a al, yeniden başlat ve MokManager’da aynı parmak iziyle kaydı onayla. Yeniden açılışta `mokutil --test-key`, `lspci -nnk -s 01:00.0` ve `nvidia-smi` ile doğrula. Ardından imzalı kaynak veya sabit SHA bağlı uyumlu CUDA llama.cpp paketini ayrı bir runtime kilidine ekle. Tam ve kısmi offload’u aynı model ve prompt ile ayrı doğrula. Onay ve konsol etkileşimi gerektiren adımlar aşağıdadır.

```bash
openssl x509 -in /var/lib/shim-signed/mok/MOK.der -inform DER -noout -fingerprint -sha256
sudo mokutil --import /var/lib/shim-signed/mok/MOK.der
sudo reboot
# MokManager: Enroll MOK → ilgili sertifika ve parmak izi → kayıt ve yeniden başlatma
mokutil --test-key /var/lib/shim-signed/mok/MOK.der
lspci -nnk -s 01:00.0
nvidia-smi
# Ayrı, doğrulanmış CUDA paketinin llama-server ikilisi
/path/to/cuda/llama-server --list-devices
```

## Kaynak yönetimi ve eşlenmiş prob

Başlangıçta 12 mantıksal CPU, 15.903.002.624 bayt kurulu RAM, yaklaşık 9,51 GB kullanılabilir RAM ve yaklaşık 2,58 GiB boş disk görüldü. Deney iş başına 150 s, çağrı başına en çok 55 s, model başına en çok 65 s, ortak model süresi en çok 125 s, 3 GiB yönetilen RAM/VRAM tavanı ve 0 ücret bütçesi kullanır. A–E bir aday değerlendirmesi, F iki aday değerlendirmesiyle sınırlandı. Referans ölçümü ayrıca çalıştırıldı. Deney sürücüsü her yeni işten önce en az 1,25 GB boş alan arar. [Önceden kaydedilen protokol](../artifacts/ec16/20261211-orchestration/live/protocol-lock.json)

| Ölçüm | Gerçek CPU Qwen2.5-Coder 0.5B | GPU |
|---|---:|---|
| Context, thread, seed | 8192, 4, 417 | Aynı sabit ayarlar kayıtlı |
| Giriş / çıkış token | 42 / 14 | BLOCKED |
| Native prompt / generation hızı | 281,95 / 76,78 token/s | BLOCKED |
| Yükleme / inference / boşaltma | 0,613 / 0,320 / 0,064 s | BLOCKED |
| Uçtan uca prob | 0,997 s | BLOCKED |
| Süreç tepe RSS | 670,44 MiB | Ölçüm yok |
| CUDA’ya aktarılan katman ve tepe VRAM | CPU profili, katman 0 | Ölçüm yok |
| Yanıt | `{"status":"ready"}`, yapı PASS | Çalışmadı |

Tek CPU probu aynı prompt ve seed üzerinde işlevsel referanstır. CPU log seviyesi nedeniyle stdout boş kaldı. Zamanlar llama.cpp’nin native HTTP token ve hız sayaçlarından ve süreç yaşam döngüsü gözlemlerinden kaydedildi. CPU/GPU hız oranı hesaplanmadı. [Sabit prob ve ölçümler](../artifacts/ec16/20261211-orchestration/cpu-gpu-comparison.json) · [Native çıkarım kanıtı](../artifacts/ec16/20261211-orchestration/native-inference-evidence.json)

`ManagedLlama` GPU’da `--device CUDA0`, tam offload için `gpu_layers=999` ve kısmi offload için sınırlı pozitif katman sayısı kullanır. Yükleme öncesi RAM, kullanılabilir VRAM ve operatör tavanını denetler. Kısmi offload ön kabulü tam yük tahminini ihtiyatlı üst sınır olarak kullanır. Native offload sayısı başlangıç logundan ayrıştırılır. PID bazlı NVIDIA örnekleri, gözlenen RSS ve süreç çıkışı kaynak makbuzunda tutulur. VRAM örneği alınamadığında alan boştur. GPU offload kaydı veya sürücüsü yoksa CPU’ya geçiş, yapılandırılmış fallback tetikleyicisiyle mümkündür. Model slotu proje genelinde process-lock ve flock ile seri çalışır. [Kaynak makbuzları](../artifacts/ec16/20261211-orchestration/resource-usage.json)

## Canlı kollar ve kontrollü sonuçlar

A–E aynı EC-13 `compare_lane` örneğini ve Area politikasını kullandı. F, mevcut ALU `shift_bug` karşı örnek fikstürünü kullandı. Süreler HTTP iş duvar süresidir ve model yükleme, çıkarım, boşaltma ile EDA’yı içerir. EDA sayısına referans dahil değildir.

| Kol | Gözlenen yürütme | Aday EDA | Sonuç | Süre |
|---|---|---:|---|---:|
| A | Deterministik tipli katalog ABSTAIN | 0 | NO_IMPROVEMENT | 1,82 s |
| B | Qwen 0.5B CPU, geçerli ABSTAIN | 0 | NO_IMPROVEMENT | 7,48 s |
| C | GPU erişimi yok | 0 | BLOCKED | — |
| D | GPU_UNAVAILABLE, CPU ABSTAIN, deterministik ABSTAIN | 0 | NO_IMPROVEMENT | 7,47 s |
| E | 0.5B Analyzer INVALID_RESPONSE, 1.5B Generator ABSTAIN, 0.5B Reporter ABSTAIN | 0 | NO_IMPROVEMENT | 21,99 s |
| F | Dosya fikstürü EQY FAIL, özgün replay PASS, 1.5B Critic ve 0.5B Repairer gerçek çağrı | 1 | NO_IMPROVEMENT | 21,98 s |

F’de özgün RTL replay `a=5, b=4, op=5` için referansın `y=5`, hatalı adayın `y=4` ürettiğini doğruladı. Canlı onarım metni hedef dosyadaki seçili modül sınırını ihlal ettiği için `INVALID_CANDIDATE` olarak durdu. Onarım EDA ve PPA’ya ilerlemedi. E’deki iki farklı model kilitlerinin SHA değerleriyle ayrılıyor. Her çağrıda işletim sistemi süreç boşaltmasını doğruladı. Canlı 1.5B koşularında yaklaşık 2,00 GiB tepe süreç RSS, 0.5B koşularında yaklaşık 0,71 GiB tepe RSS ölçüldü. Yedi gerçek yerel optimizasyon transport çağrısı ve bir sabit CPU probu tamamlandı. [Altı kol ve native sonuç yolları](../artifacts/ec16/20261211-orchestration/live-evidence.json) · [Rol sırası ve karşı örnek SHA kayıtları](../artifacts/ec16/20261211-orchestration/orchestration-evidence.json)

Kontrollü model testinde iki eleştirmen `CONFLICT` üretti, ranker hatalı adayı ilk sıraya önerdi ve motor o adayı reddetti. Gerçek EQY FAIL ve özgün RTL replay’den beslenen kontrollü onarım ayrı aday olarak EQY, RTL→mapped, SHA binding ve EC-14 kapılarından geçti. Mevcut dosya sağlayıcısının bağımsız pozitif ALU kontrolü **86,450 → 80,066 µm²** Area sonucu verdi. Donanım kabulü için kontrollü model ve kontrollü GPU hata testleri kullanılmadı. [Kontrollü deney](../artifacts/ec16/20261211-orchestration/mock-evidence.json) · [Bağımsız CLI kontrolü](../artifacts/ec16/20261211-orchestration/positive-control.log)

ALU kontrolü Yosys 0.70+219, EQY v0.70-1-gfb8b211, Verilator 5.053 devel, OpenSTA 3.1.0 ve Nangate45 typical kullandı. Alan, eşlenmiş standart hücre alanıdır. [Native ölçüm kaydı ve kaynak SHA bağları](../artifacts/ec16/20261211-orchestration/orchestration-evidence.json)

## API, güvenlik ve kanıt sözleşmesi

- Roller v2 manifestinde `analysis`, `generate`, `review`, `repair`, `ranking`, `explanation` adlarıyla atanır. İsteğe bağlı `cex_analysis` yalnız doğrulanmış CEX rotasında çalışır. Profil `deterministic_only`, `single_model`, `sequential_multi_model`, `hybrid` veya `critique_repair` çalışma biçimini seçer. Deterministik dosya sağlayıcısı mevcut varsayılan yolunu korur.
- HTTP istemcisi `GET /v1/providers` üzerinden profilleri, rolleri, sıralamayı, offload ve model bütçelerini keşfeder. `POST /v1/provider-health` uygunluk sorgular. `POST /v1/jobs` profili ve varsa operatörce tanımlanmış `model_provider` seçimini kullanır. `provider_budget` yalnız tavanları düşürebilir. Böylece gelecekteki arayüz bu sözleşmeyi kullanabilir. Serbest endpoint, key, rol, instance veya model yolu iş gövdesinden atanamaz.
- `GET /v1/jobs/{id}/result` içindeki `orchestration.events`, rol çağrı sırası, planlanan ve gerçekleşen sağlayıcı, aday bağları, varsa token, zaman, kaynak, maliyet tahmini ve fallback bilgisini taşır. `POST /v1/jobs/{id}/cancel` boş gövdeyle çalışan işi iptal eder. İlk kabul istemcisi JSON gövdesi gönderdikten sonra HTTP 400 aldı. İstemci düzeltildi ve kabul yalnız API adımlarından devam etti.
- Reporter doğrulanmış koşunun native durumu ve ölçüm kapsamını alır. Ranker öneri sırası ve critic oylaması kanıt alanıdır. Native kabul mevcut EQY, mapped proof, binding ve EC-14 seçiminden gelir. Repairer’ın öncülü özgün replay PASS ve bağlı EQY FAIL; trace, iki Yosys replay logu, EQY tarifi ve replay JSON SHA’ları iş kanıtına eklenir.
- Uzak advisory rotası dahil kaynak aktarımı iş başına açık izin gerektirir. Kademeli uzak fallback ayrıca operatör izni gerektirir. TLS/IP güvenlik denetimleri EC-15 yolundan geçer. Kimlik bilgileri tarayıcıya verilmez, yerel model süreci servis tokenlarını devralmaz. Kimlik doğrulamasız sorgu 401, başka işteki CEX artefaktına aynı adla erişim 404 verdi. Bu kabul iş kökü ve operatör profili izolasyonunu kapsar. Uzak SERVER/CLOUD canlı çıkarımı NOT_RUN.
- Verilator/Yosys/EQY/PPA kabulünde adaylar mevcut kapsam ve veri tipi denetimlerinden yeniden geçer. SHA tabanlı tekilleştirme ve aday geçmişi korunur. Tam çekirdek, instance ve fiziksel kabul kapsamı önceki sözleşmelerle devam eder. [API ve güvenlik sonuçları](../artifacts/ec16/20261211-orchestration/api-acceptance.json) · [Güvenlik denetimi](../artifacts/ec16/20261211-orchestration/security-audit.json)

## Regresyon, disk ve kapanış

Python 3.12.3 ile **890 test geçti**, hata, başarısız veya atlanan test yok. Tam `run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile **17 dk 34 sn** sürdü. `time -v` en yüksek alt süreç RSS için 477.192 KiB kaydetti. EC-15 ile yedi teknoloji çiftinin metrikleri birebir aynı. On dört RTL→mapped/binding, yedi özgün negatif replay ve 341 CV32E40P upstream dosyası geçti. Tarihsel 8.150 dosyanın 8.144’ü ilk SHA ile eşleşti ve aynı altı bilinen metadata ERROR gözlendi. [Tam regresyon logu](../artifacts/ec16/20261211-orchestration/regression.log) · [Regresyon denetimi](../artifacts/ec16/20261211-orchestration/regression-audit.json)

Kontrollü EC-16/sağlayıcı paketi 36 test, JavaScript 15 test, gerçek Chromium 22 rota ve 4 ekran görüntüsüyle geçti. Chromium’da dış istek veya tarayıcı hatası görülmedi. [Chromium çıktısı ve ekran görüntüleri](../artifacts/ec16/20261211-orchestration/browser-verified/) · [JavaScript logu](../artifacts/ec16/20261211-orchestration/javascript.log)

Eski EC-13/14 tam koşuları ve erken EC-15 ara koşusundan 384 geçici dosya 3 zstd arşivine alındı. Her dosyanın SHA-256 değeri bağımsız tar akışıyla ve örnek çıkarma ile doğrulandı. Canlı SQLite sonuçlarına bağlı kanıtlar, kaynak RTL, modeller ve tarihsel kayıtlar korundu. Dosya sistemi kazanımı **1.788.133.376 bayt (1,67 GiB)**. Yeni deneyler ve regresyon kayıtları yazıldıktan sonra **1,58 GiB** boş kaldı. Kapanışta üç SQLite bütünlük kontrolü ve 56 dosyalık yeni SHA envanteri geçti. Geri yükleme komutları bakım kaydındadır. [Disk bakım kaydı](../artifacts/ec16/20261211-orchestration/storage-maintenance.json) · [Artefakt bütünlük denetimi](../artifacts/ec16/20261211-orchestration/artifact-integrity-audit.json)

| Kabul alanı | Durum |
|---|---|
| NVIDIA erişimi, CUDA backend, gerçek GPU çıkarımı | BLOCKED |
| Tam/kısmi offloading, VRAM bütçesi ve ölçümü, eş CPU/GPU kıyası | PARTIAL |
| Model yükleme ve boşaltma | CPU PASS, GPU BLOCKED |
| Açık CPU fallback, görev rolleri, single-model, sıralı çoklu model ve hibrit | PASS |
| Critique/repair | PARTIAL. Native CEX ve tetikleme PASS, canlı onarım scope reddi |
| Uzlaşma güvenliği, formel doğrulama ve EC-14 hedefi | PASS |
| Kaynak ve maliyet bütçeleri | PARTIAL. CPU ve kontrollü protokol PASS, GPU ve canlı uzak maliyet ölçümü açık |
| API, güvenlik, regresyon ve disk bakımı | PASS |

[Makine okunabilir kabul tablosu](../artifacts/ec16/20261211-orchestration/acceptance.json)

### Tekrar üretim

```bash
source scripts/environment.sh
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
RTL_PLAYWRIGHT_MODULE=/home/emirhan/.cache/ms-playwright-go/1.57.0/package \
  PLAYWRIGHT_BROWSERS_PATH="$PWD/.cache/ec09-r1-playwright" \
  node frontend/tests/browser-check.mjs <fresh-browser-output>
.venv/bin/python -m scripts.check_ec16_live <fresh-output-root>
.venv/bin/python -m scripts.check_ec16_live <existing-output-root> --resume-api
.venv/bin/python -m scripts.record_ec16 <output-root> --validation <fresh-validation-directory>
```

### Açık yükümlülükler

GPU donanım kabulü, CUDA backend, gerçek tam/kısmi offload, GPU VRAM ölçümü ve eş CPU/GPU hız kıyası açık. Canlı geçerli onarım ve PPA kazancı açık. Tam çekirdek RTL→mapped, 82 bit feedback, CG-C PARTIAL, kritik RTL ifade izi, fiziksel sign-off ve HTTP instance optimizasyon işi açık. Aynı altı tarihsel metadata ERROR korunuyor. SCI-E yöntemi seçilmedi. EC-17 NOT_RUN.
