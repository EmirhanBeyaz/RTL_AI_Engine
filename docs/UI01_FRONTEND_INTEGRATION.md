# UI-01 üretim Workbench entegrasyonu

**12 Aralık 2026 · PASS.** 27 Aralık akademik demosunun yerel, operatör onaylı kapsamında açık P0 kalmadı. Mevcut Stitch çalışma alanı, 22 rota, koyu görsel kimlik, Inspector, dalga şekli ve ortak bileşenler korundu. API ve ölçüm sonuçlarından gelen alanlar mevcut ekranlara eklendi. [Rota ve etkileşim matrisi](UI01_ROUTE_API_COVERAGE.md)

## Entegrasyon ve kabul kapsamı

- **Projeler ve kaynaklar.** Project Launcher ve Import Wizard onaylı profil envanterini gösterir. Hardware Explorer gerçek elaboration/HKL, arayüzler, modül hiyerarşisi ve işe ait SHA bağlı RTL dosyalarını açar. Tarayıcıdan keyfî dosya yükleme, dosya yolu aktarımı ve kaynak düzenleme backend’de desteklenmiyor.
- **Hedef ve etki.** Alan, performans, güç, dengeli, özel ve Pareto hedefleri mevcut native politika şemasına gönderilir. Sert koşullar, aday/EDA bütçesi ve provider çağrı limiti backend’de doğrulanır. Shared, Instance-specific ve Hybrid formları sealed katalogdan üretilir. Scope, kaynak karması veya profil değişiminde sunucu eski önizlemeyi reddeder. Dual-core görünümü açıkça tarihsel katalog ve canlı preview ayrımını gösterir.
- **İş yaşam döngüsü.** Workbench iş aşamasını servisten okur. Progress yüzdesi türetilmez. Durum, iptal, süre aşımı ve tek retry SQLite iş kimliğine bağlıdır. Retry ile uzak RTL paylaşımı için yeniden açık izin gerekir. Geçici hata, oturum düşmesi veya yeniden başlatma sonrasında iş bağlantısından yeniden girilebilir.
- **Doğrulama, ölçüm ve export.** RTL proof, RTL→mapped, binding, özgün replay, objective kararı ve fiziksel durum ayrı gösterilir. İşte kabul edilen modül veya instance snapshot’ı gerçek ZIP olarak indirilebilir. Objective tarafından elenen ama bağı doğrulanmış instance ZIP’i ayrı tutulur. Güç ölçümü eksikse `NOT_EVALUABLE`, uygulanamaz sınırda `NO_FEASIBLE_SOLUTION` gösterilir. Kayıtlı EC-10 ve EC-12 ölçümlerindeki mapped, placement/CTS ve post-route aşamaları ve vectorless güç tanısal kapsamlarıyla sunulur. Belirsiz kaynak izi yükseltilmez.
- **Provider ve host.** Yerel CPU/CUDA cihaz envanteri, Doctor makbuzu ve gerçek model çağrısı ayrı. Model rolü, provider, runtime kaynakları, offload, fallback, ABSTAIN, token ve gerçekleşen çağrı süresi gösterilir. Rol rotaları operatör profilinden gelir. Uzak ve cloud profilleri ayrı paylaşım izni gerektirir ve canlı uzak kabul açık kalır.

[Tarayıcı E2E kanıtları](../artifacts/ui01/20261212-integration/browser-checked/browser-evidence.json) · [Güvenlik denetimi](../artifacts/ui01/20261212-integration/security-audit.json)

## Gerçek Chromium deneyleri

| Akış | Tarayıcıdan gözlenen sonuç |
|---|---|
| A · ALU | Area **86,450 → 80,066 µm²**, yaklaşık 3,9 sn. RTL/mapped/binding PASS. Seçilmiş kaynak ZIP’i indirildi. |
| B · CV32E40P decoder | Veri varışı **0,719303 → 0,669309 ns**, yaklaşık 7,1 sn. Aday alanı **253,232 µm²**, 255 µm² sınırı içinde. |
| C · Shared, Instance-specific, Hybrid | Gerçek HTTP preview, kapsam kontrolü ve native proof PASS. İşler yaklaşık 3,8–4,8 sn. Alan hedefinde referans korundu. |
| D · Dual-core | Tarihsel kaynak kapsamı SHA ile doğrulandı. Seçilen çekirdek için canlı preview PASS. Yeni full-core proof NOT_RUN. |
| E · CPU/GPU | Tek model CPU/GPU yaklaşık 7,9/9,4 sn, iki sıralı model CPU/GPU yaklaşık 19,1/18,1 sn. GPU→CPU→deterministik fallback gerçekleşti. Yerel model koşularında doğrulanmış PPA kazancı oluşmadı. |
| F · Hatalı aday | Native EQY FAIL, özgün RTL replay PASS, VCD ve farklı çıktı değeri arayüzden gözlendi. Referans korundu. |
| G · ZIP/reimport | İndirilen ALU ve Instance-specific ZIP SHA’ları eşleşti. Ayrı açma, elaboration ve sentez PASS. Instance ZIP’i objective seçimi dışında etiketlendi. |
| H · İş güvenilirliği | Gerçek decoder timeout ve tek retry yaklaşık 1,1 sn. Yeniden başlatmadan sonra ikinci retry 409. Geçersiz scope ve eski preview 400. Etkin iptal CANCELLED, sonuç 404. Kontrollü yüksek disk rezervinde backend işi başlatmadan INSUFFICIENT_DISK gösterildi. |
| I · Koşullu ölçüm ve amaç | Power NOT_EVALUABLE, sıfır alan sınırı NO_FEASIBLE_SOLUTION, Balanced IMPROVED, Custom/Pareto NO_IMPROVEMENT. Kayıtlı fiziksel sahnelerde vectorless kapsamı gösterildi. |

Chromium, 22 rota başlığı, ana form etkileşimleri, DOM ile native sonuç tutarlılığı, ağ istekleri, kaynak/VCD/ZIP erişimi ve sekmenin yeniden yüklenmesini denetledi. Beklenen erişim redleri dışında HTTP hatası gözlenmedi. Tarayıcı konsol hatası ve dış istek sıfır. İş token’ı URL’ye veya kalıcı tarayıcı deposuna yazılmadı. Mobil tablolar 390 pikselde belge taşması olmadan klavyeyle yatay kayıyor. [Görsel denetim](../artifacts/ui01/20261212-integration/visual-regression.json) · [Son kaynakla 22 rota](../artifacts/ui01/20261212-integration/browser-final-routes.json) · [Mobil klavye kanıtı](../artifacts/ui01/20261212-integration/visual-mobile-latest.json) · [Bağımsız ZIP reimport](../artifacts/ui01/20261212-integration/browser-export-reimport.json)

## Tekrar üretim

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.prepare_ui01_profiles artifacts/ui01/new-profiles --models
bash scripts/release.sh --profiles artifacts/ui01/new-profiles/profiles.json start --workbench
bash scripts/release.sh stop
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

`--models` yalnız kurulu, SHA bağlı yerel modelleri hazırlar. Modeller yoksa bu bayrağı çıkar. Tarihsel görünümler operatörün `--instance-report`, `--timing-report`, `--physical-report` ve `--doctor-report` dosyalarını onaylı olarak kaydetmesiyle açılır. Genişletilmiş tarayıcı senaryosu `frontend/tests/browser-ui01.mjs` içindedir. [Backend’e temel bağlantı](EC17_BACKEND_API_CONTRACT.md) · [EC-18 araç ve offline çalışma](EC18_RELEASE_AND_DEPLOYMENT.md)

## Regresyon ve korunan sınırlar

Son kaynaklarla **904 Python**, **20 JavaScript**, **22 Chromium rotası** geçti. Yedi eş PPA çifti, 14 mapped/binding, yedi özgün negatif replay ve 341 upstream dosyası doğrulandı. Tam motor regresyonu **17 dk 45 sn** sürdü ve `PASS_WITH_WARNINGS` kod 0 verdi. İlk genel regresyon, uzak retry için yenilenen izin denetimi eklendiğinde durduruldu ve sonuç kabulüne alınmadı. [Regresyon denetimi](../artifacts/ui01/20261212-integration/regression-audit.json)

1,25 GB koruma rezervi ve 3,00 GB yazma bütçesi uygulandı. Eski test ara çıktıları ve yanında Verilog/istatistik/üretim tarifi bulunan ikincil generic JSON kopyaları arasından 2.994 dosya geri yüklemesi doğrulanabilen 11 pakete alındı. Arşivleme **3,51 GiB** alan kazandırdı. Yeni test ve kabul çıktılarından sonra **2,95 GiB** boş alan ölçüldü. 74 yeni kanıt SHA’sı, dört SQLite bütünlük denetimi, EC-17/18’den 364 eski SHA kaydı ve özgün **0.18.0-rc.1** paketinin SHA’sı doğrulandı. [Depolama ve geri yükleme](../artifacts/ui01/20261212-integration/storage-maintenance.json) · [Artefakt bütünlüğü](../artifacts/ui01/20261212-integration/artifact-integrity.json)

Tam çekirdek RTL→mapped ve 82-bit feedback, CG-C, RTL ifade kökeni, aktivite tabanlı güç, fiziksel sign-off ve canlı uzak inference kendi açık yükümlülüklerinde kalır. Altı tarihsel metadata ERROR kaydı korunur. UI-02 veya akademik araştırma başlatılmadı. [Makinece okunur kabul](../artifacts/ui01/20261212-integration/acceptance.json)
