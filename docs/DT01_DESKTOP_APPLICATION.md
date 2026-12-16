# DT-01 — RTL AI Engine masaüstü uygulaması

**15 Aralık 2026 · 0.18.0-rc.3 · Ubuntu 24.04 x86-64.** Uygulama yerel, başlık çubuklu ve kullanıcı tarafından yeniden boyutlandırılabilen bir GTK penceresinde çalışır. Workbench’in 22 rotası, Stitch tabanlı arayüzü ve mevcut EDA zinciri aynı kaynaktan sunulur. Windows dağıtımı ayrı bir kabul kapsamıdır. [Makinece okunur kabul](../artifacts/dt01/20261215-desktop/acceptance.json)

## Ubuntu’da kullanım

Bu bilgisayarda **RTL AI Engine** uygulamalar menüsüne eklendi. Masaüstündeki aynı isimli simge GNOME tarafından güvenilir olarak işaretlendi. Simgeyi çift tıklayın veya menüden uygulamayı seçin. Açılışta yerel motor ve gerekli EDA araçları kontrol edilir. Workbench otomatik bağlanır. Pencerenin üstündeki **Restart engine** düğmesi anormal kapanıştan sonra aynı iş kuyruğunu ve proje kayıtlarını yeniden açar.

Uygulama varsayılan olarak `$XDG_STATE_HOME/rtl-ai-engine` altında, `XDG_STATE_HOME` tanımlı değilse `~/.local/state/rtl-ai-engine` altında kendi SQLite iş kuyruğunu, deney indeksini ve kullanıcı RTL revizyonlarını tutar. Aktif iş sırasında kapatmak veya yeniden başlatmak isterseniz **Keep running** ile işi sürdürün. **Cancel jobs** mevcut ve sıradaki işlerin yerel worker üzerinden iptal edilmesini ister. Sonuçlanmış işler ve proje revizyonları sonraki açılışta kullanılabilir.

Import ekranında Verilog, SystemVerilog veya ZIP seçin. İndirilebilir kanıtlarda **Download artifact** işletim sisteminin Kaydet iletişim kutusunu açar. İndirilen dosya mevcut API’deki artefakt bütünlüğü denetiminden geçer. Hazır ALU ve decoder profilleri varsayılan gelir. İzinli CPU/GPU veya model rotaları için mevcut `profiles.json` profil manifestini `RTL_ENGINE_DESKTOP_PROFILES` üzerinden veya `~/.config/rtl-ai-engine/profiles.json` konumunda tanımlayabilirsiniz. Manifestteki göreli yollar manifestin kendi konumuna göre çözülür.

### Dil ve optimizasyondan önce referans ölçümü

Üst çubuktan **Türkçe** veya **English** seçin. Masaüstü tercihi yeniden açılışta korunur. **Optimizasyon Stüdyosu** profilin RTL parametrelerini, saat ve teknoloji koşullarını ve varsayılan kısıtlarını girdi alanlarından önce gösterir. Kaynak, parametre ve ölçüm bağlamıyla eşleşen doğrulanmış bir ölçüm varsa doğrudan gösterilir. İlk ölçüm için **Referansı ölç** düğmesi tek başına mevcut RTL’yi eşler ve doğrular. Bu işlem hedef veya aday seçmez.

Ölçümden sonra alan ve performans önerileri form taslağına uygulanabilir. Açıkça istendiğinde yapılandırılmış yerel analiz modeli veya mevcut sabitlenmiş masaüstü modeli yalnız bu iki seçenekten birini önerebilir. Sayısal kısıtlar doğrulanmış referans ve profil sınırlarından gelir. Model çıktısı EDA çalıştırmaz, RTL değiştirmez ve iyileşmeyi doğrulamaz. CV32E40P RV32IMFC kod çözücü üzerinde 249,774 µm², 248 eşlenmiş hücre ve 0,719303 ns referans varışı doğrulandı. Kapsam seçili modülün eşlenmiş, yönlendirme öncesi ölçümüdür. [Masaüstü deneyi](../artifacts/dt01/20261215-workbench-reference/desktop-evidence.json) · [22 Türkçe rota](../artifacts/dt01/20261215-workbench-reference/localized-routes.json)

### Başka bir Ubuntu 24.04 kurulumu

1. [Taşınabilir rc.3 paketini](../artifacts/dt01/20261215-desktop/ubuntu-release/rtl-ai-engine-0.18.0-rc.3-ubuntu24.04-x86_64.tar.gz) [SHA256SUMS](../artifacts/dt01/20261215-desktop/ubuntu-release/SHA256SUMS) ile doğrulayıp kalıcı bir kullanıcı klasörüne çıkarın. Python 3, GTK 3, `python3-gi`, `gir1.2-gtk-3.0` ve `gir1.2-webkit2-4.1` sistemde bulunmalı.
2. [EC-18 kurulum akışı](EC18_RELEASE_AND_DEPLOYMENT.md) ile yerel EDA araçlarını ayarlayın. Kurulu araçların ve CV32E40P bağımlılığının bulunduğu dizini paylaşmak için paket kökünde `bash scripts/release.sh setup --reuse-from /mevcut/RTL_AI_Engine` kullanın. Uygulama paketine ayrı Chromium, Python dağıtımı, EDA ikilileri veya modeller eklenmedi.
3. Paket kökünden bir defa `desktop/install-linux --desktop-shortcut` çalıştırın. GNOME kısayol güveni isterse sağ tıklayıp **Allow Launching** seçin. Sonraki açılışlarda uygulama menüsünü veya masaüstü simgesini kullanın. Paket içindeki `desktop/rtl-ai-engine` de bağımsız başlatıcıdır.

## Masaüstü mimarisi ve güvenlik

Ubuntu’nun kurulu `WebKitGTK 2.52.6` ve GTK 3 bileşenleri doğrudan kullanıldı. PyWebView ve PyInstaller, aynı renderer’ı sarmalamak ve yeni paketleme bağımlılıkları eklemek gerektirecekti. GTK kapsayıcısı mevcut sistem kütüphaneleriyle WebView navigasyonu, pencere ömrü ve indirme olaylarını doğrudan yönetiyor. Taşınabilir tar arşivi, imzalı konteyner veya gömülü EDA kurulumu gerektirmeyen küçük dağıtım biçimi olarak seçildi. [WebKitGTK navigasyon politikası](https://webkitgtk.org/reference/webkit2gtk/stable/signal.WebView.decide-policy.html)

Başlatıcı her oturumda 256 bit Bearer kimliği oluşturur ve sahibi olduğu worker’a özel stdin borusundan gönderir. Worker atomik olarak boş bir IPv4 loopback portu alır. Başlatıcı, borudan bildirilen porta bağlanır, process kimliğinin türetilmiş özetini kontrol eder ve ardından Bearer gerektiren health çağrısını yapar. Tam Workbench URL’si ve uygulama JavaScript’inin hazır işareti doğrulanınca tek yönlü bir olay kimliği sayfanın bellekteki API istemcisine taşır. Token URL’ye, çalışma dosyalarına, frontend kaynağına, depolama API’lerine veya ortam değişkenlerine yazılmaz. Başlatıcı tarafından açılan WebKit oturumu geçicidir. Yabancı Host/Origin, yetkisiz REST erişimi, harici navigasyon, yeni pencere ve renderer izinleri kapalıdır. Uygulama native dosya sistemi veya komut çalıştırma nesnesi sunmaz.

Worker’ın halihazırdaki SQLite kilidi aynı state dizininde ikinci bir işleyiciyi engeller. Var olan yabancı servisin token’ı okunmaz ve süreci yönetilmez. Kapatma isteği özel boru üzerinden kuyruğun boş olup olmadığını aynı kilit altında sınar. Açık onaylı iptalde sıradaki işler `CANCELLED` olur ve etkin EDA işçisine iptal sinyali verilir. Worker kapanınca aynı state’te yeni süreç başlatılabilir. İş yarıda kalmışsa mevcut kuyruk toparlama kuralları geçerlidir.

## Windows x86-64

Windows launcher WinForms/WebView2 kullanır ve `wsl.exe` çağrılarını konsol penceresi açmadan yürütür. WSL2 dağıtım sürümünü, Ubuntu kimliğini, WebView2 Evergreen Runtime’ı, yerel profil manifestini ve EDA araçlarını denetler. Aynı stdin protokolü, Bearer, kimlik doğrulaması ve readiness akışıyla Windows loopback’ine bağlanır. Dosya seçimi ve kaydetme Windows’ta yapılırken EDA iş alanı WSL dosya sisteminde kalır. [WebView2 WinForms](https://learn.microsoft.com/en-us/microsoft-edge/webview2/gettingstarted/winforms) · [WSL localhost](https://learn.microsoft.com/windows/wsl/networking)

Ubuntu-24.04 WSL2 ve WebView2 Evergreen Runtime kurulduktan sonra WSL home dizininde `rtl-ai-engine` adlı klasöre rc.3 kaynak paketini açın ve EDA bağımlılıklarını WSL içinde hazırlayın. Farklı bir dağıtım adı veya kurulum yolu için [örnek ayarı](../desktop/windows/desktop.example.json) `%LOCALAPPDATA%\RTL AI Engine\desktop.json` adıyla kaydedin. `Root`, WSL home dizinine göre relatif veya Linux mutlak yolu olabilir. Varsayılan `State` WSL home dizini altındadır.

Windows x64 üzerinde PowerShell 7 ve .NET 8.0.4xx SDK ile `pwsh -File desktop/windows/build.ps1 -Output <yeni-klasör>` çalıştırılır. `-InnoCompiler <ISCC.exe>` verilirse masaüstü simgesi seçeneği olan `RTL-AI-Engine-Setup.exe` de paketlenir. Script publish dosyalarını, portable ZIP’i ve SHA256SUMS dosyasını üretir. Ubuntu ortamında Windows derleme SDK’sı ve WSL2 çalıştırma ortamı bulunmadığı için EXE, Setup, Windows WebView2 ve WSL kabulü `NOT_RUN`. Tamamen native Windows EDA `NOT_RUN` ve bu paketin destek kapsamı dışında. [Windows build](../desktop/windows/build.ps1) · [Kurulum tanımı](../desktop/windows/Setup.iss)

## Gerçek Ubuntu kabulü

| Kontrol | Sonuç |
|---|---|
| GNOME menü ve masaüstü simgesi | `.desktop` doğrulandı, GNOME güven özniteliği `true`, uygulama menüsü gerçek GTK penceresi açtı. |
| Pencere ve bağlantı | GTK/WebKitGTK üzerinde otomatik giriş, 22 rota, her rotada Inspector etkileşimi ve sekiz rotada kapsama özel gerçek kontrol. Yetkisiz API 401, yabancı origin 403. |
| Kullanıcı RTL | Native WebKit dosya seçme olayı, tek dosyalı RTL kaydı, SHA bağlı revizyon ve yeniden başlatmada kalıcılık. |
| ALU Area | IMPROVED, 86,450 → 80,066 µm². Gerçek formel/mapped/binding ve ZIP reimport PASS. Native Kaydet penceresinden yazılan ZIP SHA’sı API kaydıyla aynı. |
| CV32E40P decoder Performance | IMPROVED, 0,719303 → 0,669309 ns. Aday 253,232 µm² ve 255 µm² sınırı içinde. |
| Formel negatif | Kasıtlı hatalı aday EQY FAIL, kaynak replay PASS. `Mismatch reproduced` masaüstünde gösterildi. |
| CPU/GPU profilleri | İki gerçek izinli yerel profilin tanı isteği döndü. Her iki profil `NOT_LOADED` bildirdi. Bu test model çıkarımı ölçmedi. |
| Kapanış ve toparlama | Native TIMEOUT, gerçek aktif işte Keep running ve Cancel jobs, `CANCELLED`, yeniden başlatma, beklenmeyen worker kapanışı ve SQLite `quick_check=ok`. |

[WebView test kaydı](../artifacts/dt01/20261215-desktop/ubuntu-final/desktop-evidence.json) · [Kurulu menü ve X11 pencere kaydı](../artifacts/dt01/20261215-desktop/menu-install.log) · [Masaüstü kabul sürücüsü](../desktop/linux/acceptance.py)

## Paket ve regresyon

Sunum için güncel kaynak paketi `0.18.0-rc.4`. Paket, belirli bir Git commit’inden üretilir ve sürüm manifestinde o commit’i ayrıca kaydeder. [İndirme dosyaları](../downloads/README.md) · [Sunum rehberi](sunum/REHBER.md)

```bash
python3 -m desktop.build_linux pack /yeni/paket-dizini --commit <kaynak-commit>
python3 -m desktop.build_linux verify /yeni/paket-dizini/rtl-ai-engine-0.18.0-rc.4-ubuntu24.04-x86_64.tar.gz
```

rc.3, doğrulanmış rc.2 kaynak arşivine masaüstü uygulaması ve sınırlı frontend/API değişiklikleri uygulanarak hazırlandı. Manifest her paket üyesinin SHA-256 değerini ve modunu kaydeder. rc.1, rc.2, önceki deneyler ve araştırma belgeleri korunur. Geniş regresyon yerine disk rezervi içinde 35 hedefli Python ve mevcut 22 JavaScript testi çalıştı. Tekli EDA ölçümü akademik kabul kapsamındaki kombinasyonel blokları kapsar. [Paket manifesti](../artifacts/dt01/20261215-desktop/ubuntu-release/DESKTOP_MANIFEST.json) · [Depolama kaydı](../artifacts/dt01/20261215-desktop/storage-maintenance.json)

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_desktop.py tests/test_job_api.py tests/test_release.py
node frontend/tests/workbench.test.js
/usr/bin/python3 -m desktop.linux.acceptance <yeni-kanıt-dizini> <izinli-demo-profilleri.json>
```
