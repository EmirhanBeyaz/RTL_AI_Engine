# Kaynak/native veri ve kontrol geçmişi — 27 Kasım 2026

Kaynak ve native modelin **reset, root-clock ve latch saydamlık kontrolü** ilişkileri bağımsız base+tümevarım PASS aldı. Gated-clock ve veri ilişkileri base24 PASS/induction60 s TIMEOUT; bütün Q ve fiziksel çıkışları da koruyan ortak deney base24 PASS/induction120 s TIMEOUT kaldı. **CG-C PARTIAL**; daha önceki bir bitlik çapraz-model state ispat kapsamı genişletilmedi.

Önemli bulgu: latch kapalıyken kullanılmayan D kolunun koşulsuz karşılaştırılması geçerli bir eşdeğerlik öncülü değildir. Gerçek native tanıkta yalnız bu D gözlemi farklıdır; aynı sonlu izde bütün fiziksel çıkışlar ve Q vektörü eşittir. Bu koşulu düzelten gözlem guard'ı RTL'yi, state'i veya mevcut fiziksel çıkış kabulünü değiştirmez.

[Gerçek deney](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/results.json), [ilk girdi/kanıt mühürü](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/first_binding.json), [kanıt denetimi](../artifacts/cross_model_history/development/20261127/core_2_audit.json).

## Motor ve gözlem sözleşmesi

[Generic iç modül](../rtl_engine/cross_model_history.py) önceki alignment kaydını ve ilk SHA bağlarını doğrular. Aynı bağlı kaynak/native modellerine her state hücresinin D/Q/CLK/ARST/EN bağlantıları için yalnız output alias'ları ekler. Tek tek bağlantılar mevcut alias'larla çözülür; farklı elaborasyonların bit ID'leri taşınmaz. Native helper init değerleri, hücreler, bağlantılar ve mevcut portlar korunur. Her iki JSON, gözlem portları çıkarıldıktan sonra eski modellerle aynıdır.

Kaynak envanteri 180 asenkron FF/2437 bit +bir latch/1 bit =181 hücre/2438 bittir. Native model yardımcı kayıtlarla 726 global FF/5240 bit içerir. Bunlar fiziksel alan, erişilebilir durum sayısı veya yeni optimizasyon kazancı değildir.

Kontroller aynı role ve aynı kaynak/native bağlantı vektörüne göre tekrarsız gruplandırılır; tüketicileri listelenir. Bu gruplar bağımsız state kesitleri değildir. Her ispat iki **tam model** üzerinde çalışır; kesilmiş Q girdisi, ortak başlangıç, iç enable/Q eşitliği assume'u veya forcing yoktur. Yeni `__cross_valid` yalnız harness geçmişidir.

Her seçilmiş gözlem için hem mevcut vektör eşitliği hem de reset sonrası karşılaştırma başlamış iki ardışık örnekte önceki vektör eşitliği assert edilir. Bağımsız projection'lar fiziksel çıkış kabulü içermez. Ortak `joint` ispatı 13 fiziksel çıkış/113 bit +tam Q/2438 bit karşılaştırmasını aynen korur; bunlara D/kontrol vektörü/2442 bit ve geçmişi eklenir. F4-B root0011, iki reset çevrimi, dış veri/reset faz kısıtları ve fairness listesi değişmez. CG-B'nin dış-port faz varsayımı iç busy/wake/clock_en'e taşınmaz.

## Kullanılmayan latch D kolu

Native sample-history kuralları bir önceki aşamada tek-model olarak ispatlandı. Bunlar kaynak/native iç D gözlemlerinin her fazda koşulsuz eşit olduğunu söylemez. [Ayrı, mühürlü teşhis](../artifacts/cross_model_history/development/20261127/unused_latch_085602_523122f1/result.json), bu fazla güçlü iddiayı aynı tam modeller üzerinde tekrar sınadı:

* Native base-case **FAIL**, adım10; source D=1/native D=0.
* İki EN gözlemi de1; bu latch'in aktif kutbu0 olduğundan ikisi de kapalıdır.
* Aynı izde reset sonrası bütün 13 fiziksel çıkış ve tam Q vektörü bilinen/eşit değerlere sahiptir.
* Bu, kullanılmayan iç gözlem farkıdır; işlevsel RTL çürütmesi veya özgün kaynak replay'i değildir.

[Ham FAIL logu](../artifacts/cross_model_history/development/20261127/unused_latch_085602_523122f1/proof/prove/engine_0/logfile_basecase.txt), [VCD](../artifacts/cross_model_history/development/20261127/unused_latch_085602_523122f1/proof/prove/engine_0/trace.vcd), [ilk tanık bağları](../artifacts/cross_model_history/development/20261127/unused_latch_085602_523122f1/first_binding.json).

Üretim iç akışında latch D için gözlem koşulu **source açık VEYA native açık** şeklindedir. Böylece enable gözlemleri farklıysa açık taraftaki bir fark da yakalanır. İki latch kapalıysa yalnız karşılaştırma vektörünün o D ucunda iki tarafta0 kullanılır; DUT/veri/state veya eksik VCD bitleri sıfırla doldurulmaz. Native/kaynak Q ve kontrol karşılaştırmaları maskelenmez. Önceki örnek karşılaştırmasında da önce guard uygulanmış vektör kullanılır. Mevcut [stateless state-boundary sözleşmesindeki](STATE_BOUNDARY_VALIDATION.md) kapalı-latch gözlem sınırıyla tutarlıdır.

İki latch kutbunda gerçek Yosys/SBY testleri kapalı D gözlem farkında PASS, açık D farkında FAIL ve yalnız bir taraf açık göründüğünde FAIL verir. FF D ilişkisi bu deneyde daha güçlü, koşulsuz mevcut/önceki D gözlemidir; yalnız örnekleme anına indirgenmiş bir FF veri teoremi olduğu iddia edilmez.

## Gerçek CV32E40P sonuçları

Bağımsız projection'lar depth24/60 s; joint depth24/120 s, ayrı cover ve negatif fazları 60 s bütçelidir. Bu ek faz bütçeleri toplam maliyettir; önceki tek ispat bütçesiyle hız veya yöntem üstünlüğü karşılaştırması yapılmaz.

| Yükümlülük | Gözlem kapsamı | Native sonuç | Duvar süresi |
|---|---|---|---|
| control_000 | ARST, 180 FF tüketicisi/1 bit | PASS; base24+induction | 21.607494 s |
| control_001 | Gated CLK, 177 FF tüketicisi/1 bit | base24 PASS, induction TIMEOUT | 60.001790 s |
| control_002 | Root CLK, 3 FF tüketicisi/1 bit | PASS; base24+induction | 22.105725 s |
| control_003 | Latch EN, root-clock saydamlık kontrolü/1 bit | PASS; base24+induction | 22.908046 s |
| data | 2438 D gözlem biti; latch D guard'lı | base24 PASS, induction TIMEOUT | 60.001797 s |
| joint | Eski fiziksel/Q assert'leri +D/kontrol/geçmiş | base24 PASS, induction TIMEOUT | 120.001712 s |
| Reset release/reassert cover | İki hedef/iki VCD | PASS | 21.703758 s |
| Reset gözlem inversion'ı | Yalnız ek ARST output'u bozuk | FAIL; bilinen native tanık | 14.642983 s |

`control_003` latch'in saydamlık kontrolüdür; latch'in D girişindeki iç clock-enable kararının veya core busy/wake geri beslemesinin kapandığı anlamına gelmez. Üç PASS kontrol biti state ispat bitleri gibi sayılmaz. Veri/gated-clock öncülleri henüz sınırsız kanıtlanmış değildir.

Ham loglar: [reset](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/obligations/control_000/proof/prove.log), [gated clock](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/obligations/control_001/proof/prove.log), [root clock](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/obligations/control_002/proof/prove.log), [latch EN](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/obligations/control_003/proof/prove.log), [veri](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/obligations/data/proof/prove.log), [joint base](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/joint/proof/prove/engine_0/logfile_basecase.txt), [joint induction](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/joint/proof/prove/engine_0/logfile_induction.txt).

Negatifte native DUT reset bağlantısı korunur; yalnız ek ARST gözlem portuna inverter konur. Auditor inverter kaldırılınca modelin original gözlenen JSON'la aynı olduğunu doğrular. [Native FAIL](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/negative/proof/prove.log) ve [VCD](../artifacts/cross_model_history/runs/20261127T085339Z_97c902da/negative/proof/prove/engine_0/trace.vcd) adım8/ready1/source0/native1 farkını verir. Tam genişlikli/bilinen/kesintisiz başlangıç vektörü ayrı okuyucuyla denetlenir; eksik veya X/Z bit doldurulmaz. `original_rtl_replay=NOT_RUN`, `functional_rtl_disproof=false` kalır. Cover'lar native reset erişimidir; özgün kaynak replay'i bugün tekrar yapılmış sayılmaz.

## Kayıtlar, testler ve sınırlar

Girdi/plan/tarif dönüşümden önce; üretilmiş source export'u, komut logu ve kullanılan Yosys executable SHA'ları dönüşümden sonra mühürlenir. İlk girdiler yeniden denetlenir. Her fazın ilk request'i, private kopya zinciri, canonical miter'ı, native log/verdict/result ve VCD'leri mühürlenir. Dolu dizine yazılmaz; her platform koşusu yeni UUID alır. Dönen scope/model/mode/status metadata'sı bu ilk kayıtları değiştiremez. Yeni sonuç kind'ları v1'dir; mevcut qualification/F4/PPA/post-map/SQLite şemaları ve aday seçimi değiştirilmedi.

[30 yeni test](../tests/test_cross_model_history.py), [hedefli gerçek koşu](../artifacts/cross_model_history/development/20261127/tests_3.xml) geçti. İlk 24-test koşusu ek metadata guard'larından önceydi. Sonraki koşudaki dört hata, validator'ın native private-copy zincirini kaynak model yolu sanmasıydı; gerçek `original → proof/gate.json → prove/src/gate.json` zinciri ve SHA'ları denetlenerek düzeltildi. [İlk core ERROR kaydı](../artifacts/cross_model_history/runs/20261127T085259Z_6f1ac083/results.json) ve başarısız hedefli log korunur; native sonuç veya RTL bu hatayı gidermek için değiştirilmedi. Çevrimdışı ilk fazla güçlü/guard'lı denemeler development dizinindedir; ispatlanmış lemma bankası veya kaynak/core kabulü olarak kullanılmaz.

Yeni [gerçek sürüm çağrıları](../artifacts/cross_model_history/development/20261127/tool_versions.json): Python3.12.3, Yosys0.70+219/git5053d0e26, SBYv0.70-9-g79fc9ed, Bitwuzla0.9.1, Verilator5.053 devel, OpenSTA3.1.0. Yeni araç/PDK kurulmadı. Bu ölçümsüz phase donanım alan/gecikme/güç sonucu üretmez; ölçülemeyen RSS/CPU alanlarına sayı atanmaz.

Önceki [tek-model olay kanıtı](../artifacts/cross_model_history/development/20261127/previous_event_audit.json), [state hizalaması](../artifacts/cross_model_history/development/20261127/previous_alignment_audit.json) ve [bölüm kanıtı](../artifacts/cross_model_history/development/20261127/previous_partition_audit.json) salt okunur denetlendi. Yeni `bash scripts/run_checks.sh` **kod0/PASS_WITH_WARNINGS** verdi: **600 test** (570 önceki +30 yeni), failures/errors/skipped=0; pytest XML süresi **580.403 s**. [Pytest](../artifacts/validation/20261127T085401Z_3/pytest.log), [XML](../artifacts/validation/20261127T085401Z_3/pytest.xml), [özet](../artifacts/validation/20261127T085401Z_3/summary.json), [PPA/tarihsel denetim](../artifacts/validation/20261127T085401Z_3/cross_history_regression_audit.json).

Yedi teknoloji çiftinin bütün metrikleri önceki 570-test koşusuyla aynı; **14 mapped/binding PASS ve yedi gerçek kaynak negatif replay** korundu. Core generic 24795/24938 ve 236 lint tanısı aynı. Bunlar küçük blok teknoloji ölçümleridir; tam-core PPA veya yeni optimizasyon kazancı değildir. Temel kontrolün dış core-event/state-boundary pilotları NOT_RUN; bu belgedeki ayrı çapraz-model deney TIMEOUT olarak kalır.

341 upstream dosya doğrulandı. Tarihsel 8150 ledger'da 8144 dosya eşleşti; aynı altı yardımcı Git metadata istisnası dışında ek fark yok. Devralınan tarihsel bütünlük **ERROR** onarılmadı. Regresyon/new-native integrity PASS, bu ayrı tarihsel hata ERROR olarak korunur. [Önceki olay](EC01_CORE_FORMAL_DIAGNOSTICS.md).

Yeni bağımsız kanıt denetimi 183 ilk dosya bağını doğruladı. [Kapalı latch D tanığının denetimi](../artifacts/cross_model_history/development/20261127/unused_latch_audit.json) de PASS verdi. İlk girdi/log/VCD bağları ve source/native model değişmezliği, üst TIMEOUT sonucundan ayrı kontrol edilir.

## Tekrarlama ve sonraki kapı

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_cross_history --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --joint-timeout-seconds 120 --depth 24
bash scripts/run_checks.sh
```

İlk komut yeni koşuda kod2/TIMEOUT verdi. Üç bağımsız kontrol PASS'inden veya sonlu base/cover'dan tam core kabulü türetilmez. `source_equivalence`, `normalization_equivalence`, `full_core_acceptance` NOT_RUN; measurement NOT_RUN, best/comparison_key null, optimization_success false'dur. CG-A/B eski kapsamlarında PASS; CG-C PARTIAL, CG-D/E NOT_RUN.

Sıradaki kapı gated-clock üretim konisi ile reset sonrası veri/FF örnekleme geçmişinin çapraz-model kapanışıdır. Yerel native yasalar ve mevcut/önceki D/kontrol gözlemleri bütün yardımcı FF'lerin kaynak karşılığını veya tam bileşim teoremini otomatik kurmaz. Araştırma algoritması seçilmedi; bu standart doğrulama mühendisliği SCI-E özgünlüğü olarak sunulmaz. LLM/UI/RAG/multicore veya optimizasyon politikası geliştirilmedi.

## 27 Kasım devamı: yardımcı kayıtlar ve başlangıç fazı

Bu ek çalışma yalnız çevrimdışı ispat tanısıdır; üretim Python/RTL'si, kanıt sözleşmesi ve önceki sonuçlar değiştirilmedi. [Deney listesi ve bütünlük denetimi](../artifacts/gated_clock_closure/development/20261127/audit_113534_cbf12dff/audit.json), [293 dosyalık kanıt mühürü](../artifacts/gated_clock_closure/development/20261127/audit_113534_cbf12dff/evidence_binding.json).

Bağlı iki tam modelin `joint` miter'ı Yosys `prep; scc -select; simplemap; select -clear; memory_nordff; clk2fflogic; opt_clean` ile global FF biçimine getirildi. Ortak port/D ifade yapısından **5439 yardımcı-Q karşılaştırması** önerildi; ayrıca latch D örnekleri önceki saydamlık koşuluyla iki karşılaştırmaya bağlandı. Bir geri besleme kaydı eşleşmesinde `$eqx` operand genişletmesinin açık hesaplanması gerekti. Bunlar optimizasyon, fiziksel FF sayımı veya kanıtlanmış lemma bankası değildir. Yeni ilişkiler yalnız `assert` edildi; Q/enable eşitliği assume edilmedi, başlangıçlar birleştirilmedi. Mevcut DUT hücreleri/init/bağlantıları ve ilk fiziksel/Q/D/kontrol yükümlülükleri korundu; instance'lara yalnız ek gözlem çıkışı bağlantıları eklendi.

Tamamlanan dört-adımlı **tümevarım** izinde sayaç0/faz2 ile başlayan erişilemez bir harness durumu bulundu. Son adımda bütün ham Q ve mevcut D/kontrol gözlemleri eşitken yalnız kapının yardımcı geri besleme karşılaştırması (indeks5438) farklıydı. Bu izde reset başlangıcından erişim gösterilmez; sonuç **UNKNOWN**, işlevsel RTL FAIL'i değildir. Ham komutun kod1/`process.status=ERROR` alanı süreç kodudur; logdaki `Temporal induction failed` tek başına araç hatası veya erişilebilir karşı örnek sayılmaz. [Bağımsız bit/iz incelemesi](../artifacts/gated_clock_closure/development/20261127/audit_113534_cbf12dff/witness_review.json), [ham tanı logu](../artifacts/gated_clock_closure/development/20261127/filtered_113025_1eef34af/induct.log). Daha küçük VCD için yalnız SMT sinyal açıklama yorumları filtrelendi; bütün mantıksal SMT ifadelerinin aynı kaldığı kodla denetlendi.

Bu dalı dışlayan ilişki `!__seq_ready -> __seq_phase == __seq_initial_ticks[1:0]` şeklindedir. İlişki yeni ortam varsayımı değildir: iki sayaç da mevcut harness'ta0 başlar ve reset prefix'i boyunca birlikte ilerler. Tek başına, aynı ortam altında **base12+tümevarım PASS** aldı. Diğer assert'ler yalnız bu bağımsız harness projection'ında çıkarılmıştır; projection tam modele kabul sağlamaz. Eşitliği tersleyen negatif kontrol gerçek başlangıç adımında FAIL verdi; VCD'deki sayaç0/faz0/ready0 ayrıca okundu. Bu negatif DUT veya upstream hatası değildir, özgün RTL replay'i NOT_RUN'dır.

| Yeni deney | Gerçek sonuç | Süre |
|---|---|---:|
| Yalnız başlangıç sayaç–faz ilişkisi | PASS; base12+tümevarım | 15.999669 s |
| Sayaç–faz ilişkisinin terslendiği harness kontrolü | FAIL; başlangıç adım0, bağımsız VCD denetimi | 6.327266 s |
| Tam joint +5439 koşulsuz/2 koşullu yardımcı karşılaştırma | base12 PASS / induction TIMEOUT | 120.064479 s |
| Aynı tam yükümlülükler +erken hizalama assert'leri +sayaç/faz assert'i | base12 PASS / induction TIMEOUT | 120.001828 s |

[PASS logu](../artifacts/gated_clock_closure/development/20261127/phase_law_positive_113256_9997e582/prove/logfile.txt), [FAIL logu](../artifacts/gated_clock_closure/development/20261127/phase_law_negative_113312_e46c7156/prove/logfile.txt), [negatif VCD](../artifacts/gated_clock_closure/development/20261127/phase_law_negative_113312_e46c7156/prove/engine_0/trace.vcd), [tam deney TIMEOUT kaydı](../artifacts/gated_clock_closure/development/20261127/early_phase_113138_2ad47753/result.json). Ayrı sabit-derinlik Bitwuzla/Z3 ve ABC/PDR/SMTBMC `--syn` tanıları da TIMEOUT kaldı; ayrıntılar deney listesindedir. Bu deneylerin toplam bütçesi eski tek koşuyla hız/üstünlük karşılaştırması değildir. `--syn` koşusunda base12 dahi tamamlanmadı; PASS yazılmaz.

Kapanan tek yeni yükümlülük **harness başlangıç sayaç/faz teoremidir**. Üç eski kontrol PASS'i ve önceki1/2438 state ispat kapsamı genişlemedi; source/native qualification tamamlanmadı, CG-C **PARTIAL**, CG-D/E NOT_RUN kalır. Sonraki teknik iş, gated-clock geri besleme/FF örnekleme ilişkilerinin gözlenebilirlik koşullarını ayrı yükümlülükler olarak kapatmak ve bu öncüllerin tam modeldeki kapanışını göstermektir. Salt daha uzun timeout çözüm kabul edilmez.

341 upstream dosya kaynak kilidiyle yeniden doğrulandı. Eski8150 dosyanın8144'ü aynı; altı devralınan yardımcı Git metadata ERROR'u korunur ve **yeni tarihsel fark yoktur**. [Yeni upstream kontrolü](../artifacts/gated_clock_closure/development/20261127/audit_113534_cbf12dff/upstream.json), [tarihsel denetim](../artifacts/gated_clock_closure/development/20261127/audit_113534_cbf12dff/history.json). Üretim kodu/RTL değişmediğinden 607-test temel regresyon yeniden çalıştırılmadı; önceki kabul koşusudur. Yeni sonuçlar yukarıdaki gerçek SBY/çözücü deneyleridir; yeni PPA ölçümü veya optimizasyon kabulü yoktur.

Mühürlü tanıyı tekrar üretmek için, depo kökünde:

```bash
.venv/bin/python -B -m artifacts.gated_clock_closure.development.20261127.prove_phase_law
```

Bu komut her pozitif/negatif deney için yeni UUID dizini oluşturur. Girdi, dondurulmuş `early_phase_113138_2ad47753/augmented.json` dosyasıdır; modelin ilk SHA bağı ve türetim denetimi yukarıdaki kayıtlardadır. Üretim backend'i veya otomatik kabul akışı olarak sunulmaz.
