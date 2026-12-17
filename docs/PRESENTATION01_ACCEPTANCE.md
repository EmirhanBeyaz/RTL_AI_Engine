# Akademik sunum ve masaüstü kullanım kabulü

**Doğrulama kapsamı.** Rehberler MATLAB, HDL veya Git deneyimi olmayan bir okuyucu için hazırlandı. Başlangıç noktası [depo ana sayfası](../README.md), ardından [ilk deney](sunum/ORNEK_DENEYLER.md#deney-a--ilk-optimizasyon). Yeni çevrimdışı yardım ve iki ALU deney kısayolu için mevcut GTK ve WebKitGTK mimarisi kullanıldı.

## Gerçek masaüstü sonuçları

| Kontrol | Sonuç | Kanıt |
|---|---|---|
| A · Hazır ALU alan deneyi | PASS | Alan 86,450 → 80,066 µm², varış 0,615191 → 0,634165 ns. |
| B · Kullanıcı ZIP’i, yerel AI ve dışa aktarım | PASS | Qwen CPU sentetik çıkarım PASS. Yerel analiz, üretim, inceleme ve yeniden içe alma kaydedildi. MUX `NO_IMPROVEMENT`, referans korundu. |
| C · Özgün PicoRV32 ZIP | PASS | Lisans ve HDL kaynak SHA’ları kayıtlı; yerel elaboration ve Donanım Gezgini çalıştı. |
| D · Kasıtlı hatalı ALU adayı | PASS | Beklenen EQY FAIL. Özgün RTL tekrarı PASS, girişler a=5, b=4, op=5; çıkış 5 → 4. |
| Çevrimdışı yardım ve 22 rota | PASS | Türkçe ve İngilizce 22 rota, yardım bağlantıları, Escape ile odak dönüşü ve yeniden başlatmada dil/tanıtım tercihi doğrulandı. |
| İzole rc.6 paketinin tam grafik testi | NOT_RUN | Tam GTK kabulü güncel kaynak üzerinden çalıştı. Paket üzerinde ayrı açılış kapsamı aşağıda belirtilir. |
| Temiz Ubuntu’da bağımlılıkların sıfırdan kurulması | NOT_RUN | İzole paket, hazırlanmış bağımlılıkları paylaşma yöntemiyle doğrulanır. |
| Tam kaynak regresyonu | BLOCKED | Varsayılan gereksinim 4,25 GB. Yerel boş alan bu bütçenin altında. |

Masaüstü makbuzu ve ham EDA çıktıları yerelde `artifacts/presentation01/source-FyCA8TCb/run` altındadır. Başarılı koşu 66,68 sn sürdü. Güncel Yardım ve PicoRV32 görüntüsü bu koşudan. Yerel Model Yöneticisi, hedef tablosu ve model iş akışı görüntüleri daha önce ayrı kurulmuş rc.5 paketinden. Kaynak koşusundaki bazı GTK görüntüleri aynı eski kareyi döndürdüğü için rehbere alınmadı. Doğrudan WebKit yakalama denemesinde Cairo GI dönüşümü eksik kaldı. Ek native ekran yakalama komutu otomatik onay incelemesinin kullanım sınırında `BLOCKED` kaldı. [Kullanılan görüntüler](sunum/gorseller/README.md)

## Korunan kapsam

rc.4 ve rc.5 paket ve sağlama değerleri korunur. AI kaynaklı doğrulanmış PPA iyileşmesi, genel tam işlemci optimizasyonu, güç, fiziksel sign-off, Windows EXE ve canlı bulut model yönetimi açık. Bilimsel yöntem seçimi bu çalışmanın dışında ve araştırma sözleşmesinde açık.

[Uygulama adımları](sunum/UYGULAMA_KULLANIMI.md) · [Ölçümlerin yorumu](sunum/SONUCLAR.md)
