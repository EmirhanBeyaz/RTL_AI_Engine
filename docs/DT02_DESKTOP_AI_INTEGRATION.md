# DT-02 · Masaüstü yapay zekâ ve işlemci içe aktarma

**Genel durum `PARTIAL`.** Yerel model yönetimi, gerçek CPU/CUDA çıkarımı, iki işlemci ailesinin ZIP içe aktarması ve kullanıcıya ait kombinasyonel modülde model destekli ispat/ölçüm çalışıyor. Tam çekirdek optimizasyon kabulü ve canlı uzak model yönetimi açık. [Kullanıcı kılavuzu](DT02_KULLANIM.md) · [Makinece okunur kabul](../downloads/rc.5/acceptance.json)

## Başlangıç ve mimari kararlar

- Önceki varsayılan katalog yalnız ALU ve sıkıştırılmış komut çözücüyü dosya sağlayıcısıyla çalıştırıyordu. Kayıtlı kullanıcı profilleri model manifesti taşımıyordu. Model Manager yapılandırmayı gösteriyordu ve varsayılan masaüstü danışmanı yalnız sabit CPU profiliyle hedef seçiyordu.
- Yerel masaüstü kayıtları ayrı, 0600 izinli bir dosyaya atomik yazılır. Kurulu Qwen CPU/CUDA profilleri keşfedilir. Mevcut yönetilen llama.cpp veya açık bir loopback sohbet sağlayıcısı kaydedilebilir. İş akışının parmak izi gönderilen işe bağlanır. Kuyrukta beklerken değiştirilirse iş yeniden seçilmek üzere durur.
- Üretici ve onarım için içe aktarılan modülde yalnız mevcut Slang tipli bölge seçimi ve önceden tanımlı yerel dönüşümler kabul edilir. Modelin önerisi kayıtlı kaynak bölgesine uygulanır. Tip, kapsam, lint, EQY, eşlenmiş devre ispatı, artefakt bağı ve amaç politikası motorun kabul kapılarıdır. Danışman görüşü raporlanır.
- Arşiv sınırları operatör ayarına ve disk ön denetimine bağlıdır. Varsayılan 256 RTL dosyası, dosya başına 2 MiB ve toplam 24 MiB açılmış içeriktir. Arşiv yolu, dosya türü, sıkıştırma, genişleme ve eşzamanlı istek sayısı denetlenir. Paket bağımlılığına göre derleme sırası önerilir. Üst modül kaynak envanterinden seçilir ve native elaboration ile sınanır.
- Yalnız inceleme profili, işlemci kaynaklarında görülen sınırlı tanı ifadelerini ve açıkça izin verilen pragma/attribute biçimlerini kabul eder. Dosyaya erişen sistem görevleri, DPI, arşiv kaçışları ve executable içerik reddedilir. Bellek, register/latch, port ve operatör sayımı native elaboration çıktısına bağlıdır. FSM, modüller arası saat alanı ve işlemci özellikleri kanıt yoksa `UNKNOWN` kalır.
- Yapay zekâ ölçümle bağlı bir seçenek kümesinden amaç, alan/gecikme sınırı ve EDA eforu seçer. Mevcut setup/hold alt sınırları ve saat/SDC değişmez. Alan, zamanlama, dengeli, özel ve Pareto formu mevcut sözleşmeye bağlıdır. Formda tekil/toplu uygulama ve düzenleme bulunur. Güç için aktivite ölçümü gereksinimi gösterilir. Yerel model rol ve kaynak bütçeleri kaydedilen iş akışından gelir.

## Gerçek kabul

| Alan | Sonuç | Kapsam |
|---|---|---|
| GTK/WebKitGTK ve yerel model yönetimi | PASS | İzole rc.5 penceresi, native ZIP seçici, Türkçe ve İngilizce 22 rota, yeniden başlatmada dil ve yerel workflow |
| Qwen 0.5B CPU, 0.5B CUDA, 1.5B CUDA | PASS | Her biri sentetik JSON döndürdü. CUDA sırasıyla 25/25 ve 29/29 katman offload yaptı. |
| GPU→CPU, kötü yerel endpoint, GPU iptal | PASS | 32 MiB VRAM sınırı GPU kabulünü durdurdu ve CPU çağrısı gerçekleşti. İptalde gözlenen test süreci ve VRAM salındı. |
| CV32E40P, PicoRV32 | PASS | Native ZIP kaydı, seçilen üst modül, Yosys/Slang elaboration ve hiyerarşi. CV32E40P FPU=0, 29 HDL dosyası ve 25 elaborated instance. PicoRV32 üst modül `picorv32`. |
| Ibex | PARTIAL | İki kaynakla ALU elaboration PASS. Core paketi `prim_assert_yosys_macros.svh` nedeniyle kaynak güvenlik denetiminde ERROR, elaboration NOT_RUN. |
| Kullanıcı MUX, sıralı modeller | PASS | Qwen 1.5B analiz/inceleme ve Qwen 0.5B tipli aday çağrısı. Aday EQY, mapped proof ve bağ PASS. |
| Kullanıcı MUX, optimizasyon | NO_IMPROVEMENT | Referans ve aday 15,694 µm² ve 0,334096 ns. Referans seçildi. ZIP reimport/sentez PASS ve lisans özeti korundu. |
| Referans, öneri, kullanıcı değişikliği | PASS | Gerçek ölçümden taslak geldi. Öneri uygulaması iş başlatmadı. Kullanıcı alan sınırını düzenledi ve işi ayrıca başlattı. |
| Tam çekirdek, multicore optimizasyonu | PARTIAL | Kaynak ve hiyerarşi kapsamında ilerleme. Genel instance iş akışı ve tam RTL→mapped, 82-bit feedback ile CG-C kapanışı açık. |
| Güç ve fiziksel sign-off | NOT_RUN | Aktivite tabanlı güç, kritik-yakını yol ve teknoloji/SDC değiştiren deneyler bu pilotun dışında. |
| Ollama yönetimi, uzak SERVER/CLOUD ve OS anahtar kasası | PARTIAL | Mevcut operatör profilleri korunur. Yerel-only iş açık uzak paylaşımı reddetti. Yeni vendor-native arayüzler, uzak kimlik testi ve canlı anahtarlı çıkarım NOT_RUN. |
| Windows | NOT_RUN | Başlatıcı kaynakları korundu. Derlenmiş EXE ve çalışma kabulü açık. |
| Tam regresyon | BLOCKED | Başlangıçta 2,69 GB kullanılabilir. Standart koşunun 4,25 GB gereksinimi var. Aynı altı tarihsel metadata ERROR ve CG-C PARTIAL tarihsel kapsamlarında açık. |

Ham kanıt dizinleri `artifacts/dt02/` altındadır. `desktop-BOaOj8GU/run` native pencere, ZIP, kaynak ispatı, ölçüm ve SHA bağını içerir. `runtime-NDYAHuwy` ayrı sağlayıcı tanılarını içerir. İlk denemede model bağlamı yeterli gelmedi ve transport yapılmadan `PROVIDER_BUDGET_EXCEEDED` gözlendi. Kurulu modeller için 8192 token bağlamıyla tekrarlandı. İlk iptal istemcisi gövdeyle çağrı yapınca HTTP 400 aldı. Gövdesiz ayrı çağrıda kuyruk `CANCELLED` verdi ve GPU süreci kapandı.

İlk masaüstü MUX koşusunda model tipli adayı doğrudan önerdi. Son rc.5 paketindeki bağımsız koşuda model `ABSTAIN` verdi ve açıkça etkinleştirilen yerel dönüşüm adayı üretti. İki aday da aynı alan ve varışı verdi. Son paket aday etiketini `VERIFIED_NO_IMPROVEMENT` ve seçimi referans olarak kaydetti. Hedef ekranındaki ayrı model çağrısı ölçüme bağlı bir öneri üretti. [Son paketin öneri ekranı](../downloads/rc.5/studio-advice.png)

193 hedefli Python ve 24 JavaScript testi geçti. 341 CV32E40P dosya sağlaması ve rc.4 indirilebilir dosyaları doğrulandı. rc.5 aynı commit’ten iki kez üretilip byte düzeyinde karşılaştırıldı ve bağımlılıklar paylaşılarak ayrı ortamda açıldı. [rc.5 sağlama listesi](../downloads/rc.5/SHA256SUMS)

Ürün mimarisi deney altyapısı sağlar. Bilimsel yöntem seçimi açık. [Araştırma sözleşmesi](RESEARCH_CONTRACT.md)
