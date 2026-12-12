# EC-18 release, deployment ve akademik demo kabulü

**12 Aralık 2026 · v0.18.0-rc.1 · Ubuntu 24.04 x86-64 · PASS.** Akademik demo release kapsamı yerel tek operatör, onaylı kombinasyonel RTL profilleri ve sabit EDA ölçüm koşullarıdır. Bu kapsamda açık P0 kalmadı. Kaynak paketi temiz Git commit’i `86311ad` üzerinden derlendi. Paket 990.029 bayt ve doğrulanan 373 kaynak dosyası içerir. Aynı commit ve Doctor makbuzuyla ikinci paket bayt bayt eşleşti. İçeriği değiştirilmiş deneme arşivi reddedildi. [Kaynak paketi](../artifacts/ec18/20261212-academic-release/release-final/rtl-ai-engine-0.18.0-rc.1.tar.gz) · [Manifest](../artifacts/ec18/20261212-academic-release/release-final/RELEASE_MANIFEST.json) · [SHA-256](../artifacts/ec18/20261212-academic-release/release-final/SHA256SUMS)

## Kurulum ve deployment

Paket boş bir dizinde çıkarıldı. İlk Doctor kontrolü eksik araç ve profille ERROR verdi. `setup --reuse-from`, yeni Python 3.12 venv oluşturdu ve mevcut EDA ile CV32E40P kaynaklarına bağlantı kurdu. İkinci kurulum aynı sonucu verdi. İş kuyruğu, deney indeksi, loglar ve kaynak snapshot’ları yeni dizinlerde oluştu. Bu doğrulama mevcut aracın paylaşıldığı izole kurulumdur. [Kurulum makbuzu](../artifacts/ec18/20261212-academic-release/installation-evidence.json) · [İzole Doctor](../artifacts/ec18/20261212-academic-release/doctor-ready-isolated.json)

Doctor Python paketlerini, Node.js, Yosys/Slang, EQY, SBY/Bitwuzla, Verilator/Icarus, OpenSTA, isteğe bağlı OpenROAD/sv2v, Nangate45 ve 341 upstream dosyasını denetledi. Yerel modeller için llama.cpp b12753 CPU/CUDA arşivleri, iki Qwen GGUF ve CUDA aygıt tanıması doğrulandı. OpenROAD 26Q2-1164-g08f67ee5ec, OpenSTA 3.1.0, Yosys 0.70+219, Slang 12.0.0, EQY v0.70-1-gfb8b211 ve Python 3.12.3 gözlendi. [Yerel Doctor](../artifacts/ec18/20261212-academic-release/doctor-host-verified.json) · [Bağımlılık ve lisans kayıtları](THIRD_PARTY_NOTICES.md)

`release.sh` mevcut `serve` giriş noktasını kullanır. Ayarlanabilir port, state ve deney veritabanı ile iş kapasitesini yönetir. `/v1/health`, Bearer kimliği altında servis hazır durumunu ve kapasiteyi verir. Token sahibiyle sınırlı dosyada tutulur. Gerçek port çakışması, kimliksiz HTTP, yabancı origin, yanlış model SHA, geçersiz konfigürasyon ve disk rezervi negatifleri doğrulandı. Aynı port temiz kapanıştan sonra yeniden kullanılabildi. Eski `queue/1`, eklemeli `submissions` tablosuyla `queue/2` oldu. Etkin eski iş `INTERRUPTED` olarak kaldı. [Güvenlik ve deployment kanıtı](../artifacts/ec18/20261212-academic-release/security-audit.json)

## Demo sonuçları

| Vaka | Sonuç ve zaman |
|---|---|
| A · ALU Area | **IMPROVED**, 3,67 sn. Standart hücre alanı 86,450 → 80,066 µm². EQY, mapped ve binding PASS. Seçilmiş snapshot’tan ZIP üretildi. |
| B · CV32E40P decoder Performance | **IMPROVED**, 7,12 sn. STA veri varışı 0,719303 → 0,669309 ns. Aday 253,232 µm², 255 µm² sınırı içinde. |
| C · Parametreli üç politika | Shared 3,78 sn, Instance-specific 3,78 sn, Hybrid 4,70 sn. Adayların RTL/mapped/binding kapıları PASS. Alan hedefi referansı korudu. |
| D · Dual-core | Canlı HTTP impact preview PASS, yaklaşık 0,02 sn. Katalog ve kapsam önceki SHA bağlı EC-11 kaydından. Yeni dual-core ispatı NOT_RUN. |
| E · Yerel CPU/GPU | İki modelin sıralı çağrıları ve açık fallback doğrulandı. Sıralı GPU işi 18,00 sn, CPU işi 20,35 sn sürdü. Üretici `ABSTAIN` verdi, canlı model koşularında referans korundu. |
| F · Hatalı RTL | Yaklaşık 2,25 sn. Native EQY FAIL, özgün RTL replay PASS. Referans korundu, aday mapped değerlendirmeye geçmedi. |
| G · Export/reimport | Yaklaşık 0,26 sn. ALU ZIP’i ve HTTP’den indirilen Instance-specific ZIP’i bağımsız açma, hash, elaboration ve sentezden geçti. |

GPU’nun ilk erişim sorgusu bir sıralı çağrıda `GPU_UNAVAILABLE` verdi. NVIDIA cihazı etkin haldeyken tekrar iki fiziksel model çağrısı tamamlandı, offload ve proses kaynak salımı kaydedildi. CPU-only sıralı koşuda iki model yine çalıştı. Kontrollü GPU erişim yokluğu deterministik ALU ve decoder kabulünü engellemedi. Modeli açıkça isteyen model dosyasız pakette E **NOT_RUN**, genel sonuç **PARTIAL** ve çıkış kodu 2 oldu. Negatif RTL ve export/yükleme kontrolleri aynı koşuda tamamlandı. [Demo senaryoları, süreler ve native yollar](../artifacts/ec18/20261212-academic-release/demo-scenarios.json) · [Çalıştırma kılavuzu](EC18_DEMO_RUNBOOK.md)

## Release kapısı, bakım ve sınırlar

Tam regresyon `17 dk 46 sn` sürdü, tepe RSS 467 MiB ölçüldü ve çıkış kodu 0 / PASS_WITH_WARNINGS oldu. Motorun nihai kaynakları korunurken yapılan Doctor ve demo kapısı düzeltmeleri, ayrıca hedefli testler ve nihai arşivden yeni kurulumla doğrulandı. 902 Python, 15 JavaScript ve 22 Chromium rotası, yedi aynı PPA çifti, 14 mapped/binding, yedi özgün negatif replay ve 341 upstream dosya denetlendi. EC-17’nin 313 SHA bağlı kanıtı aynı kaldı. Bilinen altı tarihsel metadata ERROR açık kayıtlıdır. [Regresyon denetimi](../artifacts/ec18/20261212-academic-release/regression-audit.json) · [Kaynak makbuzu](../artifacts/ec18/20261212-academic-release/regression-resource.log) · [Artefakt bütünlüğü](../artifacts/ec18/20261212-academic-release/artifact-integrity.json)

1.250.000.000 bayt koruma rezervi ve 3.000.000.000 bayt regresyon yazma marjı uygulandı. Önceki test çalışmasındaki 62 geçici sentez dosyası 28 benzersiz içerik olarak arşivlendi. Bağımsız geri yükleme geçti ve bakım 432 KiB açtı. Yeni koşularla boş alan 6,39 GiB’den 2,88 GiB’ye düştü. Kapanışta 51 yeni kanıtın SHA’sı ve 10 SQLite bütünlük denetimi geçti. Paket kaynak dosyalarını içerir. Kurulu araçlar, modeller ve tarihsel deney arşivi mevcut konumlarında saklanır. [Depolama kaydı](../artifacts/ec18/20261212-academic-release/storage-maintenance.json)

Tam çekirdek RTL→mapped, 82-bit feedback, CG-C, kritik yol RTL ifade izi, aktivite tabanlı güç, fiziksel sign-off, canlı uzak inference ve tarihsel metadata açık. UI tasarım veya araştırma fazı açılmadı. [Kabiliyet matrisi](EC18_RELEASE_CAPABILITIES.md) · [Teknik borç](EC17_TECHNICAL_DEBT.md) · [Stitch API handoff](EC17_BACKEND_API_CONTRACT.md) · [Makinece okunur kabul](../artifacts/ec18/20261212-academic-release/acceptance.json)
