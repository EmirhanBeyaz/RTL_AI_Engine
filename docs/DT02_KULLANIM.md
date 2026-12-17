# DT-02 · Yerel yapay zekâ ile masaüstü kullanımı

Bu kılavuz, bir RTL projesini dosyadan açmayı, bir yerel model seçmeyi ve sonuçları okumayı gösterir. İlk defa sunum yapacaklar için [temel proje rehberi](sunum/REHBER.md) de kullanılabilir.

## 1. Uygulamayı açın

[Ubuntu 24.04 x86-64 paketini](../downloads/rc.5/rtl-ai-engine-0.18.0-rc.5-ubuntu24.04-x86_64.tar.gz?raw=true) yeni bir klasöre açın. Daha önce kurulmuş araçları ve yerel model dosyalarını paylaşmak için paket kökünde aşağıdaki komutları kullanın. İlk satıra hazırlanan çalışma ortamının gerçek yolunu yazın.

```bash
bash scripts/release.sh setup --reuse-from "/tam/yol/RTL_AI_Engine"
bash scripts/release.sh doctor
./desktop/rtl-ai-engine
```

Hazır uygulama GNOME menüsünden de açılabilir. Üst çubukta **Türkçe** veya **English** seçilebilir. Paket, kaynak kodu ve başlatıcıyı içerir. Grafik bileşenleri, EDA araçları, işlemci kaynakları, GGUF modelleri ve CUDA çalışma zamanı mevcut yerel kurulumdan kullanılır. Kurulum ve Ubuntu gereksinimleri önceki masaüstü kılavuzunda gösterilir. [Temel kurulum ve masaüstü kısayolu](sunum/REHBER.md#6-ubuntu-paketini-kurma)

## 2. Bir projeyi içe aktarın

1. **Proje İçe Aktarma Sihirbazı** ekranında bir ad girin. Verilog/SystemVerilog dosyalarını veya alt klasörleri koruyan bir ZIP seçin.
2. **Kaynakları ve üst modülleri keşfet** ile derlenecek kaynakları, bulunan modül adlarını ve lisans dosyalarını denetleyin. Tek aday varsa üst alanı otomatik doldurulur. Birden fazla aday varsa üst modülü seçin.
3. Gerekiyorsa **Derleme yapılandırması** altında dosya sırasını, include klasörlerini, define ve üst parametreleri yazın. Desteklenen paket bağımlılıkları başlangıç derleme sırasına yansır. HDL üreticileri için üretilmiş Verilog veya SystemVerilog dosyalarını yükleyin.
4. Tam çekirdek ve saatli sistem denemelerinde **Yalnız inceleme** seçin. **Projeyi kaydet** ve **Tasarımı İncele** ile native elaboration işini çalıştırın. **Donanım Gezgini** ekranında hiyerarşiyi, portları, parametreleri ve hücre/pin özetini açın.

Arşivdeki HDL ve lisans bildirimleri saklanır. Script, derleme programı, çalıştırılabilir dosya ve test tezgâhlarını ZIP hazırlarken dışarıda bırakın. Harici bellek dosyaları veya black-box gerektiren tasarımlar için hata ayrıntısını okuyun ve gerekli bağımlılıkları gözden geçirin. Dosya keşfi, native elaboration, eşdeğerlik ispatı ve alan/zamanlama ölçümü farklı adımlardır.

## 3. Modeli ve rolleri seçin

**Yapay Zekâ Model Yöneticisi** ekranındaki **Masaüstü modellerini yükle** düğmesi, kurulumda bulunan CPU/CUDA profillerini ve kaydedilen modelleri listeler.

- **Kullanılabilirliği denetle** kaynakları kontrol eder. Yönetilen model için `NOT_LOADED`, modelin henüz belleğe alınmadığını gösterir.
- **Gerçek çıkarımı dene** küçük bir sentetik istek gönderir. Sonuçta görünen CUDA katmanı, süre, token ve süreç belleği alanları gerçekleşen çağrıdan gelir.
- Model eklerken hazır llama.cpp kurulumu için `.tools` içindeki GGUF yolunu veya yerel OpenAI uyumlu sohbet servisi için port ve model adını girin. Ayarlar yerel uygulama durumunda saklanır.
- Yeni bir **iş akışı kimliği** girin, en az Üretici rolünü seçin ve kaydedin. Analiz, inceleme, onarım, sıralama ve raporlama rollerini ihtiyaca göre atayın. İkinci bir modelin seçilmesi uygun çağrıların sırayla yürütülmesini sağlar. CUDA→CPU veya deterministik geçiş iş akışında ayrı ayrı seçilir.

## 4. Ölçün ve optimizasyonu başlatın

1. Desteklenen kombinasyonel proje için **Optimizasyon Stüdyosu** ekranında projeyi ve **Masaüstü iş akışını** seçin.
2. **Referansı ölç** ile mevcut alanı, veri varışını ve zamanlama payını görün. Alan bilgisi eşlenmiş hücrelerden gelir. Saat ve teknoloji koşulları referansla birlikte gösterilir.
3. **Yerel yapay zekâya sor** ile ölçülmüş değerlerin yanına düzenlenebilir hedef taslağı alın. Tek satırı veya tüm önerileri uygulayabilirsiniz. Geçersiz model yanıtında ölçüme bağlı varsayılanlar görünür. Aktivite ölçümü yoksa güç `NOT_EVALUABLE` kalır.
4. İstediğiniz alan, zamanlama ve aday bütçesini kontrol edip **Optimizasyonu Başlat** düğmesini kullanın. Uygun aday formel eşdeğerlik ve gerçek teknoloji ölçümünden geçer. İyileşme yoksa sonuç `NO_IMPROVEMENT` olur ve referans korunur.
5. **Formel Doğrulama**, **Alan ve Zamanlama** ve **Çoklu Model İş Akışı** ekranlarından önce/sonra, model rolü ve doğrulama kararını inceleyin. Dışa aktarım işaretlendiyse doğrulanmış seçim için **Kanıt Merkezi** üzerinden ZIP’i alın. Dosyanın bağımsız elaboration ve sentez kontrolü motor tarafından yeniden çalıştırılır.

Tam çekirdek ve multicore tasarımlarda bu sürümün genel kabulü kaynak kaydı ve hiyerarşi incelemesini kapsar. Genel tam çekirdek optimizasyonu, RTL→mapped kapanışı ve aktivite tabanlı güç ayrı doğrulama gerektirir. [DT-02 kabul kapsamı](DT02_DESKTOP_AI_INTEGRATION.md)
