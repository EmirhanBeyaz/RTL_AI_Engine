# Pre-EC17 — CUDA kurulumu ve GPU kabulü

11 Aralık 2026. Kurulum ve ölçümler EC-16’dan ayrı bir kabul kaydında tutulur. EC-17 başlamadı.

## Kurulum ve kaynak doğrulama

Ubuntu 24.04.4 LTS ana sisteminde Secure Boot etkin, MOK kayıtlı ve RTX 3050 Ti için NVIDIA 580.196.07 çalışıyor. `nvidia-smi` 4096 MiB fiziksel VRAM bildirdi. CUDA backend `CUDA0` aygıtını seçebildi. Sandbox ve ana sistem erişimi farklı olduğu için GPU çalıştırmaları ana sistemde, yalnız loopback API ve model uç noktalarıyla yürütüldü. [Native aygıt ve yükleyici logu](../artifacts/pre_ec17/20261211-gpu/native-discovery.log)

CPU ve CUDA çalışma zamanları llama.cpp **b12753 / 679d8677b** sürümünde sabitlendi. CUDA 12.8 x64 ikilisi ve aynı sürümün cuBLAS/cuBLASLt/CUDA Runtime paketi `.tools/llama-b12753-cuda128` altında izole edildi. İndirilen arşivler 815 MB, açılan düzenli dosyalar 1.151 MB tuttu. İki paket için yayımlanan SHA-256 ve GitHub Actions `release-publish.yml` Sigstore attestations doğrulandı. llama.cpp MIT, NVIDIA kütüphaneleri CUDA 12.8 EULA kapsamındadır. [Kurulum manifesti](../artifacts/pre_ec17/20261211-gpu/runtime-installation.json) · [Resmî sürüm](https://github.com/ggml-org/llama.cpp/releases/tag/b12753) · [NVIDIA lisansı](https://docs.nvidia.com/cuda/archive/12.8.0/eula/index.html)

Python sağlayıcısı ikiliyi, library paketini ve GGUF’ı kilitli SHA değerlerinden doğrular. `LD_LIBRARY_PATH` yalnız alt süreç ortamına, arşivden doğrulanan dizin için eklenir. Doğrudan native kontrolde kütüphane yolu kaldırılınca CUDA aygıtı listelenmedi. GPU profili cihaz ve offload doğrulamasından geçmeden çıkarım sonucunu kabul etmez. Kurulu CPU paketi, iki GGUF ve sürücü korundu.

## Native ve API kanıtı

- GPU single-model işinde Qwen 0.5B **25/25** katmanı CUDA’ya yükledi ve `ABSTAIN` döndürdü. GPU sıralı model işi 0.5B → 1.5B → 0.5B çağrılarını sırayla yürüttü. Native makbuzlar 25/25 ve 29/29 katmanı ve her çağrıdan sonra PID VRAM salımını gösterir. Analyzer yanıtı `INVALID_RESPONSE` olarak saklandı. Generator ve Reporter `ABSTAIN` verdi. [GPU API deneyleri](../artifacts/pre_ec17/20261211-gpu/live-evidence.json)
- Hibrit kol, ilk tek çağrılık bütçede 8/25 GPU offload ve `ABSTAIN` sonrasında CPU çağrısına bütçe vermedi. İkinci koşuda açık iki çağrılık bütçeyle 8/25 GPU → CPU → deterministik akış `NO_IMPROVEMENT` ile tamamlandı. Ayrı bir işte GPU erişim sorgusu süre sınırına ulaştı ve açık CPU fallback çalıştı. Ana sistemdeki ayrı 32 MiB VRAM uygunluk deneyi modeli yüklemeden `RESOURCE_BUDGET_EXCEEDED` verdi. [Hibrit tekrar](../artifacts/pre_ec17/20261211-gpu/gpu-hybrid-two-call.json) · [Fallback](../artifacts/pre_ec17/20261211-gpu/resource-fallback.json) · [VRAM ön denetimi](../artifacts/pre_ec17/20261211-gpu/native-vram-admission.json)
- API çalışan işi iptal etti. Ayrı native kabulünde GPU’ya yüklenmiş 0.5B modeli iptal edildi, süreç kapandı ve PID kaynakları serbest kaldı. OOM hata sınıflandırması ve slot çakışması kontrollü test kapsamındadır. Donanımı zorlayacak OOM koşusu çalıştırılmadı. [API kabulü](../artifacts/pre_ec17/20261211-gpu/api-acceptance.json) · [Native iptal makbuzu](../artifacts/pre_ec17/20261211-gpu/native-gpu-cancel.json)
- Mevcut ALU negatif kontrolü EQY FAIL ve özgün RTL replay PASS aldı. Model incelemesi adayın native sonucunu değiştirmedi ve referans korundu. Canlı katman aktarımı ve çıkarım PASS sonuçları ayrı bir PPA kazancı anlamına gelmez. [Aday ve native ölçüm kayıtları](../artifacts/pre_ec17/20261211-gpu/live-evidence.json)

## Eş ayarlı CPU/GPU ölçümü

Aynı GGUF, context 4.096, 4 thread, seed 417, sıcaklık 0, en çok 48 çıktı tokenı ve kapalı prompt cache kullanıldı. Her modda bir ısınma ve iki ölçüm çalıştırıldı. Medyanlar native llama.cpp zamanlarından, RAM ve VRAM süreç makbuzlarından gelir. CPU oturumu aynı sürümün sabit CPU arşivini kullanır. CUDA oturumlarında kısmi 8 katman ve tam offload ayrı ölçülür.

Tüm ölçülen istekler 43 giriş ve 14 çıkış tokenı kullandı, cache sayacı 0 ve beklenen JSON sonucu PASS. Toplam süre yükleme, ısınma, iki ölçüm ve boşaltmayı içerir.

| Qwen | Mod | Katman | Prompt tok/s | Üretim tok/s | Tepe RSS / VRAM (MiB) | Yükleme / boşaltma / toplam (sn) |
|---|---|---:|---:|---:|---:|---:|
| 0.5B | CPU | 0 | 321,22 | 95,56 | 623 / — | 0,412 / 0,064 / 1,288 |
| 0.5B | CUDA tam | 25/25 | 4.627,75 | 246,29 | 789 / 558 | 0,735 / 0,164 / 1,175 |
| 0.5B | CUDA kısmi | 8/25 | 1.226,48 | 147,24 | 818 / 382 | 1,037 / 0,164 / 1,661 |
| 1.5B | CPU | 0 | 153,45 | 40,23 | 1.855 / — | 1,142 / 0,114 / 3,072 |
| 1.5B | CUDA tam | 29/29 | 2.920,26 | 135,28 | 1.387 / 1.218 | 0,863 / 0,164 / 1,442 |
| 1.5B | CUDA kısmi | 8/29 | 549,81 | 59,69 | 1.409 / 604 | 1,126 / 0,214 / 2,313 |

Tam CUDA üretim hızı CPU’ya göre 0.5B’de **2,58×**, 1.5B’de **3,36×** arttı. Kısmi aktarımda oranlar **1,54×** ve **1,48×**. Bu, sabit kısa prompttaki iki tekrarın medyanıdır. Native 1.5B CUDA logu CUDA0 üzerinde 934,70 MiB model, 112,00 MiB KV ve 68,51 MiB compute buffer gösterdi. Süreç tepe VRAM’i ayrı PID örneklemesidir. CPU ve CUDA ikilileri aynı commit’ten yayımlanmıştır ve derleyicileri sırasıyla GNU 11.4 ve GNU 13.3’tür. [Ölçümler ve hız oranları](../artifacts/pre_ec17/20261211-gpu/cpu-gpu-comparison.json) · [CUDA tensor logu](../artifacts/pre_ec17/20261211-gpu/qwen15-full.log)

## Kabul, regresyon ve disk

| Kabul alanı | Durum |
|---|---|
| Ana sistem GPU ve CUDA 12.8 yükleyicisi | PASS |
| İki modelde tam/kısmi offload, ölçülen VRAM ve salım | PASS |
| Eş ayarlı CPU/GPU karşılaştırması | PASS |
| GPU single-model, sıralı çoklu model ve hibrit API | PASS |
| VRAM ön denetimi, açık fallback, API ve native model iptali | PASS |
| Kimlik doğrulama, iş kanıt izolasyonu ve formel FAIL reddi | PASS |
| Fiziksel GPU OOM | NOT_RUN · Kontrollü sınıflandırma testi mevcut |

**895 Python testi, 15 JavaScript testi ve 22 Chromium rotası** geçti. Yedi PPA çifti EC-16 ile birebir aynı, 14 mapped/binding ve yedi özgün replay PASS, 341 upstream dosyasının bağı doğrulandı. Eski altı tarihsel metadata ERROR aynı kaldı. [Makine okunabilir kabul](../artifacts/pre_ec17/20261211-gpu/acceptance.json) · [Regresyon](../artifacts/pre_ec17/20261211-gpu/regression-audit.json) · [Bütünlük](../artifacts/pre_ec17/20261211-gpu/artifact-integrity.json)

Diskte bakımın başında 14,23 GiB, kurulum, deney ve regresyon kayıtlarından sonra **9,71 GiB** boş kalmıştır. Tamamlanmış aralık parçaları ve yarım indirme kopyaları kaldırıldı. İki doğrulanmış arşiv, yükleme anındaki çalışma zamanı güvenlik denetimi için kullanılıyor. [Disk bakım kaydı](../artifacts/pre_ec17/20261211-gpu/storage-maintenance.json)

## Açık kapsam

EC-16 tarihsel BLOCKED kaydı olduğu koşuda durur. Tam çekirdek RTL→mapped, 82 bit feedback, CG-C, kritik RTL ifade izi, fiziksel sign-off, HTTP instance işi ve altı tarihsel metadata ERROR açık. Yeni SCI-E yöntemine ilişkin kabul yok.
