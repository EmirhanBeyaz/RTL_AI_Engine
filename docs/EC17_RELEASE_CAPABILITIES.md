# EC-17 release capability matrix

Bu matris 27 Aralık akademik modül demosunun kapsamını verir. Koşullu özelliklerde istemci, koşul ve doğrulama seviyesini sonucu gösterdiği yerde belirtir.

| Kabiliyet | Durum | Yayın kapsamı |
|---|---|---|
| Operatörün tanımladığı projeleri listeleme, kaynak manifesti ve HKL inspect | Destekleniyor | Kimlik doğrulamalı localhost, onaylı profil ve SHA bağlı girdiler |
| HTTP ile yeni proje yükleme, kaynak düzenleme, çok kiracılı yetki | Desteklenmiyor | Operatörce kayıtlı proje modeli |
| Kombinasyonel modül optimize | Destekleniyor | ALU Area ve CV32E40P decoder Performance gerçek EDA ile doğrulandı |
| Instance preview | Destekleniyor | Tam tasarım, modül tanımı, instance, grup ve kayıtlı çekirdek sınırı |
| HTTP Shared ve Instance-specific | Destekleniyor | Onaylı native işlemlerle kombinasyonel profil, ortak referans, full top-port EQY/mapped/binding |
| HTTP Hybrid instance politikası | Destekleniyor | Bağımsız girişli dört lane pilotunda üç doğrudan edit, bir korunan instance, EQY/mapped/binding ve reimport PASS. EQY tanığı özgün replay ile doğrulanamazsa aday UNKNOWN kalır. |
| CV32E40P dual-core | Koşullu | HTTP impact preview ve yeniden hash doğrulanmış reset kapsamlı kaynak kanıtı. Tam RTL→mapped ve sign-off açık. |
| Sıralı UART | Koşullu | HTTP inspect ve önceki SHA bağlı sıralı kanıtla referans koruma. Genel sıralı optimize job yok. |
| Area, Performance, Custom ve Pareto | Destekleniyor | Karşılaştırılabilir mapped ölçüm ve proof koşulu |
| Balanced | Koşullu | Area/timing ağırlıklarıyla desteklenir. Aktivite tabanlı güç gerektiren ağırlıkta metrik yoksa NOT_EVALUABLE. |
| Power / aktivite tabanlı ölçüm | Desteklenmiyor | Native ölçüm koşulu sağlanmadığında NOT_EVALUABLE. Vectorless yalnız tanısal. |
| Yerel CPU/GPU, sıralı çoklu model, açık fallback | Destekleniyor | Onaylı modül profilleri, tek yerel slot, katman ve VRAM kapsamı makbuzda |
| Serbest LLM ile instance-native edit | Desteklenmiyor | Onaylı deterministik bundle edit’leri kullanılır |
| Uzak/cloud canlı inference | Doğrulanmadı | Yetki, protokol ve SSRF kontrolleri test edildi. Canlı uzak çağrı yok. |
| Job izleme, iptal ve dayanıklı yeniden başlatma | Destekleniyor | Gerçek aşamalar ve durumlar, önceki etkin iş INTERRUPTED |
| İş tekrarı, aynı isteği tekilleştirme | Destekleniyor | İsteğe bağlı anahtar ve aynı başarısız istek için tek kontrollü retry |
| Log, VCD, JSON ve iş sahipli export ZIP indirmesi | Destekleniyor | Dosya SHA, boyut ve ilgili iş dizini sınırı |
| Tam çekirdek RTL→mapped / 82 bit feedback / CG-C | Doğrulanmadı | Mevcut kısmi ispatlar kendi bağlamlarında |
| Kritik zamanlama yolunun RTL ifade kökeni | Koşullu | Raporlanmış pin/instance kökeni ve açık ifade UNRESOLVED noktaları |
| ODB/DEF/SPEF kanıtlarının gösterimi | Koşullu | Tarihsel parasitik ve STA kayıtları, kendi kısmi fiziksel doğrulama kapsamlarıyla. |
| Fiziksel sign-off | Desteklenmiyor | DRC, short, capacitance, antenna ve çoklu corner kapanışı açık. |

[Uç nokta ve hata sözleşmesi](EC17_BACKEND_API_CONTRACT.md) · [Açık teknik yükümlülükler](EC17_TECHNICAL_DEBT.md)
