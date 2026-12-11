# EC-12 — Yönlendirme sonrası fiziksel tasarım ve PPA

9 Aralık 2026. EC-12, EC-09/EC-11’de üretilmiş ve bağlanmış S0/S1 ile D0/D4 eşlerini değerlendirir. S0 referans CV32E40P FPU=0, S1 c01, D0 bağımsız çift çekirdek referansı, D4 aynı topolojinin hybrid adayıdır. Yeni RTL adayı üretilmedi. [EC-09-R2 formel sınırı](EC09_R2_BOUND_FULL_CORE_PROOF.md) · [EC-10 kaynak izi](EC10_CRITICAL_PATH_MULTIMODULE.md) · [EC-11 fiziksel başlangıç](EC11_MULTICORE_INSTANCE_OPTIMIZATION.md).

## Girdiler ve deney bütçesi

Her çiftin placement/CTS Tcl, Liberty, SDC, teknoloji LEF, cell LEF ve geçmiş mapped→placement kanıtı yeniden hash denetimi aldı. S0/S1 400 µm kare die, D0/D4 570 µm kare die kullanır. Aynı çifte aynı floorplan reçetesi, 10 ns SDC, clock propagation, signal metal2–metal10, clock metal4–metal10, GRT kapasite ayarı ve DRT seed 42 uygulanır. SDC’ye false path, multicycle veya gevşetme eklenmedi. Çiftler arasındaki floorplan farkı ölçek içindir.

OpenROAD 26Q2-1164-g08f67ee5ec, sabit Nangate45 typical Liberty ile çalışır. OpenRCX 10 katmanlı model, mevcut LEF ile aynı resmi OpenROAD-flow-scripts revizyonundan alındı. SHA-256 değeri `2f65fafbe2c704b378563c53a680b93cef080c2799997019d43df7d1e5a563e9`. Extraction yalnız gerçek DRT ODB geometrisi üzerinde yürütülür. STA, aynı ODB ve Liberty’yi gerçek SPEF ile yeniden açar. [Sabit model](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/64939f3717ad7c694199ba04cb98924b98022868/flow/platforms/nangate45/rcx_patterns.rules) · [OpenRCX komutları](https://openroad.readthedocs.io/en/latest/main/openroad/rcx/README.html).

İlk profil S çiftinde 900 s, D çiftinde 1.200 s route sınırı, dört thread ve 16 DRT iterasyonu tanımladı. Regresyon ve router aynı host kaynaklarını kullanır. Daha kısa tanısal profil ilk DRT iterasyonunu ve üç thread’i kullanır. Bu profil nihai DRC kabulünden ayrı tutulur. Önce tek çekirdek çifti değerlendirilir. Yeni setup/hold onarımı ancak temiz ve bağlı routed başlangıçta anlamlı olduğunda değerlendirilebilir.

## İlk hatalar ve gerçek pozitif kontrol

İlk S0/S1 GRT koşusu sonrasında DRT, terminali olmayan `zero_` GROUND takma adını reddetti. Sonraki koşu aktif terminali, wire veya special-wire kaydı olan hiçbir P/G ağında bu işlemi yapmaz. Geçmiş ODB dosyaları korunur. [İlk S0](../artifacts/ec12/20261209-nangate45/S0/route.log) · [İlk S1](../artifacts/ec12/20261209-nangate45/S1/route.log).

Üç gerçek Nangate45 hücreli bağımsız kontrol, GRT, DRT, OpenRCX, SPEF-STA, ODB ve DEF yeniden okuma ile mapped→route terminal bağını geçti. Altı routed ağın tamamı SPEF’te yer aldı. Yanlış SPEF tasarım adı, stale SHA, gerçek SPEF’ten bir ağın çıkarılması ve hücre girişinin yanlış bağlanması ayrı negatif kontrollerde yakalandı. [Native kontrol ve bağlantı](../artifacts/ec12/20261209-nangate45-v2/native-control/formal-binding.json) · [Dört negatif](../artifacts/ec12/20261209-nangate45-bounded/negative-controls/results.json).

## ICG ve güç sözleşmesi

Aynı `CLKGATETST_X1` statetable ve pin rolleri, gerçek Liberty’nin binary fonksiyonuna bağlandı. Bağımsız OpenROAD fixture’ı CK→GCK koşullu propagation, CK pulse width ve E/SE için CK referanslı setup/hold arklarını native grafikte gösterdi. 12 ns E gecikmesi olan ayrı negatif kontrol, sabit 10 ns clock altında −2,077978 ns gating setup ihlali verdi. Genel sınıf raporu bu yolu tek başına döndürmediği için instance pinlerine açık `report_checks -to` eklenir. İlk fixture raporundaki PARTIAL, native kenarların pin adını hiyerarşi öneki olmadan yazmasıyla ilgili ayrıştırma hatasıydı. [İlk fixture](../artifacts/ec12/20261209-nangate45-v2/icg/results.json) · [Doğrulanmış ICG ark ve negatif](../artifacts/ec12/20261209-nangate45-v2/icg-retry/results.json).

Workload temelli aktivite sağlayan bağlı tam çekirdek simülasyon izi bulunmadığından karşılaştırılabilir güç profili vectorless tahmindir. Giriş toggle aktivitesi 0,10 ve duty 0,50, clock 10 ns, Liberty typical 1,1 V ve 25 °C. İç, anahtarlama, sızıntı ve toplam ayrı saklanır. Simülasyon kökenli annotation sayısı sıfırdır. Kullanılan tahmin native rapor ve çıkarılmış SPEF’e bağlıdır.

Nangate45 LEF setinde gerekli layer antenna oranları ve yük gate alanları bulunmadı. OpenROAD’un mekanik antenna sayısı, bu profil için qualified antenna sonucu vermez. Üretim LVS/DRC, MCMM, PG/IR-drop/EM ve foundry sign-off kapsam dışındadır. [Nangate45 antenna sınırlamasının upstream kaydı](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/issues/597).

## API ve tekrar çalışma

`serve --physical-report <comparison.json>` mevcut kimlik doğrulamalı API’de `GET /v1/physical-evaluation` sunar. Veriler `mapped`, `placement_cts` ve `post_route` alanlarında ayrıdır. Fiziksel akış genel amaçlı OpenDB/Liberty/SPEF yordamlarını ve önceki terminal bağ denetimini kullanır. CV32E40P pilotu yalnız sabit başlangıç artefaktlarını seçer.

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_ec12 <run-root> --detail-iterations 0 --threads 3 S0 S1
"$RTL_ENGINE_PYTHON" -m scripts.evaluate_ec12 <run-root> S0 S1
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec12 <run-root>
bash scripts/run_checks.sh
```

Girdi dizininde sabit `technology/rcx_patterns.rules` dosyası gereklidir. Taze koşu dizini eski kanıtların üzerine yazmayı engeller.

## Çift çekirdek global routing

Her iki 570 µm die girdisi global routing’i sıfır taşmayla tamamladı. D4 haritası daha kısa tahmini tel ve daha düşük toplam kullanım verdi. Kalan DRC ve ilk tek çekirdek onarım bütçesinin tükenmesi nedeniyle çift çekirdek için detaylı routing, SPEF ve post-route STA yürütülmedi.

| Koşu | GRT taşma | Global kapasite kullanımı | Global tel tahmini µm | Süre s |
|---|---:|---:|---:|---:|
| D0 | 0 | %20,75 | 2.377.276 | 14,747 |
| D4 | 0 | %20,20 | 2.317.343 | 15,145 |

[Global D0](../artifacts/ec12/20261209-nangate45-bounded/D0/routing-metrics.json) · [Global D4](../artifacts/ec12/20261209-nangate45-bounded/D4/routing-metrics.json).

## Regresyon ve önceki ispat sınırları

Tam `bash scripts/run_checks.sh` kod 0 ve PASS_WITH_WARNINGS verdi. 831 Python testi, yedi aynı ölçümlü teknoloji çifti, 14 mapped/binding doğrulaması, yedi özgün negatif replay ve 341 upstream dosya geçti. 15 JavaScript testi geçti. Chromium ilk koşusu otomatik onay incelemesindeki kullanım sınırı nedeniyle BLOCKED; bir tekrar koşusu yürütülmedi. EC-11’deki 22 rota sonucu tarihsel kanıt olarak duruyor. Altı tarihsel metadata ERROR değişmedi.

Tanımlı reset kapsamındaki geçmiş kaynak RTL ispatı korunur. Tam RTL→mapped, 82 bit feedback, CG-C, özgün RTL ifade düzeyinde kaynak izi ve HTTP instance optimizasyon işini başlatma açık. EC-09, EC-10 veya EC-11 yeniden açılmadı. [Python ve EDA özeti](../artifacts/validation/20261209T180522Z_3/summary.json) · [Regresyon ve tarihsel denetim](../artifacts/ec12/20261209-nangate45-bounded/regression-audit.json).

## Tek çekirdek post-route ölçümü

**EC-12 sonucu PARTIAL, referans seçili.** Geniş S0/S1 koşularının ikisi de 900 s sınırında TIMEOUT oldu. Son tamamlanan iterasyonlardaki 39.852 ve 56.172 marker, nihai DRC sonucu değildir. İlk-iterasyon tanısında iki tasarım da gerçek routed ODB/DEF üretti. Native routed denetimi geçti ve zorunlu ağlarda açık bağlantı bulunmadı. Buna rağmen shorts dahil çok sayıda detaylı DRC marker kaldı. Bu geometri üzerinde hesaplanan STA ve güç yalnız tanısal karşılaştırmadır. [S0 TIMEOUT](../artifacts/ec12/20261209-nangate45-v2/S0/routing-metrics.json) · [S1 TIMEOUT](../artifacts/ec12/20261209-nangate45-v2/S1/routing-metrics.json).

| Tanısal ölçüm | S0 referans | S1 c01 |
|---|---:|---:|
| Açık zorunlu ağ | 0 | 0 |
| Native DRT marker | 61.881 | 56.172 |
| Fiziksel tel uzunluğu µm | 882.053 | 878.670 |
| Via | 325.047 | 323.812 |
| Standard-cell alanı µm² | 55.334,118 | 55.381,200 |
| Die alanı µm² | 160.000 | 160.000 |
| SPEF’e bağlı routed ağ | 40.023 / 40.023 | 40.057 / 40.057 |
| Minimum setup ns | +0,320756 | +0,343859 |
| Minimum hold ns | +0,012086 | +0,020499 |
| Setup/hold WNS ve TNS ns | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Max capacitance ihlali | 41 | 44 |
| Max slew ihlali | 1 | 0 |
| Vectorless internal mW | 9,452 | 9,399 |
| Vectorless switching mW | 10,054 | 9,936 |
| Vectorless leakage mW | 1,225 | 1,227 |
| Vectorless toplam mW | 20,731 | 20,562 |

S1’in setup payı 23,103 ps ve hold payı 8,413 ps daha yüksek. Mapped alanda −1,330 µm² olan fark, routed standard-cell alanında +47,082 µm² oldu. Yaklaşık −0,170 mW vectorless farkı iş yükü veya geçerli çip güç tasarrufu sonucu değildir. En kötü örneklenmiş setup yolu `debug_req_i → instr_addr_o[2]` iken S1’de `instr_addr_o[3]` ucuna kaydı. Yerleşimden yönlendirmeye yeni hücre, kaldırma veya resize görülmedi. Onarım başlatılmadı; iki tasarımda da önce kısa devre ve diğer DRC türlerinin giderilmesi gerekir.

S0 ve S1’in 2.595 ve 2.586 unannotated driver tanısının tamamı yükü bulunmayan uçlara ait çıktı. Kısmi unannotated driver yok. `check_setup` iki tarafta da geçti. Per-pin E ve SE gating setup/hold’da ihlal görülmedi. Recovery/removal, minimum clock pulse/period ve fanout ayrı native dosyalarda saklandı. Clock latency/skew, dört yol sınıfı, unconstrained sorgusu ve kritik yol örnekleri bağlı STA kanıtında yer alıyor. [S0 ölçümü](../artifacts/ec12/20261209-nangate45-bounded/S0/post-route.json) · [S1 ölçümü](../artifacts/ec12/20261209-nangate45-bounded/S1/post-route.json) · [S0 annotation denetimi](../artifacts/ec12/20261209-nangate45-bounded/S0/annotation-audit.json) · [S1 annotation denetimi](../artifacts/ec12/20261209-nangate45-bounded/S1/annotation-audit.json).

## Kabul tablosu

| Alan | Hüküm |
|---|---|
| Kaynak RTL | **PASS** · Önceki düşük-faz reset kapsamı. |
| RTL→mapped | **PARTIAL** · Önceki açık zincir korundu. |
| Mapped→route yapısal/fonksiyonel bağ | **PASS** · S0/S1 gerçek Liberty identity/constant modelleri altında terminal grafiği. Routed Verilog, ODB ve DEF yeniden açıldı. DRC fiziksel kısa devreleri ayrı bir hatadır. |
| Routing bütünlüğü | **PARTIAL** · S0/S1 ağ kapsamı PASS, DRC FAIL. D0/D4 GRT PASS, ayrıntılı aşama NOT_RUN. |
| Antenna | **BLOCKED** · Mevcut LEF’te nitelikli kural ve yük kapsamı yok. |
| Çıkarılmış parazitik | **PASS** · S0/S1 gerçek geometri ve tam routed-net SPEF kapsamı. |
| Post-route timing | **FAIL** · S0/S1 setup/hold WNS/TNS sıfır, max capacitance ihlali açık. |
| ICG | **PASS** · Bağımsız native model ve ölçülen arc/endpoint kapsamı. Fiziksel glitch ve üretim timing sign-off açık. |
| Güç | **PASS** · S0/S1 tanısal vectorless tahmin akışı. İş yükü aktivitesi NOT_RUN. |
| Nihai fiziksel kabul | **FAIL** · DRC ve elektriksel kontroller açık. Referans korunur. |

[Karşılaştırma ve API yükü](../artifacts/ec12/20261209-nangate45-bounded/comparison.json) · [Kabul](../artifacts/ec12/20261209-nangate45-bounded/acceptance.json).

## Kaynak ve disk kapanışı

Başlangıçta 12 mantıksal CPU, yaklaşık 9,9 GiB kullanılabilir RAM ve 11,23 GiB boş disk vardı. Tanısal detaylı yönlendirme S0’da 835,11 s, S1’de 777,12 s sürdü. OpenRCX çıkarımı sırasıyla 8,84 s ve 8,93 s. Tam GNU time kaydı bulunan alt süreçlerin CPU toplamı 4.960,62 s, tepe RSS 2,11 GiB. TIMEOUT süreçlerinde tamamlanmış GNU time kaydı yok; native ilerleme ve bellek satırları ayrı loglarda duruyor.

Dört DEF/ODB terminal yeniden okuma ara dosyası kayıpsız arşivlendi. Her geri okumanın SHA-256 değeri native ilk bağla karşılaştırıldı ve **0,104 GiB** açıldı. Kapanışta **7,79 GiB** boş alan, **84,61 GiB** proje ve **79,49 GiB** artefakt kaydedildi. Ana EC-12 ölçüm dizini 0,73 GiB. Fiziksel ODB/DEF/SPEF, formel orijinler, native loglar, regresyon ve geçmiş kanıtlar korundu. Yeni ölçüm ve SHA kayıtlarının bütünlüğü PASS. [Kaynak raporu](../artifacts/ec12/20261209-nangate45-bounded/resource-usage.json) · [Disk bakımı](../artifacts/ec12/20261209-nangate45-bounded/storage-maintenance.json) · [Bütünlük ve SQLite](../artifacts/ec12/20261209-nangate45-bounded/artifact-integrity-audit.json).
