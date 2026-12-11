# EC-15 — Birleşik model sağlayıcıları ve kaynak yönetimi

10 Aralık 2026 · **PARTIAL**

Kurulu Qwen2.5-Coder 0.5B modeli, kimlik doğrulamalı yerel API işinde gerçek llama.cpp CPU çıkarımı yaptı. GPU rotası sürücü erişimi olmadığından `GPU_UNAVAILABLE` verdi. Açıkça tanımlanan CPU fallback çalıştı ve model yapılandırılmış `ABSTAIN` döndürdü. Ayrı varsayılan dosya sağlayıcısı gerçek ALU adayını mevcut EQY, RTL→mapped, bağ ve EC-14 Area hedefi üzerinden seçti. Eşlenmiş alan 86,450 µm²’den 80,066 µm²’ye indi. [Son gerçek çıkarım ve EDA işleri](../artifacts/ec15/20261210-providers/verified/live-evidence.json)

## Sağlayıcı matrisi

| Kip | Yapılandırma ve protokol | Canlı çıkarım ve kaynak | Optimizasyon ve formel kabul |
| --- | --- | --- | --- |
| Deterministic | PASS. Dosya sağlayıcısı ve tipli bölge kataloğu mevcut adaptörleri kullanır. | Model, token ve ücret bağımlılığı yok. | PASS. Varsayılan dosya adayının EQY, RTL→mapped ve bağı geçti. Ayrı tipli katalog kontrolü `ABSTAIN` verdi. |
| Local CPU | PASS. Yerel erişim ve kilitli runtime/model bilgisi kayıtlı. | PASS. Pinned Qwen 0.5B/llama.cpp ile gerçek `ABSTAIN`, yükleme ve başarılı boşaltma. | Alan hedefli gerçek EDA referansı doğrulandı. Bu model çağrısından RTL adayı çıkmadı. |
| Local GPU | Yapılandırma ve erişilebilirlik kontrolü PASS. | BLOCKED. RTX 3050 Ti Mobile PCI üzerinde görülüyor. NVIDIA sürücüsüne erişilemedi ve VRAM ölçülmedi. | GPU çalıştırması NOT_RUN. Açık GPU→CPU rotası PASS. |
| Remote inference server | HTTPS Chat Completions sözleşmesi, DNS/IP koruması ve protokol kontrollü testleri PASS. | Gerçek sunucu ve model çıkarımı NOT_RUN. | PARTIAL. Uzak kaynak paylaşımı ve fallback yetki kapıları test edildi. |
| Cloud API | Kimlik doğrulama, model yapılandırması, maliyet tahsisi ve hata sınıflandırması kontrollü testte PASS. | Canlı cloud çıkarımı NOT_RUN. Ücretli çağrı sayısı 0. | PARTIAL. Canlı modelden üretilen RTL/EDA deneyi bekliyor. |

## Ortak sözleşme

- `model_routes` v2, adlandırılmış sağlayıcıları, göreve bağlı rotaları, izinli generator seçimlerini, fallback tetikleyicilerini ve ortak bütçeyi bildirir. Mevcut v1 manifestleri ve `CandidateProvider` arayüzü kullanılabilir. Sağlayıcı zinciri, yalnız mevcut `Proposal` veya `Abstention` değerlerini optimizasyon denetleyicisine aktarır.
- Serbest aday üretimi, tipli katalog seçimi, review ve özgün replay verisinden onarım mevcut doğrulama kapılarını kullanır. RTL analizi, teknik açıklama, aday sıralama ve CEX analizi için ayrı görev sözleşmeleri vardır. Sıralama yalnız verilen aday kimliklerinin permütasyonunu veya `ABSTAIN` kabul eder. CEX analizi, replay kaydındaki girdi/çıktı ve gerçek uyuşmazlık kümesini kontrol eder. Açıklamalar `UNTRUSTED_ADVICE` kapsamındadır. Native tool sonucu, resmi eşdeğerlik, ölçüm veya RTL patch olarak kullanılmaz.
- Managed llama.cpp, yerel kilit ve dosya kilidiyle aynı checkout’ta en çok bir yönetilen model yükler. Doğrulanmış kurulu runtime, bağlanan alt sürecin loopback soketiyle eşleştirilir. Çağrı sonunda alt süreç ve model sonlandırılır. Harici önceden açılmış Ollama ve llama.cpp örneklerinin yaşam döngüsü kendi operatörüne aittir. Ollama adaptörü `/api/status` ile yerel-only durumu teyit eder; canlı Ollama kabulü bu deneyde çalıştırılmadı.
- Sağlayıcı seçimi ve gerçekleşen sağlayıcı, görev, model SHA’sı, runtime sürümü, giriş ve çıkış token’ı, süre, retry, fallback nedeni ve kaynak kullanımı her çağrı kaydında bulunur. Model veya API kullanım sayısını bildirmediğinde alanlar `null` kalır.
- Timeout, iptal, `ABSTAIN`, geçersiz yanıt, kimlik doğrulama hatası, rate limit ve OOM ayrı statülerdir. Bir tüketici iptali zinciri sona erdirir. Yeniden deneme yalnız rate limit için sınırlıdır. Fallback en fazla dört farklı operatör tanımlı sağlayıcıya gidebilir. Zincir, aynı deployment kimliğini tekrar kabul etmez. Strict sağlayıcı hatası yeni girişimleri durdurur.

## Kaynak ve maliyet

İki model dosyası tespit edildi ve korundu. Qwen2.5-Coder 0.5B Q4_K_M dosyası 491.400.064 bayt, 1.5B Q4_K_M dosyası 1.117.320.768 bayt. Canlı kabul 0.5B asset, llama.cpp b12753, 4 thread ve 8.192 yapılandırılmış context token ile koştu. GPU hiç yüklenmedi. Son CPU çağrısı **1.145 giriş / 17 çıkış token**, yaklaşık **4,87 sn** duvar süresi, **0,51 sn** yükleme, **15,31 CPU saniyesi** ve **726 MiB** gözlenen tepe RSS verdi. Yükleme için hesaplanan **1,46 GiB** ön tahmin ayrı bir alandır. [Gerçek ölçüm ve tahmin](../artifacts/ec15/20261210-providers/verified/live-evidence.json) · [NVIDIA sürücü sorgusu](../artifacts/ec15/20261210-providers/cuda-probe.log)

Çağrı, token, completion, context ve süre limitleri servis isteği öncesinde denetlenir. Girdi için seri hale getirilmiş baytlar ve şablon marjı konservatif bir rezerv olarak tutulur. Native token kullanımının yerine bu rezerv yazılmaz. Operatör birim fiyatı ve üst sınır verdiyse planlanan ücret yerel tahminle önceden ayrılır. Fiyat bilgisi olmadan ücret sınırı istenen uzak istek reddedilir. Canlı çağrılar yerel olduğundan harcama 0 USD. Uzak fiyat/miktar bilgisi gerçek fatura kabulü taşımaz.

## HTTP ve güvenlik

Mevcut loopback kimlik doğrulaması altında `GET /v1/providers` ve `POST /v1/provider-health` çalışır. Model seçimi yalnız profilin izinli `model_provider` kimliğinden yapılır. `provider_budget` operatör tavanlarını azaltabilir. Uzak kaynak içeren generator, repair veya review zinciri açık `allow_remote_source` gerektirir. Uzak fallback için ayrıca operatör manifestinde izin gerekir. İstemci endpoint, sır değeri, shell komutu veya model yolu gönderemez. Uzak bağlantı durumu API’de operatör probu bekler. Bu sağlık uç noktası uzak ağlara kendiliğinden istek göndermez. [Profil ve kullanım kaydı](../artifacts/ec15/20261210-providers/verified/live/routes.json) · [Kimlik doğrulamalı API sonucu](../artifacts/ec15/20261210-providers/verified/api-acceptance.json)

`POST /v1/jobs` için kayıtlı seçim örneği aşağıdaki gibidir.

```json
{
  "profile": "pilot",
  "operation": "optimize",
  "model_provider": "gpu_to_cpu",
  "provider_budget": {"calls": 1, "completion_tokens": 384}
}
```

Stitch tüketicisi model ve görevleri profil kataloğundaki `roles`, `advisory_roles` ve `generator_choices` alanlarından okuyabilir. `GET /v1/jobs/{id}/result` içinde `attempts[].model_call.provider_calls` her fiili çağrıyı ve fallback nedenini taşır. `trials` ve `objective_result` formel/EDA kabulünün kaynağıdır. Sağlayıcı olayı formal gate yerine kullanılmaz.

HTTPS taşıması bağımsız DNS doğrulamasından sonra soketi doğrulanan public IP’ye sabitler ve TLS sertifika doğrulamasında özgün hostname’i kullanır. Loopback, özel/link-local, multicast, IPv4-mapped özel ve tanımlı IPv6 geçiş adresleri ile karışık DNS cevapları reddedilir. Redirect izlenmez. Credential yalnız ayarlanmış ortam değişkeninden taşıma için okunur. API, SQLite job gövdesi, JSON model kaydı ve hata yanıtında credential değeri bulunmaz. Kimlik doğrulama, erişilemeyen endpoint, timeout, OOM, rate limit, malformed sonuç, ilan edilmemiş rank kimliği, bütçe aşımı, iptal, fallback döngüsü, yanlış RTL hedefi ve özgün replay ile doğrulanan gerçek formel FAIL kontrolleri ayrı kaydedildi. [Mock ve entegrasyon kanıtı](../artifacts/ec15/20261210-providers/mock-evidence.json) · [Güvenlik kanıtı](../artifacts/ec15/20261210-providers/security.json)

## Tekrar üretim, regresyon ve bakım

```bash
source scripts/environment.sh
export PYTHONPATH="$PWD"
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_provider_management.py tests/test_model_optimization.py tests/test_job_api.py tests/test_objectives.py
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Canlı kabul `scripts/check_ec15_live.py` komutuyla yeni çıktı dizinine yazılır. Çalışan modeller ve kurulu EDA korunarak beş eski regresyonun atıl ara dosyaları seçildi. 709 dosya, kaynak ve kanıt ledger’larıyla karşılaştırıldıktan sonra kayıpsız arşivlendi. Açılmış üyelerin SHA’ları ve bağımsız geri yükleme örnekleri doğrulandı. Gerçek dosya bloklarında 3,85 GiB geri kazanıldı. [Disk bakım ve geri yükleme kayıtları](../artifacts/ec15/20261210-providers/storage-maintenance.json)

İlk EC-15 test koşusu, zincir üzerinden doğrudan optimizasyonda uzak kaynak paylaşımı koruması güçlendirildiği için durduruldu. Nihai regresyon ayrı bir çalışma dizininde son kaynakla başlatıldı. Geçmiş altı metadata hatası, tam çekirdek RTL→mapped, 82 bit feedback, CG-C, kritik yol kaynak izi, fiziksel sign-off ve EC-17 HTTP instance işi açık. **EC-16 `NOT_RUN`.**

Nihai koşu 17 dk 32 sn’de exit 0 ve `PASS_WITH_WARNINGS` verdi. 876 Python testinde hata, failure veya skip yok. 15 JavaScript testi, 22 Chromium rotası, birebir aynı yedi teknoloji çifti, 14 mapped/binding, yedi özgün negatif replay ve 341 CV32E40P upstream dosyası doğrulandı. Beş arşivdeki içerik kapanışta yeniden açılıp denetlendi. Disk alanı başlangıçta 1,48 GiB, kapanışta 2,29 GiB boştu. [Son regresyon logu](../artifacts/ec15/20261210-providers/final-checks.log) · [Chromium kabulü](../artifacts/ec15/20261210-providers/browser-verified/) · [Kaynak kullanımı](../artifacts/ec15/20261210-providers/resource-usage.json)

[Kabul](../artifacts/ec15/20261210-providers/acceptance.json) · [Sağlayıcı yetenekleri](../artifacts/ec15/20261210-providers/provider-capability.json) · [Regresyon](../artifacts/ec15/20261210-providers/regression-audit.json) · [Bütünlük](../artifacts/ec15/20261210-providers/artifact-integrity-audit.json)
