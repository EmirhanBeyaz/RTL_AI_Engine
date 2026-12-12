# EC-17 nihai backend kabulü

12 Aralık 2026 · **PASS — 27 Aralık akademik demosunun yerel backend kapsamı.** Açık P0 yok. Kabul, operatörün onayladığı kombinasyonel modül ve instance profilleri ile doğrulanmış yerel CPU/GPU rotalarını kapsar. Tam çekirdek RTL→mapped ve CG-C **PARTIAL**. Fiziksel sign-off ve uzak sağlayıcıların canlı kabulü **NOT_RUN**. Araştırma algoritması seçilmedi. EC-18 başlatılmadı. [Kabul kararı](../artifacts/ec17/20261211-backend/acceptance.json) · [Destek matrisi](EC17_RELEASE_CAPABILITIES.md)

## Gerçek ürün akışları

İşler kimlik doğrulamalı loopback HTTP ile başlatıldı. Instance işleri güncel SHA bağlı impact preview ve aynı parametrelerle başladı. Native specialization yalnız uygulanacak edit’i ve ilgili hiyerarşiyi değiştirdi. Tüm tasarımın üst port eşdeğerliği, mapped-netlist ispatı ve artefakt bağı objective seçiminden önce denetlendi. PPA değerleri eşlenmiş standart hücre alanı ve sentez sonrası STA veri varışıdır. [Gerçek HTTP işleri ve native kanıtlar](../artifacts/ec17/20261211-backend/final/http-evidence.json)

| Gerçek iş | Sonuç | Ölçüm veya kanıt |
|---|---|---|
| ALU, Area | **IMPROVED** | EQY, mapped proof ve binding PASS. Alan **86,450 → 80,066 µm² (%7,38)**. Veri varışı 0,615191 → 0,634165 ns. |
| CV32E40P RV32IMFC decoder, Performance | **IMPROVED** | EQY, mapped proof ve binding PASS. Veri varışı **0,719303 → 0,669309 ns (%6,95)**. Alan 249,774 → 253,232 µm², 255 µm² sınırı içinde. İkinci aday native FAIL verdi, özgün RTL replay farkı doğruladı. |
| Parametreli RTL, Shared ve Instance-specific | Aday proof **PASS**, seçim **NO_IMPROVEMENT** | WIDTH=8. İki aday da 0,397575 ns, alan 34,580 → 35,378 µm². Referans seçildi. İki doğrulanmış aday ZIP’i HTTP’den indirildi, ayrı dizinlerde hash, elaboration ve synthesis tekrar geçti. |
| Parametreli RTL, Hybrid | Aday proof **PASS**, seçim **NO_IMPROVEMENT** | Bağımsız girişli dört lane, üç doğrudan edit ve bir korunan instance. EQY, mapped/binding ve reimport PASS. Alan 77,672 → 80,864 µm². İlk ortak girişli fikstür, EQY çıkış alias tanığı özgün RTL’de tekrar edilemediği için **UNKNOWN** kaldı. |
| CV32E40P dual-core | HTTP preview **PASS**, kaynak RTL **PASS** | Seçilmiş çekirdek preview’i çalıştı. Önceki EC-11 bileşim kanıtı SHA ve konfigürasyonla yeniden denetlendi, yerleşmiş düşük faz reset kapsamı korunur. Dual-core RTL→mapped **NOT_RUN**. |
| UART | HTTP inspect **PASS**, referans korundu | Sıfır aday. Önceki PDR, mapped ve bağ kanıtı güncel kaynak karmasına bağlandı. Yeni sıralı optimizasyon çalıştırılmadı. |
| Custom ve Pareto | **NO_IMPROVEMENT** | Alan kazancı ve varış kaybı birlikte değerlendirildi, referans korundu. |
| Balanced | **IMPROVED** | ALU, alan ve varış ağırlıklarıyla seçildi. Aktivite verisi gerektiren Power **NOT_EVALUABLE**. |
| Uygulanamaz sert alan sınırı | **NO_FEASIBLE_SOLUTION** | `max_area_um2=0`, hiçbir tasarım seçilmedi. |

[Bağımsız ZIP reimport](../artifacts/ec17/20261211-backend/export-readback.json) · [Hybrid ilk koşu](../artifacts/ec17/20261211-backend/final/hybrid-http.json) · [Hybrid doğrulanan koşu](../artifacts/ec17/20261211-backend/hybrid-repeat/hybrid-http.json) · [Dual-core kaynak kanıtı](../artifacts/ec17/20261211-backend/final/preparation/dual-source-audit.json) · [UART kanıtı](../artifacts/ec17/20261211-backend/final/preparation/uart-retention.json)

## Kuyruk, erişim ve hata davranışları

- Paralel gönderilen Shared ve Instance-specific işler ayrı native artefakt üretti. Aynı idempotency anahtarı ve gövde, servis yeniden başladıktan sonra da aynı işle eşleşti. Farklı gövde `409` aldı. Bir saniye süreli gerçek decoder işi ve izinli tekrarı `TIMEOUT` verdi. Aynı retry tekrar gönderilince mevcut retry kimliği döndü, ikinci retry `409 RETRY_UNAVAILABLE` aldı. Sıradaki ALU inspect PASS verdi. [HTTP lifecycle](../artifacts/ec17/20261211-backend/lifecycle-repeat/lifecycle-http.json)
- Etkin HTTP iş iptali `CANCELLED` ve sonuç indirme `404` verdi. Alt süreç sonlandırması kontrollü süreç testiyle, yüklü model sürecinin ve GPU belleğinin serbest bırakılması ayrı native GPU deneyiyle doğrulandı. Native TIMEOUT tanı raporu indirilebilir ve seçilebilir tasarım içermez. [Güvenlik denetimi](../artifacts/ec17/20261211-backend/security-audit.json) · [GPU iptali](../artifacts/ec17/20261211-backend/gpu/native-gpu-cancel.json)
- HTTP negatifleri; eksik oturum, erişilemeyen profil, yanlış scope, eski preview, yerelde harici RTL paylaşım isteği, model override, traversal ve iş dışı artefakt erişimini kapsadı. Kontrollü regresyonlar parametre/define uyuşmazlığı, kanıt manipülasyonu, kaynak değişmiş bekleyen iş, bozuk model yanıtı, formel kapsamın yanlış yükseltilmesi, disk rezervi, EDA hatası, SSRF, secret suppression ve export bağımlılıklarını kapsadı. Fiziksel OOM ve diski gerçekten dolduran deney **NOT_RUN**. Uzak protokol ve OOM sınıflandırması kontrollü girdilerle sınandı. [Güvenlik denetimi](../artifacts/ec17/20261211-backend/security-audit.json)

## Yerel provider ve GPU

Kurulu llama.cpp b12753 CPU/CUDA 12.8, paket arşivleri, iki GGUF ve Pre-EC17’nin 40 SHA kaydı yeniden doğrulandı. RTX 3050 Ti üzerinde tek Qwen 0.5B çağrısında **25/25** katman, sıralı 0.5B → 1.5B → 0.5B koşusunda **25/25, 29/29, 25/25** katman yüklendi. Ölçülen GPU tepe belleği yaklaşık 614 MiB ve 1.340 MiB idi. Her çağrıdan sonra proses VRAM’i serbest bırakıldı. Model `ABSTAIN` ve `INVALID_RESPONSE` ayrı kaldı. İki çağrı bütçeli Hybrid rota **8/25** GPU → CPU → deterministik fallback ile `NO_IMPROVEMENT` verdi. Tek çağrılı ilk rota CPU çağrısını `PROVIDER_BUDGET_EXCEEDED` ile reddetti. GPU erişim sorgusu ilk bütçe denemesinde `GPU_UNAVAILABLE` verdi. NVIDIA sorgusu etkin haldeyken yapılan HTTP tekrarında 32 MiB sınırı `RESOURCE_BUDGET_EXCEEDED` verdi, GPU modeli yüklenmedi ve gerçek CPU fallback çalıştı. [GPU/provider kabulü](../artifacts/ec17/20261211-backend/gpu-provider-regression.json) · [Gerçek HTTP VRAM sınırı](../artifacts/ec17/20261211-backend/gpu/budget-repeat/receipt.json)

Yerel GPU ve CPU oturumları bu smoke koşularında doğrulanmış PPA kazancı üretmedi. Kontrollü ALU negatifinin EQY FAIL ve özgün replay PASS sonucu model incelemesinden sonra da geçerli kaldı. Instance işi deterministik onaylı native bundle, model tabanlı modül işi mevcut orchestration sözleşmesini kullanır. Uzak/cloud canlı çağrı, ücretli API, model indirme ve yeni hız benchmark’ı yapılmadı. [Provider iş kayıtları](../artifacts/ec17/20261211-backend/gpu/live-evidence.json)

## Regresyon, kaynak tüketimi ve arşiv

- 897 Python, 15 JavaScript, Chromium’da 22 rota iki bağımsız çalıştırmada PASS. Her Chromium koşusunda üç viewport, dört ekran görüntüsü, canlı decoder sonucu ve VCD kontrolü ile sıfır tarayıcı hatası ve dış istek. BODY odak düşüşü için DOM yeniden çiziminde kimliği koruyan ve gerekirse workspace odağına dönen hedefli düzeltme yapıldı.
- Yedi birebir PPA çiftinde 14 mapped/binding PASS ve yedi özgün negatif replay PASS. 341 CV32E40P upstream dosyası doğrulandı. Tarihsel 8.150 kayıt içinde aynı altı metadata ERROR korundu.
- Tam regresyon **17 dk 37 sn** sürdü ve tepe RSS **469 MiB** ölçüldü. Python test aşaması **14 dk 43 sn** sürdü. Süreç **0 / PASS_WITH_WARNINGS** ile tamamlandı. 1.250.000.000 bayt disk rezervi ve 3.000.000.000 bayt regresyon yazma marjı uygulandı.
- Önceki test koşusundaki 62 geçici sentez dosyası 28 benzersiz içerik olarak kayıpsız paketlendi. Bağımsız geri yükleme doğrulandı. Bakımın ölçülen net kazanımı 432 KiB. Yeni kabul ve regresyon sonrasında boş alan **9,62 GiB’den 6,43 GiB’ye** indi. **313 kanıt dosyasının SHA’sı ve altı SQLite bütünlük denetimi** geçti.

[Regresyon denetimi](../artifacts/ec17/20261211-backend/regression-audit.json) · [Chromium ilk koşu](../artifacts/ec17/20261211-backend/browser-verified/browser-summary.json) · [Chromium tekrar](../artifacts/ec17/20261211-backend/browser-repeat/browser-summary.json) · [Kaynak makbuzu](../artifacts/ec17/20261211-backend/regression-resource.log) · [Disk bakımı](../artifacts/ec17/20261211-backend/storage-maintenance.json) · [Artefakt ve SQLite bütünlüğü](../artifacts/ec17/20261211-backend/artifact-integrity.json)

## Tekrar üretim ve handoff

```bash
source scripts/environment.sh
bash scripts/run_checks.sh
npm --prefix frontend test
node frontend/tests/browser-check.mjs artifacts/ui_validation/ec17-browser-reproduction
"$RTL_ENGINE_PYTHON" -m scripts.check_ec17_http artifacts/ec17/reproduction --prepare
"$RTL_ENGINE_PYTHON" -m scripts.check_ec17_http artifacts/ec17/reproduction
"$RTL_ENGINE_PYTHON" -m scripts.check_ec17_http artifacts/ec17/reproduction --hybrid
"$RTL_ENGINE_PYTHON" -m scripts.check_ec17_http artifacts/ec17/reproduction --lifecycle
"$RTL_ENGINE_PYTHON" -m scripts.check_pre_ec17_gpu artifacts/ec17/reproduction/gpu --api
"$RTL_ENGINE_PYTHON" -m scripts.check_pre_ec17_gpu artifacts/ec17/reproduction/gpu --retry-hybrid
```

Araçlar Python 3.12.3, Node.js 18.19.1, Yosys 0.70+219, EQY v0.70-1-gfb8b211, OpenSTA 3.1.0 ve SHA ile sabitlenmiş llama.cpp b12753 CPU/CUDA 12.8. GPU API komutları GPU’ya erişen ana sistemde, Chromium loopback ve kurulu Playwright ile çalıştırılır. CLI işlemleri yeni çıktı dizini kullanır.

Stitch entegrasyon sözleşmesi gerçek endpoint, şema, izin ve kabul semantiğini toplar. Altı tarihsel metadata ERROR, kritik RTL ifade izi, 82-bit feedback, CG-C, tam çekirdek RTL→mapped, PicoRV32 lint/mapped, aktivite tabanlı güç, fiziksel ihlaller ve sign-off, anten kapsamı ve canlı uzak sağlayıcılar kendi teknik borç kapsamlarında açık. [API sözleşmesi](EC17_BACKEND_API_CONTRACT.md) · [Teknik borç kaydı](EC17_TECHNICAL_DEBT.md)
