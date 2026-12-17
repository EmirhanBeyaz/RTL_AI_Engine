# RTL AI Engine

RTL AI Engine, bir dijital devrenin aynı işi yapan daha küçük veya daha hızlı bir sürümünü bulmaya çalışan bir masaüstü uygulamasıdır. Uygulama önce devrenin mevcut durumunu ölçer. Bir değişikliği kabul etmeden önce devrenin aynı şekilde çalıştığını matematiksel olarak kontrol eder ve seçilen hedefe göre tekrar ölçer.

## Sunumu inceleyin

- **[Adım adım proje rehberi](docs/sunum/REHBER.md)** · Projeyi ilk kez görenler için terimler, ekranlar, demo ve sonuçların anlamı.
- **[PDF rehberini indirin](downloads/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true)** · Kurulum gerekmeden okunabilir.
- **[Ubuntu 24.04 uygulamasını indirin](downloads/rtl-ai-engine-0.18.0-rc.4-ubuntu24.04-x86_64.tar.gz?raw=true)** · Hazır deney ortamında çalışır. [Kurulum ve gereksinimler](docs/sunum/REHBER.md#6-ubuntu-paketini-kurma) · [Dosya doğrulama](downloads/README.md)

![Optimizasyon Stüdyosu, hedef alanlarından önce ölçülen dekoder alanını, hücre sayısını ve veri varış süresini gösteriyor.](docs/sunum/optimizasyon-studyosu.png)

## Demo sonuçları

| Örnek devre | Kullanıcı hedefi | Önce → Sonra |
|---|---|---:|
| 4 bitlik aritmetik ve mantık birimi (ALU) | Daha az devre alanı | 86,450 → 80,066 µm² (%7,38 azalma) |
| CV32E40P işlemcisinin sıkıştırılmış komut çözücü bloğu | 255 µm² alan sınırı içinde daha kısa veri varış süresi | 0,719303 → 0,669309 ns (%6,95 azalma) |

Her iki seçilen aday eşdeğerlik kontrolünü geçti. Bilerek bozulan ALU adayı, aynı girişte farklı sonuç verdiği için elendi. Bu ölçümler Nangate45 standart hücre kütüphanesiyle ve fiziksel yerleşimden önce yapıldı. Tam işlemci, üretim sonrası zamanlama ve güç değerlendirmeleri ayrı çalışmalardır. [Ölçüm tablosu ve gerçek araç çıktıları](artifacts/published/README.md)

## Teknik inceleme

[Kaynak kod ve klasörler](docs/sunum/TEKNIK_DIZIN.md) · [Masaüstü doğrulama kaydı](docs/DT01_DESKTOP_APPLICATION.md) · [Proje kapsamı](docs/PROJECT_SCOPE.md)

## Yerel yapay zekâ ile işlemci inceleme önizlemesi

DT-02, gerçek işlemci kaynaklarını ZIP ile açmayı ve yerel AI iş akışını kullanıcı projesinde çalıştırmayı gösterir. [Türkçe kullanım rehberi](docs/DT02_KULLANIM.md) · [Deney kapsamı](docs/DT02_DESKTOP_AI_INTEGRATION.md) · [Ubuntu önizlemesini indir](downloads/rc.5/rtl-ai-engine-0.18.0-rc.5-ubuntu24.04-x86_64.tar.gz?raw=true)
