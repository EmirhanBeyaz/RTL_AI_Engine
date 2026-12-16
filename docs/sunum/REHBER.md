# RTL AI Engine · Proje rehberi

Bu rehber, dijital devre tasarımı veya GitHub deneyimi gerektirmeden uygulamanın ne yaptığını, bir demo sonucunun nasıl okunduğunu ve paketin nasıl açıldığını anlatır. Projeyi **1–5. bölümlerden** herhangi bir kurulum yapmadan inceleyebilirsiniz. Hazır Ubuntu bilgisayarda canlı demo için **6. bölümü** kullanın.

## 1. Hangi problemi çözüyoruz?

Bir dijital devrede aynı işlemi yapan birden fazla tasarım olabilir. Örneğin bir hesaplama bloğu, daha az mantık hücresi kullanacak biçimde yeniden yazılabilir. Bir değişiklik bir işlemi bozabilir veya alanı azaltırken verinin çıkışa ulaşmasını geciktirebilir. RTL AI Engine önce özgün devreyi tanır, bir değişikliği sınar ve kullanıcıya ölçülebilir bir karşılaştırma verir.

| Terim | Buradaki anlamı |
|---|---|
| **RTL** | Dijital devrenin yaptığı işi ve sinyaller arasındaki ilişkileri tarif eden kaynak dosya. |
| **Referans** | Deneyin başlangıcındaki özgün devre. Ekrandaki *referans varsayılanları*, seçili profilin başlangıç değerleridir. |
| **Aday** | Motorun sınamak için aldığı veya ürettiği değiştirilmiş devre. |
| **Mantık hücresi** | Devreyi gerçeklemek için kullanılan kütüphane yapı taşı. Alan sütunu bu hücrelerin toplam alanıdır. |
| **Veri varış süresi** | Deneyin zamanlama koşullarında sinyalin ölçülen çıkış noktasına ulaşma süresi. Daha küçük değer bu ölçümde daha erken varış gösterir. |
| **Formel eşdeğerlik** | Referans ile adayın tanımlı kapsamda aynı davranıp davranmadığını matematiksel olarak denetleme. |
| **ALU / komut çözücü** | ALU aritmetik ve mantık işlemleri yapar. Komut çözücü işlemciye gelen komutun anlamını çıkaran bloklardan biridir. |

## 2. Uygulama hangi sırayla çalışıyor?

1. **Projeyi seçeriz.** Hazır bir demo bloğu veya içe aktarılmış RTL projesinin kayıtlı profili açılır.
2. **Başlangıç durumunu görürüz.** Parametre, kütüphane ve saat ayarları hedef girişinden önce görünür. Geçerli ölçüm yoksa **Referansı ölç** ile alan, hücre sayısı ve veri varış süresi hesaplanır.
3. **Hedefi belirleriz.** Örneğin alanı azaltabilir veya bir alan sınırı içinde daha kısa veri varışı isteyebiliriz. Motor ölçülen referansa dayalı, değiştirilebilir bir başlangıç taslağı sunar.
4. **Adayın davranışını sınarız.** EQY kaynak devreleri karşılaştırır. Motor ayrıca ölçülen hücre devresi ile RTL arasındaki eşdeğerlik ve kanıt bağını denetler.
5. **Ölçüp karar veririz.** Aynı kütüphane ve ölçüm ayarlarıyla alan ve zamanlamayı karşılaştırırız. Geçerli bir iyileşme bulunamazsa uygulama referansı korur.

| Durum | Nasıl okunur? |
|---|---|
| **PASS** | İlgili eşdeğerlik kontrolü tanımlı kapsamda geçti. |
| **FAIL** | Bir davranış farkı bulundu. Karşı örnek, farkı gösteren giriş ve çıkışları içerir. |
| **UNKNOWN / TIMEOUT** | Bütçe içinde kesin karar çıkmadı. Aday kabul edilmez. |
| **ERROR** | Kontrolü çalıştıran araç, yapılandırma veya çalışma ortamı hata verdi. |
| **NO_IMPROVEMENT** | Uygun bir aday kullanıcının hedefinde ölçülebilir bir iyileşme sağlamadı. |

## 3. Canlı demo · Yaklaşık 5 dakika

1. Hazır Ubuntu bilgisayarda **RTL AI Engine** uygulamasını açın. Üst çubuktan **Türkçe** veya **English** seçilebilir. Dil tercihi sonraki açılışta korunur.
2. **Optimizasyon Stüdyosu** ekranını açın. Proje/profil listesinden **CV32E40P** komut çözücüsünün **RV32IMFC** profilini seçin. Referans varsayılanlarını gösterin. Decoder seçildiğinde görülen parametreler ve ölçümler o profile aittir.
3. Ölçüm kayıtlıysa referans değerlerini okuyun. Gerekirse **Referansı ölç** düğmesini kullanıp işin bitmesini bekleyin. Beklenen örnek başlangıç değerleri **249,774 µm²**, **248 hücre** ve **0,719303 ns**.
4. **Performans başlangıç ayarını kullan** seçeneğini deneyin. Formun dolduğunu gösterin. Demo karşılaştırmasını yeniden üretmek için alan üst sınırını **255 µm²** olarak kontrol edin ve gerekirse düzenleyin. **Optimizasyonu Başlat** düğmesiyle işi çalıştırın. Yerel model gerektirmeyen hazır profil ilk sunum için yeterlidir.
5. Sonuçta **Formel Doğrulama** ekranından kabul edilen adayın ispatını, **Alan ve Zamanlama** ekranından aynı ayarlardaki önce/sonra değerlerini gösterin. **Kanıt Merkezi** ekranından ilgili kayda ulaşın.
6. İkinci kısa örnek için **4 bitlik ALU** profilini seçin. Bu kez alan hedefini seçin. Ayrı negatif örnekte **a=5, b=4, op=5** girişine özgün devre **5**, bozuk aday **4** verir. [ALU PASS kaydı](../../artifacts/published/alu4-eqy-pass.txt) · [Kasıtlı hatanın FAIL kaydı](../../artifacts/published/alu4-eqy-fail.txt)

![Türkçe Optimizasyon Stüdyosu ve ölçülmüş decoder referansı](optimizasyon-studyosu.png)

## 4. Ölçülen değerler nasıl okunur?

| Deney | Referans | Seçilen aday | Yorum |
|---|---|---|---|
| **ALU, alan öncelikli** | 86,450 µm², 0,615191 ns | 80,066 µm², 0,634165 ns | Alan %7,38 azaldı. Veri varış süresi bir miktar arttı. |
| **Komut çözücü, performans öncelikli** | 249,774 µm², 0,719303 ns | 253,232 µm², 0,669309 ns | Veri %6,95 daha erken ulaştı. Adayın alanı 255 µm² sınırına uydu. |

**255 µm²** kullanıcının kabul ettiği üst sınırdır. **249,774 µm²** özgün bloğun ölçülmüş alanı ve **253,232 µm²** adayın ölçülmüş alanıdır. Alan, Nangate45 kütüphanesindeki hücrelerden hesaplandı. Zamanlama, fiziksel yönlendirmeden önceki analizden gelir. Buradaki CV32E40P sonucu işlemcinin komut çözücü bloğunu kapsar. [Deney kayıtları ve araç logları](../../artifacts/published/README.md)

## 5. Yapay zekâ hangi kararı veriyor?

Yerel bir model yapılandırılmışsa, ölçülmüş referansa bakılarak hazırlanmış alan ve performans taslaklarından birini önerebilir. Öneri isteğe bağlıdır. Model bir seçim yapmadan çekilebilir. Kullanıcı formdaki değerleri değiştirebilir ve deneyin başlatılmasını kendisi seçer. Bir RTL değişikliğinin kabulü formel kontrol ile gerçek araç ölçümüne bağlıdır.

**Sunumda kullanılabilecek kısa anlatım.** “Önce özgün devrenin mevcut değerlerini ekranda gösteriyorum. Ardından korunacak alan sınırını ve iyileştirmek istediğim metriği seçiyorum. Yazılım, yeni devreyi aynı girişlerde aynı şekilde çalıştığını ispatladıktan sonra ölçümlerle karşılaştırıyor. Kayıtlı örneğimizde işlemcinin komut çözücü bloğunda veri daha erken ulaştı ve alan 255 mikrometrekare sınırında kaldı.”

## 6. Ubuntu paketini kurma

**Sürüm 0.18.0-rc.4 · Ubuntu 24.04, x86-64.** Hazır sunum bilgisayarında daha önce ayarlanmış güncel uygulama simgesiyle doğrudan açabilirsiniz. Aşağıdaki adımlar paketi yeni bir klasöre açmak içindir.

1. GitHub ana sayfasından **Ubuntu 24.04 uygulamasını indirin** bağlantısını açın. İsterseniz dosyanın sağlamasını aynı indirme sayfasındaki `SHA256SUMS` ile kontrol edebilirsiniz.
2. Dosya yöneticisinde `RTL-AI-Engine` adlı bir klasör oluşturun. İndirilen `.tar.gz` dosyasını açın ve **Çıkart** seçeneğiyle hedef olarak bu klasörü seçin. İçinde `desktop`, `docs` ve `scripts` klasörlerini göreceksiniz.
3. Grafik pencere için Python 3, `python3-gi`, `gir1.2-gtk-3.0` ve `gir1.2-webkit2-4.1` gerekir. Deneyleri çalıştırmak için OSS CAD Suite, OpenSTA, Nangate45 kütüphanesi, sv2v ve kilitli CV32E40P kaynakları ayrı hazırlanır. Doğrulanmış ortamı hazırlamak için [bir defalık teknik kurulum](../EC18_INSTALL_AND_USE.md#kur-ve-başlat) kullanılabilir. Temel demo yerel model veya API anahtarı gerektirmez.
4. Araçlar aynı bilgisayarda mevcut bir RTL AI Engine klasöründe kuruluysa, çıkarttığınız klasörü terminalde açıp aşağıdaki komutları çalıştırın. İlk komutta örnek yolu kurulu projenin tam yoluyla değiştirin. Sanal ortam kurulumu için Ubuntu'nun `python3-venv` paketi gerekir.

```bash
bash scripts/release.sh setup --reuse-from "/tam/yol/RTL_AI_Engine"
bash scripts/release.sh doctor
./desktop/rtl-ai-engine
```

5. İlk açılış çalıştıktan sonra GNOME menüsü ve isteğe bağlı masaüstü simgesi için `./desktop/install-linux --desktop-shortcut` çalıştırılabilir. GNOME isterse simgeye sağ tıklayıp **Başlatmaya İzin Ver** seçin. Eski bir kısayol başka klasöre bağlıysa yeni paketi `./desktop/rtl-ai-engine` ile açabilirsiniz.

**Windows durumu.** Depoda Windows başlatıcısının derleme kaynakları bulunur. Windows EXE ve çalışma doğrulaması bu teslimde açık olduğu için indirilebilir uygulama Ubuntu paketidir.

[GitHub ana sayfasına dön](../../README.md) · [Teknik dizin](TEKNIK_DIZIN.md)
