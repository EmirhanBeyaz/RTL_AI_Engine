# Kod yazmadan dört örnek deney

Önce uygulamayı açın ve **Motor bağlı** yazısını bekleyin. A, C ve D model gerektirmez. B için kurulu bir yerel CPU modeli yeterlidir. Terminal, kurulum veya teknik doğrulama için gerekir. Bu deneyler uygulama içinden yürütülür.

## Deney A — İlk optimizasyon

**Başlangıç.** Hazır `alu4` profili. ALU küçük bir aritmetik ve mantık birimidir.

1. **Akademik Demo** → **ALU alan deneyini hazırla** düğmesini seçin. **Optimizasyon Stüdyosu** açılır. Profil `alu4`, hedef **Alan**, sağlayıcı profil varsayılanıdır.
2. **Optimizasyonu Başlat** düğmesine basın. İş bitince **Formel Doğrulama** ekranında seçilen adayın `PASS` sonucunu açın.
3. **Alan ve Zamanlama** ekranına geçin. Alan kayıtta **86,450 → 80,066 µm²** düştü. Veri varışı **0,615191 → 0,634165 ns** oldu.
4. **Yorum.** Alan %7,38 düştü ve veri biraz daha geç ulaştı. Hazır aday dosyasının kazanımı alan hedefinde ölçüldü. [ALU araç kayıtları](../../artifacts/published/README.md)

## Deney B — Yerel yapay zekâyı kullanma

**Başlangıç.** [MUX seçici devre ZIP’ini indirin](ornekler/mux8.zip?raw=true). Bu küçük devre iki 8 bitlik değerden birini bir kontrol girişine göre seçer.

1. **Yapay Zekâ Model Yöneticisi** → **Masaüstü modellerini yükle**. `qwen05_cpu` satırında **Kullanılabilirliği denetle**, ardından **Gerçek çıkarımı dene** seçin. Kurulu ortamda sentetik çağrı `PASS` verdi.
2. `sunum_cpu` kimliğiyle bir iş akışı kaydedin. Üretici olarak `qwen05_cpu`, analiz ve inceleme rolleri için varsa `qwen15_cpu` seçin. Motorun uygun yerel dönüşüme geçmesini istiyorsanız fallback seçeneğini işaretleyin.
3. **Proje İçe Aktarma Sihirbazı**’nda proje adı olarak **MUX 8 bit** girin, ZIP’i seçin ve keşfedin. Üst modül `mux_top` görünür. **Yalnız inceleme** seçeneğini kapalı bırakıp **Projeyi kaydet** düğmesine basın.
4. **Optimizasyon Stüdyosu**’nda MUX projesini ve `sunum_cpu` iş akışını seçin. **Referansı ölç** düğmesinden sonra **Yerel yapay zekâya sor** seçeneğini açın.
5. **Tüm önerileri uygula** düğmesini kullanın. Hedefi **Alan**, en büyük alanı **150 µm²** olarak düzenleyin. Dışa aktarma seçeneğini işaretleyip **Optimizasyonu Başlat** düğmesine basın.
6. **Çok Modelli İş Akışı** ekranında hangi modellerin çağrıldığını görün. **Kanıt Merkezi** → `design-export` → **Kanıt dosyasını indir** ile doğrulanmış seçimin ZIP’ini alın.
7. **Yorum.** Ölçülmüş örnekte **15,694 µm²** ve **0,334096 ns** eşit kaldı. `NO_IMPROVEMENT` geçerli bir deney sonucudur. Model `ABSTAIN` dönerse modelin öneri sunmadığı kaydedilir. İzin verdiğiniz motor dönüşümü ayrıca denenebilir.

## Deney C — Bir işlemciyi yükleme

**Başlangıç.** [PicoRV32 işlemci kaynak ZIP’ini indirin](ornekler/picorv32.zip?raw=true). Arşivde özgün Verilog kaynağı ve ISC lisansı bulunur. [Kaynak sürümü ve lisans](ornekler/README.md)

1. **Proje İçe Aktarma Sihirbazı**’nda **PicoRV32** adını ve ZIP’i seçin. **Yalnız inceleme** seçeneğini işaretleyin.
2. **Kaynakları ve üst modülleri keşfet** düğmesine basın. Üst modülü `picorv32` seçip **Projeyi kaydet** düğmesini kullanın.
3. Kayıt satırındaki **Tasarımı İncele** ile Stüdyo’ya geçin ve incelemeyi başlatın. Bitince **Donanım Gezgini** → **Donanım bilgisini yükle** düğmesini kullanın.
4. **Yorum.** Üst modülün açılması, dosyanın derlenebildiğini ve gözlenen port/bağlantıların çıkarıldığını gösterir. Varsayılan PicoRV32 profilinde görünen örnek sayısı ile tek başına bir işlemcinin fiziksel boyutu hakkında çıkarım yapılmaz.

## Deney D — Hatalı aday neden reddedilir?

**Başlangıç.** Motorla gelen `alu4` profili ve kasıtlı hatalı `shift_bug` adayı.

1. **Akademik Demo** → **Hatalı ALU kontrolünü hazırla** düğmesine basın. Stüdyo’da işlem **Değerlendir** görünür.
2. **Değerlendir** düğmesini kullanın. İş tamamlanınca **Formel Doğrulama** ekranını açıp `shift_bug` adayını seçin.
3. `FAIL` ve **Uyuşmazlık yeniden üretildi** kayıtlarını okuyun. Karşı örnekte girişler **a=5, b=4, op=5** iken özgün çıkış **5**, hatalı çıkış **4**.
4. **Yorum.** Aynı girdiye farklı çıktı veren aday elenir. Karşı örneği yeniden çalıştırmak, bu davranış farkını özgün RTL üzerinde ayrıca gösterir. Hata, test için hazırlanmış adayda oluşur. [Gerçek formel FAIL kaydı](../../artifacts/published/alu4-eqy-fail.txt)

Hazır sunum bilgisayarındaki ilk koşuda A’nın motor işi **3,5 sn**, D’nin doğrulama işi **3,4 sn**, C’nin elaboration işi **0,3 sn**, B’nin referans ölçümü **1,6 sn** ve modelle optimizasyon işi **23,8 sn** sürdü. Bunlar iş kaydındaki sürelerdir. Yükleme, okuma ve tıklama süresi ayrıca değişir.
