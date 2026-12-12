# Pre-EC17 — Depolama denetimi ve artefakt bakımı

**11 Aralık 2026 · Depolama hedefi PASS.** Dosya sisteminde **12,73 GiB** net alan açıldı. EC-17 çalışması açılmadı.

## Ölçülen alan

| Ölçüm | Başlangıç | Kapanış |
|---|---:|---:|
| Ubuntu ext4 dosya sistemi, kullanılabilir alan | 1.610.813.440 B · 1,50 GiB | 15.278.850.048 B · 14,23 GiB |
| Proje, fiziksel bloklar | 92,45 GiB | 78,14 GiB |
| `artifacts`, fiziksel bloklar | 87,51 GiB | 73,21 GiB |

Kapanışta projenin mantıksal boyutu 74,09 GiB ve `artifacts` mantıksal boyutu 69,26 GiB. Fiziksel ölçümler `du -x -B1`, mantıksal ölçümler `du -x --apparent-size -B1`, gerçek disk kazanımı aynı ext4 hacmindeki iki kullanılabilir alan ölçümüyle kaydedildi. Tarama 1.283.483 düzenli dosya yolu ve 273 symlink gördü. Symlink hedefleri ikinci kez sayılmadı. Açık dosya yollarında ortak inode bulunmadı. Başlangıçta JSON 43,55 GiB, RTLIL 10,19 GiB, Liberty 9,68 GiB, Verilog 4,67 GiB, zstd arşivleri 4,34 GiB ve SMT2 2,12 GiB fiziksel blok kullanıyordu. [Başlangıç envanteri](../artifacts/pre_ec17/20261211-storage/initial-inventory.json) · [Kapanış ölçümü](../artifacts/pre_ec17/20261211-storage/storage-maintenance.json)

## Kararlar ve yapılan işlemler

| Karar | Uygulama |
|---|---|
| KEEP | Aktif ve tarihsel RTL, modeller ve araçlar, kaynak snapshot’ları, formel durum ve native loglar, VCD ve karşı örnekler, ölçüm için gereken netlist/Liberty/ODB/DEF/SPEF, SHA kayıtları ve SQLite |
| ARCHIVE | 65.471 doğrulanmış ara dosya 40 zstd pakete alındı. Açık kopyalarda 14,58 GiB fiziksel blok kullanımına karşılık sıkıştırılmış arşivler yaklaşık 226 MiB, makbuzlar 42 MiB tuttu. |
| DEDUPLICATE | 65.471 yol için 5.950 ayrı arşiv üyesi saklandı. Aynı SHA-256 içerikten 59.521 tekrar paket içinde tekilleştirildi. Geri yüklenen dosyalar ayrı inode kullanır. |
| DELETE | Mevcut kaynaklarından tekrar üretilebilen 103 proje içi CPython bytecode dosyası kaldırıldı. |
| REVIEW | Açık Liberty kopyaları, ham fiziksel dosyalar, upstream/model/araç paketleri ve eski build dizinleri yerinde duruyor. Bu hacimde reflink probe `Operation not supported` verdi. |

Arşivlenen blokların 7,68 GiB’ı solver model ara üretimi, 3,12 GiB’ı ham elaboration JSON ve 2,65 GiB’ı EQY RTLIL çıktısıydı. Diğer gruplar eski genel sentez ara kopyaları, yan JSON ihracı, eski regresyon scratch ve replay derleyici çıktılarını içerir. Yan generic JSON yalnız eşlik eden Verilog netlisti, istatistik ve üretim tarifi açıkken düşünüldü. Technology-mapped netlistler, bağlanan formal dosyalar ve canlı API çıktıları yerinde kaldı. Başarısız koşularda karar dosyaları ve negatif kanıtlar korundu. [Paket ve silme işlemleri](../artifacts/pre_ec17/20261211-storage/storage-maintenance.json) · [Bytecode kaydı](../artifacts/pre_ec17/20261211-storage/cache-maintenance.json)

İki tarama EC-01–16 ve önceki test çalıştırmalarının 49.859 metadata dosyasını, 207 deney/iş veritabanı adayını, 1.368 kayıt satırını ve 21 güncel sonuç kökünü karşılaştırdı. Statik kod, test, API/CLI, SHA/binding, manifestler ve belgeler de tarandı. Mevcut 52 workspace arşivinin yanında açık workspace dizini bulunmadı. Korumalı başvurular iki denetim kaydında dosya yoluyla listelenir. [İlk bağımlılık taraması](../artifacts/pre_ec17/20261211-storage/dependency-audit.json) · [İkinci bağımlılık taraması](../artifacts/pre_ec17/20261211-storage/dependency-audit-2.json)

Kayıt, her deney için kaldırılan fiziksel blokları ve her paket için gerçek disk değişimini verir. Birden fazla deney aynı arşiv üyesini paylaşabildiği için sıkıştırma maliyeti deney başına tahmin edilmedi. Kapanış disk kazanımı hacim ölçümünden hesaplandı. [Deney ve paket bazında döküm](../artifacts/pre_ec17/20261211-storage/storage-maintenance.json)

### Kalan büyük gruplar

| Kalan grup | Fiziksel boyut |
|---|---:|
| `artifacts/experiments` | 18,18 GiB |
| `artifacts/platforms` | 14,91 GiB |
| `artifacts/validation` | 11,18 GiB |
| `artifacts/ec11` | 4,46 GiB |
| `.tools` | Yaklaşık 4,24 GiB |
| `artifacts/transition_closure` | 3,50 GiB |

20–30 GiB tercihine ulaşmak için kalıcı araç, model veya bağlı kanıt dosyası kaldırılmadı. Bir sonraki daha derin incelemedeki adaylar OpenSTA/CUDD kaynak ve build grupları, büyük tamamlanmış routing çalışma dosyaları ve açık Liberty kopyalarıdır. Araç/build grupları yaklaşık 104 MiB. Bunların veya bağı açık tutulması gereken fiziksel ve Liberty artefaktlarının kaldırılması için kullanıcı onayı gerekir. [Kalan dizinler](../artifacts/pre_ec17/20261211-storage/final-largest.txt)

## Doğrulama ve geri yükleme

- Paketlerin tüm üyeleri özgün kopya kaldırılmadan önce SHA-256 ile tekrar okundu. Son denetim 40 sıkıştırılmış dosyanın SHA değerini doğruladı. İlk, orta ve son gruptan örnekler bağımsız olarak geri yüklendi. Örneklerin SHA’ları ve ayrı inode’ları eşleşti. [Geri yükleme testi](../artifacts/pre_ec17/20261211-storage/restoration-audit.json)
- EC-16’nın 56 mühürlü dosyası, önceki yedi eş PPA çifti, 14 RTL→mapped/binding ve yedi özgün negatif replay mevcut verilerden tekrar doğrulandı. 341 CV32E40P dosyasının upstream kontrolü PASS. 8.150 tarihsel dosyada aynı altı metadata ERROR korunuyor. Ayrıca 16 olumlu EC-13 export manifesti ve kaynak bağımlılıkları doğrulandı. [Native denetim](../artifacts/pre_ec17/20261211-storage/native-regression-final-readback.json) · [Bütünlük kaydı](../artifacts/pre_ec17/20261211-storage/artifact-integrity.json)
- Dört SQLite `quick_check` PASS. Ana indekste 1.112 tamamlanmış deneyin sonuç dosyasına erişildi. Gerçek localhost HTTP okuması beş EC-16 işinin sonuç SHA’larını ve onarım karşı örneğini doğruladı. Başka iş üzerinden istek 404, kimlik doğrulamasız istek 401 verdi. Qwen 0.5B ve 1.5B ile sabit CPU çalışma zamanı SHA denetiminden geçti. Yosys, EQY, SBY, OpenSTA, Verilator ve Slang sürüm sorguları çalıştı. Git nesne denetimi PASS ve HEAD değişmedi. [API okuması](../artifacts/pre_ec17/20261211-storage/api-readback.json) · [SQLite, model ve araç okuması](../artifacts/pre_ec17/20261211-storage/artifact-readback.json)
- Değişen yürütme ve depolama yollarında 73 hedefli Python testi geçti. 890 Python, 15 JavaScript ve 22 Chromium değeri EC-16’nın korunmuş referansıdır. Bu bakımda pahalı EDA, routing ve tam regresyon koşuları tekrar başlatılmadı. [Hedefli regresyon](../artifacts/pre_ec17/20261211-storage/regression.json)

Belirli bir özgün yolu makbuzdan geri yüklemek için:

```bash
.venv/bin/python -m scripts.storage_maintenance restore \
  artifacts/pre_ec17/20261211-storage/archive/batch-001.json \
  <makbuzdaki-özgün-artefakt-yolu>
```

## Kalıcı büyüme kontrolü

Önceki politika kapanışta envanter istiyordu. Farklı scriptlerdeki bakım seçimleri manuel ve deney bazındaydı. Varsayılan çalışma dizinleri birikiyor, harici süreç yürürken boş alan ölçülmiyor ve eş içeriği farklı deneyler için tekrar yazılıyordu. Ortak yürütücü artık iş öncesi ve sırasında çıktı hacmini denetliyor. Tam regresyon başlatıcısı varsayılan 3,00 GB beklenen yazma bütçesine ek olarak 1,25 GB rezerv istiyor. Paylaşılan bakım aracı, açık planla sınırlı paketleme, SHA ile içerik tekilleştirme ve seçmeli geri yükleme sağlıyor. Kullanılabilir alanı aşan kontrollü başlatma denemesi EDA başlamadan çıkış kodu 1 verdi. [Güncel politika](ARTIFACT_POLICY.md) · [Bütçe denetimi](../artifacts/pre_ec17/20261211-storage/low-disk-preflight.log)

## NVIDIA güncellemesi

Kullanıcının MOK kaydından sonra ana sistemde **NVIDIA 580.196.07**, **RTX 3050 Ti** ve **4096 MiB VRAM** doğrulandı. PCI aygıtının bağlı sürücüsü `nvidia`. Sandbox erişimi farklı. `nvcc` ve `libcudart` gözlenmedi. Sabit llama.cpp CPU paketi CUDA aygıtı listelemedi. CUDA kurulumu, model indirme ve GPU inference bu bakımın kapsamında değildi. EC-16’nın tarihsel BLOCKED sonucu kendi koşusuna aittir. Tam çekirdek RTL→mapped, 82 bit feedback, CG-C, kritik RTL kaynak izi, fiziksel sign-off ve HTTP instance işi açık. [Yeni ana sistem doğrulaması](../artifacts/pre_ec17/20261211-storage/gpu-host-verification.json)
