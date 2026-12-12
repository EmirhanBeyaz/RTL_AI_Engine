# EC-18 release kabiliyet matrisi

| Kabiliyet | Durum ve kapsam |
|---|---|
| Yerel paket ve deployment | Ubuntu 24.04 x86-64, Python 3.12. Kaynak paketi, mevcut doğrulanmış araçlara bağlanarak kurulabilir. |
| Güvenli başlatma, durum, durdurma ve restart | Tek loopback servis, operatör kimliği, dosya tabanlı token, özel state ve SQLite. |
| Stitch / Workbench | Aynı origin ve mevcut 22 rota. API sözleşmesi yayımlanır. Yeni ekran veya frontend tasarımı bu release kapsamının dışında. |
| ALU, decoder, çoklu instance | Live HTTP ve native EQY/mapped/binding. Modül PPA Nangate45 post-synthesis STA kapsamındadır. |
| Dual-core | Tarihsel SHA bağlı katalog, canlı preview. Reset kapsamındaki kaynak RTL kanıtı tarihsel. |
| LOCAL CPU/GPU ve fallback | Sabit Qwen ve llama.cpp paketleriyle koşullu. EDA ve deterministik akış GPU bağımlılığı taşımaz. |
| SERVER/CLOUD | Sözleşme ve izin denetimleri mevcut. Canlı uzak kabul NOT_RUN. |
| Aktivite tabanlı güç | Açık. Power hedefi ölçüm yokken NOT_EVALUABLE. |
| Full-core RTL→mapped, 82-bit feedback ve CG-C | Açık. Kısmi proof ve mevcut reset kapsamı korunur. |
| Kritik yol RTL ifade izi ve fiziksel sign-off | Açık. DRC, antenna, kısa devre, capacitance ve ifade kökeni için önceki kapsam geçerli. |
| Tarihsel bütünlük | Altı bilinen metadata ERROR önceki kayıt olarak görünür. |

[EC-17 teknik borç kaydı](EC17_TECHNICAL_DEBT.md) · [Kurulum](EC18_INSTALL_AND_USE.md)
