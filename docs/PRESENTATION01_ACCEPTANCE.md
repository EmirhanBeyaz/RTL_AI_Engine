# Akademik sunum ve masaüstü kullanım kabulü

**Doğrulama kapsamı.** Rehberler donanım veya Git deneyimi olmayan bir okuyucu için hazırlandı. Başlangıç noktası [depo ana sayfası](../README.md), ardından [ilk deney](sunum/ORNEK_DENEYLER.md#deney-a--ilk-optimizasyon). Yeni çevrimdışı yardım ve iki ALU deney kısayolu için mevcut GTK ve WebKitGTK mimarisi kullanıldı.

## Gerçek masaüstü sonuçları

| Kontrol | Sonuç | Kanıt |
|---|---|---|
| A · Hazır ALU alan deneyi | PASS | Alan 86,450 → 80,066 µm², varış 0,615191 → 0,634165 ns. |
| B · Kullanıcı ZIP’i, yerel AI ve dışa aktarım | PASS | Qwen CPU sentetik çıkarım PASS. Yerel analiz, üretim, inceleme ve yeniden içe alma kaydedildi. MUX `NO_IMPROVEMENT`, referans korundu. |
| C · Özgün PicoRV32 ZIP | PASS | Lisans ve HDL kaynak SHA’ları kayıtlı; yerel elaboration ve Donanım Gezgini çalıştı. |
| D · Kasıtlı hatalı ALU adayı | PASS | Beklenen EQY FAIL. Özgün RTL tekrarı PASS, girişler a=5, b=4, op=5; çıkış 5 → 4. |
| Çevrimdışı yardım ve 22 rota | PASS | Türkçe ve İngilizce 22 rota, yardım bağlantıları, Escape ile odak dönüşü ve yeniden başlatmada dil/tanıtım tercihi doğrulandı. |
| Paket bütünlüğü ve masaüstü araç kontrolü | PASS | rc.6 aynı kaynak commit’inden iki kez bayt düzeyinde aynı üretildi. Manifest 456 dosyayı doğruladı. İzole çıkarma, ortam hazırlama ve masaüstü araç denetimi PASS. |
| İzole rc.6 paketinin tam grafik testi | NOT_RUN | Tam GTK kabulü güncel kaynak üzerinden çalıştı. İzole paketin genel Doctor denetiminde sandbox loopback soketi açamadı. |
| Temiz Ubuntu’da bağımlılıkların sıfırdan kurulması | NOT_RUN | İzole pakette hazırlanmış bağımlılıkları paylaşma yöntemi kullanıldı. |
| Hedefli kaynak regresyonu | PASS | 85 Python ve 24 JavaScript testi. |
| Tam kaynak regresyonu | BLOCKED | 4,25 GB gereksinim için kontrol anında 2,19 GB kullanılabilir alan vardı. |
| PDF ve indirme bağlantıları | PASS | A4 ve 19 sayfa. Türkçe karakterler, içindekiler sayfa numaraları, görseller ve dosya sağlamaları kontrol edildi. |

Masaüstü makbuzu ve ham EDA çıktıları yerelde `artifacts/presentation01/source-FyCA8TCb/run` altındadır. Başarılı koşu 66,68 sn sürdü. Güncel Yardım ve PicoRV32 görüntüsü bu koşudan. Yerel Model Yöneticisi, hedef tablosu ve model iş akışı görüntüleri daha önce ayrı kurulmuş rc.5 paketinden. Kaynak koşusundaki bazı GTK görüntüleri aynı eski kareyi döndürdüğü için rehbere alınmadı. Doğrudan WebKit yakalama denemesinde Cairo GI dönüşümü eksik kaldı. Ek native ekran yakalama komutu otomatik onay incelemesinin kullanım sınırında `BLOCKED` kaldı. [Kullanılan görüntüler](sunum/gorseller/README.md)

## Korunan kapsam

rc.4 ve rc.5 paket ve sağlama değerleri korunur. AI kaynaklı doğrulanmış PPA iyileşmesi, genel tam işlemci optimizasyonu, güç, fiziksel sign-off, Windows EXE ve canlı bulut model yönetimi açık. Bilimsel yöntem seçimi bu çalışmanın dışında ve araştırma sözleşmesinde açık.

[Uygulama adımları](sunum/UYGULAMA_KULLANIMI.md) · [Ölçümlerin yorumu](sunum/SONUCLAR.md) · [Paket ve doğrulama dosyaları](../downloads/rc.6/SHA256SUMS) · [Makinece okunur kabul](../downloads/rc.6/acceptance.json)
