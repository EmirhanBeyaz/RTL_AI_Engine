# EC-14 — Kullanıcı tanımlı ve çok amaçlı RTL optimizasyonu

10 Aralık 2026 · **PARTIAL**

Gerçek CV32E40P compressed decoder deneyi, kimlik doğrulamalı loopback API ve mevcut optimizasyon motoru üzerinden geçti. Performans hedefi EQY, RTL→mapped ve artefakt bağı PASS olan `c01` adayını seçti. Eşlenmiş veri varışı 0,719303 ns’den 0,648357 ns’ye indi (%9,86). Alan 249,774 µm²’den 250,838 µm²’ye çıktı ve 255 µm² üst sınırının altında kaldı. Aynı bir adaylık bütçe ile ikinci bağımsız koşu seçim ve metrikleri tekrar üretti. Bu kabul RV32IMFC parametreli tek decoder modülü ve Nangate45 mapped STA kapsamındadır. [Son API ve gerçek EDA sonucu](../artifacts/ec14/20261210-objectives/api-acceptance-final.json) · [İlk koşu](../artifacts/ec14/20261210-objectives/api-acceptance.json)

## Objective ve kabul sözleşmesi

| Mod | Karar | EC-14 kanıtı |
| --- | --- | --- |
| Performance | Kullanıcının seçtiği timing metriği ve yönü. | PASS. Tarihsel tam decoder taraması ve bir adaylık gerçek decoder işi `c01` seçti. |
| Area | Standard-cell alanı, µm², minimum. | PASS. Decoder ve `compare_array` referansı korundu. |
| Power | Profil eşleşirse güç, mW, minimum. | PARTIAL. Eş aktivite koşulları kontrollü testte, gerçek EC-12 vectorless tahminleri tanısal sıralamada doğrulandı. Canlı mapped akışında güç `NOT_EVALUABLE`. |
| Balanced | Pozitif ağırlıklı `delay_ns`, `standard_cell_area_um2`, `power_mw` değerlerinin referansa oranlarının ağırlıklı toplamı. | PARTIAL. Aritmetik ve hata kontrolleri PASS. Gerçek güç içeren sonuç EC-12 vektörsüz tanıma dayanır. |
| Custom | Tanımlı metrikleri belirtilen sırada leksikografik karşılaştırır. | PASS. Kontrollü seçim ve zorunlu kısıt testleri geçti. EC-10 çekirdek sıralaması tanısal. |
| Pareto | Karşılaştırılabilir ve uygun noktaların nondominated cephesi. | PASS. Eşitlik, dominance ve bağımsız tam tarama doğrulandı. EC-11 cephesi tanısal. |

`delay_ns` SDC giriş gecikmesi dahil veri varışı, `critical_path_delay_ns` raporlanan yolun veri yol aralığı ve `worst_slack_ns` ile `hold_worst_slack_ns` setup/hold paylarıdır. Gecikmede küçük, slack’te büyük değer üstündür. SDC clock period ölçüm koşuludur. Bu metriklerden Fmax çıkarılmaz. Monolitik kombinasyonel live kapsamı `all` veya `input_output`. Register içeren sınıflar ancak ilgili bağlı native yol raporu bulunan tanısal sistem karşılaştırmalarında değerlendirilir. [Sabit hedefler, bütçeler ve kapsam](../artifacts/ec14/20261210-objectives/objective-constraint.json)

Balanced ağırlıkları sonlu, negatif olmayan ve en az biri pozitif olacak şekilde doğrulanır, toplamı bire normalize edilir. Pozitif ağırlıklı metrikte eksik veya sıfır referans, aday lehine skor üretmeden `NOT_EVALUABLE` verir. Kısıtlar ayrı kapıdır. Referans da aynı kısıtlarla değerlendirilir. Referansın kısıta uymadığı ölçümle belirlenirse doğrulanmış ve uygun aday seçilebilir. Uygunluğu belirsiz referansla zorunlu karşılaştırma `NOT_EVALUABLE` olur. Uygun tasarım yoksa `NO_FEASIBLE_SOLUTION` kaydedilir ve özgün kaynak erişilebilir kalır.

Eşit skorda referans tercih edilir. Adaylar arası bağlar deterministik kimlikle çözülür. Pareto dominance için her eksende en az eşitlik ve en az bir eksende toleransı aşan iyileşme gerekir. Böylece eşit noktalar korunur ve tolerans döngüsü oluşmaz. Bir Pareto adayı mevcut uygun referansı ancak domine ederse otomatik seçilir. Cephenin diğer noktaları raporda kalır.

Her gözlem RTL, RTL→mapped, ilk SHA/binding, ölçüm, fiziksel ve değerlendirme durumlarını taşır. PASS olmayan zincir veya yanlış bağ tam kabul kapısını geçemez. Tanısal modda karşılaştırılabilir fiziksel ölçümler sıralanabilir. Yanlış SHA veya işlevsel FAIL tanısal sıralamaya da giremez. Ölçüm aşaması, hedef kapsamı, zamanlama yol sınıfı ve ölçüm koşulları birebir uyuşmalıdır. Native ölçüm reçetesinin fizibilite sınırları da tam kabul için geçerlidir.

## Mevcut kanıtların yeniden değerlendirilmesi

| Havuz | Ölçüm ve sonuç |
| --- | --- |
| EC-08 decoder | 15 adayın sabit exhaustive havuzu tekrar değerlendirildi. Performance `c01`, Area referans. Başlangıç SHA, kaynak snapshot’ları, EQY PASS ve mapped proof girdileri yeniden denetlendi. |
| EC-10 core | Dört sabit aday ve referans, mapped alan ve setup payı ile tanısal karşılaştırıldı. Genel sistem hedefinde referans ilk sırayı korudu. Register→register setup sıralamasında `b54cbc8f78b3` önde. Hold ihlali ve açık tam-core RTL→mapped nedeniyle tam kabul yok. |
| EC-11 dual-core | Bağımsız sistemde `D4` 105.262,318 → 104.454,476 µm² ve setup +0,641851 → +0,647928 ns ile tek tanısal Pareto noktası. Paylaşımlı veri sisteminde cephe `D0`, `D1`, `D4`. Paylaşımlı `D4` alanı düşürürken setup payı +0,678107 → +0,585765 ns geriledi. Her iki sistemin mapped hold ihlalleri açık. |
| EC-12 post-route | Aynı Liberty, SDC, SPEF çıkarım koşulları ve sabit vectorless aktivite altında `S0` 20,731475 mW, `S1` 20,561941 mW. Eşit alan/güç ağırlığında `S1` skoru 0,996337, referans 1,0. Fiziksel DRC ve STA kabulleri FAIL olduğundan S0 referans kaldı. |
| EC-13 fixture | Shared ve instance-specific adayların mapped alanı 34,580 → 35,378 µm², varış aynı. Hem Area hem de Pareto referansı seçti. |

Sabit havuzlar için bağımsız tam tarama ile kararlar denetlendi. Toplam 438 native SHA/evidence girdisi yeniden okundu. Geçmiş havuzlarda yeni sentez, solver veya routing işi açılmadı. EC-12 güç sayıları gerçek OpenROAD vectorless çıktısında W’tan mW’a çevrildi. 10 ns SDC profili 100 MHz tahmin koşulunu verir. Aktiviteye dayalı sign-off gücü ve dinamik IR/fiziksel sign-off açık. [Karşılaştırma ve bağımsız tarama](../artifacts/ec14/20261210-objectives/comparison.json) · [Pareto cepheleri](../artifacts/ec14/20261210-objectives/pareto.json)

## Backend ve Stitch veri sözleşmesi

Operatör profilindeki `objective_policy` veya CLI `--objective-policy` sürümlü JSON alır. `objectives` alanı sıralı metrik adı ya da `{metric, unit, direction}` kaydı kabul eder. `constraints` içinde `max_area_um2`, `max_delay_ns`, `max_power_mw`, `min_setup_slack_ns`, `min_hold_slack_ns` kullanılabilir. `weights`, `measurement_stage`, `timing_path_class` ve `{kind, target}` biçimindeki `scope` açık alanlardır. [Çalışan profil](../artifacts/ec14/20261210-objectives/profiles.json)

`POST /v1/jobs` üstünde `objective_policy` ve `budget` yalnız operatör `allow_objective_override` açtığında kabul edilir. Profildeki sabit kısıtlar korunur ve istek yalnız bütçeyi azaltabilir. Aday bütçesi üretim girişimlerini, EDA bütçesi değerlendirmeye alınan adayları sayar. Bir doğrulanmış referans ölçümü ayrı kaydedilir. Canlı API’de yalnız operatörün yetkilendirdiği tasarım üstü veya modül değerlendirilebilir. Core ve instance kapsamları kayıtlı tanısal girdilerde temsil edilir. HTTP instance job EC-17’ye açıktır.

`GET /v1/jobs/{id}/result` yanıtındaki `objective_result`, `policy`, `observations`, `ranking`, `pareto_front`, `reference` ve `selected` alanlarını taşır. Her gözlemde raw metrik, ölçüm ve proof kapıları, kısıt sonucu, normalleştirilmiş değer, skor, Pareto durumu ve karar nedeni vardır. Mevcut `best`, `trials`, job durumu ve hata alanları eski arayüzle uyumludur. Yetkisiz istek 401, bütçe aşımı, path enjeksiyonu ve izinsiz instance isteği 400 döndü. [HTTP kanıtı](../artifacts/ec14/20261210-objectives/api-acceptance.json) · [Eski bağ ile değiştirilmiş netlist negatifi](../artifacts/ec14/20261210-objectives/negative-binding/results.json)

## Tekrar üretim ve bakım

```bash
source scripts/environment.sh
export PYTHONPATH="$PWD"
"$RTL_ENGINE_PYTHON" scripts/run_ec14.py artifacts/ec14/20261210-objectives compare
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_objectives.py tests/test_job_api.py
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Yeni bir çıktı dizininde `scripts/run_ec14.py ... freeze` ile hedefler sabitlenir, `prepare-live` kayıtlı tek decoder adayını ve profili doğrular. Kimlik doğrulamalı `scripts/check_ec14_http.py` loopback kabulünü çalıştırır. Mevcut açık RTL→mapped, 82-bit feedback, CG-C, kritik kaynak ifade izi, HTTP instance job, tarihsel altı metadata ERROR ve fiziksel sign-off korunur. EC-15 `NOT_RUN`.

Tam Python koşusu başladıktan sonra ölçümü belirsiz referansla seçim engeli ve aday girişiminin nihai seçim durumuyla hizalanması tamamlandı. Son kodda 31 hedefli objective/API testi ve gerçek decoder API tekrarı geçti. [Son hedefli çalışma](../artifacts/ec14/20261210-objectives/targeted-final.log) · [Son gerçek decoder işi](../artifacts/ec14/20261210-objectives/api-acceptance-final.json)

Tam regresyon 17 dk 41 sn’de exit 0 ve `PASS_WITH_WARNINGS` verdi. 854 Python testinde hata, failure veya skip yok. 15 JavaScript testi, 22 Chromium rotası, aynı metriklere sahip 7 teknoloji çifti, 14 mapped/binding, 7 özgün negatif replay ve 341 CV32E40P upstream dosyası doğrulandı. Eski altı metadata hatası `ERROR` olarak kaydedildi. [Tam koşu logu](../artifacts/ec14/20261210-objectives/full-checks.log) · [Bağımsız regresyon denetimi](../artifacts/ec14/20261210-objectives/regression-audit.json)

Disk başlangıcında 3,81 GiB boştu. 172 derleme nesnesi ve 47 eski pytest ara kopyası kayıpsız arşivlendi. Arşiv verileri açıldı, üye SHA’ları eşleştirildi ve GNU tar ile bağımsız geri yükleme örnekleri doğrulandı. Gerçek dosya bloklarında 202,63 MiB geri kazanıldı. Yeni kanıtlar ve regresyon yazıldıktan sonra 1,47 GiB boş alan kaldı. Koşudaki örneklenmiş en düşük değer 1.582.313.472 bayttı ve zorunlu 1.250.000.000 bayt alt sınırının üzerinde kaldı. [Disk bakımı ve geri yükleme komutları](../artifacts/ec14/20261210-objectives/storage-maintenance.json)

[Kabul](../artifacts/ec14/20261210-objectives/acceptance.json) · [Regresyon](../artifacts/ec14/20261210-objectives/regression-audit.json) · [Kaynak kullanımı](../artifacts/ec14/20261210-objectives/resource-usage.json) · [Disk bakımı ve geri yükleme](../artifacts/ec14/20261210-objectives/storage-maintenance.json) · [Bütünlük](../artifacts/ec14/20261210-objectives/artifact-integrity-audit.json) · [Chromium](../artifacts/ec14/20261210-objectives/browser/)
