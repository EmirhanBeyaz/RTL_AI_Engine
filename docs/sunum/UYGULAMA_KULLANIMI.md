# Uygulamayı ekran ekran kullanma

Bu rehber Türkçe arayüz adlarını kullanır. Üst çubuktan **Türkçe** veya **English** seçebilirsiniz. İlk açılış tanıtımı kapatılabilir. Daha sonra **Yardım** düğmesiyle aynı başlangıç akışlarına erişebilirsiniz.

## Projeyi seçme ve inceleme

| Ekran | Ne yapın? | Ne görürsünüz? |
|---|---|---|
| Açılış | RTL AI Engine’i simgesinden açıp **Motor bağlı** yazısını bekleyin. | Hazır yerel çalışma alanı. |
| Akademik Demo | **ALU alan deneyini hazırla** veya **Hatalı ALU kontrolünü hazırla** düğmesini seçin. | Optimizasyon Stüdyosu’nda ilgili hazır profil ve işlem. İş henüz başlamaz. |
| Proje Başlatıcı | Listeden ALU veya CV32E40P komut çözücü profilini seçin. | Seçilen profil, üst modülü ve kullanılabilir işlemleri. |
| Proje İçe Aktarma Sihirbazı | ZIP’i ve bir proje adını seçin. **Kaynakları ve üst modülleri keşfet** düğmesine basın. | ZIP içindeki HDL kaynakları, olası üst modüller ve lisans dosyaları. |
| Proje İçe Aktarma Sihirbazı | Listeden üst modülü seçin. İşlemci için **Yalnız inceleme** işaretleyin. **Projeyi kaydet** düğmesine basın. | Kaynağın hash ile kaydedilmiş bir sürümü. Derlenebilme kontrolü daha sonra çalışır. |
| Optimizasyon Stüdyosu | İşlem olarak **Tasarımı İncele** seçin ve alttaki **Tasarımı İncele** düğmesine basın. | Motorun çözdüğü modüller, bağlantılar ve parametreler. |
| Donanım Gezgini | Bitmiş inceleme işini açın ve **Donanım bilgisini yükle** düğmesine basın. | Üst modül, alt örnekleri ve mevcut olduğunda hücre ve pin özeti. |

![PicoRV32 ZIP yüklemesinden sonra Donanım Gezgini](gorseller/pico-hiyerarsi.png)

## Yerel modeli ve iş akışını ayarlama

1. **Yapay Zekâ Model Yöneticisi** → **Masaüstü modellerini yükle** düğmesi kurulu profilleri listeler. CPU için `qwen05_cpu` ile başlayın.
2. **Kullanılabilirliği denetle** dosya ve donanım durumunu sorgular. `NOT_LOADED` modelin henüz belleğe alınmadığını ifade eder. Ardından **Gerçek çıkarımı dene** düğmesine basın. `PASS` modelin küçük test isteğine yanıt verdiğini gösterir.
3. **İş akışı kimliği** olarak örneğin `sunum_cpu` yazın. Üretici için `qwen05_cpu` seçin. İsteğe bağlı analiz ve inceleme için `qwen15_cpu` seçilebilir. Çekilme durumunda yerel dönüşümü de denemek için **Motorun yerel dönüşümlerine geçişe izin ver** seçeneğini işaretleyin. **İş akışını kaydet** düğmesine basın.
4. **Optimizasyon Stüdyosu** ekranında yüklediğiniz kombinasyonel devreyi ve **Masaüstü iş akışı** alanında `sunum_cpu` seçeneğini seçin.

![Yerel Model Yöneticisi’nde CPU çıkarım testi](gorseller/model-yoneticisi.png)

## Ölçme, optimizasyon ve sonuç

| Ekran | Ne yapın? | Ne görürsünüz? |
|---|---|---|
| Optimizasyon Stüdyosu | **Referansı ölç** düğmesine basın ve işin bitmesini bekleyin. | Özgün devrenin ölçülen alanı, hücre sayısı, veri varışı ve zamanlama payları. |
| Optimizasyon Stüdyosu | **Yerel yapay zekâya sor** seçeneğini açın. | Mevcut değer, önerilen değer ve dayanak. Geçersiz veya eksik model yanıtında ölçüme dayalı varsayılanlar gösterilir. |
| Optimizasyon Stüdyosu | İstediğiniz satırda **Uygula** veya altta **Tüm önerileri uygula** seçin. Gerekirse hedefleri düzenleyin. | Düzenlenebilir form. Aday deneyi henüz başlamaz. |
| Optimizasyon Stüdyosu | ZIP istiyorsanız **Kabul edilen seçimi dışa aktar ve tekrar içe al** seçin. **Optimizasyonu Başlat** düğmesine basın. | İş kuyruğunda yeni bir deney. |
| Formel Doğrulama | Bitmiş işi ve ilgili adayı seçin. | İspatın durumu ve varsa özgün RTL’de yeniden üretilen karşı örnek. |
| Alan ve Zamanlama | Referans ve adayı karşılaştırın. | Alan, veri varışı ve seçili hedefe göre karar. `NO_IMPROVEMENT` durumunda referans korunur. |
| Kanıt Merkezi | `design-export` kaydını açın. **Kanıt dosyasını indir** düğmesine basıp klasörü seçin. | Bağımsız yeniden içe alma ve sentez kontrolü geçen kaynak ZIP’i. |

Üstteki **Yardım** düğmesi durumların anlamını açıklar. Formdaki **?** işaretlerine fareyle veya Tab tuşuyla ulaşabilirsiniz. İş çalışırken pencereyi kapatırsanız uygulama işi sürdürme veya iptal etme seçeneklerini sunar. Kapanıştan sonra bitmiş işler korunur.

## 22 ekranın görevi

| Ekran | Ne için kullanılır? |
|---|---|
| Proje Başlatıcı | Hazır ve içe aktarılmış proje profillerini açar. |
| Optimizasyon Stüdyosu | Referansı ölçer, hedef ve kısıt seçtirir, işi başlatır. |
| İş İzleyici | Bekleyen, çalışan ve biten işleri, iptal ve yeniden denemeyi gösterir. |
| Akademik Demo | Hazır ALU ve komut çözücü akışlarını açar. |
| Donanım Gezgini | Kayıtlı gerçek modül ve örnek hiyerarşisini gösterir. |
| Tasarım Analizi | Üst modül, hedef bağlamı ve yapılacak kontrolleri gösterir. |
| Aday Gezgini | Denenen alternatiflerin kökenini ve durumunu gösterir. |
| Formel Doğrulama | Yerel ispatı ve varsa karşı örnek tekrarını gösterir. |
| Alan ve Zamanlama | Aynı ölçüm bağlamındaki referans ve adayları karşılaştırır. |
| RTL Farkı ve Dalga Şekilleri | Kaynak değişikliklerini ve kayıtlı karşı örnek izini gösterir. |
| Kanıt Merkezi | Sağlama değerlerini, logları ve doğrulanmış ZIP’i açar. |
| Deney Geçmişi | Salt okunur deney listesidir. |
| Yapay Zekâ Model Yöneticisi | Masaüstünde yerel model/iş akışı ayarı ve çıkarım testi yapar. Uzak servis yönetimi kısmi. |
| Ortam | Salt okunur araç ve donanım durumu gösterir. |
| Çok Modelli İş Akışı | Kayıtlı rol ve çağrı sonuçlarını gösterir. Atamalar Model Yöneticisi’nde yapılır. |
| RTL Editörü | Kaynak ve bölge kanıtlarını salt okunur gösterir. |
| Proje İçe Aktarma Sihirbazı | ZIP veya RTL yükler, derleme ayarını ve üst modülü kaydeder. |
| Optimizasyon Önizlemesi | Uygun profillerde örnek bazlı değişikliğin etkisini önizler. |
| Algoritma Kataloğu | Mevcut dönüşüm ailesi ve kabul kapılarını salt okunur gösterir. |
| Araştırma Laboratuvarı | Yayımlanmış deney kanıtlarını salt okunur gösterir. |
| Tek Çekirdekli Mimari | Kayıtlı tek çekirdek kanıtlarını gösterir. Genel tam işlemci optimizasyonu kısmi. |
| Çok Çekirdekli Mimari | Kayıtlı çok çekirdekli kanıtları gösterir. Genel optimizasyon kısmi. |

[Örnek deneyler ve indirilebilir ZIP’ler](ORNEK_DENEYLER.md) · [Bir hata aldım](SIK_SORULANLAR.md)
