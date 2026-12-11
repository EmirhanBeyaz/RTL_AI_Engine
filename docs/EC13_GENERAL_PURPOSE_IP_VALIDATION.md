# EC-13 — Genel amaçlı RTL ve IP doğrulaması

10 Aralık 2026 · **PARTIAL** · **Referanslar seçili**

CV32E40P dışındaki bağımsız bir sıralı IP'de, wbuart32 `txuartlite` vericisinde, tüm üst çıkışlar için RTL → gerçek Nangate45 mapped Verilog ispatı, SHA bağı ve mapped STA tamamlandı. Çok dosyalı kontrol tasarımı, ortak tanım ve tek instance düzenlemelerinde uçtan uca eşdeğerlik ve ölçüm aldı. PicoRV32'de gerçek çekirdek kaynakları içe aktarıldı, aday native EQY ve upstream smoke testini geçti. PicoRV32'nin mevcut sıralı proof profili ve `X` içeren mapped üst çıkışları genel kabulü açık bıraktı.

## Kapsam ve seçim

| Tasarım | Sabit kaynak, top ve konfigürasyon |
| --- | --- |
| PicoRV32 | `87c89acc18994c8cf9a2311e871818e87d304568`, ISC, `picorv32.v`, `picorv32`, upstream varsayılan parametreler, açık include/define yok. Özgün `testbench_ez.v` de aynı committendir. [Upstream](https://github.com/YosysHQ/picorv32/tree/87c89acc18994c8cf9a2311e871818e87d304568) |
| wbuart32 | `f43a6b83c3a70fb2ac0696a45c5545b233fb860b`, GPLv3, `rtl/txuartlite.v`, `txuartlite`, varsayılan `TIMING_BITS=24` ve `CLOCKS_PER_BAUD=8`, açık include/define yok. [Upstream](https://github.com/ZipCPU/wbuart32/tree/f43a6b83c3a70fb2ac0696a45c5545b233fb860b) |
| Parametreli kontrol | `compare_lane.sv` → `compare_array.sv`, `include/compare_mode.svh`, `ENABLE_EC13_MUX`, `WIDTH=8`. İki generate örneğinde sırasıyla `FLIP=0` ve `FLIP=1`. Gerçek saat içermeyen kombinasyonel tasarım. [Kaynaklar](../benchmarks/ec13_multifile/) |
| Ibex, isteğe bağlı | `3be5223a8d2700b443bdbb37f9f7a11b4ec65646`, Apache-2.0 ana lisansı, `ibex_core` ve `ibex_alu`. Çekirdek manifesti vendored primitifleri, paket sırasını, `SYNTHESIS` define'ını ve include envanterini kaydeder. ALU girdisi sırasıyla `ibex_pkg.sv` ve `ibex_alu.sv`. [Upstream](https://github.com/lowRISC/ibex/tree/3be5223a8d2700b443bdbb37f9f7a11b4ec65646) |

UART, aday ve PPA sonuçları alınmadan seçildi. ISA'dan bağımsız seri çıkış, sayaç, başlangıç değerli durum, senkron reset ve upstream formel yükümlülüğü birlikte kapsar. Tip uyumlu tekil adaylar kaynak SHA'sına göre tekilleştirildi. PicoRV32, UART ve kontrol için komut başına 75, 45 ve 30 saniye sınırı, aile başına ilk tekil aday ve tasarım başına en fazla iki seçim önceden kaydedildi. İsteğe bağlı Ibex çekirdek/ALU sınırları 45/35 saniye, ALU EDA bütçesi bir adaydı. [Ön kayıt ve upstream SHA listesi](../artifacts/ec13/20261210-general-purpose-v4/pre-registration.json) · [Aday havuzu SHA listesi](../artifacts/ec13/20261210-general-purpose-v4/candidate-pools-lock.json)

## Kabul matrisi

| Tasarım | Import, elaboration, hiyerarşi | Aday üretimi ve RTL eşdeğerliği | RTL → mapped ve bağ | Alan ve zamanlama | Export / yeniden import | Negatif ve HTTP kabulü |
| --- | --- | --- | --- | --- | --- | --- |
| PicoRV32 | PASS | 16 tipli bölge, aynı ailede 3 benzersiz aday, 1 işlendi. Native EQY PASS, 751 bölüm. Sıkı lint ve reset kapsamlı sıralı sözleşme ERROR. | RTL→mapped UNKNOWN, ölçülen netlistin SHA bağı PASS | Alan tanısal, STA NOT_RUN | PASS | Tasarıma özgü negatif NOT_RUN, HTTP `inspect` PASS |
| `txuartlite` | PASS | 1 bölge, 0 katalog işlemi. Referans seçili. | Referans RTL→mapped, PDR, erişilebilirlik ve SHA bağı PASS | PASS | PASS | Ayrı netlist kopyasının eski SHA ile reddi PASS, HTTP `inspect` PASS |
| `compare_array` ve `compare_lane` | PASS | İki örneği kapsayan shared ve tek örneği kapsayan instance-specific adayın sistem EQY'si PASS. Ayrı leaf adayı da PASS. | Referans ve aday zincirleri PASS | PASS | Özgün çok dosyalı kaynak ve üç materialized varyant PASS | Signedness replay, kapsam ve import negatifleri PASS, HTTP `evaluate` PASS |
| Ibex | ALU PASS. Çekirdek ERROR, vendored header'dan çözümlenmemiş `uvm_macros.svh`. | ALU'da 93 tipli bölge, iki ailede 5 aday, 1 deneme. Sıkı lint ERROR. | NOT_RUN | NOT_RUN | NOT_RUN | NOT_RUN |

PicoRV32'nin `mux_polarity_swap` adayı native EQY'nin bölümleme ve tanımlı değer kuralları altında PASS aldı. Referans ve aday `testbench_ez.v` ile simüle edildi ve 272 bellek işleminin izi eşleşti. Sıkı lint `BLKSEQ`, `GENUNNAMED` ve `UNUSEDSIGNAL` bildirdi. Sıralı profil kaynak bellekli durumu reddetti. Mapped modelde `pcpi_insn` ve `trace_data` çıkışlarının her birinde 32 `X` biti bulundu. Mevcut binary proof sözleşmesi UNKNOWN verdi ve nitelikli STA çalışmadı. [PicoRV32 EQY, Icarus ve Yosys kayıtları](../artifacts/ec13/20261210-general-purpose-v4/picorv32/supplement-v2/results.json)

UART ispatı `i_clk` yükselen kenarını ve ilk iki çevrimde aktif yüksek senkron `i_reset` varsayımını kullanır. Sonraki reset ve diğer binary girişler serbesttir. Upstream'de açıkça belirtilen başlangıç bitleri korunur ve diğer başlangıç durumu serbesttir. Gözlem kümesi ilk resetten sonra aynı örnekte `o_busy` ve `o_uart_tx` portlarının tamamıdır. İlk SMT koşusunda base16 PASS ve tümevarım UNKNOWN geldi. Aynı kapsamdaki ABC PDR `Property proved.` ile zamansal derinlik sınırı olmayan ispat verdi. Bağımsız tekrarda aynı ispat ve aynı teknoloji metrikleri elde edildi. Ayrı upstream `txuartlite.sby prf` yükümlülüğü `timeout 60` ile TIMEOUT kaldı. [UART native ispat kaydı](../artifacts/ec13/20261210-general-purpose-v4/uart/pdr-receipt.json) · [Bağımsız tekrar](../artifacts/ec13/20261210-general-purpose-v4/uart/pdr-reproduction/receipt.json) · [Upstream SBY logu](../artifacts/ec13/20261210-general-purpose-v4/uart/upstream-sby.log)

Kontrol tasarımında instance yolları, tanım, kaynak aralığı ve parametre yapıları native elaborasyondaki iki alt örneğe bağlandı. Shared iki örneği, instance-specific yalnız hedeflenen örneği değiştirdi. İkinci örneğin korunduğu ve yanlış shared kapsamının reddedildiği doğrulandı. Kasıtlı signed→unsigned hatasında EQY FAIL verdi. Bölümlenmiş izin özgün kaynak replay'i için eksik girdisi UNKNOWN kaldı. Bağımsız tam giriş SAT tanığı `data_i=128`, `rhs_i=180`, `select_i=0` ile özgün RTL replay PASS aldı ve `negative_o` çıktısındaki farkı gösterdi. [Instance etki kaydı](../artifacts/ec13/20261210-general-purpose-v4/multifile/system-v6/change-impact.json) · [Native FAIL ve özgün replay](../artifacts/ec13/20261210-general-purpose-v4/multifile/system-v6/negative-replay.json)

Yanlış top, eksik kaynak, eksik include, tanımsız zorunlu makro, uygulanmayan parametre, eski kaynak SHA, eksik export header'ı ve değiştirilmiş parametre manifesti 8/8 doğru nedenle reddedildi. Ayrı kontrollerde yanlış mapped artefakt SHA'sı ve adayın 16 bit yerine 17 bit çıkış sunması da reddedildi. [Import ve export negatifleri](../artifacts/ec13/20261210-general-purpose-v4/negative-imports-v2.json) · [Artefakt bağı negatifi](../artifacts/ec13/20261210-general-purpose-v4/negative-binding/results.json) · [Bit genişliği negatifi](../artifacts/ec13/20261210-general-purpose-v4/negative-width/results.json)

## Teknoloji ölçümü

Her satır kendi sabit profiline aittir. Nangate45 typical 1,10 V ve 25 °C, 10 ns, Yosys/ABC eşleme ve OpenSTA kullanıldı. UART gerçek root clock, kontrol tasarımı sanal I/O clock kullanır. Mapped veriler ideal saat altında ve parazitikler olmadan ölçüldü. Placement/CTS, post-route, güç ve fiziksel sign-off NOT_RUN.

| Tasarım / varyant | Generic hücre | Mapped hücre | Alan (µm²) | Veri varışı (ns) | Worst setup / hold slack (ns) |
| --- | ---: | ---: | ---: | ---: | ---: |
| PicoRV32 referans | 9.582 | 10.098 | 17.089,170 tanısal | — | — |
| PicoRV32 c01 | 9.576 | 10.139 | 17.094,490 tanısal | — | — |
| UART referans | 172 | 222 | 358,834 | 1,097230 | +8,822891 / +0,011463 |
| `compare_array` referans | 23 | 22 | 34,580 | 0,397575 | +9,352425 / 0,000000 |
| `compare_array` shared | 23 | 23 | 35,378 | 0,397575 | +9,352425 / +0,040832 |
| `compare_array` instance-specific | 23 | 23 | 35,378 | 0,397575 | +9,352425 / +0,040832 |
| `compare_lane` referans ve c01 | 15 / 15 | 12 / 12 | 19,418 / 19,418 | 0,334096 / 0,334096 | +9,415904 / 0,000000, iki ölçüm |

UART kritik setup yolu `_397_/Q → _421_/D`, hücre-ağ veri yolu aralığı 1,001067 ns. Kontrolün sistem kritik setup yolu `select_i → data_o[0]`, aralığı 0,197575 ns. UART'ta 41, üç sistem varyantının her birinde 20 kısıtlı uç raporlandı. Altı SHA bağlı STA koşusunun tamamında setup ve hold WNS/TNS 0 ns, `check_setup` PASS ve `-unconstrained` raporunda kısıtsız uç 0. Kritik yolun RTL ifade düzeyinde kaynak izi UNRESOLVED. [Native STA kapsamı, yollar ve komutlar](../artifacts/ec13/20261210-general-purpose-v4/timing-audit-v3.json)

Sistem adayları alanı 0,798 µm² (%2,31) artırdı ve veri varışını değiştirmedi. Alan minimizasyonunda kontrol referansı seçildi. UART'ta katalog adayı bulunmadı. PicoRV32'nin iki diagnostic alanı fiziksel kabul ve aday seçimi için kullanılmadı. CV32E40P'nin geçmişte kabul edilen blok proof'ları ile EC-12'nin kapsamlı fiziksel ölçümleri, burada denenmiş yeni tasarımların destek sınırlarını karşılaştırmak için kullanılır. Farklı IP'lerin alanları ve gecikmeleri doğrudan kazanç karşılaştırmasına alınmaz. [Makine okunabilir karşılaştırma](../artifacts/ec13/20261210-general-purpose-v4/comparison.json) · [EC-12 geçmişi](EC12_POST_ROUTE_PHYSICAL_PPA.md)

## Motor, API ve export

- Slang üst port denetimi, native HKL'nin eksik signedness bilgisini kaynak SHA'sına bağlı AST'den alır ve enum/type alias taban tiplerini çözer. Generate dizilerinde indeks, Slang `GenerateBlockArray` ile native hiyerarşi arasında tam örnek yoluna bağlanır. Lint içermeyen import ve reimport akışlarında istenen her Slang parametresinin gerçekten uygulandığı denetlenir.
- Açık senkron `declared_or_unconstrained` ve `abc_pdr` seçenekleri mevcut SBY akışındadır. PDR kabulü native ispat satırı, tamamlanmış SBY durumu ve exit kodu ister. Varsayılan sıralı sözleşme ile bellek, asenkron ve çok saatli proof sınırları geçerlidir.
- `project_export` dosya sırasını, kaynak ve bağımlılıkları, parametreleri, include ve define bilgilerini göreli manifest ve SHA listesi ile ayrı klasöre yazar. Mevcut hedefe yazmayı reddeder. Orijinal kontrol export'u `WIDTH=8` üst override'ı ve header'ı ile yeniden doğrulandı. Materialized instance varyantları belirli `WIDTH=8` elaborasyonundan üretilir. Slang'ın tekrar okuyamadığı instance/modül adları port ve bağlantılara dokunulmadan tutarlı biçimde adlandırıldı ve eşleme kaydedildi. PicoRV32 ve UART export paketlerine lisans kopyası eklendi. [Özgün kontrol projesi readback](../artifacts/ec13/20261210-general-purpose-v4/multifile/original-export-receipt.json) · [Bağımsız reimport/sentez](../artifacts/ec13/20261210-general-purpose-v4/final-reimport/results.json)
- Mevcut kimlik doğrulamalı loopback HTTP kuyruğunda PicoRV32 ve UART için `inspect`, kontrol için `evaluate` native PASS verdi. Kimlik doğrulamasız istek 401, profilde izinli olmayan işlem 400 döndü. HTTP instance optimizasyon job'ı EC-17'ye açık bırakıldı. [HTTP kanıtı](../artifacts/ec13/20261210-general-purpose-v4/api-acceptance.json)

## Kaynak, regresyon ve bakım kayıtları

Başlangıçta 12 mantıksal CPU, 9,2 GiB kullanılabilir RAM ve 9,60 GiB disk alanı ölçüldü. Kullanılan başlıca araçlar Ubuntu 24.04.4 LTS, Python 3.12.3, pytest 8.4.2, Yosys 0.70+219, Slang 12.0.0, Verilator 5.053 geliştirme sürümü, EQY 0.70, SBY 0.70, Bitwuzla 0.9.1, OpenSTA 3.1.0 ve Icarus Verilog 14.0 geliştirme sürümü. Çocuk ölçümlerinin CPU/RSS ve yürütme süreleri komut kayıtlarına dayanır. [Sürüm logu](../artifacts/ec13/20261210-general-purpose-v4/tools.log) · [Kaynak kullanımı](../artifacts/ec13/20261210-general-purpose-v4/resource-usage.json)

Dokuz eski EC-13 ara çıktısı kayıpsız arşivlendi. Her dosyanın açılmış SHA-256 değeri orijinalle eşleştirildi. Arşiv ve makbuz blokları hesaba katıldığında proje artefaktlarından 45.342.720 bayt (43,24 MiB) geri kazanıldı. Eşzamanlı regresyonun yazdığı yeni veri serbest alan sayacına ayrıca yansıdı. Denetim kapanışında 3,79 GiB boş alan vardı. [İşlem ve geri yükleme kayıtları](../artifacts/ec13/20261210-general-purpose-v4/storage-maintenance.json)

Son çalışma ağacıyla `run_checks.sh` 17 dk 36 sn içinde exit 0 ve `PASS_WITH_WARNINGS` verdi. Python 837/837, JavaScript 15/15, Chromium 22 rota, yedi aynı teknoloji çifti, 14 mapped/binding, yedi özgün negatif replay ve 341 CV32E40P upstream dosyası doğrulandı. 8.150 tarihsel kaydın aynı altısında metadata ERROR görüldü. EC-13 bütünlük denetimi 533 yeni upstream dosyası, altı kaynak export'u, dokuz arşiv ve SQLite kayıtlarını doğruladı. [Tam koşu](../artifacts/ec13/final-checks.log) · [Regresyon denetimi](../artifacts/ec13/20261210-general-purpose-v4/regression-audit.json) · [Bütünlük denetimi](../artifacts/ec13/20261210-general-purpose-v4/artifact-integrity-audit.json)

```bash
source scripts/environment.sh
export PYTHONPATH="$PWD"
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
"$RTL_ENGINE_PYTHON" scripts/audit_ec13.py artifacts/ec13/20261210-general-purpose-v4 negatives --negative-output new-negative-run
"$RTL_ENGINE_PYTHON" scripts/audit_ec13.py artifacts/ec13/20261210-general-purpose-v4 timing --timing-output new-timing-run
"$RTL_ENGINE_PYTHON" scripts/run_ec13.py artifacts/ec13/20261210-general-purpose-v4 --uart-pdr-output /tmp/ec13-uart-pdr
```

Pilot komutları ve girdileri `scripts/run_ec13.py`, `scripts/run_ec13_pico_diagnostic.py`, `scripts/run_ec13_instances.py` ve `scripts/run_ec13_ibex.py` içindedir. Native `.command.json`, `.ys`, `.sby`, `.eqy`, `.tcl` ve loglar kabul kayıtlarının bağladığı ayrı koşu dizinlerindedir. [Kabul kaydı](../artifacts/ec13/20261210-general-purpose-v4/acceptance.json) · [Formel kanıtlar](../artifacts/ec13/20261210-general-purpose-v4/formal-evidence.json) · [Regresyon denetimi](../artifacts/ec13/20261210-general-purpose-v4/regression-audit.json) · [Chromium ve 4 ekran görüntüsü](../artifacts/ec13/browser-final/) · [Disk bakımı](../artifacts/ec13/20261210-general-purpose-v4/storage-maintenance.json) · [SHA ve SQLite denetimi](../artifacts/ec13/20261210-general-purpose-v4/artifact-integrity-audit.json)

## Açık yükümlülükler

CV32E40P tam RTL→mapped, 82 bit feedback, CG-C, tam kritik yol→ifade kaynak izi, HTTP instance job ve fiziksel sign-off açık. Bilinen altı tarihsel metadata uyuşmazlığı ERROR. EC-12 Chromium BLOCKED kaydı kendi koşusuna ait. EC-13'te ayrı Chromium kabulü PASS. PicoRV32'nin bellek ve tanımsız çıkış modeli ile Ibex çekirdek bağımlılıkları ve ALU lint kabulü yeni açık kalemlerdir. EC-14 başlatılmadı. Araştırma algoritması seçilmedi.
