# Sık sorulanlar

## Git veya donanım tasarımı bilmem gerekiyor mu?

Örnek deneyler için gerekmez. GitHub’daki paketi ve örnek ZIP’i dosya olarak indirin. Hazır ALU profilinde kaynak kod yazmazsınız. [İlk deney](ORNEK_DENEYLER.md#deney-a--ilk-optimizasyon)

## İlk deney internet, GPU veya API anahtarı ister mi?

Hazır ALU deneyi, EDA araçları önceden kurulduğunda yerel çalışır. AI deneyinde kurulu bir CPU modeli yeterlidir. Modelin ilk kurulumunda ağırlığı ve çalışma zamanını ayrı hazırlamak gerekir.

## Paket açıldı ama motor bağlanmadı

Paketi açtığınız klasörde `bash scripts/release.sh doctor` çalıştırın. Araç veya kaynak eksikse [kurulum rehberindeki](KURULUM.md) tablo ve bağlantıları kullanın. Disk yetersizliği halinde motor yeni ağır işleri durdurabilir. **Ortam** ekranında boş alanı ve araç durumunu kontrol edin. Masaüstü uygulaması boşta iken **Motoru yeniden başlat** düğmesi bağlantıyı yeniler.

## Model `NOT_LOADED` veya `ABSTAIN` gösteriyor

`NOT_LOADED`, modelin henüz belleğe alınmadığını bildirir. **Gerçek çıkarımı dene** düğmesiyle çağrı yapabilirsiniz. `ABSTAIN`, modelin dönüşüm ya da ayar önermemeyi seçtiği tamamlanmış bir çağrıdır. `INVALID_RESPONSE` ise çıktı biçiminin kabul edilmediğini gösterir. [Model akışı](YAPAY_ZEKA.md)

## `PASS` gördüm. Devre kesin iyileşti mi?

`PASS`, baktığınız kontrolün kendi kapsamı için geçerli. Formel ekrandaki `PASS` davranışın ispatlandığını, model ekranındaki `PASS` çağrının başarılı olduğunu gösterir. İyileşme için **Alan ve Zamanlama** ekranındaki önce/sonra değerlerine ve seçime bakın.

## `FAIL`, `UNKNOWN` ve `TIMEOUT` nasıl okunur?

Formel `FAIL` için işteki karşı örneğe bakın. `UNKNOWN` kesin eşdeğerlik hükmü çıkmadığını, `TIMEOUT` süre sınırına ulaşıldığını bildirir. Bu iki durumda aday başarıyla doğrulanmış sayılmaz. `ERROR` araç, ortam veya giriş hatası olabilir.

## İşlemci ZIP’inde üst modül bulunmadı

İndirilen arşiv HDL içermeli ve gerekli kaynaklar dışında çalıştırılabilir dosya taşımamalı. **Kaynakları ve üst modülleri keşfet** düğmesini kullanın. Eksik include veya desteklenmeyen öğe varsa hata ayrıntısındaki dosyayı kontrol edin. İlk denemede [hazır PicoRV32 ZIP’i](ornekler/picorv32.zip?raw=true) kullanabilirsiniz.

## Neden güç değeri yok?

Desteklenen ölçüm zinciri bu deneyde alanı ve zamanlamayı doğruladı. Güç için gerçekçi sinyal etkinliği verisi gerekir. Bu veri yoksa `NOT_EVALUABLE` görünür.

## Windows’ta nasıl açarım?

Bu önizleme için doğrulanan çalışma platformu Ubuntu 24.04 x86-64. Windows için derleme altyapısı mevcut ve EXE kabulü açık. Uygulama kurulmadan [PDF](../../downloads/rc.6/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true) ve [sonuç sayfası](SONUCLAR.md) okunabilir.
