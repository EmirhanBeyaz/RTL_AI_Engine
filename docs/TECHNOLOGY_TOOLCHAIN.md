# Nangate45 ve OpenSTA araç ortamı

27 Ekim 2026: Ubuntu 24.04.4 x86-64, GCC 13.3, mevcut CMake/Ninja/Tcl runtime/zlib ortamında kuruldu. Sistem paketleri veya shell profil dosyaları değiştirilmedi. EDA/Python ortamı [development](development.md) içinde; bu belge teknoloji ölçümü için eklenen yerel araçları açıklar.

| Bileşen | Sabit kaynak / kurulu konum |
|---|---|
| OpenSTA 3.1.0 | `parallaxsw/OpenSTA` commit `4af3c13079e2247b7d604eef9735e039ba5ca0ef`; `.tools/opensta/bin/sta` |
| CUDD 3.0.0 | `cuddorg/cudd` commit `f54f533303640afd5dbe47a05ebeabb3066f2a25`; `.tools/cudd/` static |
| Nangate45 typical revision 1.0 | ORFS commit `64939f3717ad7c694199ba04cb98924b98022868`; `.tools/nangate45/` |
| Yerel derleme bağımlılıkları | `.tools/opensta-deps/root/`; paket arşivleri aynı üst dizinin `archives/` klasöründe |

Binary, Liberty, LEF, lisans ve indirilen `.deb` SHA-256 değerleri [opensta_installation.json](../artifacts/environment/opensta_installation.json) içindedir. Derleme logları [environment/opensta](../artifacts/environment/opensta/) altındadır. `.tools` kaynak deposuna dahil edilmez; lisans dosyaları kurulumlarla birlikte korunur. Başka sistemde derlenen binary karmasının aynı olması garanti edilmez; deney kendi kullandığı binary karmasını kaydeder.

## Yerel kurulumun yeniden üretilmesi

Aşağıdaki komutlar mevcut kurulumun tarifidir; kurulu makinede tekrar indirme/derleme gerekmez. Önce mevcut araçları kontrol et. Farklı dağıtımda paket sürümlerini sessizce değiştirme; yeni araç ortamı kaydı oluştur. Sistem C++ derleyicisi, CMake, Ninja, make, zlib ve Tcl runtime bulunmalıdır.

Ubuntu paketleri `apt-get download` ile yalnız indirilip `dpkg-deb -x` ile `.tools/opensta-deps/root` altına açıldı; `apt install`/sudo kullanılmadı. Sürümler: `tcl8.6-dev=8.6.14+dfsg-1build1`, `flex=2.6.4-8.2build1`, `libfl-dev=2.6.4-8.2build1`, `bison=2:3.8.2+dfsg-1ubuntu0.24.04.1`, `m4=1.4.19-4build1`, `swig=4.2.0-2ubuntu1`, `libeigen3-dev=3.4.0-4build0.1`. İndirme sonrası kurulum kaydındaki karmalar doğrulandı.

Kaynaklar resmî depolardan `.tools/opensta-src` ve `.tools/cudd-src` altına klonlandı; yukarıdaki commit'ler kullanıldı. CUDD mevcut oluşturulmuş `configure` dosyasıyla yapılandırıldı:

```bash
# Proje kökünü kendi çalışma konumuna göre ayarla.
RTL_PPA_ROOT="$PWD"
cd .tools/cudd-src
./configure --prefix="$RTL_PPA_ROOT/.tools/cudd" --enable-shared=no --enable-static=yes
make -j2 ACLOCAL=true AUTOCONF=true AUTOHEADER=true AUTOMAKE=true
make install ACLOCAL=true AUTOCONF=true AUTOHEADER=true AUTOMAKE=true
cd "$RTL_PPA_ROOT"
```

Git checkout zaman damgaları CUDD'nin eski autotools sürümünü aramasına neden olmuştu. `true` değerleri mevcut oluşturulmuş build dosyalarını yeniden üretmeyi engeller; kaynak algoritması değiştirilmedi.

```bash
export PATH="$PWD/.tools/opensta-deps/root/usr/bin:$PATH"
export M4="$PWD/.tools/opensta-deps/root/usr/bin/m4"
export BISON_PKGDATADIR="$PWD/.tools/opensta-deps/root/usr/share/bison"
export SWIG_LIB="$PWD/.tools/opensta-deps/root/usr/share/swig4.0"
cmake -S .tools/opensta-src -B .tools/opensta-build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/.tools/opensta" \
  -DCUDD_DIR="$PWD/.tools/cudd" \
  -DEigen3_DIR="$PWD/.tools/opensta-deps/root/usr/share/eigen3/cmake" \
  -DTCL_HEADER="$PWD/.tools/opensta-deps/root/usr/include/tcl8.6/tcl.h" \
  -DTCL_LIBRARY=/usr/lib/x86_64-linux-gnu/libtcl8.6.so \
  -DFLEX_INCLUDE_DIR="$PWD/.tools/opensta-deps/root/usr/include" \
  -DUSE_TCL_READLINE=OFF
cmake --build .tools/opensta-build -j2
cmake --install .tools/opensta-build
.tools/opensta/bin/sta -version
```

Nangate dosyaları aynı sabit ORFS commit'inin `flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib`, `lef/NangateOpenCellLibrary.macro.mod.lef` ve `LICENSE` yollarından alındı. `.tools/nangate45/` altında özgün adlarla saklanır; Liberty karması [teknoloji profiliyle](../configs/technology/nangate45_typical.json) eşleşmelidir. Yeni kütüphaneyi bu kilidin yerine aynı dosya adıyla koyma.

Günlük kullanım için `source scripts/environment.sh` yeterlidir. Yalnız başlatılan sürecin PATH'i ayarlanır; aktif venv kullanılabilir. Tek teknoloji kontrolü:

```bash
bash scripts/run_ppa_checks.sh
```

Eksik araç/Liberty/SDC başarı sayılmaz. Yeni makinede CV32E40P sabit checkout'u da kurulmalı; toplu akış 341 dosyanın kaynağını doğrular. Ölçüm koşulları [PPA_MEASUREMENT_CONTRACT](PPA_MEASUREMENT_CONTRACT.md) içindedir.
