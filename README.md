# RTL AI Engine

Bir dijital devreyi aynı işi yapmaya devam ederek küçültebilir veya hızlandırabilir miyiz? RTL AI Engine mevcut devreyi ölçer, değişiklik adayları dener ve sonuçları aynı koşullarda karşılaştırır. Yapay zekâ aday önerebilir. Kararı matematiksel doğrulama ve araç ölçümleri verir.

**[İlk deneyden başlayın](docs/sunum/ORNEK_DENEYLER.md#deney-a--ilk-optimizasyon)** · **[Ubuntu paketini indirin](downloads/rc.6/rtl-ai-engine-0.18.0-rc.6-ubuntu24.04-x86_64.tar.gz?raw=true)** · **[PDF rehberini indirin](downloads/rc.6/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true)**

![Türkçe yardım ekranında hazır deney, model ve işlemci inceleme yolları](docs/sunum/gorseller/yardim.png)

## Hangi problemi çözüyoruz?

Aynı hesabı yapan iki devre farklı miktarda yer kaplayabilir. Biri daha küçükken sinyal çıkışa daha geç ulaşabilir. Uygulama hangi değişikliğin seçilen hedefe uyduğunu, davranışı koruyup korumadığını ve ne ölçüldüğünü aynı deneyde gösterir.

**İşlemci**, program komutlarını yürüten dijital devredir. İçindeki hesaplama veya komut çözme parçaları ayrı ayrı incelenebilir. **RTL**, bu devrelerin nasıl davrandığını tarif eden kaynak dosyadır. [Donanımı ilk kez tanıyanlar için başlangıç](docs/sunum/BASLANGIC.md) · [Terimler sözlüğü](docs/sunum/TERIMLER.md)

## Yapay zekâ hangi işi yapıyor?

Yerel bir model, mevcut ölçümleri ve kaynak bağlamını kullanarak hedef önerir veya motorun izin verdiği bir değişikliği seçer. Başka bir model aday hakkında görüş bildirebilir. Uygulama sonucu kabul etmeden önce iki devrenin tanımlı kapsamda aynı davrandığını kontrol eder ve gerçek alan/zamanlama ölçümlerini karşılaştırır.

**Projeyi yükle → Kaynağı incele → Referansı ölç → Öneri al → Adayı doğrula → Ölç → Karar ver**

Karşı örnek, iki devrenin hangi girişte farklı sonuç verdiğini gösterir. Aday aynı hedefte iyileşme sağlamazsa uygulama özgün devreyi korur. [Model rolleri ve doğrulama akışı](docs/sunum/YAPAY_ZEKA.md)

## Gerçek deneylerden

| Deney | Gözlenen sonuç |
|---|---|
| 4 bitlik hesaplama bloğu (ALU) | Hazır adayın alanı **86,450 → 80,066 µm²** düştü. Veri varışı **0,615191 → 0,634165 ns** oldu. |
| CV32E40P komut çözücü bloğu | Hazır aday **255 µm²** alan sınırı içinde veri varışını **0,719303 → 0,669309 ns** düşürdü. |
| Kullanıcının yüklediği seçici devre | Yerel iş akışı ve formel kontrol çalıştı. Ölçümler eşit kaldı ve referans korundu. |
| Gerçek işlemci kaynakları | CV32E40P’nin FPU kapalı profili ve PicoRV32, üst modül ve örnek hiyerarşisiyle açıldı. |

Alan, **Nangate45** kütüphanesindeki eşlenmiş hücrelerin toplamıdır. Zamanlama, fiziksel yönlendirmeden önceki ölçümdür. [Ölçümlerin yorumu ve araç kayıtları](docs/sunum/SONUCLAR.md)

## İndirin ve ilk deneyi çalıştırın

1. **Ubuntu 24.04 x86-64** paketini indirin. Doğrulanmış sunum bilgisayarında **RTL AI Engine** simgesini açabilirsiniz. Yeni bilgisayar için EDA araçları ayrıca hazırlanır. [Kurulum rehberi](docs/sunum/KURULUM.md)
2. Üst çubuktan **Türkçe** ve **Yardım** seçilebilir. **Akademik Demo** ekranında **ALU alan deneyini hazırla** ile başlayın. İlk deney model veya API anahtarı gerektirmez. [Tıklama sırasıyla dört deney](docs/sunum/ORNEK_DENEYLER.md)
3. Sonuçtan **Formel Doğrulama** ekranına, ardından **Alan ve Zamanlama** ekranına geçin. [Ekran ekran kullanım](docs/sunum/UYGULAMA_KULLANIMI.md) · [Sık sorulanlar](docs/sunum/SIK_SORULANLAR.md)

## Şu anda neleri yapabiliyoruz?

Masaüstünde Verilog/SystemVerilog ZIP’i açabilir, üst modülü ve hiyerarşiyi görebilir, yerel CPU/CUDA modeliyle çalışabilir ve desteklenen kombinasyonel devrelerde doğrulanmış çıktıyı ZIP olarak alabilirsiniz.

AI kaynaklı doğrulanmış alan veya zamanlama kazancı bu örneklerde henüz gösterilmedi. Genel tam işlemci optimizasyonu, güç ölçümü, üretime hazır fiziksel doğrulama, bulut model yönetimi ve Windows EXE kabulü üzerinde çalışılıyor. Bilimsel yöntem ve özgünlük açık. [Kapsam ve teknik inceleme](docs/sunum/TEKNIK_DIZIN.md)
