# Çekirdek clock-gating/reset entegrasyon ispatı sözleşmesi

İlk taslak: 27 Ekim 2026; güncel kabul: 1 Aralık 2026. **CG-A ve izole CG-B uygulandı; CG-C PARTIAL, sınırsız core proof TIMEOUT. CG-D/E yalnız izole sleep + 8-bit gated kayıt probunda PASS; tam-core entegrasyonları NOT_RUN.** [Root-clock/teknoloji kanıtları](ROOT_CLOCK_TECHNOLOGY_VALIDATION.md), [clock-gate](CLOCK_GATE_VALIDATION.md), [sleep/gate](SLEEP_UNIT_VALIDATION.md), [envanter/decoder](CORE_INTEGRATION_FEASIBILITY.md), [core olay/bütçe v1](CORE_EVENT_VALIDATION.md), [scan bağımsız v2](CORE_EVENT_NORMAL_FETCH.md). Genel `verify-sequential` latch/türetilmiş saat reddini korur; platform kapıları bu genel sınırı genişletmez. Aşağıdaki tarihli kayıtlar kendi dönemlerinin sonuçlarıdır.

## 1. Sabit kaynak ve mevcut kanıt

Platform CV32E40P v1.8.3, commit `360d272898d81806be3377193870dbf83a3ea79f`; [341 dosyalık kaynak kilidi](../configs/cv32e40p_source.lock.json). İlk kapsam `FPU=0`, `ZFINX=0`, `COREV_PULP=0`, `COREV_CLUSTER=0`, `NUM_MHPMCOUNTERS=1` profiline bağlıdır. FPU/cluster veya başka konfigürasyonlar bu kapsamda doğrulanmış sayılmaz.

İncelenen kilitli birincil kaynaklar:

- [Entegrasyon belgesi](../third_party/cv32e40p/docs/source/integration.rst): `rst_ni` aktif düşük asenkron reset; scan clock-gate enable; simülasyon hücresi sentez için kullanılmaz, teknolojiye uygun hücre gerekir.
- [Sleep unit belgesi](../third_party/cv32e40p/docs/source/sleep.rst): startup/reset sırasında ve fetch-enable öncesi dahili clock-gating; WFI uyku/uyanma ve dış saat durdurma koşulları.
- [Sleep unit RTL](../third_party/cv32e40p/rtl/cv32e40p_sleep_unit.sv): ungated saatle güncellenen sticky fetch-enable/busy durumları, `clock_en`, gated clock çıkışı ve `core_sleep_o`.
- [Core RTL](../third_party/cv32e40p/rtl/cv32e40p_core.sv), [top RTL](../third_party/cv32e40p/rtl/cv32e40p_top.sv): ungated/gated saat ve reset bağlantıları; top içindeki FPU kapıları parametreye bağlıdır.
- [Upstream simülasyon clock-gate modeli](../third_party/cv32e40p/bhv/cv32e40p_sim_clock_gate.sv) ve [yerel generic model](../platforms/cv32e40p/cv32e40p_clock_gate.sv): düşük seviyede geçirgen latch, `en_i | scan_cg_en_i` ve AND çıkışı. 31 Ekim CG-A sonucu, bu iki dosyanın yalnız açık dört fazlı/yerleşmiş dijital gözlem sözleşmesinde eşdeğerliğini kanıtlar; teknoloji hücresi ve bütün olay sıralamaları kapsamı değildir.

[Decoder pilotu](CV32E40P_DECODER_PILOT.md) yalnız blok eşdeğerliği, tek dosya değişimi, proof/core SHA bağı, instance/isimlendirilmiş bağlantı, lint/elaborasyon ve generic sentez kanıtı sağlar. [Post-map blok kontrolü](POSTMAP_VALIDATION.md) de çekirdek clock-gating ispatı değildir.

Saat kapsamı yalnız dokümandaki genel açıklamadan çıkarılmaz: kilitli core RTL, ungated `clk_i` sinyalini sleep unit yanında ID-stage'e, oradan controller'a da aktarır. [ID-stage bağlantısı](../third_party/cv32e40p/rtl/cv32e40p_id_stage.sv), [controller RTL](../third_party/cv32e40p/rtl/cv32e40p_controller.sv). FPU kapalı mevcut elaborasyonda clock-gate instance'ı `cv32e40p_top/core_i/sleep_unit_i/core_clock_gate_i` olarak bulunur. CG-C’nin ilk fizibilite adımında bu tüketiciler ve desteklenen bütün state hücrelerinin bağlantıları native hiyerarşiden çıkarıldı; tek saat varsayımıyla portları birleştirmek doğru değildir. Envanter tek başına core olay ispatı sağlamaz.

## 2. Ayrı kabul kapıları

| Kapı | Kapsam | Gereken somut kanıt | Durum |
|---|---|---|---|
| CG-A | Yerel generic clock-gate modeli ↔ upstream simülasyon modeli | Sürümlü dört fazlı sözleşme; base+tümevarım, sekiz cover ve özgün kaynak replay; üç gerçek negatif FAIL/replay | PASS; referans COMBDLY tanısı açık kabul, temiz lint değil |
| CG-B | `COREV_CLUSTER=0` izole sleep unit + clock-gate | Doğrudan tüm çıkışlarda base+tümevarım; 15 cover/özgün RTL replay; üç gerçek negatif ve iki çevrim durmuş saat sırasında ek reset FAIL/replay | PASS; kaynak bağlı tanılar açık, core/ISA/ICG/STA kapsamı değil |
| CG-C | Seçilmiş blok için çekirdek entegrasyon sözleşmesi | Top/clock/reset/çevre, kaynak ve instance bağları; doğrudan core proof veya öncülleri ispatlanmış compositional proof | PARTIAL: envanter/leaf PASS; v2 scan-independent normal fetch/özgün replay PASS, fiziksel negatif FAIL; sınırsız safety proof induction TIMEOUT |
| CG-D | Dışarıdan durdurulabilen root clock | Root-clock duruş/yeniden başlatma olay modeli, wake-up ve çevre yükümlülükleri; CG-B'den ayrı varsayımlar | İzole sleep + 8-bit gated probe PASS: base+tümevarım, sekiz cover/replay, iki gerçek negatif; tam-core NOT_RUN |
| CG-E | Teknoloji clock-gate hücresi | Gerçek teknoloji modeli/bağlantısı, mantıksal model eşdeğerliği ve uygun generated-clock/STA kısıtları | Aynı probe + Nangate45 CLKGATETST_X1 PASS: kaynak/actual mapped proof/replay ve generated-clock STA; tam-core/sign-off/power NOT_RUN |

CG-A/B'nin tamamlanması CG-C/D/E veya tam çekirdek/ISA/cluster kabulü değildir. Sadece derleme başarısı, sınırlı BMC, erişim cover'ı veya bir blok PASS'i üst kapıyı tamamlamaz.

## 3. İlk dijital zaman modeli önerisi

CG-A/B için başlangıç önerisi, F4-B'nin dört fazlı olay modelini temel alır: parent saat `0,0,1,1`; veri/enable/scan değişimleri yalnız sabit düşük/yüksek fazlarda, saat kenarlarında sabit. Her olaydan sonra yerleşmiş dijital değerler örneklenir. Bu **öneridir**; yeni harness uygulanıp kaynak RTL replay ile uyuşmadan kabul edilmiş sözleşme sayılmaz.

31 Ekim kabul ayrımı: bu önerinin **yalnız CG-A için** sürüm 1 uygulaması [manifestte](../configs/cv32e40p_clock_gate_validation.json) sabitlendi. Reset portu yoktur; DUT latch başlangıcı keyfîdir. Karşılaştırma ilk düşük gözlemden sonra, faz 1'den itibaren yapılır. Saat yüksekken enable/scan değişimi serbesttir; çıkış düşük fazda yakalanan değeri tutmalıdır. SBY `multiclock on`/`clk2fflogic` ile çalışır. Sekiz cover ve pozitif cover izlerinin tamamı özgün iki kaynakta Icarus ile tekrarlandı. CG-B'nin reset/çevre ve iç enable davranışı bu küçük harness'e eklenmiş sayılmaz.

Ardından uygulanan CG-B v1 adaptörü [pilot manifesti](../configs/cv32e40p_sleep_pilot.json) ve [model girdisi](../configs/cv32e40p_sleep_event_validation.json) ile ayrı kimlik taşır. F4-B'nin dört faz/reset/giriş ve özgün RTL replay yardımcılarını kullanır; genel sıralı modelin kapsamını genişletmez. Başlangıçta iki tam parent reset çevrimi (8 mikro-adım), sonra sabit fazlarda tekrar assertion ve yalnız düşük faz 1'de deassertion vardır. DUT FF/latch başlangıçları keyfî kalır; gözlem reset başlangıcından sonra başlar. Dört cluster-only giriş 0'a bağlıdır; fetch/busy/wake/scan ve sonraki reset hareketleri zaman sözleşmesi içinde serbesttir. Parent durması ve cluster=1 ayrı kapsamlardır.

CG-A'nın giriş enable'ı için faz varsayımı CG-B'nin **iç** `clock_en` sinyaline taşınmaz. Bu sinyal ungated FF'lerden parent kenarında da değişebilir. CG-B upstream sleep+upstream gate ile aynı sleep+generic gate'i baştan sona doğrudan ispatlar; CG-A sonucu bir varsayım-kapanışı veya compositional core teoremi olarak kullanılmaz. CG-A bağımlılığı gerçek dosya kimliği ve kendi model sözleşmesiyle ayrıca kayıtlıdır.

Asenkron reset sleep FF'lerini parent/gated kenarı olmadan temizler. Gate latch resetlenmediğinden, başlamış bir yüksek gated pulse reset assertion sırasında tamamlanabilir; anında gated=0 dayatılmaz. Ayrıca scan test override'ı açıkken `core_sleep_o=1` ve gated saat=1 birlikte erişilebilir. Safety ve cover'lar bu gerçek RTL davranışlarını korur. Bir cover, iki tam çevrim durmuş çıkıştan sonra reseti gösterir; bağımsız ek negatif hedef, aynı koşulda senkron-reset bozulmasını gerçek karşı örnek/replay ile doğrular. Bu test amaçlı hedef ana tüm-adım/tüm-çıkış eşdeğerlik koşulunu daraltmaz.

- Parent clock ilk alt kapsamda düzenli çalışır; **derived clock'un durması serbesttir**. Bütün saatler hep çalışıyormuş gibi soyutlama yapılmaz.
- Gate latch'i resetlenmez ve ilk iç değeri keyfîdir. İlk gözlem öncesi parent'ın düşük olduğu ve latch'in gerçek girişini örnekleyebildiği olaylar açıkça modellenmelidir; iç latch veya DUT durumu sıfırla doldurulmaz.
- Core/sleep FF resetleri aktif düşük/asenkron kalır. Başlangıç reseti ve gözlem başlangıcı ayrı yazılır; tekrar reseti parent fazı sabitken, derived clock durmuşken de sınanır.
- İlk öneride reset bırakılması sabit düşük parent fazına alınır; bu bir dijital çevre varsayımıdır. Fiziksel reset synchronizer, recovery/removal veya metastabilite doğrulaması değildir.
- CG-A'da `en_i` ve `scan_cg_en_i` veri girişidir. Parent yüksekken bunların değişmesi latch çıkışını aynı yüksek faz içinde değiştirmemelidir; düşük fazda sonraki parent kenarına yansıyabilir.
- CG-B'de `clock_en` DUT içinden üretilir; iç enable'a çevre varsayımı konmaz. Dış fetch/busy/wake/scan verileri açık port ve faz kurallarıyla modellenir.
- Zero-cycle gözlemsel eşdeğerlik korunur; latency değişikliği veya farklı geçerli olay sıralaması için başka sözleşme gerekir. Fiziksel glitch/pulse width veya analog zamanlama iddiası yapılmaz.

Mevcut F4-A'nın tek-posedge modeliyle latch'i kaldırmak, asenkron reseti `async2sync` ile gizlemek, gate enable'ı 1'e bağlamak veya düşük/ yüksek seviyeleri yalnız aynı clock kenarında görmek bu kabulün yerine geçmez. Gerekli çok-olaylı destek ayrı sürümlü giriş/sonuç şeması ve gerçek RTL olay replay'iyle geliştirilecek.

## 4. Safety, cover ve ilerleme ayrımı

CG-A için önerilen kontroller: parent düşükken gated çıkış düşük; parent yüksekken tutulan enable değişmez; scan enable düşük fazda etkili olur; iki modelin gated-clock dalga şekli her gözlemde aynı olur. Nonblocking/blocking güncelleme farkları ancak açık olay/yerleşme modeli altında karşılaştırılır.

CG-B için önerilen cover'lar: resetten çıkış, fetch-enable sonrası gated kenar oluşması, aktiften uykuya geçiş, birden fazla parent çevrimi boyunca gated-clock duruşu, wake sonrası yeniden kenar, scan override ve gated-clock durmuşken yeniden reset. Bunlar sonlu erişim kanıtlarıdır; genel ilerleme veya liveness değildir.

Safety deneylerinde fairness varsayımı başlangıçta **yoktur**. Sürekli uyku veya gelmeyen wake girdisi başarı zorlamasıyla dışlanmaz. İleride ilerleme iddiası seçilirse parent clock'un sürmesi, wake/response gelmesi ve varsa protokol varsayımları ayrı, gerekçeli bir liveness sözleşmesine taşınır.

COREV_CLUSTER=1 için upstream çevre şartları farklıdır; `pulp_clock_en_i`/IRQ/debug/OBI response kuralları ayrı incelenmeden CG-B sonucu o parametreye genişletilmez. Root clock'un dışarıdan durması CG-D işidir; dört fazlı düzenli parent modeli bu davranışı kapsamaz.

## 5. Negatif kontroller ve durum politikası

İlk uygulamada gerçek hata kontrolleri gerekir: latch'i kaldırıp enable'ı doğrudan AND'e bağlama; scan enable'ı yok sayma; latch örnekleme fazını değiştirme; downstream asenkron reset duyarlılığını kaldırma. Her FAIL uygun olay modelinde erişilebilir karşı örnek ve özgün RTL/modeller üzerinde replay ile doğrulanmalıdır.

Base case+tümevarım ve gerekli erişim kontrolleri olmadan PASS; yalnız induction trace veya eksik/bilinmeyen girişle FAIL verilemez. UNKNOWN, TIMEOUT, ERROR, SKIPPED ve NOT_RUN ayrı saklanır. Replay parent/derived clock olaylarını, reset/enable/scan girişlerini ve örnekleme fazını denetler; iç state zorlanmaz.

## 6. Ölçüm, kaynak bağları ve uygulama sınırı

Her kapı kaynak/konfigürasyon/araç/model/varsayım SHA'ları ve proof kapsamını kaydedecek. Çekirdeğe kullanılan kaynaklar gerçekten kanıtlanan blok/model snapshot'larına bağlanmalı; bağlantı, parametre aktarımı ve değişmeyen dosyalar ayrıca denetlenmelidir. Child parametre metadatası yoksa değer uydurulmaz.

Genel Nangate45 fonksiyonel importunda bazı clock-gate hücreleri eksik iç pin fonksiyonu nedeniyle atlanır. Post-map kontrolü kullanılan hücreyi eksik modelle kabul etmez. 1 Aralık özel CG-E profili gerçek CLKGATETST_X1 statetable/state_function/pin rollerinden tam binary model üretip kaynak ve actual mapped proof/replay ile denetler; genel import tarifini gevşetmez. Generic latch/AND alanı teknoloji ICG, clock tree veya fiziksel güç sonucu değildir. Bu yerel teknoloji kabulü tam-core ICG/STA kapsamına genişletilmez.

CG-A/B ardından CG-C envanter/decoder ve [bütün-top olay fizibilitesi](CORE_EVENT_VALIDATION.md) uygulandı. İkinci deney, iç busy/wake'e CG-B faz öncülü aktarmadan gerçek 13 fiziksel çıkış/113 biti ve dört gözlemi doğrudan karşılaştırır. İlk iki reset çevrimi ve dış veri fazları açık; iç state eşitliği varsayılmaz. İsteğe bağlı güçlendirme gerçek state ilişkisini ek assert olarak sınar; base+tümevarım yükümlülüğünü kaldırmaz. Native sınırlı temel kontrol geçti, tümevarım TIMEOUT kaldı. Bu bütçede core eşdeğerliği veya yardımcı invariant ispatlanmış değildir. Sonraki iş tümevarım darboğazı ve ölçeklenebilir verification backend fizibilitesidir; kapatılmamış öncüller veya induction-only izlerle CG-C PASS/işlevsel FAIL verilmez. CG-D/E ve SCI-E yöntem seçimi ayrı açık kapılardır; LLM/arayüz/RAG/multicore uygulamasına geçilmez.

1 Kasım v2 kapısı: [normal-fetch cover ve kaynak denetimi](CORE_EVENT_NORMAL_FETCH.md), scan'in başlangıçtan hedefe kadar hep 0 olduğu ve fetch kaydının gerçek gated yükselen kenardan önce 1 olduğu izi doğruladı. Bu bir cover hedefidir; güvenlik varsayımları v1 ile aynı kalır. V1 normal-fetch'i geçmişte sağlamış sayılmaz. Word-SMT mevcut proof'ta induction TIMEOUT; frozen v1 üzerinde --syn model hazırlamada, PDR30/PDR120 solver aşamasında TIMEOUT verdi. Bu backend tanıları core PASS veya bilimsel yöntem seçimi değildir.

1 Kasım durum sınırı kapısı: [yerel geçiş/reset paketi](STATE_BOUNDARY_VALIDATION.md) 176 state hücresi/2388 Q bitini gerçek alias'larla eşler; ortak Q girdili ayrı stateless kesitte veri/kontrol/çıkış fonksiyonlarını sınar. Bu yerel önermenin ortak-Q girdisi, core miter'ına başlangıç/iç-state assume ekleme izni değildir. Bağımsız başlangıçlı gerçek state modellerinde Q ve kontrol eşitliği yalnız bounded reset prefix'inde assert edilir. Sınırsız saat-geçmişi/latch olay bileşimi henüz mekanik olarak kapanmadığından yerel paket PASS'i CG-C PASS'e yükseltilmez. Kesit negatifindeki keyfî Q girdisi özgün core'da erişilebilir sayılmaz; yalnız cut-model replay ile yerel çürütmedir. Doğrudan core proof'un TIMEOUT hükmü korunur.

## 8 Kasım native history yerel öncülleri

Dört tek-model native sample/gate/transparent/hold assert lemaları PASS'tir. Bunlar source/native ortak başlangıç veya state hizalaması değildir. Gerçek bütün fiziksel çıkış köprüsünde ek assert denemesi base24 PASS/induction TIMEOUT kalmıştır; CG-C PARTIAL, CG-D/E NOT_RUN değişmez. [Öncüller ve kanıtlar](NATIVE_HISTORY_VALIDATION.md).

## 26 Kasım kaynak/native state adayı

Tüm 181 raw state hücresi/2438 Q biti ve 13 fiziksel çıkış/113 bit için aynı F4-B altında bağımsız başlangıçlı source/native assert deneyi base 24 PASS/induction TIMEOUT verdi. İki reset cover/özgün replay ve fiziksel negatif/replay tamamlandı. Bu aday unbounded invariant değildir; CG-C PARTIAL, CG-D/E NOT_RUN. [Kanıt ve sınırlar](STATE_ALIGNMENT_VALIDATION.md).

## 26 Kasım bağımlılık bölümlemesi

3 clock/reset grubu bağımsız değildir; D/control grafiği 7 source SCC verir. İki tam modelde bir-bit fetch source/native ilişkisi native base+induction PASS, büyük 2367-bit hedef TIMEOUT, 70 bit açık öncülle NOT_RUN. Bu yerel bank physical-output/core kabulü değildir; CG-C PARTIAL, CG-D/E NOT_RUN kalır. Gözlem bozulması negatifi işlevsel RTL FAIL'i olarak kullanılmaz. [Bağlar ve kanıt](ALIGNMENT_PARTITIONS_VALIDATION.md).

## 1 Aralık yerel root-clock/teknoloji kapısı

CG-D/E tablodaki dar kapsamda kapanmıştır; bu kararın dayanağı [gerçek proof, cover/replay, netlist ve STA kayıtlarıdır](ROOT_CLOCK_TECHNOLOGY_VALIDATION.md). Root clock düşük/yüksek seviyede süresiz durabilir, fairness yoktur; ilk iki reset çevrimi açıktır. İç busy yalnız ek assert gözlemidir, assume değildir. Nangate45 actual macro + 17 hücreli probe alanı63.042 µm², root10 ns/generated clock ve açık quarter-cycle SDC altında max/min slack +1.363944/+0.050887 ns. Koşullar değiştirilerek teknoloji üstünlüğü iddia edilmez. Sınırsız core hizalaması yeni guard'lı tanıda base24 PASS/induction180 s TIMEOUT; CG-C PARTIAL ve tam-core root-clock/ICG/PPA/ISA kabulü açık kalır. 645-test regresyon geçti; SCI-E algoritması seçilmedi.

## 1 Aralık state-port öncülleri

Kaynak ve native modellerin ayrı geçiş bankaları, ayrı saat-latch tutarlılığı ve açık Q-eşitliği öncüllü83-bit latch-D/1-bit gated-CLK ilişkileri [gerçek araçla sınandı](STATE_IMPLICATIONS_VALIDATION.md). Koşullu teoremdeki Q öncülleri kapalı state invariant'ı değildir; assume yapılamaz veya cover ile kapatılmış sayılamaz. Bütün eski joint yükümlülükleri korunarak yalnız ek assert deneyi base24 PASS/induction180 s TIMEOUT kaldı; CG-C PARTIAL. CG-D/E'nin yerel kabulü korunur; tam-core STA/PPA/ISA kabulü açılmaz.
