# EC-10 teknik hazırlığı — Kritik yol odaklı çok modüllü RTL optimizasyonu

9 Aralık 2026. Kapsam, mevcut RTL AI Engine altyapısının teknik değerlendirmesidir. EC-10 uygulaması, yeni aday üretimi ve bilimsel özgünlük değerlendirmesi bu hazırlıkta başlamadı.

## Mevcut kabiliyetler ve eksikler

| Alan | Mevcut kabiliyet | EC-10 için açık teknik iş |
|---|---|---|
| STA kritik yol çıkarımı | Genel teknoloji akışı OpenSTA'dan en kötü setup ve hold slack, yol uçları, veri varışı ve gecikme ölçüyor. CV32E40P deneyleri tam pin izi ve dört yol sınıfı kaydetti. | Yapılandırılmış pin/net/bitiş noktası zincirini placement/CTS ve diğer aşamalar için ortak, sürümlü ve SHA bağlı kayıt olarak üretmek. Her girdi SDC, Liberty, clock domain ve RC aşamasını taşımalı. |
| Netlist → RTL kaynak izi | HKL elabore hiyerarşi ve arayüzleri, Slang katalogu tip denetimli RTL ifade byte aralıklarını, OpenSTA tam pin yolunu veriyor. | Sentez dönüşümleri ve flatten boyunca güvenilir many-to-many bağ. Fanout, birleşen mantık ve yeniden adlandırma için birden çok kaynak bölgesi veya `UNRESOLVED` durumu saklanmalı. |
| Kritik ve kritik-yakını yollar | Setup/hold, clock grupları, port ve kayıt yolları ayrılabiliyor. Mevcut referans ve aday koşularında setup endpoint değişimi gözlendi. | Tek WNS veya ilk yol yerine aynı tanımlı slack bandındaki birden fazla yol ve path-group kapsamı. Setup, hold ve recovery/removal ayrı. Yeniden sentez sonucu değişen hücre adlarından bağımsız endpoint veya hiyerarşi kimliği. |
| Birden çok modülde dönüşüm bölgesi | Slang her hedef modül için ifadeleri snapshot ve bağlam kimliğiyle çıkarıyor. Gerçek CV32E40P decoder ve popcount kullanan deneyler var. | Aynı core snapshot'ı ve gerçek instance yollarıyla çalışan çok hedefli katalog. Aynı modülün farklı elaborated parametrelerini ayırmak, güvenilir path bölgesine bağlanamayan ifadeyi kayıtlı belirsizlikle bırakmak. |
| Tam sistem hedefiyle aday seçimi | `RankingPolicy` ve `SearchStrategy` ayrı. `ConstrainedMinimum` tek modül ölçümünde alan veya varışı karşılaştırıyor. | Tam çekirdek profile bağlı setup/hold/recovery ve alan sözleşmesi. İç kritik-yakını yolların yer değiştirmesi ve referansla karşılaştırılabilir fiziksel koşullar hesaba katılmalı. |
| Birden çok RTL değişikliğini uygulamak | `overridden_sources` bir snapshot'a birden çok dosya override'ı uygulayabiliyor ve include bütünlüğünü denetliyor. Optimizasyon isteği ve canlı katalog tek `target_file`/modülle bağlı. | Atomik çok dosyalı aday kimliği, kaynak ve AST SHA'ları, çakışan byte düzenlemeleri, modül/interface etkisi ve her alt değişikliğin geçmişi. Mevcut referans snapshot ayrı kalmalı. |
| Modül ve sistem doğrulaması | Kombinasyonel EQY, gerçek mapped/binding, özgün karşı örnek replay ve koşullu tam çekirdek RTL bileşimi mevcut. | Çoklu değişikliklerin aynı anda uygulanmasıyla yeni bileşim yükümlülükleri. Her değişen modülün bağımsız ispatı yanında tam bağlam, geçerli reset ve saat sözleşmesi. Uçtan uca RTL→mapped kapısındaki EC-09-R2 eksiklikleri aday kabulünde görünür kalmalı. |
| Formel ve fiziksel durumların ayrılması | Mevcut raporlar native proof, artefakt bağı, tanısal STA ve seçim kararını ayrı tutuyor. | Çok modüllü sonuç şemasında her kapının ayrı statüsü ve proof kapsamı. Yerleşim tahmini, routed ölçüm ve aday seçiminin dayandığı metrik aşaması açık olmalı. |

[OpenSTA yol çıkarma ve teknoloji ölçümü](../rtl_engine/technology_measurement.py) · [HKL yapısal görünümü](../rtl_engine/hardware_knowledge.py) · [Slang bölge sözleşmesi](../rtl_engine/rtl_regions.py) · [Arama ve seçim arayüzleri](../rtl_engine/optimization.py) · [Snapshot override](../rtl_engine/configuration.py).

## Gerçek veriyle ölçülen kaynak izi boşluğu

EC-09 referans netlistinde `debug_req_i → instr_addr_o[2]` setup yolunun 36 pin kaydı ve 17 farklı mantık hücresi var. 17 hücrenin tamamı exact exported JSON'da bulunuyor. Bu 17 kaydın `src` alanı sadece yeniden okunan `netlist.v` satırını gösteriyor. Hiçbiri doğrudan upstream SystemVerilog ifade aralığına bağlanmıyor. Eski denetimde decoder çıkış sınırına uğramadığı ayrıca net düzeyinde gösterildi. Bu gözlem yolun debug ve instruction-address bağını açığa çıkarır, kaynak ifadesine attribution sağlamaz. [Native yol ve kaynak iz denetimi](../artifacts/ec09_r2/20261209-reference/scope-audit.json) · [Decoder sınırı denetimi](../artifacts/ec09/20261208-c01-core/technology-comparison-v2/results.json).

## İlk mühendislik kapısı

İlk teslim, mevcut referans snapshot'ında aynı STA yollarını yeniden okuyup yerleştirilmiş hücreden elabore instance ve kaynak aday bölgelerine uzanan kanıt zincirini ölçebilen salt-okunur bir rapor olabilir. Bir gerçek setup yolu, bir yakın yol ve bir hold/recovery yolu seçilerek bağ doğruluğu ve çözülemeyen adımlar görünür tutulmalı. Sonraki kapı, birden fazla modül için aynı kaynak snapshot'a bağlı atomik düzenleme ve ayrı formal/STA kabul kayıtlarıdır. Her iki adımda tek decoder kazanımı, sistem optimizasyonu için otomatik seçim ölçütü sayılmaz. Algoritma veya yayın katkısı seçilmiş değildir.
