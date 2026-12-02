# Native durum olay kuralları — 26 Kasım 2026

CV32E40P'nin kaynak envanterindeki **181 hücre/2438 state bitinin native gözlemleri için dört yerel geçiş kuralı ailesi base case + tümevarımla PASS** verdi. Bu kurallar ek assert olarak tam kaynak/native hizalama miter'ına taşındı: **base24 PASS, induction 60 s TIMEOUT**. CG-C **PARTIAL** kalır. Kaynak/native state hizalamasında daha önce kanıtlanan 1 bitlik kapsam bu deneyle 2438 bite yükseltilmez.

[Gerçek deney](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/results.json), [ilk girdi/kanıt mühürü](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/first_binding.json), [bağımsız kanıt denetimi](../artifacts/state_event_laws/development/20261126/core_2_audit.json).

## Eklenen altyapı ve sözleşme

[Generic motor](../rtl_engine/state_event_laws.py) mevcut alignment kaydını ve ilk SHA'larını doğrular. Kaynağın gerçek `$adff/$dff/$dlatch` hücrelerindeki her D/Q/clock/reset/enable biti aynı hazırlıkta korunan alias'lar üzerinden native modele çözülür. Bu yerel eşleme gizli alias'ları da kullanabilir; farklı elaborasyonlardan bit ID veya üretilmiş FF adı taşınmaz. Eksik/çelişkili/X-Z eşleme reddedilir.

Her state bağlantısı için yalnız bir gözlem output'u eklenir. Hücreler, bağlantılar, fiziksel portlar ve mevcut init nitelikleri değişmez. Planın yeniden türetilmesi ve gözlemler çıkarıldıktan sonraki tam JSON karşılaştırması denetlenir. Kaynak core envanteri 180 asenkron FF hücresi/2437 bit ve bir latch/1 bittir. Aynı native model yardımcı örnekleme kayıtlarıyla 726 global FF/5240 bit içerir; yeni gözlem portları bu sayıyı değiştirmez. Bu sayımlar fiziksel alan değildir.

Her lemma yalnız **tek native model** üzerinde çalışır. Fiziksel girişler her global adımda serbesttir; F4-B çevre varsayımları bu yerel ispatlara eklenmez. İlk adımdan sonra geçerli olan harness history biti DUT başlangıcını sınırlamaz. Diğer modele Q eşitliği, clock enable veya başka iç durum assume edilmez; state cutpoint veya forcing yoktur.

Global örnek t için kurallar:

| Aile | Assert edilen ilişki |
|---|---|
| reset | Reset şimdi veya önceki örnekte etkinse Q, kayıtlı reset değeridir. |
| sample | Uzatılmış reset etkin değilken seçilmiş saat kenarı varsa Q, önceki D örneğidir. |
| hold | Uzatılmış reset etkin değilken seçilmiş saat kenarı yoksa Q, önceki Q örneğidir. |
| latch | Latch açıkken Q mevcut D; kapalıyken önceki Q örneğidir. |

Pozitif/negatif saat ve reset kutupları, sıfır dışı reset değeri, iki latch kutbu ve resetsiz DFF küçük gerçek Yosys/SBY kontrolleriyle sınanır. Resetin önceki örneğinin de kullanılması, `clk2fflogic` olay modelinin bir özelliğidir; IEEE dört-değerli/timing eşitliği veya araç qualification'ı iddia edilmez. [Yosys uygulaması ve model açıklaması](https://github.com/YosysHQ/yosys/blob/main/passes/sat/clk2fflogic.cc) bağlam sağlar; bu deneyin kanıtı güncel web kodu değil, sabit araçlarla üretilmiş gerçek JSON ve native loglardır.

## Gerçek sonuçlar

Yerel lemalar: **depth4 base + tümevarım**, her faz için 60 s dış bütçe. Dört adımlık base tek başına kabul değildir; her ailede induction da tamamlanmıştır. Tam hizalama deneyi ayrı **depth24/60 s** ayarını kullanır. Bu bütçeler önceki depth24/120 s deneyiyle yöntem hız karşılaştırması değildir.

| Kontrol | Native sonuç | Duvar süresi |
|---|---|---|
| reset, 180 FF hücresi | PASS; base + induction | 6.627432 s |
| sample, 180 FF hücresi | PASS; base + induction | 16.596231 s |
| hold, 180 FF hücresi | PASS; base + induction | 13.740823 s |
| latch, 1 hücre | PASS; base + induction | 4.824420 s |
| Altı etkinleşme cover'ı | PASS; dört VCD | Ayrı cover fazında kayıtlı |
| Kasıtlı Q gözlem inversion'ı | FAIL; bilinen reset tanığı | Özgün RTL bug'ı değil |
| Bütün state + 13 fiziksel çıkış/113 bit hizalaması | base24 PASS, induction TIMEOUT | 60 s dış bütçe |

Yerel proof logları: [reset](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/reset/prove.log), [sample](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/sample/prove.log), [hold](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/hold/prove.log), [latch](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/latch/prove.log). [Tam hizalama base](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/strengthened_alignment/prove/engine_0/logfile_basecase.txt), [induction](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/strengthened_alignment/prove/engine_0/logfile_induction.txt).

Gerçek sürüm çağrıları: [Yosys 0.70+219 / git5053d0e26](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/reset/tools/yosys.log), [SBY v0.70-9-g79fc9ed](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/reset/tools/sby.log), [Bitwuzla 0.9.1](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/laws/reset/tools/bitwuzla.log). Yeni araç veya PDK kurulmadı. Bu deney sentez/teknoloji ölçümü üretmez; CPU/RSS ölçülemeyen alanlarına sayı atanmaz.

Cover'lar reset/reset bırakılması, veri örnekleme, değeri koruma ve latch açık/kapalı etkinleşmesidir. Aynı iz birden fazla hedefi karşılayabildiğinden **altı hedef/dört iz** vardır. Bunlar serbest native girişlerle yerel etkinleşme örnekleridir; F4-B reset cover'ı, özgün kaynak replay'i, genel boot veya liveness kanıtı değildir.

Negatifte yalnız ilk FF'nin ek Q gözlem bitine inverter konur. Auditor bunu kaldırınca JSON'un özgün gözlenen modelle aynı olduğunu doğrular. [Gerçek FAIL](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/negative/prove.log), [VCD](../artifacts/state_event_laws/runs/20261126T174420Z_83415618/negative/prove/engine_0/trace.vcd): adım1, gözlenen1/beklenen0. Ayrı okuyucu resetin şimdiki/önceki değerlerini, history geçerliliğini, vektör genişliğini, bilinen bitleri ve kesintisiz başlangıç prefix'ini denetler. Eksik veya bilinmeyen değer doldurulmaz; sonuç UNKNOWN olur. `original_rtl_replay=NOT_RUN`, `functional_rtl_disproof=false` kalır. Veri örnekleme FF'sini bozan ayrı gerçek negatif de küçük testlerde FAIL verir.

## Tam modele taşıma ve sınırlar

Yalnız aynı gözlenen modeldeki canonical property için gerçek native base+induction PASS, ilk native sonuç/input/log SHA bağları ve tam aile kapsamı doğrulandıktan sonra lemalar tekrar **assert** edilir. Miter'da bütün eski state ve fiziksel çıkış assert'leri korunur; F4-B root0011/reset/dış giriş/fairness varsayım listesi aynıdır. Lemalar assume yapılmaz. Default source/native qualification, F4, PPA/post-map, aday seçimi ve SQLite şemaları değişmez.

Bağımsız denetim 132 ilk girdi/kanıt dosyasını, dört canonical lemma miter'ını, altı cover hedefini, negatif gözlem kapsamını ve tam miter'ı doğruladı. Kanıt bütünlüğü PASS, üst ispat TIMEOUT olarak ayrı saklanır. Her koşu yeni UUID dizinine yazılır; eski native dosyalar yeniden üretilmez.

İlk keşif koşusunda yerel base depth24 kullanıldı; reset/latch PASS, sample/hold TIMEOUT oldu. Negatif VCD okuyucusunun SMTBMC'nin son, sinyal değeri içermeyen adım işaretini eksik frame sanması nedeniyle bu eski sürücü koşusu **ERROR** kaydetti. [İlk kayıt](../artifacts/state_event_laws/runs/20261126T174126Z_714c349a/results.json) korunur. Okuyucu yalnız tamamen boş son işareti atlar; kısmi frame, yanlış genişlik, bilinmeyen bit veya gerçek adım boşluğu reddedilmeye devam eder. Depth4 base+tümevarımlı yeni koşu ayrı kayıttır; eski TIMEOUT/ERROR sonuçları değiştirilmedi.

Yeni 46 test [gerçek araçlarla geçti](../artifacts/state_event_laws/development/20261126/tests_6.xml). İlk hedefli koşulardaki dizin hazırlama, testte fazladan harness assert'ini sayma ve son VCD işaretini okuma hatalarının logları artifacts altında korunur; RTL veya proof varsayımları gevşetilmedi.

## Tam regresyon ve korunmuş ölçümler

Yeni `bash scripts/run_checks.sh` **kod0/PASS_WITH_WARNINGS** verdi: **570 test** (524 önceki +46 yeni), failures/errors/skipped=0; pytest XML süresi **555.233 s**. [Pytest](../artifacts/validation/20261126T174440Z_3/pytest.log), [XML](../artifacts/validation/20261126T174440Z_3/pytest.xml), [temel özet](../artifacts/validation/20261126T174440Z_3/summary.json), [PPA/tarihsel karşılaştırma](../artifacts/validation/20261126T174440Z_3/event_regression_audit.json).

Yedi karşılaştırılabilir teknoloji çiftinde bütün metrikler öncekiyle aynı; **14 mapped/binding PASS ve yedi gerçek kaynak negatif replay** korundu. Core generic sayımları 24795/24938, lint tanıları 236 olarak kaldı. Bu blok ölçümleri tam-core PPA veya yeni optimizasyon kazancı değildir. Temel komutun dış core-event/state-boundary pilotları NOT_RUN; bu belgedeki ayrı yeni olay-kuralı deneyi TIMEOUT olarak saklanır.

341 upstream dosya doğrulandı. [Önceki alignment](../artifacts/state_event_laws/development/20261126/previous_alignment_audit.json) ve [bölüm kanıtları](../artifacts/state_event_laws/development/20261126/previous_partition_audit.json) değişmedi. Önceki 8150 dosyalı tarihsel listede **8144 eşleşme ve aynı altı yardımcı Git metadata istisnası** vardır; ek tarihsel fark yoktur. Devralınan tarihsel bütünlük **ERROR** onarılmadı. Regresyon ve yeni native kanıt denetimi PASS, bu ayrı tarihsel hata ERROR olarak raporlanır. [Önceki olay](EC01_CORE_FORMAL_DIAGNOSTICS.md).

## Tekrarlama ve sonraki kapı

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_event_laws --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --depth 24 --lemma-depth 4
bash scripts/run_checks.sh
```

İlk komut yeni koşuda kod2/TIMEOUT verdi. Yerel kanıtlar tam kaynak/native temsil ilişkisini veya referans/adayı core eşdeğerliğini henüz kapatmaz. `source_equivalence`, `normalization_equivalence`, `full_core_acceptance`, `physical_output_proof` NOT_RUN; measurement NOT_RUN, best/comparison_key null ve optimization_success false kalır. Aynı koşudaki state+fiziksel çıkış yükümlülüğü TIMEOUT ayrıca saklanır.

Sıradaki kapı, kaynak ve native modeller arasındaki D/clock/reset örnekleme geçmişi ve reset sonrası hizalama öncüllerinin bağımsız assert yükümlülükleridir. Tek-model geçiş yasalarının kapanması çapraz-model bileşimin kapanması değildir. CG-A/B önceki kapsamlarında PASS, CG-C PARTIAL, CG-D/E NOT_RUN. SCI-E algoritması seçilmedi; bu standart doğrulama mühendisliği bilimsel özgünlük olarak sunulmaz. LLM/UI/RAG/multicore veya araştırma politikası geliştirilmedi.
