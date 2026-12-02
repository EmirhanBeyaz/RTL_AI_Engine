# Gerçek Nangate45 alan ve STA sonuçları

Bu belge 171 testlik ilk teknoloji ölçümü/v5 tesliminin tarihsel raporudur. Güncel v6 post-map kanıtları [POSTMAP_VALIDATION](POSTMAP_VALIDATION.md), son toplam sonuç [validation_results](validation_results.md) içindedir. Aşağıdaki eski koşular sonradan post-map PASS almış sayılmaz.

27 Ekim 2026. Mevcut motor teknoloji ölçümüyle genişletildi. **151 mevcut + 20 yeni = 171 test geçti; 0 hata, 0 atlama.** Dört alan/STA deneyi tamamlandı. Toplu kontrol, önceki CV32E40P çekirdek lint'inin 236 uyarısı nedeniyle `PASS_WITH_WARNINGS`; teknoloji alt akışı `PASS` durumundadır.

[Tam kontrol özeti](../artifacts/validation/20261027T140242Z_3/summary.json), [pytest logu](../artifacts/validation/20261027T140242Z_3/pytest.log), [JUnit](../artifacts/validation/20261027T140242Z_3/pytest.xml), [teknoloji toplu raporu](../artifacts/ppa/20261027T140348Z_115dd523/REPORT.md), [ham toplu JSON](../artifacts/ppa/20261027T140348Z_115dd523/results.json).

## 1. Araç ve koşullar

| Bileşen | Gerçek sürüm |
|---|---|
| İşletim sistemi / Python / pytest | Ubuntu 24.04.4 x86-64 / 3.12.3 / 8.4.2 |
| OSS CAD Suite | 2026-10-25 |
| Yosys | 0.70+219, git `5053d0e26` |
| ABC | UC Berkeley ABC 1.01, Oct 24 2026 derlemesi |
| Verilator | 5.053 devel, `v5.052-586-g1838b6ed0` |
| EQY / SBY | v0.70-1-gfb8b211 / v0.70-9-g79fc9ed |
| Bitwuzla / Icarus-vvp | 0.9.1 / 14.0 devel `s20260301-670-g2b8d42dc0` |
| OpenSTA | 3.1.0, commit `4af3c13079e2247b7d604eef9735e039ba5ca0ef` |
| Teknoloji | Nangate45 revision 1.0 typical, nominal process 1.0, 1.1 V / 25 °C |

[Gerçek araç kayıtları](../artifacts/experiments/runs/20261027T140349Z_0f081d98/tool_versions.json), [ek kurulum/karmalar](../artifacts/environment/opensta_installation.json), [kurulum tarifi](TECHNOLOGY_TOOLCHAIN.md). OpenSTA ve derleme bağımlılıkları yalnız `.tools/` altına kuruldu; sistem paket kurulumu veya profil değişikliği yapılmadı.

Liberty SHA-256: `8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`. ORFS kaynak commit'i `64939f3717ad7c694199ba04cb98924b98022868`. Liberty, SDC, ABC sürücü/yük, kaynaklar ve konfigürasyon her deneyde snapshot olarak saklandı. Tüm referans/aday ölçümleri aynı profil ve tarifle yapıldı.

İlk profil: 10 ns saat, max input/output delay 0.2 ns, min 0 ns, input slew 0.05 ns, output load 5 fF, setup uncertainty 0.05 ns, hold uncertainty 0 ns. Kombinasyonel blokta sanal saat; sayaçta gerçek `clk_i`, senkron reset sıradan zamanlanan giriş. Amaç: **en küçük standart hücre alanı**, arrival ≤5 ns, setup/hold slack ≥0 ns. Bu değerler başlangıç deney koşullarıdır; kullanıcı üretim şartnamesi değildir. [Kesin metrik ve kapsam tanımları](PPA_MEASUREMENT_CONTRACT.md).

## 2. Alan ve zamanlama

Arrival sütunu `delay_ns` alanıdır: SDC giriş gecikmesi dahil raporlanan en büyük setup data arrival. Alan **µm² standart hücre toplamı**; fiziksel çip alanı değildir. Sekiz ölçümde de mapping/STA `PASS`, setup WNS **0 ns**, fizibilite true.

| Tasarım | Generic hücre | Teknoloji hücresi | Alan µm² | Arrival ns | Setup worst slack ns | Hold worst slack ns | Setup/hold yol sayısı |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALU referans | 106 | 79 | 86.450 | 0.615191 | 9.134809 | 0.047730 | 4 / 4 |
| ALU shared_arithmetic | 102 | 75 | 80.066 | 0.634165 | 9.115835 | 0.038947 | 4 / 4 |
| Mux referans | 8 | 9 | 15.694 | 0.334096 | 9.415904 | 0.055228 | 8 / 8 |
| Mux bitmask | 8 | 9 | 15.694 | 0.334096 | 9.415904 | 0.055228 | 8 / 8 |
| Senkron sayaç referans | NOT_RUN | 16 | 30.324 | 0.344221 | 9.575957 | 0.009314 | 8 / 8 |
| Sayaç complemented_state | NOT_RUN | 23 | 36.974 | 0.314022 | 9.603909 | 0.013359 | 8 / 8 |
| CV32E40P popcount referans | 141 | 134 | 157.206 | 1.071197 | 8.678803 | 0.032033 | 6 / 6 |
| Popcount operand_order_control | 141 | 134 | 157.206 | 1.071197 | 8.678803 | 0.032033 | 6 / 6 |

Yol sayısı her endpoint/path group için bir en kötü setup/hold yoldur; bütün olası yollar sayılmadı. Farklı setup endpoint sayıları sırasıyla 4, 8, 8, 6'dır. Sayaç referans/adayı gerçekten **4 adet DFF_X1** içerir. Mux eşlemesi `8 × MUX2_X1 + 1 × BUF_X1` oldu. Bütün hücre türleri/adetleri her trial'ın `stat.json` ve `results.json` dosyalarında kayıtlı; alan toplamı Liberty hücre alanları ile bağımsız toplanıp Yosys istatistiğiyle karşılaştırıldı.

| Deney | Aday alan değişimi | Aday arrival değişimi | Karar |
|---|---:|---:|---|
| ALU4 | −%7.3846 | +%3.0842 | Alan hedefi ve timing sınırları sağlandı; shared_arithmetic seçildi |
| Mux8 | %0 | %0 | Eşitlik; referans korundu |
| Senkron sayaç | +%21.9298 | −%8.7731 | Alan açısından kötü; referans korundu |
| Gerçek popcount | %0 | %0 | Eşitlik; referans korundu |

ALU sonucunda gecikme iyileşmesi iddia edilmez: alan azalırken arrival arttı. Sayaç hız/alan ödünleşmesi alan hedefine göre reddedildi. Mux ve popcount kontrolleri ölçüm fizibilitesini gösterir; bu iki örnekte optimizasyon başarısı yoktur. Bu hazır adaylar özgün arama algoritması veya SCI-E düzeyinde üstünlük kanıtı değildir.

## 3. Kritik yollar ve ham ölçüm kanıtları

En kötü slack'li data yolunun span'i, arrival'dan ayrı tutulur:

| Tasarım | Kritik data yolu | Span ns |
|---|---|---:|
| ALU referans / aday | `op[2] → y[3]` | 0.415191 / 0.434165 |
| Mux referans / aday | `sel → y[0]` | 0.134096 / 0.134096 |
| Sayaç referans / aday | `enable_i → _31_/D` / `enable_i → _41_/D` | 0.144221 / 0.114022 |
| Popcount referans / aday | `in_i[1] → result_o[4]` | 0.871197 / 0.871197 |

Tam hücre yolu, arrival/required time, setup/hold ilişkileri OpenSTA logundadır:

| Deney / kimlik | Bütün sonuçlar | Referans Yosys | Referans STA | Aday STA |
|---|---|---|---|---|
| ALU `20261027T140349Z_0f081d98` | [rapor](../artifacts/experiments/runs/20261027T140349Z_0f081d98/REPORT.md) | [mapping](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/reference/technology/mapping.log) | [STA](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/reference/technology/sta.log) | [STA](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/shared_arithmetic/technology/sta.log) |
| Mux `20261027T140352Z_291a6096` | [rapor](../artifacts/experiments/runs/20261027T140352Z_291a6096/REPORT.md) | [mapping](../artifacts/experiments/runs/20261027T140352Z_291a6096/trials/reference/technology/mapping.log) | [STA](../artifacts/experiments/runs/20261027T140352Z_291a6096/trials/reference/technology/sta.log) | [STA](../artifacts/experiments/runs/20261027T140352Z_291a6096/trials/bitmask/technology/sta.log) |
| Sayaç `20261027T140354Z_62c13301` | [rapor](../artifacts/experiments/runs/20261027T140354Z_62c13301/REPORT.md) | [mapping](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/reference/technology/mapping.log) | [STA](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/reference/technology/sta.log) | [STA](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/complemented_state/technology/sta.log) |
| Popcount `20261027T140357Z_5387027a` | [rapor](../artifacts/experiments/runs/20261027T140357Z_5387027a/REPORT.md) | [mapping](../artifacts/experiments/runs/20261027T140357Z_5387027a/trials/reference/technology/mapping.log) | [STA](../artifacts/experiments/runs/20261027T140357Z_5387027a/trials/reference/technology/sta.log) | [STA](../artifacts/experiments/runs/20261027T140357Z_5387027a/trials/operand_order_control/technology/sta.log) |

Her `technology/` dizininde komut kaydı, mapping scripti, `stat.json`, netlist, `sta.tcl`, `timing.tsv`, `paths.tsv` ve ölçüm JSON'u bulunur. Ölçümlü koşularda lint/proof dahil bütün motor komutlarının wall/CPU/max RSS kaydı vardır. Örnek: ALU referans mapping 0.19 s user + 0.13 s system CPU / 26192 KiB max RSS; STA 0.14 + 0.01 s / 47668 KiB. Bunlar bu koşunun süreç ölçümleridir; genellenmiş maliyet veya donanım gücü değildir.

## 4. Gerçek formal sonuçlar ve ölçüm kapısı

| Deney | Eşdeğer aday | Hatalı aday | Hatalı aday RTL replay | Hatalı aday ölçümü |
|---|---|---|---|---|
| ALU4 | EQY PASS | EQY FAIL | PASS | SKIPPED |
| Mux8 | EQY PASS | EQY FAIL | PASS | SKIPPED |
| Sayaç | SBY base case + induction PASS | Ulaşılabilir base-case FAIL | PASS | SKIPPED |
| Popcount | EQY PASS | EQY FAIL | PASS | SKIPPED |

ALU gerçek çıktı sonları: `DONE (PASS, rc=0)` ve `DONE (FAIL, rc=2)`. [Pozitif log](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/shared_arithmetic/equivalence.log), [negatif log](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/shift_bug/equivalence.log). Negatif karar yalnız FAIL dosyasından verilmedi: [özgün RTL karşı örneği](../artifacts/experiments/runs/20261027T140349Z_0f081d98/trials/shift_bug/counterexample.json) `a=5, b=4, op=5`, referans `y=5`, aday `y=4` sonucunu doğruladı.

[Sayaç tümevarım logu](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/complemented_state/prove.log), [gerçek FAIL logu](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/incorrect_hold/prove.log), [base-case VCD](../artifacts/experiments/runs/20261027T140354Z_62c13301/trials/incorrect_hold/prove/engine_0/trace.vcd). Sıralı replay'de step 5'te `count_o=3/2` farkı özgün RTL'de tekrarlandı. Negatif adaylarda `technology/` dizini oluşturulmadığı da test edildi.

Gerçek popcount kaynağı sabit CV32E40P v1.8.3, commit `360d272898d81806be3377193870dbf83a3ea79f` içindendir. [Toplu kaynak denetimi](../artifacts/ppa/20261027T140348Z_115dd523/results.json) gerçek Git ve 341 dosyanın SHA değerlerini önce/sonra doğruladı. Upstream referanslar değiştirilmedi. Bu sonuç blok kapsamındadır; tam işlemci, ISA veya protokol ispatı değildir.

## 5. Regresyonlar ve çözülen problemler

[Yeni test kaynağı](../tests/test_technology_measurement.py) 20 test ekler. Gerçek araç çıktısıyla dört pozitif/negatif formal kapısı, dört desteklenmeyen hücre kontrolü, eksik Liberty/SDC, geçersiz/kısıtsız SDC, başarısız mapping, zamanlama yolu bulunmaması, uyumsuz ölçüm bağlamları, geçerli ama sınır dışı aday ve farklı SDC'li geçmiş karşılaştırma reddi doğrulandı. Aynı dört gerçek deney ALU'nun daha iyi, sayacın daha kötü ve iki eşit sonucu için seçim davranışını da denetler. Bilinen hata koşulunun beklendiği gibi reddedilmesi performans başarısı sayılmadı.

- **OpenSTA ilk prototipinde çıkış 139:** ikinci `find_timing_paths` aramasından sonra önceki path nesnelerinin kullanılması çökmeye yol açtı. Önce setup nesneleri tüketilip dosyaya yazılıyor, ardından hold araması yapılıyor. [Eski hata kaydı](../artifacts/ppa/development/20261027T134312Z/trials/reference/technology/results.json) korundu; dört gerçek STA regresyonu artık tamamlanıyor.
- **İlk hold profilinde negatif slack:** 0.05 ns hold uncertainty ile ALU referansı −0.002270 ns verdi; [eski ölçüm](../artifacts/experiments/runs/20261027T134610Z_6e54e7b5/trials/reference/technology/results.json) ve SDC snapshot'ı korundu. İlk ideal-clock deney profili açıkça 0 ns hold uncertainty ile tanımlandı; yeni ölçüm farklı koşul/karmadır. Önceki ihlal fiziksel olarak giderilmiş sayılmaz. Setup uncertainty 0.05 ns kaldı; iki tasarıma aynı koşul uygulandı. Gerçek hedef uncertainty'si gelince yeniden değerlendirme gerekir.
- **Sıfır hücreli tasarım:** Yosys `stat` alan anahtarını yazmıyordu; ilk test mapping aşamasında yanlış yerde durdu. Yalnız sıfır hücrede alan sıfır kabul ediliyor; gerçek OpenSTA ardından “No constrained … timing paths” ile ölçümü reddediyor. [İlk başarısız test kaydı](../artifacts/ppa/development/targeted_tests.xml) ve [düzeltilmiş hedefli kontrol](../artifacts/ppa/development/targeted_tests_2.xml) korundu.
- **Yerel derleme bağımlılıkları:** FlexLexer başlığı, Bison/m4 verileri, Tcl/Eigen/SWIG ve CUDD autotools timestamp sorunları yerel paket çıkarma/derleme ayarlarıyla çözüldü. [Kurulum logları](../artifacts/environment/opensta/) ve [sabit tarif](TECHNOLOGY_TOOLCHAIN.md).
- **Yanlış seçim riski:** generic hücre adedi ile teknoloji alanı ayrıldı; geçerli fakat büyük aday referansı değiştirmiyor. Formal FAIL ölçüme girmiyor. Amaç/SDC/PVT uyumsuz karşılaştırmalar reddediliyor. SQLite tabloları ve tarihsel ham kayıtlar korunuyor.

## 6. Değişiklikler ve kullanılan komutlar

| Dosyalar | Değişiklik |
|---|---|
| `rtl_engine/technology_config.py`, `technology_measurement.py`, `measurement_policy.py` | Yeni teknoloji/SDC sözleşmesi, alan/STA adaptörü, ortak bağlam/kabul/seçim |
| `configuration.py`, `sequential_contract.py` | İsteğe bağlı measurement; senkron/virtual-real clock kapsam denetimi |
| `eda_runner.py`, `execution.py` | Mevcut backend'e adaptör/probe ve gerçek kaynak tüketimi |
| `experiment_manager.py`, `sequential_runner.py`, `experiment_store.py` | Mevcut deneyde v5 kayıt, formal kapısı, alan seçimi ve uyumlu geçmiş karşılaştırması |
| `scripts/environment.sh`, `run_checks.sh`, `run_ppa_checks.py/.sh` | Yerel STA yolu ve tek komutla gerçek ölçüm/regresyon |
| `configs/*_ppa_validation.json`, `technology/`, `constraints/` | Dört deney, sabit Nangate45 profili ve açık iki SDC |
| `tests/test_technology_measurement.py` | 20 yeni gerçek araç/regresyon kontrolü |
| `AGENTS.md`, README ve ilgili kapsam/mimari/araştırma/kullanım/sonuç belgeleri | Yeni faz, gerçek kanıtlar, ölçüm tanımı ve kalan sınırlar |

Referans RTL ve `third_party/cv32e40p` içeriği değiştirilmedi. Yeni teknik sözleşme [PPA_MEASUREMENT_CONTRACT.md](PPA_MEASUREMENT_CONTRACT.md), kurulum tarifi [TECHNOLOGY_TOOLCHAIN.md](TECHNOLOGY_TOOLCHAIN.md).

Çalıştırılan ana kontrol komutları:

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_technology_measurement.py \
  --basetemp=artifacts/ppa/development/targeted_tests_2 \
  --junitxml=artifacts/ppa/development/targeted_tests_2.xml
bash scripts/run_ppa_checks.sh
bash scripts/run_checks.sh
```

Hedefli kontrol 20/20; son tam kontrol 171/171. Gerçek EDA çağrıları `yosys -Q -T -s .../mapping.ys`, `sta -no_init -exit .../sta.tcl`, `eqy -d ...`, `sby -d ...` olarak komut JSON'larında kayıtlıdır. Komutların cwd, executable, timeout, dönüş kodu ve süreleri saklanır. Kurulum derleme/indirme komutlarının sabit kaynakları ayrıca belgelendi.

## 7. Açık işler ve kabul sınırı

Bu teslim küçük kombinasyonel/senkron bloklarda teknoloji eşlenmiş ölçüm tabanını sağlar. Kalanlar: daha temsilî CV32E40P blok/instance ve çekirdek bağlamı, asenkron reset/clock-gating STA sözleşmesi, bağımsız post-map equivalence, çok köşe/teknoloji, gerçek donanım SDC hedefleri, fiziksel tasarım/parazitikler ve etkinlik tabanlı güç. Mapped alan veya bu STA sonucu sistem throughput/hızlanma sonucuna çevrilemez.

Tam çekirdek lint uyarıları, entegrasyon/ISA/protokol ve multicore kabul işleri açıktır. LLM bağlantısı, frontend, RAG veya özgün optimizasyon algoritması geliştirilmedi. SCI-E hedefi [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) altında sürer; özgün yöntem henüz seçilmedi.

Kullanıcı faz talimatının SHA-256 kaydı: `77b611ac9731250f496c732f43a897ead232b1b4b0bff06d0530d8b942db09a2`.
