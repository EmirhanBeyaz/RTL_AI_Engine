# EC-10 — Kritik yol odaklı çok modüllü RTL optimizasyon pilotu

9 Aralık 2026. **EC-10 sonucu PARTIAL.** Genel kaynak izi, kritik ve kritik-yakını yol çıkarımı, üç ayrı modülde aday, tek ve birleşik çekirdek RTL ispatı ve eşit bütçeli mapped karşılaştırma çalıştı. Referans çekirdek korundu. Tam çekirdek RTL→mapped ve nihai fiziksel sign-off açık. [Sabit deney bütçesi](../artifacts/ec10/20261209-cv32e40p/budget.json) · [Bağımsız karşılaştırma](../artifacts/ec10/20261209-cv32e40p/comparison.json).

## Kaynak izi ve zamanlama

Slang elabore instance ve portları, Yosys src, hdlname, scopename ve scopeinfo kayıtlarıyla bağlandı. Kaynak dosya ve ifade aralığı kendi snapshot’ındaki SHA-256 ile doğrulandı. Farklı parametre ve instance bağlamları ayrı kaydedildi. Aynı kaynak diliminden etkilenen her instance’ta dönüşüm önerisi ve tip denetimi yeniden kontrol edildi.

Native sentez reçetesi önceki mapped Verilog, JSON, stat ve ABC ara snapshot’larını bayt düzeyinde yeniden üretti. Canonical export sonrasında ayrı scope snapshot’ı alındı. Kısa ve uzun Verilog export’ları yeniden okundu. Port ve hücre pinlerinin tamamı, sabitler dahil, bit düzeyinde karşılaştırıldı. Gerçek hiyerarşiden yeniden kurulan bağlantılarla **37.321 mapped hücre ve 25 elabore instance** bağlandı. [Exact sentez ve export](../artifacts/ec10/20261209-cv32e40p/capture/receipt.json).

Mapped hücrenin aday ifade ilişkisi, native fan-out ve generic koninin gerçek modül/state sınırındaki karşılığıyla kuruldu. EXACT, doğrudan taşınan native hücrede birebir aralık. MULTIPLE, birden fazla destekli bölge. INFERRED, tek dolaylı bölge. UNRESOLVED, ifade kanıtı yetersiz. GENERATED, bağı doğrulanan yeni fiziksel hücre. Rapor her hücre için artefakt SHA, tip ve pinler, instance, RTL modülü ve dosya, kaynak aralığı, ifade, bölge kimliği ve eşleştirme yöntemini kaydeder.

| Zamanlama kapsamı | Bölge ilişkisi bulunabilen | UNRESOLVED | GENERATED |
|---|---:|---:|---:|
| Arşivdeki kritik 17 hücre | 1 MULTIPLE, 1 INFERRED | 15 | 0 |
| Mapped seçili yolların 345 hücresi | 56 MULTIPLE, 25 INFERRED | 264 | 0 |
| Placement/CTS seçili yolların 568 hücresi | 74 MULTIPLE, 28 INFERRED | 407 | 59 |

Arşivdeki debug_req_i → instr_addr_o[2] yolunun 17 hücresi controller, IF, prefetch controller ve OBI instance’larına kesin bağlandı. 15 hücrenin RTL ifade aralığı açık. Bu kapsam, B kolunda kullanılan prefetch mux ilişkisinin dolaylı olduğunu gösterir. [Hücre, pin ve ifade kanıtları](../artifacts/ec10/20261209-cv32e40p/timing-provenance.json).

OpenSTA dört I/O ve kayıt yol sınıfı için setup ve hold’u ayrı çıkardı. Varsayılan 10 endpoint/grup ve en kötü slack’ten 0,25 ns bant, her sınıf ve analiz için ayrı uygulandı. 92’şer raporlanmış yoldan 59’u mapped ve 80’i placement/CTS bandına girdi. Limit dolan gruplar raporda işaretlendi. Start/end, launch/capture saat ilişkisi ve kenarları ile pin ve arc kayıtları native çıktıya bağlı. Pre-synthesis STA ölçülmedi. [Mapped OpenSTA](../artifacts/ec10/20261209-cv32e40p/mapped/receipt.json) · [Placement/CTS tekrar-okuma](../artifacts/ec10/20261209-cv32e40p/physical/receipt.json).

Küçük native kontroller farklı parametre ve tekrarlı instance, flatten, iki ifadenin paylaşılan mantığa birleşmesi, kullanılmayan ifadenin silinmesi, makro/include sınırı ve üretilmiş hücre sınıfını sınadı. Değiştirilmiş terminal bağlantısı ve stale kaynak SHA reddedildi. İsteğe bağlı **serve --timing-report** seçeneği, sürümlü **GET /v1/timing-analysis** uç noktasını sunar. Yerel test yetkisiz istekte 401, yetkili istekte 200 ve dosyayla birebir JSON verdi. [Native kontroller](../tests/test_ec10_provenance.py) · [API veri sözleşmesi örneği](../artifacts/ec10/20261209-cv32e40p/api-report.json).

## Sabit havuz ve formel akış

181 uygulanabilir katalog seçeneğinin 4’ü gözlenen yol bölgeleriyle ilişkilendi. Ortak üç adaylık havuz ilk aday PPA ölçümü öncesinde source SHA, span ve iki seçim kararıyla sabitlendi. İki kolun bütçesi birer mapped EDA idi. A kolu EC-08 yapısal sıralamasını, B kolu setup önceliği, kritik slack ve tekrar eden kaynak izi kanıtını kullandı. c01 mevcut aday olarak korundu. [Donmuş havuz ve seçim](../artifacts/ec10/20261209-cv32e40p/pool.json).

| Aday | Dönüşüm | Modül RTL | Modül RTL→mapped | Entegre çekirdek RTL, tanımlı reset |
|---|---|---|---|---|
| A · decoder | 12 bit sıfır karşılaştırmasını reduction yapma | PASS | PASS, kombinasyonel specialization | PASS |
| B · prefetch controller | Branch seçicisini olumsuzlayıp mux kollarını değiştirme | PASS | NOT_RUN, durumlu modül | PASS |
| Tam tarama · register file | Okuma mux seçici ve kol değişimi | PASS | NOT_RUN, durumlu modül | PASS |
| Birleşik A+B | İki farklı RTL dosyasına atomik düzenleme | PASS, bağımsız tekrar | Birleşik mapped kapısı açık | PASS, bağımsız tekrar |

Üç aday ve birleşim yeniden Slang tip/kapsam denetimi aldı. Yosys SAT, değişen modüllerde bütün çıkışları, çocuk girişlerini, next-state, saat ve reset işlevlerini sınadı. Değişmeyen modüllerin pin grafiği ve init bilgisi eşleşti. Her adayın gerçek çekirdek snapshot’ında bağımsız başlangıçlı FF/latch yakınsaması tanımlı düşük-faz reset sözleşmesi altında yeniden doğrulandı. Birleşik sonuç, tekil adayların PASS durumlarını devralmak yerine yeni native ispatlarla oluşturuldu. [Dört adayın formel ve entegrasyon kanıtları](../artifacts/ec10/20261209-cv32e40p/pilot-v2/study.json) · [Kombinasyonel decoder mapped kanıtı](../artifacts/ec10/20261209-cv32e40p/decoder-leaf/results.json).

İlk native kaynak koşusunda pre-flatten temizliği reset hücre biçimini değiştirdi ve reset envanteri ERROR verdi. Reset checkpoint’i EC-09’un gerçek process/flatten sırasına geri alındı, modül incelemesi ayrı checkpoint’te sürdürüldü. [İlk hata kaydı](../artifacts/ec10/20261209-cv32e40p/pilot.log).

## Mapped sistem karşılaştırması

| Tasarım | Setup slack (ns) | Reg→reg setup (ns) | Hold slack (ns) | Standard-cell alanı (µm²) |
|---|---:|---:|---:|---:|
| Referans | +0,683806 | +3,065910 | −5,485157 | 52.216,598 |
| A · decoder | +0,683806 | +3,065910 | −5,485157 | 52.216,598 |
| B · prefetch | +0,679948 | +3,026780 | −5,500456 | 52.220,322 |
| Register file | +0,681767 | +3,065953 | −5,485157 | 52.168,452 |
| Birleşik A+B | +0,679948 | +3,026780 | −5,500456 | 52.220,322 |

A ve B birer mapped değerlendirme ve birer doğrulanmış çekirdek kaynak adayı üretti. B’nin sistem setup payı **3,858 ps**, reg→reg setup payı **39,130 ps** ve hold payı **15,299 ps** daha düşüktü. Alan **3,724 µm²** arttı. Register file alanı **48,146 µm²** azaltırken sistem setup payını **2,039 ps** düşürdü. Global en kötü setup yolu bütün tasarımlarda debug_req_i → instr_addr_o[2]. Reg→reg ve hold uçları native kayıtlarda mevcut.

Decoder’ın yerel mapped proof’u iki tarafta geçti. Yerel alan **326,116 µm²** ve veri varışı **3,070 ns** olarak aynı kaldı. A çekirdeği referans mapped Verilog’unu bayt düzeyinde yeniden üretti. Birleşik mapped Verilog B ile aynı. Prefetch ve register file için ayrı durumlu blok PPA’sı ölçülmedi. [Alan, süre, yol uçları ve karşılaştırma](../artifacts/ec10/20261209-cv32e40p/comparison.json).

## Tek placement/CTS tanısı

B adayı R1 ile aynı OpenROAD placement, CTS, reset tamponlama, setup/hold onarımı ve 10 ns placement RC profiline alındı. Tek fiziksel EDA hakkı bu tanı içindi ve eşit bütçeli A–B mapped kıyasına katılmadı.

| 10 ns placement/CTS | R1 referans | B · prefetch |
|---|---:|---:|
| En düşük setup slack | +0,379073 ns | +0,423517 ns |
| En düşük hold slack | +0,001874 ns | +0,011857 ns |
| Setup ve hold WNS/TNS | 0 / 0 ns | 0 / 0 ns |
| OpenROAD yuvarlanmış hücre alanı | 55.334 µm² | 55.350 µm² |

Bu placement koşusunda setup payı referanstan **44,444 ps**, hold payı **9,983 ps** yüksek ölçüldü. B, mapped→onarılmış fiziksel netlist bağlantı ispatı ve artefakt bağını geçti. Yedi hold tamponu eklendi. Routing, çıkarılmış parazitik ve ICG timing arc qualification açık. Tam RTL→mapped ispatı açık olduğundan fiziksel sonuç tanısal kaldı ve seçim **referansı koru** oldu. [B OpenROAD native logu](../artifacts/ec10/20261209-cv32e40p/critical-placement/openroad.log) · [B fiziksel artefakt doğrulaması](../artifacts/ec10/20261209-cv32e40p/critical-placement/formal_and_timing_audit.json).

## Maliyet ve kabul

Exact mapping 10,18 s, Slang 0,41 s, paired native export 5,83 s, iz birleştirme 6,38 s. Tam tarama için 3 mapped değerlendirme, birleşim için 1 ek mapped değerlendirme, decoder için 2 küçük yerel mapping/ispat ve B için 1 placement/CTS. Üç aday ve birleşik akış 73,96 s, placement 41,00 s sürdü. A ve B’nin sonuçları ortak sabit havuzdan okundu. Yeni kanıt dizini arşivleme öncesi yaklaşık 686 MiB gördü. Yedi yeni native dosya açılmış SHA-256’ları tekrar doğrulanarak kayıpsız arşivlendi ve yaklaşık 223 MiB yer kazanıldı. [Kayıpsız arşiv SHA kaydı](../artifacts/ec10/20261209-cv32e40p/lossless-native-archive.json).

| Kabul ölçütü | Sonuç |
|---|---|
| Genel amaçlı RTL kaynak izi | **PARTIAL**. Güvenilir native pin/hiyerarşi bağı, sınırlı ABC sonrası ifade kapsamı. |
| Instance ve ifade bölgesi eşleştirme | **PASS** kontrollü tasarımlarda ve 25 çekirdek instance’ında. Gerçek kritik yolda 15 ifade çözülmedi. |
| Gerçek kritik/kritik-yakını yol analizi | **PASS**. Dört yol sınıfı, ayrı setup/hold, mapped ve placement/CTS. |
| Kritik yol odaklı bölge seçimi | **PASS**. Dolaylı kanıt, önceden sabit seçim. |
| Çok modüllü aday ve çekirdeğe entegrasyon | **PASS**. Üç modül, üç tekil aday ve birleşik snapshot. |
| Çoklu değişikliği birlikte doğrulama | **PASS**. A+B yeniden formel ve mapped STA aldı. |
| Sistem optimizasyon karşılaştırması | **PASS**. Tek mapped EDA/kol, B üstünlük göstermedi. |
| Formel ve fiziksel kabul | **PARTIAL**. Reset kapsamlı RTL PASS. B placement tanısal. Tam RTL→mapped ve sign-off açık. |

EC-09-R2 geçmişi, açık 82 bitlik feedback ve CG-C PARTIAL durumu korundu. Yeni EC-09 revizyonu, LLM deneyi, kapsamlı arayüz değişikliği ve multicore çalışması başlamadı. EC-11 açılmadı. SCI-E özgün yöntemi seçilmiş sayılmadı.

## Tekrar denetleme

```bash
source scripts/environment.sh
ec10_root=artifacts/ec10/20261209-cv32e40p
ec10_mapped=artifacts/ec09/20261208-c01-core/technology/reference-v2
ec10_physical=artifacts/ec09_r1/20261209-c01-closure/physical/reference-reset
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec10_pilot "$ec10_root" "$ec10_mapped" "$ec10_physical"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec10_provenance "$ec10_root" "$ec10_mapped" "$ec10_physical" \
  --top cv32e40p_top --output-dir artifacts/ec10/reproduced-provenance
```

Bağımsız arşiv tekrarında çalışma süresi alanı dışında zamanlama ve kaynak izi raporları eşleşti. Aday havuzu ve native kanıtlar mevcut deney deposunda `ec10_fe3d3d1ebe1c10498d` kimliğiyle kayıtlıdır. Tarihsel ve yeni kayıtların kaynak bilgisi yerel kimlik doğrulamalı serviste tutulur. [API kabul kaydı](../artifacts/ec10/20261209-cv32e40p/api-acceptance.json).

## Regresyon

Tam `bash scripts/run_checks.sh` kod 0 ve PASS_WITH_WARNINGS verdi. **804 Python testi** hata, başarısızlık ve atlama olmadan geçti. 15 JavaScript testi ve son API koduyla gerçek Chromium’da 22 rota geçti. Bilinen Chromium odak kararsızlığı iki EC-10 koşusunda görülmedi, EC-09-R2’deki kayıt açık. Yedi teknoloji karşılaştırması EC-09-R2 ile birebir aynı, 14 mapped/binding ve yedi negatif kaynak replay PASS. 341 upstream dosya doğrulandı ve 8.150 tarihsel dosyada aynı altı metadata ERROR açık. CG-C PARTIAL. [Tam koşu](../artifacts/validation/20261209T152627Z_4/summary.json) · [Regresyon denetimi](../artifacts/validation/20261209T152627Z_4/ec10_regression_audit.json) · [Son Chromium](../artifacts/ec10/20261209-cv32e40p/browser-final/browser-summary.json) · [Makine kabul kaydı](../artifacts/ec10/20261209-cv32e40p/acceptance.json).
