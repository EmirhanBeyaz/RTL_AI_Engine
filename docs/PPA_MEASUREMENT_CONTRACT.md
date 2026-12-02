# Teknoloji eşlenmiş ölçüm sözleşmesi

Karar: 27 Ekim 2026, kullanıcının “Technology-aware PPA evaluation” talimatı. Bu sürüm **standart hücre alanı ve post-synthesis STA** ölçer. Güç, fiziksel çip alanı, yerleşim/yönlendirme, çıkarılmış parazitikler ve sign-off sonucu yoktur. Sekiz haftalık kapsam ve seçilmemiş özgün algoritma hedefi korunur.

## 1. Mevcut backend'e eklenen aşama

Manifestte isteğe bağlı `measurement` alanı kullanılır. Alan yoksa mevcut generic kombinasyonel değerlendirme veya sıralı proof akışı korunur. Alan v1/v2 kaynak manifestleriyle birlikte çalışır. İlk ölçüm sürümü v5'ti; post-map kapısını zorunlu kılan güncel ölçümlü sonuç şeması **v6**, backend bağlamı v2, iç post-map sözleşmesi v1'dir. Geçmiş v5 sonuçları yeniden yazılmaz ve post-map PASS almış gibi gösterilmez.

`EDARunner` içindeki teknoloji adaptörü `technology_config.py` ile girdileri doğrular, `technology_measurement.py` ile Yosys/ABC ve OpenSTA çalıştırır. `postmap_verification.py`, gerçekten ölçülecek mapped Verilog'u kendi RTL snapshot'ıyla doğrular. `measurement_policy.py`, kombinasyonel ve senkron sıralı akışların ortak kabul/seçim kuralıdır. Ayrı deney yöneticisi veya veri tabanı kurulmadı. `run_ppa_checks.sh` dört mevcut motor çağrısını ve CV32E40P kaynak doğrulamasını toplar.

Desteklenen ilk kapsam: kombinasyonel bloklar ve F4-A sözleşmeli tek yükselen kenarlı, senkron resetli bloklar. Asenkron reset, türetilmiş/gated/multiple clock ve clock-tree ölçümü bu sürümde desteklenmez. F4-B proof desteği bu ölçüm sınırını genişletmez. Gerçek IP ölçüm örneği izole CV32E40P popcount bloğudur; tam çekirdek/OBI/cluster PPA'sı değildir.

## 2. Teknoloji ve değişmez girdiler

[Teknoloji profili](../configs/technology/nangate45_typical.json), Liberty yolu, SHA-256, sürüm, kaynak commit'i, PVT ve alan birimini içerir. İlk profil Nangate45 revision 1.0, typical: nominal process 1.0, **1.1 V / 25 °C**. Liberty birimleri 1 ns ve 1 fF'dir. Alanın µm² olduğu, aynı kaynak sürümündeki LEF `AND2_X1` boyutları ile kontrol edildi: `0.76 × 1.4 = 1.064 µm²`. Kaynak dosyalarındaki lisans bildirimleri korunur.

Liberty SHA-256:

```text
8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1
```

Her deney `inputs/measurement/` altında Liberty, SDC, teknoloji profili, çözümlenmiş sözleşme ve ABC yük/sürücü ayarlarını saklar. Kaynak ve kopya karmaları işlem öncesi/sonrası denetlenir. Değişim ölçümü geçersiz kılar. RTL kaynakları ayrı snapshot'tadır; upstream dosyalarına yazılmaz. Teknoloji yolu konfigürasyondadır, motor içinde Nangate veya çekirdek adı sabitlenmez. İlk Liberty okuyucusu genel Liberty standardının tamamını desteklemez; 1 ns/1 fF ve açık hücre alan/pin modelleri ister.

## 3. Eşleme ve alan

Her referans/kanıtlanmış aday için aynı okuma/parametre/flatten ve eşleme tarifi uygulanır:

```yosys
read_liberty -lib inputs/measurement/library.lib
# Manifestin kaynak/ön yüz/parametre komutları burada uygulanır.
hierarchy -check -top TOP
proc
flatten -noscopeinfo
synth -top TOP -noabc
dfflibmap -liberty inputs/measurement/library.lib
abc -liberty inputs/measurement/library.lib -constr inputs/measurement/abc.constr -D 10000
clean
check -assert
stat -json -liberty inputs/measurement/library.lib
write_json NETLIST_JSON
write_verilog -noattr NETLIST_VERILOG
```

Gerçek komut, göreli yollar ve `tee` ile istatistik kaydı her trial'ın `technology/mapping.ys` dosyasındadır. ABC sürücüsü `BUF_X1`, yükü 5 fF, hedefi 10000 ps'dir. `dfflibmap` FF'leri, ABC kombinasyonel mantığı eşler. Generic sentez sonucu bu sonuçtan ayrı tutulur.

`standard_cell_area_um2 = Σ hücre_adedi[tür] × Liberty_alanı[tür]`. JSON netlist hücre sayısı/türleri, Yosys `stat -liberty` sayıları ve alan toplamı uyuşmalıdır. Eksik model/pin, eşlenmemiş iç hücre, çözümlenmemiş bağlantı veya kalan process/bellek geçerli sonuç vermez. Hücresiz tasarımda Yosys alanı yazmayabilir; yalnız gerçekten sıfır hücre varsa alan sıfırdır. Bu, zamanlama yolu bulunmayan tasarımın başarılı olduğu anlamına gelmez.

Alan, eşlenmiş standart hücrelerin toplamıdır. Die/core alanı, doluluk, yerleşim boşluğu, clock tree, routing veya sonradan eklenen buffer maliyeti içermez. Kaynak RTL alternatifinin referansa proof'u ile her RTL'nin kendi mapped netlistine proof'u ayrı kapılardır; yeni post-map akışı aşağıda tanımlıdır.

### Zorunlu RTL → mapped netlist kapısı

Mapping sonrasında `netlist.v` tekrar Yosys ile okunur. Bu dosyanın hücre türü/adedi, alan toplamı ve portları mapping JSON/istatistikleriyle uyuşmalıdır. Böylece STA'nın okuduğu Verilog ile alan kaydı bağlanır. Kaynak, Liberty, mapping çıktıları, modeller ve proof girdileri SHA-256 ile işlem öncesi/sonrası ve ölçüm sonunda denetlenir; ilk mapping karması sonraki proof karmasıyla değiştirilmez.

Aynı sabit Liberty'den `read_liberty -ignore_miss_func` ile işlevsel Verilog/JSON modelleri üretilir. Seçenek yalnız kullanılmayan eksik fonksiyonlu hücrelerin import edilmemesine izin verir. **Kullanılan her hücre** için model/pin/genişlik gerekir; blackbox/whitebox, eksik model ve tri-state desteklenmez. Latch/türetilmiş saat/bellek kapsamı genişlemez. Clock-gate modelinin importta atlanması o hücreyi kullanma izni değildir.

Kombinasyonel akışta bütün çıkışlar aynı anda, stateless SBY/Bitwuzla `mode prove, depth 1` ile karşılaştırılır. PASS için base case ve induction kanıtı gerekir; state olmadığı için bu bütün ikili girişler üzerinde anlık eşitliktir, bir çevrimlik sıralı test iddiası değildir. Senkron akışta mevcut F4-A saat/reset/başlangıç/çevre sözleşmesi, reset-sonrası cover ve base case+induction kullanılır; post-map karşılaştırması bütün çıkışları kapsar. Başlangıç DUT state'i keyfî kalır ve yeni reset/çevre varsayımı eklenmez.

FAIL yalnız erişilebilir base-case VCD ve **özgün RTL snapshot'ı ↔ gerçek mapped Verilog + Liberty modeli** replay farkıyla korunur. Kombinasyonelde Yosys eval, senkron durumda Icarus/vvp kullanılır. Eksik/bilinmeyen giriş tamamlanmaz, iç state zorlanmaz; induction-only başarısızlık FAIL değildir. Üst seviye sabit X/Z çıkışı UNKNOWN, eksik/kapsam dışı model ERROR, gerçek süre aşımı TIMEOUT olur. Yosys'in ikili formal semantiği esas alınır; IEEE dört değerli/timing simülasyon eşitliği veya analog hücre karakterizasyonu iddia edilmez.

Referans baseline dahil, post-map PASS ve artifact binding PASS olmadan STA/ana PPA metrikleri üretilmez. Kaynak adayı RTL eşdeğerliği PASS olsa bile bozulmuş map FAIL olabilir; bu iki alan ayrı kaydedilir. Hatalı sonuçtaki `area` kısmi tanı verisi olabilir; geçerli ölçüm kararı `status`, `postmap_verification`, `artifact_binding`, `inputs_unchanged` ve ana `metrics` alanlarına bağlıdır.

Bu, mapping'den ayrı bir doğrulama aşamasıdır; tamamen bağımsız araç çeşitliliği/qualification değildir. Yosys ön yüzü ve Liberty importer'ı ortak güven sınırıdır. [Gerçek olumlu/olumsuz deneyler ve süreler](POSTMAP_VALIDATION.md). Çekirdek clock-gating/reset genişlemesi [ayrı taslak sözleşmedir](CORE_INTEGRATION_PROOF_CONTRACT.md); uygulanmış sayılmaz.

## 4. STA ve metrik tanımları

OpenSTA `sta -no_init -exit .../sta.tcl` ile aynı Liberty ve eşlenmiş netlisti okur. Parazitik dosyası veya wire-load modeli uygulanmaz; ideal sıfır gecikmeli saat ve bağlantılarla post-synthesis analiz yapılır. `report_units`, `check_setup -verbose`, ayrıntılı setup/hold yolları ve worst slack ham logda saklanır.

| Alan | Kesin anlamı |
|---|---|
| `delay_ns` | Raporlanan setup yollarının **en büyük data arrival** değeri; SDC giriş gecikmesini içerir. Saf hücre gecikmesi değildir. |
| `critical_path_delay_ns` | En kötü setup slack'li yolun ilk/son data noktaları arasındaki arrival farkı. |
| `critical_path` | En kötü setup slack'li yolun startpoint/endpoint, arrival, slack ve data span kaydı. Tam hücre yolu ham STA logundadır. |
| `worst_slack_ns` | En düşük setup slack; pozitif değer korunur. |
| `wns_ns` | `min(0, worst_slack_ns)`; setup WNS. |
| `hold_worst_slack_ns` | En düşük hold slack; ayrı fizibilite koşulu. |
| `setup_path_count` / `hold_path_count` | Her path group/endpoint için bir en kötü max/min yol. Bütün olası mantık yollarının toplamı değildir. |
| `constrained_endpoint_count` | Raporlanan setup yollarındaki farklı endpoint sayısı. |

Tam bir tek saat; adı, periyodu ve sanal/gerçek kaynak portu sözleşmeyle aynı olmalıdır. `check_setup` başarısızsa, kısıtsız endpoint/model hatası varsa, setup/hold yolu bulunamazsa veya rapor sınırına ulaşılırsa geçerli gecikme üretilmez. Hata kodu, Tcl hatası ve tamamlanma işareti birlikte denetlenir. `ERROR/TIMEOUT` ve ölçüm `SKIPPED` başarı değildir. Timing violation ise analiz hatasından ayrıdır: ölçüm `PASS`, fakat `feasible=false` olabilir.

İlk SDC alt kümesi açık `create_clock`, input/output delay, input transition, load, clock uncertainty/transition komutlarıdır. Tcl script, false path, multicycle ve diğer istisnalar reddedilir. Çok saat veya geniş istisna desteği varmış gibi değerlendirme yapılmaz.

Gerçek paketli IP'lerde lint için isteğe bağlı, sürümlü `lint_policy` kullanılabilir. İlk politika yalnız kaynak dosyası/SHA/sayı sınırı/gerekçesi sabit UNUSEDPARAM tanılarını kabul eder; bütün ham uyarılar tutulur ve `PASS_WITH_WARNINGS` temiz lint sayılmaz. Mantık tanılarını veya formal koşullarını gevşetmez. Politika ölçüm bağlamına dahildir. [Çözücü pilotu](CV32E40P_DECODER_PILOT.md) bunun gerçek örneğidir.

## 5. İlk deney profilinin varsayımları

[Kombinasyonel SDC](../configs/constraints/combinational_10ns.sdc) sanal `virtual_io`, [sayaç SDC](../configs/constraints/counter_10ns.sdc) gerçek `clk_i/core_clk` kullanır:

- Periyot 10 ns; input/output max delay 0.2 ns, min delay 0 ns.
- Giriş slew 0.05 ns, çıkış yükü 5 fF; sayaç clock slew 0.05 ns.
- Setup uncertainty 0.05 ns, hold uncertainty **0 ns**; ideal clock, skew yok.
- Sayaç senkron reseti `rst_ni`, enable gibi sıradan zamanlanan giriştir; reset false-path yapılmaz. Proof başlangıç reset sözleşmesi ayrıca kaydedilir.

Bunlar altyapı deneyinin açık başlangıç varsayımlarıdır; kullanıcı tarafından verilmiş üretim çipi şartnamesi değildir. Farklı gerçek donanım hedefinde SDC ve amaç yeniden tanımlanır. İlk geliştirme profilindeki 0.05 ns hold uncertainty küçük negatif slack üretmişti; o sonuç dışlanmadan korundu. Mevcut ideal-saat profilinin 0 ns hold uncertainty kararı yeni SDC karmasıyla yeni koşul olarak kaydedildi. Eski ihlal çözülmüş fiziksel tasarım gibi sunulmaz; [teknik sonuç raporuna](PPA_VALIDATION.md) bakınız.

## 6. Kabul, karşılaştırma ve referansı koruma

İlk amaç, açık sınırlarla standart hücre alanını azaltmaktır:

```text
min standard_cell_area_um2
delay_ns <= 5.0
worst_slack_ns >= 0.0
hold_worst_slack_ns >= 0.0
```

Bu alanlar manifestte zorunlu ve değiştirilebilirdir. Şu anda genel amaç DSL'i veya arama algoritması yoktur. `static_candidate_list` strateji kimliği, önceden verilmiş adayların deterministik değerlendirmesini belirtir; özgün yöntem değildir.

Aday yalnız analiz ve **gerçek kaynak-RTL formal PASS** sonrasında mapping'e alınır. FAIL/UNKNOWN/TIMEOUT/ERROR adayı ölçüm ve seçim dışında kalır. Referans başlangıç baseline'ıdır; kendine karşı kaynak-RTL proof gerektirmez, fakat **kendi mapped netlistine post-map PASS gerektirir**. Aday için de post-map/binding PASS, geçerli alan+STA, aynı ölçüm bağlamı, bütün fizibilite koşulları ve mevcut seçilenden kesin küçük alan gerekir. Eşitlikte referans/mevcut seçenek korunur. Uygun iyileşme yoksa referans kalır; referansın kendisi sınır dışındaysa bu `best.feasible=false` ile açık kalır, başarılı optimizasyon denmez.

Deneyin `status=PASS` olması, beklenen pozitif/negatif kontrollerin ve gerekli ölçümlerin tamamlandığı anlamındadır. **`optimization_success` ayrı alandır.** Geçerli fakat kötü/sınır dışı aday test akışını başarısız yapmaz ve referansı değiştirmez. Negatif kontrolün beklenen FAIL'i optimizasyon başarısı değildir.

Alan/arrival yüzde değişimi `100 × (aday − referans) / referans` olarak ayrı raporlanır. Negatif alan değişimi azalma demektir. Sıfır baseline'da yüzde tanımsızdır ve `null` bırakılır.

Karşılaştırma anahtarı kaynak kümesi, top/parametre/ön yüz, proof sözleşmesi, araç sürümleri, Liberty/PVT/kaynak sürümü, SDC karması, clock, ABC tarifi, amaç, adaptör, post-map sözleşmesi/uygulama karması ve STA binary karmasını kapsar. Farklı koşul `compare` tarafından reddedilir. Generic ve teknoloji sonuçları aynı metrik sayılmaz. v5/v6 bağlamları aynı kabul edilmez. Adaylar arası geçerlilik denetimi de ortak ölçüm bağlamını gerektirir.

## 7. Kayıt, maliyet ve genişleme

SQLite'ın mevcut deney/trial JSON alanlarında güncel şema v6 saklanır; tabloları çoğaltan ikinci depo yoktur. Kaynak/aday kimliği, iki proof kapsamı, alan/arrival/slack/hücre türleri, teknoloji/SDC, strateji, konfigürasyon, araçlar ve log yolları kaydedilir. Ölçümlü koşularda tüm motor komutları wall time, GNU time user/system CPU ve max RSS kaydı alır; bitmeyen kaynak izlemesi `UNAVAILABLE` ve gerekçeyle yazılır. Tepe RAM fazlar arasında toplanmaz; wall/CPU süreleri veya bu tek koşular enerji tüketimi değildir. Başarısız/atlanan aşamalar korunur.

`artifacts/experiments/runs/<id>/trials/<name>/technology/`: `mapping.ys`, `mapping.log`, `stat.json`, `netlist.json/.v`, `sta.tcl`, `sta.log`, `paths.tsv`, `timing.tsv`, faz `results.json`, komut ve kaynak tüketimi dosyaları. Deney düzeyinde `REPORT.md`, `results.json`, `best_source_set.json` ve SQLite indeksi vardır.

`technology/postmap/`: yeniden okunmuş netlist/istatistik, Liberty-derived `models.json/.v`, `gold.v/gate.v`, hazırlama script/logları, miter/SBY konfigürasyonu, `proof.log` veya `prove.log`, native SBY workdir/status/VCD, varsa replay/karşı örnek ve `results.json`. Sabit dosyalarla birlikte kaynak-kütüphane-netlist-model/proof hash bağı kayıtlıdır.

İleride OpenROAD/başka teknoloji için adaptör, farklı measurement level ve yeni şema/bağlam kimliği eklenebilir. Yerleşimli veya parazitikli sonuçlar bu post-synthesis ölçümle eşit koşul sayılmaz. HKL bu kanıtları ileride tüketebilir; bu görevde HKL/RAG/LLM/optimizasyon algoritması uygulanmadı. Araştırma karşılaştırmaları [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) koşullarına tabidir.

Birincil kaynaklar: [OpenSTA kaynak kodu ve kullanım belgeleri](https://github.com/parallaxsw/OpenSTA), [OpenROAD STA belgeleri](https://openroad.readthedocs.io/en/latest/main/src/sta/README.html), [sabit ORFS Nangate45 kaynakları](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/64939f3717ad7c694199ba04cb98924b98022868/flow/platforms/nangate45). Yerel sürüm/karmalar [kurulum kaydındadır](../artifacts/environment/opensta_installation.json).
