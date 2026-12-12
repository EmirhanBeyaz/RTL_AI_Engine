# UI-02 nihai ürün kabulü

**12 Aralık 2026 · RTL AI Engine 0.18.0-rc.2 · Ubuntu 24.04 x86_64**

**Akademik demo PASS. Yerel kombinasyonel kullanıcı RTL ürünü PASS.**

Akademik demo, izinli operatör profilleriyle gerçek formel, EDA ve model akışlarını kapsar. Genel amaçlı ürün kabulü, bağımsız kullanıcı RTL'inin yerel kombinasyonel import, elaboration, optimizasyon, seçim ve export akışını kapsar. [Makinece okunur kabul](../artifacts/ui02/20261212-final-product/acceptance.json) · [22 rota ve API kapsamı](UI02_ROUTE_API_COVERAGE.md) · [Kabiliyet ve güvenlik sınırları](UI02_IMPORT_AND_SECURITY.md)

## Akademik demo

| Senaryo | Native sonuç |
|---|---|
| ALU, Area | EQY, mapped proof ve binding PASS. Alan 86,450 → 80,066 µm². Seçilen aday ZIP olarak indirildi. |
| CV32E40P RV32IMFC decoder, Performance | EQY, mapped proof ve binding PASS. Varış 0,719303 → 0,669309 ns. Aday 253,232 µm² ve sınır 255 µm². |
| Shared, Instance-specific, Hybrid | Üç native koşuda EQY ve mapped/binding PASS. `NO_IMPROVEMENT` ile referans korundu. Instance-specific adayın ZIP'i doğrulanmış ve amaç dışında olarak indirildi. |
| Multicore | SHA bağlı EC-11 kataloğunda yeni HTTP impact preview. Tarihsel kaynak proof kapsamı gösterildi. |
| CPU, RTX 3050 Ti ve sıralı modeller | Tekli CPU/GPU, sıralı CPU/GPU ve yapılandırılmış fallback rotaları çalıştı. GPU native offload ve kaynak salımı kaydedildi. Sıralı analiz rolü INVALID_RESPONSE, generator ABSTAIN verdi. Referans korundu. |
| Negatif RTL | EQY FAIL ve özgün RTL replay PASS. Hatalı aday reddedildi. |
| Timeout, retry, iptal, rezerv | Timeout ve yeniden deneme TIMEOUT, iptal CANCELLED. Kontrollü rezerv işinde `INSUFFICIENT_DISK` ve native `NOT_RUN`. |
| Objective ve hard constraints | Dengeli hedef IMPROVED, Custom ve Pareto NO_IMPROVEMENT, eksik aktivite gücü NOT_EVALUABLE, imkânsız alan sınırı NO_FEASIBLE_SOLUTION. |

[Tarayıcı, iş kimlikleri ve native SHA kayıtları](../artifacts/ui02/20261212-final-product/browser-integrated-final/browser-evidence.json) · [Disk kontrolü](../artifacts/ui02/20261212-final-product/browser-disk-budget.json)

## Kullanıcı projesi

Yeni `ui02_switch_panel` projesi üç dosya, bir Verilog alt modülü, SystemVerilog top, literal başlık, kullanıcı tanımlı kaynak sırası, define ve `WIDTH=8` ile Chromium'dan kaydedildi. Elaboration ve hiyerarşi PASS. Kaynak ve revizyon SHA'ları servis durdurma, tarayıcı yenileme ve yeniden bağlanmadan sonra aynı kaldı. Sözdizimi kontrolü native ERROR verdi. Eksik include HTTP 400, kimliksiz erişim 401 ve yabancı origin 403 olarak reddedildi.

Yerel katalog `mux_polarity_swap` adayını üretti. Tip, EQY, mapped proof ve binding PASS. Her iki tasarım 9 Nangate45 hücresi, 15,694 µm² ve 0,334096 ns mapped varış verdi. `NO_IMPROVEMENT` ile referans seçildi. Arşiv tarayıcıdan indirildi, SHA doğrulandı ve bağımsız yeniden elaboration/sentez PASS verdi. [Kaynak koşunun makbuzu](../artifacts/ui02/20261212-final-product/browser-final/browser-evidence.json) · [Bağımsız yeniden içe alma](../artifacts/ui02/20261212-final-product/browser-final/independent-evidence.json)

Kaynak görüntüleyici salt okunur kaldı. Düzenlenmiş kaynaklar ayrı revizyon olarak kaydedilebilir. Genel kullanıcı işi bir yerel deterministik aday, sabit ölçüm bağlamı ve mevcut kombinasyonel EDA kurallarıyla sınırlı. Rastgele yerel dosya yolları, yürütülebilir proje talimatı ve kullanıcı sağlayıcı yapılandırması desteklenmiyor. Algorithm Registry beş yürürlükteki tip denetimli dönüşümü ve provider envanterini gösterir. Research Lab 2 Aralık yayın makbuzunda iki tarihsel deney, mapped PPA ve doğrulama kayıtlarını gösterir. Bilimsel araştırma yöntemi seçilmedi.

## Görsel ve işlevsel denetim

Stitch koyu tema, uygulama kabuğu, Inspector ve 22 rota korundu. Hiyerarşi filtrelenebilir, 30 satır sayfalıdır ve port ayrıntısını açarken oluşturur. HTML yükleme, uzun hash, kod, diff, grafikler ve delil tabloları aynı bileşenleri kullanır. 360 px import ve 390, 1024, 1440 px metrik görünümlerinde sayfa yatay taşma denetimi uygulandı. Dinamik alan, kayıtlı veri, hata, eksik ve tarihsel durumlar gerçek servis yanıtlarından gösterildi. [Import](../artifacts/ui02/20261212-final-product/browser-final/import.png) · [Mobil](../artifacts/ui02/20261212-final-product/browser-final/mobile-import.png) · [Formel](../artifacts/ui02/20261212-final-product/browser-final/proof.png) · [Algoritma kataloğu](../artifacts/ui02/20261212-final-product/browser-final/algorithm-registry.png) · [Araştırma kayıtları](../artifacts/ui02/20261212-final-product/browser-final/research-lab.png)

## Release ve bağımlılıklar

EC-18 paket mekanizması ile `8eae3c6` temiz kaynak commit'inden 386 üyeli, 1.035.353 baytlık `0.18.0-rc.2` oluşturuldu. Aynı commit ve Doctor makbuzuyla ikinci paket bayt düzeyinde eşleşti. Paket ve manifest SHA kontrolü geçti. `rc.1` özgün SHA'sı korundu.

Paket boş bir dizine açıldı. Yeni Python 3.12.3 venv, ayrı kuyruk ve deney indeksi kuruldu. `setup --reuse-from` OSS CAD Suite, OpenSTA, Nangate45, sv2v ve CV32E40P için mevcut makinenin dosyalarına bağlandı. Chromium mevcut yerel Playwright dağıtımından çalıştırıldı. Native Yosys 0.70+219, Slang 12.0.0, EQY v0.70-1-gfb8b211, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1 ve OpenSTA 3.1.0 denetlendi. Doctor ilk kısıtlı yürütmede port bağlayamadı. Loopback erişimli tekrar PASS verdi. İzole tarayıcıda import, EQY, mapped proof, binding, seçim, export ve bağımsız reimport tamamlandı. Fiziksel OpenROAD ve model/GPU izole kabul kapsamı dışındadır. [Paket](../artifacts/ui02/20261212-final-product/release-rc2/rtl-ai-engine-0.18.0-rc.2.tar.gz) · [Manifest](../artifacts/ui02/20261212-final-product/release-rc2/RELEASE_MANIFEST.json) · [SHA256SUMS](../artifacts/ui02/20261212-final-product/release-rc2/SHA256SUMS) · [İzole Doctor](../artifacts/ui02/20261212-final-product/isolated-doctor-verified.json) · [İzole tarayıcı ve reimport](../artifacts/ui02/20261212-final-product/browser-isolated/independent-evidence.json)

## Regresyon ve depolama

921 Python, 22 JavaScript testi ve 22 etkileşimli Chromium rotası geçti. Yedi PPA çifti UI-01 referansıyla aynı metrikleri verdi. 14 mapped/binding ve yedi negatif özgün RTL replay geçti. 341 CV32E40P upstream dosyası doğrulandı. Sınırlı CV32E40P temel koşusu PASS_WITH_WARNINGS verdi. Tarihsel bütünlük denetimi aynı altı metadata ERROR'u korudu. [Tam regresyon logu](../artifacts/ui02/20261212-final-product/regression.log) · [Native sonuç karşılaştırması](../artifacts/ui02/20261212-final-product/regression-audit.json) · [Görsel ve etkileşim kaydı](../artifacts/ui02/20261212-final-product/visual-acceptance.json) · [Import güvenlik kaydı](../artifacts/ui02/20261212-final-product/import-security-audit.json)

ARTIFACT_POLICY prosedürüyle 2.870 türetilmiş ara dosya beş zstd pakete alındı. Kaynak kopyalar kaldırılmadan önce üye SHA'ları, arşiv ve bağımsız GNU tar örnek çıkarması doğrulandı. Toplam 1,53 GiB alan açıldı. Tam koşu 4.580.364.288 bayt boş alanla başladı. Kapanışta 1,42 GiB boş alan vardı. EC-17, EC-18 ve UI-01 kayıtlarındaki 438 bağlı dosya ile önceki sürüm SHA'sı tekrar doğrulandı. [Arşiv ve geri okuma makbuzları](../artifacts/ui02/20261212-final-product/storage-maintenance.json) · [UI-02 bütünlük defteri](../artifacts/ui02/20261212-final-product/artifact-integrity.json)

## Tekrar üretim

```bash
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
node frontend/tests/browser-ui02.mjs /path/to/fresh-browser-evidence
python -m scripts.prepare_ui01_profiles /path/to/fresh-profiles --models
node frontend/tests/browser-ui01.mjs /path/to/fresh-demo-evidence /path/to/fresh-profiles/profiles.json --models
python -m scripts.build_release pack /path/to/fresh-release --doctor /path/to/doctor.json
bash scripts/release.sh setup --reuse-from /path/to/rtl-ai-engine
```

## Açık yükümlülükler

Tam çekirdek RTL→mapped, 82-bit feedback, CG-C PARTIAL, kritik RTL ifade izi, aktivite tabanlı güç, fiziksel sign-off, canlı uzak sağlayıcı ve altı tarihsel metadata ERROR açık. Canlı model çağrısı kabulü, bir modelin PPA iyileştirmesi gösterdiği anlamına gelmez. Paket, mevcut yerel araçları paylaşan izole kurulumla doğrulandı. İlk geniş tarayıcı koşusunda test daha önce yüklenmiş kataloğun yükleme düğmesini yeniden bekledi. Import testinin ilk denemelerinde tam metin seçicileri kayıt ve elabore modül adlarıyla uyuşmadı. Kontrollü bağlantı kesintisi de beklenmeyen konsol olayı olarak sayıldı. Seçiciler ve ağ kontrolü düzeltildi. Ham koşu kayıtları tutuldu.
