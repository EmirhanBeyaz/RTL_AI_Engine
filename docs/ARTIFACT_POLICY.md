# Deney kanıtları ve disk bakımı

Her görev başlangıcında ve kapanışında boş disk alanını, proje ve artefakt boyutlarını ve büyük çıktı kategorilerini kaydet. EDA, solver, tarayıcı ve fiziksel koşu bütçesine canlı boş alanı dahil et. Kapanış sırası deney kaydı, bakım ve bütünlük denetimidir.

1. Tamamlanmış deneylerdeki ara çıktıları, derleme ve önbellek dosyalarını, solver geçici dosyalarını sınıflandır. Kod, test, API, CLI, SQLite sonuç yolları, manifest, belge ve dinamik model sağlayıcılarının bağımlılıklarını kontrol et. Kanıt niteliği taşımayan, referans edilmeyen ve yeniden üretilebilir geçici dosyalar kaldırılabilir.
2. Kaynak RTL, upstream, kullanıcı projeleri, model dosyaları, sonuçlar, olumsuz bulgular, formel log/karşı örnek/replay, kabul ve ilk SHA/binding kayıtları, gerekli netlistler, konfigürasyon, SQLite, Git geçmişi ve commit edilmemiş kullanıcı değişiklikleri korunur. Deney dizinini topluca silme. Kalıcı kaynak veya tekrar üretilebilirlik etkileniyorsa gerekçeli kullanıcı onayı al. Proje dışında otomatik temizlik yapma.
3. Aynı görünen dosyalarda bayt eşitliğini SHA-256 ile doğrula. Referans yolları ve bağımsız snapshot semantiği korunuyorsa tekilleştir. Değiştirilebilir dosyaları hard link ile birleştirme.
4. Seyrek kullanılan kanıtları kayıpsız arşivlerken ilk bağın açık dosya gereksinimini ve API/CLI erişimini denetle. Arşiv ve açılmış içerik SHA-256 değerlerini karşılaştır, bağımsız açma/okuma ve geri yükleme komutunu doğrula. Ham dosyayı ancak bu kontrollerden sonra kaldır. Canlı okuyucunun gerek duyduğu dosyayı yerinde tut.
5. Bakım sonrası ilgili SHA, manifest, binding, SQLite, bağımlılık, API ve hedefli regresyon denetimlerini kaydet. Belirsiz dosyayı koru.

Her koşunun `storage-maintenance.json` kaydı başlangıç ve temizlik öncesi/sonrası boş alanı, üretilen veriyi ve net kazancı; işlem başına yolu, boyutu, gerekçeyi, bağımlılık denetimini, gerekli SHA değerlerini ve varsa geri yükleme komutunu içerir. Korunan kanıtları, bütünlük sonucunu ve kullanıcı kararı gerektiren önerileri ayrıca kaydet.

## Başlatma bütçesi ve koşu sırasında izleme

- `RTL_ENGINE_MIN_FREE_BYTES` iş hacminde korunacak boş alanı belirler. Varsayılan 1.250.000.000 bayttır. HTTP işçisi bunu yeni iş başında denetler. Yer kalmadığında iş `INSUFFICIENT_DISK` ile sonuçlanır.
- `bash scripts/run_checks.sh` bu rezerve ek olarak varsayılan 3.000.000.000 bayt koşu bütçesi ister. `RTL_ENGINE_REGRESSION_BUDGET_BYTES` ile iş kapsamına uygun bir tahmin verilebilir. Routing veya deneysel tam çekirdek çalıştırmalarında önce aynı teknoloji/iş yükünün daha önceki fiziksel disk tüketimini kontrol et ve bütçeyi buna göre belirle.
- Ortak `run_command` yolunu kullanan Yosys, EQY, SBY, OpenROAD ve diğer EDA komutlarında çıktı diski başlatmadan önce, çalışırken 0,5 saniyede bir ve çıkışta örneklenir. Eşik aşıldığında komut grubuna son verilir. Ham log ve komut makbuzundaki `disk` alanı kullanılabilir en düşük örneği ve son değeri saklar. Ölçüm örneklemelidir. Araç sürümü sorgularında ve ortak yürütücünün dışında başlatılan araçlarda operatör denetimi kullanılır.

## Ara dosya yaşam döngüsü

Tam regresyon, yoğun routing ve formel koşulardan sonra hızlı bir disk envanteri al. Bir sonraki pahalı koşudan önce fiziksel boyutları ve tamamlanmış koşu ara dosyalarını yeniden incele. `du -x -B1 -d2 artifacts` fiziksel tüketimi, `du -x --apparent-size -B1 -d2 artifacts` mantıksal boyutu gösterir. Hardlink sayımları ve symlink hedefleriyle kast edilen kapsamı kaydet. Etkin deney, dosya tabanlı API indirmesi, yapılandırma, SHA/binding, upstream/model ve kaynak bağımlılıklarını gözden geçir. Bilinen aktif okuyucu ve hash zinciri olan dosyalar açık kalır.

Tamamlanmış, referanssız ve yeniden üretilebilir ara dosyalar için dosya adı, fiziksel bayt, mantıksal bayt, değişiklik zamanı ve sınıflandırmadan oluşan bir JSON planı hazırla. `scripts.storage_maintenance` bu açık planı paketler. Bir paketteki eş SHA-256 içerik tek üyeye yazılır. Her üye tekrar okunur ve bağımsız GNU tar çıkarma örneği denetlenir. Arşiv ve dayanıklı makbuz hazır olduktan sonra özgün dosyalar kaldırılır. Geri yükleme aynı içerikli dosyaları ayrı inode’larla açar ve değişmiş dosyaya yazmaz. [Ölçülmüş Pre-EC17 uygulaması](PRE_EC17_STORAGE_AUDIT.md)

```bash
.venv/bin/python -m scripts.storage_maintenance pack <reviewed-plan.json> <artifact-vault>
.venv/bin/python -m scripts.storage_maintenance restore <batch-receipt.json> <original-artifact-path>
```

Makbuzdaki `VERIFIED_PENDING_UNLINK` durumu, doğrulanmış arşiv ile özgün dosyalardan kalanların birlikte durabileceği kesintili paketi gösterir. Böyle bir durumda önce makbuzu ve her iki kopyanın SHA değerlerini tekrar denetle. Bakım ve geri yüklemenin aynı deney girdilerini kullanan çalışan süreçlerle çakışmasını önle.
