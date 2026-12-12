# Yerel kurulum ve kullanıcı kılavuzu

Doğrulanan platform Ubuntu 24.04 x86-64. Python 3.12 ile backend ve HTML/JavaScript çalışma alanı yerelde çalışır. Node.js 18, Pytest ve Playwright geliştirici kontrolleri içindir. [Kabiliyet matrisi](EC18_RELEASE_CAPABILITIES.md)

## Kur ve başlat

Paketi yayın SHA-256 kaydıyla karşılaştır ve doğrulanmış arşivi yeni bir dizine aç. Git checkout ile de aynı komutlar çalışır.

```bash
bash scripts/release.sh setup
bash scripts/release.sh doctor
bash scripts/release.sh start --workbench
bash scripts/release.sh status
bash scripts/release.sh stop
```

Kurulum, proje içinde sanal ortamı ve özel modlu yerel API token dosyasını hazırlar. Yeniden çalıştırma mevcut dosyaları kullanır. Paket yöneticisi ve indirme varsayılan olarak devreye girmez. Başka bir doğrulanmış checkout’taki EDA ve upstream dizinlerini paylaşmak için bu komutu kullan.

```bash
bash scripts/release.sh setup --reuse-from /path/to/verified/RTL_AI_Engine
bash scripts/release.sh setup --wheelhouse /path/to/pinned-wheelhouse
```

`--wheelhouse` isteğe bağlı, çevrimdışı geliştirici kurulumudur. Pytest paketlerini [sürüm listesine](../requirements-dev.txt) göre operatör sağlar. Ortam kurulmadan önce şu kayıtlar ile edinilen kaynakları karşılaştır.

- OSS CAD Suite arşivini kaynak kilidindeki URL’den edin, SHA-256 ve boyutunu kontrol et, doğrulanmış içeriği `.tools/oss-cad-suite/` altına aç. Kurulum klasöründeki sürüm dosyası 20261025 olmalıdır. [Kilit](../configs/eda_toolchain.lock.json) · [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
- Nangate45 typical Liberty ve OpenSTA’yı doğrula. Sabit commit, kütüphane SHA’sı ve kullanıcı alanında derleme adımları teknoloji kılavuzunda yer alır. [Teknoloji araçları](TECHNOLOGY_TOOLCHAIN.md)
- CV32E40P checkout’unu belirtilen etiketten kur. Doctor, commit, tree ve 341 dosyanın SHA’sını denetler. [Kaynak edinme](../third_party/README.md) · [Upstream kilidi](../configs/cv32e40p_source.lock.json)
- CPU modeli için çalışma zamanı arşivi ve iki GGUF dosyasını model kilitlerindeki konumlara yerleştir. CUDA için aynı llama.cpp sürümünün CUDA 12.8 ve bağımlılık arşivlerini Pre-EC17 kurulum kaydına göre hazırla. Dosyaları edinmeden önce lisanslarını incele. [Model kilidi](../configs/demo_local_model.lock.json) · [İkinci model](../configs/demo_local_reviewer.lock.json) · [CUDA kurulumu](PRE_EC17_GPU_ACCEPTANCE.md) · [Lisans kayıtları](THIRD_PARTY_NOTICES.md)

## Kullan ve tanıla

Varsayılan adres `http://127.0.0.1:8765/workbench/`. Arayüze operatörün `artifacts/release-runtime/state/api.token` dosyasından aldığı token girilir. HTTP istemcileri `Authorization: Bearer` kullanır. Üretim ve demo profillerinde model kimlikleri, endpoint ve bütçe operatörce onaylanır. API yerel operatör için tasarlanmıştır. [Gerçek endpoint ve arayüz sözleşmesi](EC17_BACKEND_API_CONTRACT.md)

```bash
bash scripts/release.sh --state /path/to/private-state --db /path/to/experiments.sqlite3 \
  --profiles configs/demo_job_profiles.json --port 8876 start --workbench --capacity 4
bash scripts/release.sh --state /path/to/private-state status
bash scripts/release.sh --state /path/to/private-state stop
bash scripts/release.sh doctor --models --development
```

- `--state` iş kuyruğunu, logları ve işe ait artefaktları taşır. Dizin operatöre ait ve özel erişimli olmalıdır. `--db` deney indeksinin yeridir. `server.log` başlangıç ve kapanış tanılarını içerir. `/v1/health` kimlik doğrulaması sonrasında hazır API’yi bildirir. API hazır olsa da her EDA işi kendi ispat ve ölçüm durumunu üretir.
- Profil dosyası model rotalarını, modelleri, kaynak tavanlarını, amaçları ve timeout’u tanımlar. `--capacity` bekleyen ve etkin işlerin ortak sınırıdır. Disk rezervi `RTL_ENGINE_MIN_FREE_BYTES` veya `start --reserve` ile ayarlanabilir. Tam regresyon ek yazma payını `RTL_ENGINE_REGRESSION_BUDGET_BYTES` ile alır. [Disk bütçesi](ARTIFACT_POLICY.md)
- `PORT_IN_USE` için farklı port seç veya tanınan önceki servisi kendi state dizini üzerinden durdur. Sağlıksız görünen süreçte `server.log` ve Doctor sonucunu incele. Yeniden başlatmada SQLite bekleyen işleri korur ve çöküşte yarıda kalan etkin işleri `INTERRUPTED` olarak işaretler.
- Eksik GPU veya model, yerel deterministik ALU/decoder profilini engellemez. Model SHA ya da kütüphane hatasında sabit paketleri yeniden doğrula. Eşdeğerlik `UNKNOWN`, `TIMEOUT` veya `FAIL` verirse adayın PPA kabulü gerçekleşmez.
- `INSUFFICIENT_DISK` olursa yeni iş başlatma, tarihsel kanıtı salt okunur göster. Eksik araç veya EDA hatasında rapordaki native nedeni kullan. Başarısız işi iyileşme olarak gösterme.

Geliştirici için `bash scripts/run_checks.sh`, `npm --prefix frontend test` ve `node frontend/tests/browser-check.mjs <yeni-çıktı>` ayrı kontrollerdir. Sonuncusu Playwright 1.57.0 ve onun Chromium paketiyle çalışır. Hazır kurulumu `RTL_PLAYWRIGHT_MODULE` ve `PLAYWRIGHT_BROWSERS_PATH` üzerinden verebilirsin. Tam tarihsel regresyon dondurulmuş deney kayıtlarının yerel arşivini kullanır. [Teknik mimari](architecture.md) · [Paket ve demo](EC18_DEMO_RUNBOOK.md)
