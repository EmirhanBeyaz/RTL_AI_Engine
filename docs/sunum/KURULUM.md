# Ubuntu’da indirme ve ilk açılış

**Güncel paket 0.18.0-rc.6.** Doğrulanan ortam Ubuntu 24.04 x86-64. Program çevrimdışı çalışabilir. Paket masaüstü uygulamasını, kaynak kodunu, örnek ZIP’leri ve rehberi içerir. Devreyi doğrulayan EDA araçları, kilitli CV32E40P kaynakları ve kullanacaksanız yerel yapay zekâ ağırlıkları ayrı hazırlanır.

- [Güncel Ubuntu paketi](../../downloads/rc.6/rtl-ai-engine-0.18.0-rc.6-ubuntu24.04-x86_64.tar.gz?raw=true)
- [Sağlama listesi](../../downloads/rc.6/SHA256SUMS?raw=true) · [Paket manifesti](../../downloads/rc.6/DESKTOP_MANIFEST.json?raw=true)
- [Kurulum yapmadan okunabilen PDF](../../downloads/rc.6/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true)

## A. Hazırlanmış bilgisayarda açma

1. Sunum bilgisayarında **RTL AI Engine** masaüstü simgesine çift tıklayın. Simge yoksa uygulama menüsünde **RTL AI Engine** aratın.
2. Uygulama penceresinin üstünde **Motor bağlı** veya **Engine connected** ifadesini bekleyin. Masaüstü başlatıcısı yerel motoru ve bağlantıyı kendi açar.
3. Üst çubuktan **Türkçe** seçin. **Yardım** → **Akademik Demo** üzerinden ilk deneye geçebilirsiniz.
4. Aynı bilgisayarda yeni paketi ayrı klasörden açacaksanız aşağıdaki indirme ve çıkarma adımlarını izleyin. Araçları o bilgisayardaki hazırlanmış proje dizininden paylaşın.

## B. Paketi açma ve yeni bilgisayara kurma

1. GitHub sayfasından `rtl-ai-engine-0.18.0-rc.6-ubuntu24.04-x86_64.tar.gz` dosyasını indirin. Sağlama kontrolü istiyorsanız aynı klasöre **SHA256SUMS** dosyasını da indirin. Terminalde o klasöre gidip `sha256sum --ignore-missing -c SHA256SUMS` çalıştırın. Paket satırında `OK` beklenir.
2. Dosya yöneticisinde **RTL-AI-Engine** adlı bir klasör oluşturun. İndirilen arşivi açıp **Çıkart** düğmesiyle hedef olarak bu klasörü seçin. Klasörün içinde `desktop`, `scripts` ve `docs` görünmeli.
3. Çıkarttığınız klasörde Terminal açın. Ubuntu dosya yöneticisinde klasördeki boş bir yere sağ tıklayıp **Terminalde Aç** seçeneğini kullanabilirsiniz. `pwd` komutu konumu, `ls` de içeriği gösterir. `ls` çıktısında `desktop` ve `scripts` olmalı.
4. Grafik bileşenleri eksikse Ubuntu’daki yetkili kullanıcı bu paketleri yükler. Sunum bilgisayarında önceden kurulmuşsa bu adım geçilebilir.

```bash
sudo apt install python3-venv python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1
```

5. **Kurulu araçları paylaşma.** Aynı bilgisayarda hazırlanmış bir RTL AI Engine klasörü varsa ilk komuttaki örnek yolu o klasörün tam yoluyla değiştirin. Aşağıdaki komutları yeni paketin klasöründen sırayla çalıştırın.

```bash
bash scripts/release.sh setup --reuse-from "/tam/yol/hazir/RTL_AI_Engine"
bash scripts/release.sh doctor
./desktop/rtl-ai-engine
```

6. **Temiz bilgisayarda araçları hazırlama.** Hazırlanmış bir proje yoksa OSS CAD Suite, OpenSTA, Nangate45, sv2v ve kilitli CV32E40P kaynakları teknik kılavuzdaki konumlara yerleştirilir. Sürüm ve sağlama değerleri orada listelenir. Ardından aynı klasörde şu komutları çalıştırın. Bu yayında temiz Ubuntu’da bütün bağımlılıkları ağdan edinme adımı denenmedi. İzole paket, önceden hazırlanmış bağımlılıklarla açıldı. [Araçları hazırlama](../EC18_INSTALL_AND_USE.md#kur-ve-başlat) · [Zamanlama araçları](../TECHNOLOGY_TOOLCHAIN.md)

```bash
bash scripts/release.sh setup
bash scripts/release.sh doctor
./desktop/rtl-ai-engine
```

Araç denetiminde `PASS` bekleyin. Eksik bir araç görünürse o satırın adını not edin ve teknik kurulum bağlantısından konumunu kontrol edin. Grafik pencere açılınca üst çubukta **Motor bağlı** görünür.

İsterseniz çalışan paketten `./desktop/install-linux --desktop-shortcut` ile GNOME simgesi ekleyebilirsiniz. Simge sağ tık menüsünde **Başlatmaya İzin Ver** istenebilir. Eski simge başka bir klasöre bağlıysa `./desktop/rtl-ai-engine` komutu yeni paketi doğrudan açar.

## GPU, model ve Windows

Hazır ALU ve işlemci inceleme deneyleri yerel model istemez. AI deneyi için kurulu bir **CPU** modeli yeterlidir. CUDA profili, uygun NVIDIA sürücüsü ve kurulu CUDA çalışma zamanı varsa denenebilir. [Yerel model kullanımı](YAPAY_ZEKA.md)

Windows tarafında derleme kaynakları mevcut. Windows EXE için indirme ve çalışma kabulü açık. Ubuntu dışında sunumu [PDF’den](../../downloads/rc.6/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true) veya [kayıtlı sonuçlardan](SONUCLAR.md) inceleyebilirsiniz.
