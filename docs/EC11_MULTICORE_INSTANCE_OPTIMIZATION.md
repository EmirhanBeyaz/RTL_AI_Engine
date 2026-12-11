# EC-11 — Çok çekirdekli RTL optimizasyonu ve ortak instance yönetimi

EC-10’un referansı koruma kararı başlangıç koşuluydu. EC-11, CV32E40P FPU=0 yapılandırmasında eski aday düzenlemelerini yeni elabore instance’lara bağlar. Motorun genel amaçlı planlayıcısı CV32E40P adı veya portu bilmez. Platforma özel çekirdek, saat, reset ve veri yolu sözleşmeleri pilot sürücüsündedir. [Genel planlayıcı](../rtl_engine/instance_optimization.py) · [Pilot](../scripts/run_ec11.py).

## Kaynak modeli ve etkiler

Slang/Yosys hiyerarşisinde modül tanımı kaynak konumuna, her specialization elabore yoluna bağlıdır. Kapalı kaynak snapshot’ı ve port imzaları kullanılır. SV include/define içeriği snapshot girdisidir. Üretilen adayın kapsamı native RTLIL modül tanımları ve üst instance tipi bağlantılarıyla gerçekleştirilir. Parametre/generate elaboration sabitlenir. Çıktı olarak RTLIL ve üretilmiş Verilog verilir. RTLIL yeniden içe aktarılarak native terminal grafiği ve init doğrulanır. Üretilmiş Verilog yeniden içe aktarma kanıtı ayrıca sınırlıdır.

Shared, ilgili tanımın tüm elabore örneklerini kapsar. Instance-specific yalnız seçilen örneği ve gerekli üst specialization’ı değiştirir. Hybrid, ortak compressed decoder ve çekirdeğe özel prefetch/register file düzenlemelerini birleştirir. Plan, doğrudan değişenleri, yeniden bağlanan üst hiyerarşiyi ve yapısal olarak korunan örnekleri gösterir. Korunan tanımın fiziksel instance bağlantısı ve davranışı sisteme ait bileşimsel ispatla değerlendirilir.

Yerel bearer-token API, donmuş katalog için `GET /v1/instance-catalog` ve `POST /v1/instance-impact` sağlar. İstek biçimi `{policy, scope: {kind, id}, edits: [{operation, policy, scope: {kind, id}}]}`. Kapsam türleri `entire-design`, `module-definition`, `single-instance`, `instance-group` ve `selected-core`. Katalog `serve --instance-report <dosya>` ile açıkça sağlanır. Aday üretme ve EDA deneyi pilot/backend katmanında yürür. HTTP uç noktası değişiklik önizlemesi verir. [Gerçek API kabulü](../artifacts/ec11/20261209-cv32e40p/api-acceptance.json) · [Sabit katalog](../artifacts/ec11/20261209-cv32e40p/independent/instance-report.json).

## Test mimarisi ve formel kapsam

A tasarımında aynı clock/reset altında iki ayrı CV32E40P bulunur. Hart kimlikleri 0 ve 1, instruction/data ve IRQ/debug/fetch portları ayrı. B’de instruction, IRQ ve debug ayrı kalır, data istekleri tek outstanding işleme izin veren ortak round-robin hakeme bağlanır. Hakem slave grant gecikirse seçimi saklar ve cevabı kabul edilen sahibine yönlendirir. Köle cevabı grant çevriminden sonra gelir; çevre resetten önceki isteği reset sonrasında cevaplamaz. Grant bekleyen master isteği ve payload’ı tutar. Bu modelde cache coherence, SMP ve işletim sistemi kabulü yoktur. [Ortak veri portu](../platforms/cv32e40p/cv32e40p_shared_data.sv) · [Formel protokol denetleyicisi](../platforms/cv32e40p/cv32e40p_shared_data_properties.sv).

D1 iki decoder’ı, D2 yalnız core 0 decoder’ını, D3 yalnız core 1 decoder’ını değiştirir. D4 iki decoder’la birlikte core 0 prefetch controller ve core 1 register file düzenlemesini içerir. Her değişiklikte yeni Slang elaboration ve yerel SAT ispatı vardır. Değişmeyen çocuklar, üst tanımlar ve bağlantılar native terminal grafiğiyle denetlenir. Her çekirdeğin başlangıç yakınsaması, aktif reset altında yerleşmiş düşük root saati fazında ayrı kontrol edilir. Bu sonuç ilgili ikili model ve reset kapsamına aittir.

Hakemin ilk koşusunda base 12 PASS, induction UNKNOWN. İkinci koşuda monitor/DUT state ilişkileri ve bekleyen isteğin tutulması assertion ile ispatlandı; base ve induction PASS. Beş cover ve iki kasıtlı bozuk arbitration/cevap yönlendirme deneyi native iz üretti. [İlk koşu](../artifacts/ec11/20261209-cv32e40p/interconnect/results.json) · [İkinci koşu](../artifacts/ec11/20261209-cv32e40p/interconnect-r2/results.json).

Quad-core yalnız elaboration ve change-impact kontrolü aldı. D4 eşdeğeri altı doğrudan etki verdi. [Quad fizibilitesi](../artifacts/ec11/20261209-cv32e40p/quad-analysis.json).

## 10 ns Nangate45 timing ve alan

S0 ve S1, EC-09’un hash bağlı tek çekirdek ölçümleridir. S0 37.321 hücre ve 52.216,598 µm², S1 37.325 hücre ve 52.215,268 µm². Çok çekirdekli koşuların caps, I/O gecikmeleri, saat periyodu ve Liberty köşesi aynı; iki gerçek ICG çıkışı için iki generated clock kullanıldı. Top I/O port listeleri topolojiye göre oluşturuldu. Multicore reçetesi, yerel ispatla bağlı native snapshot’tan başlar. Tek çekirdek ve çift çekirdek kardinalite oranı bu reçete ve topoloji farkını içerir.

| Topoloji | Koşu | Hücre | Alan µm² | En düşük setup ns | En düşük hold ns |
|---|---|---:|---:|---:|---:|
| Bağımsız | D0 | 75.403 | 105.262,318 | +0,641851 | −5,483584 |
| Bağımsız | D1 | 75.710 | 105.440,006 | +0,624208 | −5,511271 |
| Bağımsız | D2 | 75.690 | 105.407,288 | +0,622126 | −5,511271 |
| Bağımsız | D3 | 75.707 | 105.442,134 | +0,624208 | −5,511271 |
| Bağımsız | D4 | 74.893 | 104.454,476 | +0,647928 | −5,469999 |
| Ortak veri | D0 | 75.623 | 105.773,570 | +0,678107 | −5,488997 |
| Ortak veri | D1 | 75.831 | 105.560,770 | +0,668814 | −5,490589 |
| Ortak veri | D2 | 75.900 | 105.627,270 | +0,668686 | −5,490589 |
| Ortak veri | D3 | 75.841 | 105.576,198 | +0,668814 | −5,490589 |
| Ortak veri | D4 | 75.196 | 104.967,324 | +0,585765 | −5,473125 |

On koşuda setup WNS/TNS 0, hold WNS ve TNS negatif. Bağımsız D4 alanı 807,842 µm² azaltırken setup payı 6,077 ps yükseldi. Ortak veri D4 alanı 806,246 µm² azalttı, setup payını 92,342 ps düşürdü. Ortak veri hakeminin flatten öncesi ayrımında 174 hücre ve 256,158 µm² gözlendi. Dört yol sınıfı, setup/hold ayrımı, 0,25 ns kritik-yakını bant, sınırlı yol listesinin kapsaması ve örneklenmiş core/hakem uçları JSON’da. Çekirdek ya da ifade izi çözülemeyen hücrelerin kaydı açık bırakıldı. Dört D0/D4 mapped netlist, OpenSTA’ya verilen gerçek Verilog’un yeniden içe aktarımıyla native pin grafiğine birebir bağlandı. ABC sonrası özgün RTL ifade izi bu pilotta UNRESOLVED. [Native ölçüm ve köken özeti](../artifacts/ec11/20261209-cv32e40p/timing-results.json).

### Bağımsız D0/D4 placement ve CTS

| Koşu | Minimum setup ns | Minimum hold ns | Setup/hold WNS/TNS | Hücre alanı µm² |
|---|---:|---:|---:|---:|
| D0 | +0,199234 | +0,007878 | 0 / 0 / 0 / 0 | 112.379 |
| D4 | +0,155802 | +0,002927 | 0 / 0 / 0 / 0 | 111.243 |

OpenROAD’de aynı 570 µm kare die, Nangate45 ve placement RC kullanıldı. İki tasarım da mapped→CTS ve mapped→onarılmış netlist terminal bağı ile OpenSTA timing kapsamını geçti. Hold onarımı sonrası D4 yaklaşık 1.136 µm² daha küçük, minimum setup payı 43,432 ps ve minimum hold payı 4,951 ps daha düşük. Routed parazitik, fiziksel sign-off ve tam ICG ark kabulü açık. Ortak veri tasarımları mapped seviyede kaldı. Kritik ve kritik-yakını yollarda D0 için 137, D4 için 118 yeni fiziksel hücre GENERATED olarak bağlandı. [Placement ve CTS sonuçları](../artifacts/ec11/20261209-cv32e40p/placement-cts.json) · [Üretilen hücrelerin kanıtı](../artifacts/ec11/20261209-cv32e40p/placement-provenance.json).

## Kabul ve açık yükümlülükler

| Kabul alanı | Sonuç |
|---|---|
| Hiyerarşi, parametreler, kapsam ve etki analizi | PASS. Bağımsız tasarımda 51, ortak veri tasarımında 52, quad elabore hiyerarşide 101 kayıt. |
| Üç politika, instance specialization ve korunan taraflar | PASS. Native RTLIL niyeti ve bağlantısı doğrulandı. |
| Modül, single-core bağlamı ve çift çekirdek kaynak RTL | PASS. Yerleşmiş düşük-faz reset profilinde bileşimsel; her çekirdekte 2.366 kalan asenkron reset FF biti ve sleep latch kontrol edildi. |
| Ortak veri arbitrajı ve cevap yönlendirme | PASS. Son SBY base/induction, cover ve iki native negatif. |
| RTL→mapped | NOT_RUN bu çift çekirdekler için; önceki tam çekirdek PARTIAL. |
| Alan ve timing | Ölçümler PASS, mapped hold FAIL. İki bağımsız placement/CTS koşusu ilgili fiziksel model kapsamında PASS. |
| Timing instance ilişkisi / özgün ifade kaynağı | PARTIAL. D0/D4 terminal bağı PASS; ifade çözünürlüğü açık. |
| API | PASS katalog, etki önizlemesi ve bearer doğrulama. HTTP üzerinden optimizasyon işi başlatma açık. |
| Quad-core | PASS elaboration ve etki analizi; formel ve fiziksel NOT_RUN. |
| Genel seçim | **PARTIAL, referans seçili.** Tarihsel 82 bit feedback, CG-C, RTL→mapped ve fiziksel sign-off açık. |

[Model ve formel kanıt denetimi](../artifacts/ec11/20261209-cv32e40p/formal-evidence-audit.json) · [Makine kabulü](../artifacts/ec11/20261209-cv32e40p/acceptance.json).

### Tekrar çalıştırma

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_ec11 artifacts/ec11/reproduced
"$RTL_ENGINE_PYTHON" -m scripts.run_ec11_physical artifacts/ec11/reproduced
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
```

İlk EC-11 koşusunda hakem ispatı açık kaldığından ortak veri mapping kapısı bekledi. Sonraki ispat PASS verince mevcut RTL kanıtları kullanılarak aynı beş mapped koşu tamamlandı. Bu çalıştırmalar ayrı kanıt dizinlerinde durur. [Araç sürümleri](../artifacts/ec11/20261209-cv32e40p/tool-versions.txt).

## Regresyon

`bash scripts/run_checks.sh` kod 0 ve PASS_WITH_WARNINGS verdi. 820 Python testi geçti. Yedi tarihsel teknoloji çifti aynı ölçümleri verdi, 14 mapped/binding kontrolü ve yedi özgün RTL negatif replay geçti. Upstream kilidindeki 341 dosya doğrulandı. Tarihsel 8.150 dosyada aynı altı metadata ERROR açık.

15 JavaScript testi geçti. Chromium ilk koşuda bilinen BODY odak hatasını verdi. Arayüz kodu değiştirilmeden yapılan ayrı koşu 22 rotayı geçti, dört ekran görüntüsü kaydetti ve dış istek görmedi. [Ana regresyon](../artifacts/validation/20261209T162607Z_3/summary.json) · [Karşılaştırma ve tarihsel bütünlük](../artifacts/ec11/20261209-cv32e40p/regression-audit.json) · [İlk Chromium logu](../artifacts/ec11/20261209-browser.log) · [Chromium tekrar kanıtı](../artifacts/ec11/20261209-browser-retry/browser-summary.json).

## Kaynak tüketimi ve disk

Başlangıçta 12 mantıksal CPU, yaklaşık 9 GiB kullanılabilir RAM ve 18,22 GiB boş disk vardı. On mapping komutu toplam 144,96 s, on iki STA komutu 117,53 s, iki OpenROAD placement/CTS komutu 163,62 s sürdü. Ölçülen alt süreçlerde toplam CPU zamanı 947,16 s, en yüksek RSS yaklaşık 788 MiB. Python regresyonu 869,49 s sürdü ve bu alt süreç toplamına dahil değil. [Kaynak denetimi](../artifacts/ec11/20261209-cv32e40p/resource-usage.json).

On Slang AST dosyası kayıpsız arşivlendi. 0,695 GiB ham içerik 0,031 GiB oldu. Sıkıştırılmış verilerden geri okunan içerik ilk SHA-256 ile doğrulandı ve 0,664 GiB yer açıldı. Kapanışta 11,22 GiB boş alan, 81,21 GiB proje, 76,09 GiB artefakt ve 4,43 GiB EC-11 ana kanıt dizini ölçüldü. Kaynak snapshot’ları, formel sonuçlar, mapped ve fiziksel netlistler, replay kayıtları ve Git korunuyor. [Bakım tablosu](../artifacts/ec11/20261209-cv32e40p/storage-maintenance.json) · [Bütünlük ve SQLite denetimi](../artifacts/ec11/20261209-cv32e40p/artifact-integrity-audit.json) · [Son karşılaştırma](../artifacts/ec11/20261209-cv32e40p/final/comparison.json).
