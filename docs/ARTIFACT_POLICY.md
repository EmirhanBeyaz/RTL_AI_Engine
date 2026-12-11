# Deney kanıtları ve disk bakımı

Her görev başlangıcında ve kapanışında boş disk alanını, proje ve artefakt boyutlarını ve büyük çıktı kategorilerini kaydet. EDA, solver, tarayıcı ve fiziksel koşu bütçesine canlı boş alanı dahil et. Kapanış sırası deney kaydı, bakım ve bütünlük denetimidir.

1. Tamamlanmış deneylerdeki ara çıktıları, derleme ve önbellek dosyalarını, solver geçici dosyalarını sınıflandır. Kod, test, API, CLI, SQLite sonuç yolları, manifest, belge ve dinamik model sağlayıcılarının bağımlılıklarını kontrol et. Kanıt niteliği taşımayan, referans edilmeyen ve yeniden üretilebilir geçici dosyalar kaldırılabilir.
2. Kaynak RTL, upstream, kullanıcı projeleri, model dosyaları, sonuçlar, olumsuz bulgular, formel log/karşı örnek/replay, kabul ve ilk SHA/binding kayıtları, gerekli netlistler, konfigürasyon, SQLite, Git geçmişi ve commit edilmemiş kullanıcı değişiklikleri korunur. Deney dizinini topluca silme. Kalıcı kaynak veya tekrar üretilebilirlik etkileniyorsa gerekçeli kullanıcı onayı al. Proje dışında otomatik temizlik yapma.
3. Aynı görünen dosyalarda bayt eşitliğini SHA-256 ile doğrula. Referans yolları ve bağımsız snapshot semantiği korunuyorsa tekilleştir. Değiştirilebilir dosyaları hard link ile birleştirme.
4. Seyrek kullanılan kanıtları kayıpsız arşivlerken ilk bağın açık dosya gereksinimini ve API/CLI erişimini denetle. Arşiv ve açılmış içerik SHA-256 değerlerini karşılaştır, bağımsız açma/okuma ve geri yükleme komutunu doğrula. Ham dosyayı ancak bu kontrollerden sonra kaldır. Canlı okuyucunun gerek duyduğu dosyayı yerinde tut.
5. Bakım sonrası ilgili SHA, manifest, binding, SQLite, bağımlılık, API ve hedefli regresyon denetimlerini kaydet. Belirsiz dosyayı koru.

Her koşunun `storage-maintenance.json` kaydı başlangıç ve temizlik öncesi/sonrası boş alanı, üretilen veriyi ve net kazancı; işlem başına yolu, boyutu, gerekçeyi, bağımlılık denetimini, gerekli SHA değerlerini ve varsa geri yükleme komutunu içerir. Korunan kanıtları, bütünlük sonucunu ve kullanıcı kararı gerektiren önerileri ayrıca kaydet.
