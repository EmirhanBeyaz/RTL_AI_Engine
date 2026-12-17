# Ölçümler ne gösteriyor?

Aşağıdaki alan ve zamanlama değerleri Nangate45 standart hücre kütüphanesiyle, fiziksel yönlendirmeden önce ölçüldü. İki aday kıyaslanırken aynı kütüphane ve zamanlama ayarları kullanıldı.

| Devre ve hedef | Referans | Doğrulanmış aday | Karar |
|---|---|---|---|
| 4 bit ALU · alan | 86,450 µm² · 0,615191 ns | 80,066 µm² · 0,634165 ns | Alan %7,38 azaldı. Veri varışı uzadı. Hazır dosya adayı. |
| CV32E40P komut çözücü · veri varışı | 249,774 µm² · 0,719303 ns | 253,232 µm² · 0,669309 ns | Varış %6,95 kısaldı. Aday 255 µm² alan sınırına uydu. Hazır dosya adayı. |
| Kullanıcı MUX · alan | 15,694 µm² · 0,334096 ns | 15,694 µm² · 0,334096 ns | Eşdeğerlik kontrolü geçti. İyileşme çıkmadı ve referans korundu. |

**255 µm²** izin verilen üst sınır, **253,232 µm²** ise ölçülen aday alanıdır. Komut çözücü çalışması işlemcinin belirli bir bloğunu kapsar. ALU’nun kasıtlı hatalı adayı yerel eşdeğerlik aracı tarafından reddedildi ve davranış farkı yeniden üretildi. [Native EQY ve OpenSTA kayıtları](../../artifacts/published/README.md)

## CPU, CUDA ve işlemci inceleme

| Deney | Gözlenen |
|---|---|
| Qwen 0.5B CPU | Gerçek sentetik çağrı `PASS`. Sunum deneyinde yanıt ~3,2 sn sürdü. |
| Qwen 0.5B CUDA | Gerçek çağrı `PASS`. 25/25 model katmanı GPU’ya yüklendi. |
| Qwen 1.5B CUDA | Gerçek çağrı `PASS`. 29/29 model katmanı GPU’ya yüklendi. |
| Kullanıcı devresinde AI | Analiz, tipli üretim ve inceleme çağrıları kaydedildi. Geçersiz yanıt ve çekilme ayrı durumlar. Adayın kabulü formel ve ölçüm kapılarına bağlı kaldı. |
| PicoRV32 | Özgün tek kaynak ve lisans ZIP’ten açıldı. Üst modül `picorv32`; derlenebilir kaynak yapısı doğrulandı. |
| CV32E40P | FPU kapalı örnekte 29 HDL dosyası ve 25 elaborated instance ile kaynak incelemesi geçti. |

İşlemci incelemesi HDL kaynaklarından modül ağacının ve bağlantıların çıkarılmasını kapsar. [CPU/CUDA ve önceki işlemci kabul kaydı](../../downloads/rc.5/acceptance.json) · [Sunum örneklerinin kabulü](../PRESENTATION01_ACCEPTANCE.md)

## Üzerinde çalışılan özellikler

- AI kaynaklı doğrulanmış PPA kazanımı bu deneylerde gösterilmedi. Genel tam işlemci optimizasyonu ve tam kaynak devre ispatı kısmi.
- Aktivite tabanlı güç ölçümü ve üretime hazır fiziksel doğrulama açık.
- Uzak bulut model yönetimi ve Windows EXE çalışma kabulü açık.
- Disk bütçesi, bu aşamadaki standart tam regresyon için yetersiz kaldı. Hedefli testlerin sonucu kabul kaydında.
- Bilimsel özgünlük kanıtı ve nihai araştırma yöntemi açık.

[Başlangıç rehberi](BASLANGIC.md) · [Teknik kaynak haritası](TEKNIK_DIZIN.md)
