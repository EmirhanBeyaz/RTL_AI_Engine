# Teknik inceleme dizini

Sunumu okumak için [başlangıç rehberinden](BASLANGIC.md) veya [örnek deneylerden](ORNEK_DENEYLER.md) başlayın. Bu dizin, uygulamanın içini ve kanıtları incelemek isteyen okuyucu içindir.

| Aradığınız bilgi | Konum |
|---|---|
| Güncel masaüstü kabulü | [Sunum kabulü](../PRESENTATION01_ACCEPTANCE.md) · [Önceki AI ve işlemci kabulü](../DT02_DESKTOP_AI_INTEGRATION.md) |
| ALU ve komut çözücü ispat/ölçüm kayıtları | [Yayımlanan gerçek araç çıktıları](../../artifacts/published/README.md) |
| Ubuntu başlatıcısı ve pencere güvenliği | [desktop](../../desktop/) · [Masaüstü doğrulaması](../DT01_DESKTOP_APPLICATION.md) |
| Yerel web arayüzü ve masaüstü ekranları | [frontend](../../frontend/) · [22 ekran ve API kapsamı](../UI02_ROUTE_API_COVERAGE.md) |
| Motor, iş kuyruğu, eşdeğerlik ve sentez | [rtl_engine](../../rtl_engine/) · [Mimari](../architecture.md) |
| Örnek devreler ve deney ayarları | [benchmarks](../../benchmarks/) · [configs](../../configs/) · [CV32E40P kaynak kilidi](../../third_party/README.md) |
| Yerelde tekrar çalıştırma | [Araç kurulumu](../EC18_INSTALL_AND_USE.md) · [Geliştirici komutları](../development.md) |
| Araştırma hedefi ve sınırları | [Proje kapsamı](../PROJECT_SCOPE.md) · [Araştırma sözleşmesi](../RESEARCH_CONTRACT.md) · [Bağımsız denetim](../research/SCI01_ADVERSARIAL_RESEARCH_AUDIT.md) |

Depoda küçük, paylaşılabilir deney kanıtları bulunur. Ham native çıktıların tamamı, araç ikilileri, model ağırlıkları ve SQLite deney kayıtları yerel çalışma ortamında tutulur. Tarihsel regresyon için ilgili arşivler ayrıca gerekir. [Deney arşivi açıklaması](../../artifacts/README.md)
