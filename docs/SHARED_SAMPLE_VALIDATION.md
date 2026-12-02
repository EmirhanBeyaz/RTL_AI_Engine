# Ortak giriş örnekleri ve koşullu gate geçiş kuralları — 27 Kasım 2026

Gerçek CV32E40P kaynak/native modellerinde **204 yardımcı-Q karşılaştırması base12+tümevarım PASS** aldı. Ayrı gate olay deneyi dört kural için base16+tümevarım PASS verdi; üçü açık veri/geçmiş eşitliği koşullarına bağlıdır. **Tam joint base24 PASS / induction90 s TIMEOUT** kaldı. CG-C PARTIAL; önceki 1/2438 mimari state ispat kapsamı genişlemedi. Bu çalışma optimizasyon veya tam çekirdek kabulü değildir.

## Motora eklenen kapsam

[shared_samples.py](../rtl_engine/shared_samples.py), iki ayrı flat/global-FF modülün aynı parent primary input'una bağlı girişlerinden örnek alan kayıtları bulur. Eşleme çocuk port adının benzerliğine dayanmaz: gerçek parent bağlantı biti ve doğrudan giriş/bit düzeyinde NOT ifadesi kullanılır. İç D/Q veya üretilmiş gated clock eşitliği eşleştirme öncülü yapılmaz. İç parent telleri bu ilk kapsamda seçilmez. Aynı input'u örnekleyen yinelenmiş FF'ler de açık karşılaştırmalar olarak kaydedilir.

API `prepare_projection` ile beklenen input SHA'sını denetler; tek okunan payload'dan değişmez özel kopya, uygulama kopyası, projection ve sürüm1 plan üretir. `load_projection` ilk plan/model/uygulama SHA'larını ve deterministik türetimi yeniden denetler. Dolu dizin üzerine yazılmaz. Bilinmeyen/muğlak bağlantı, input'u süren hücre, çoklu sürücü, işlenmemiş saatli state, hiyerarşik DUT ve ayrılmış ad çakışması reddedilir. Bu bir normalizer veya genel source qualification API'si değildir.

Projection orijinal DUT hücrelerini, bağlantılarını, init değerlerini ve mevcut portlarını korur; yalnız gözlem output'ları ekler. Parent'ın eski assert/cover yükümlülükleri bu bağımsız alt ispat için plan içinde açıkça listelenerek çıkarılır. **Bütün eski assume hücreleri aynen korunur**, yeni iç assume eklenmez. İki bağımsız DUT başlangıcı eşitlenmez. Yeni `valid` biti yalnız harness gözlem geçmişidir; ilk global örnekten sonra karşılaştırma başlar. Native PASS yalnız seçilmiş yardımcı kayıtlara aittir; `affects_parent_acceptance=false`, source/full-core NOT_RUN ve yeni mimari state ispat katkısı0 kalır.

Negatif kontrol yalnız yeni karşılaştırma gözleminin bir bitini tersler; DUT veya upstream RTL değiştirilmez. Yeni modül genel motora CV32E40P adı/portu yerleştirmez; pilot dosya/instance profili deney sürücüsündedir. Mevcut F4/qualification/ölçümv6/post-map/SQLite sözleşmeleri değiştirilmedi.

## Sabit gerçek IP girdisi ve sonuçlar

Girdi önceki [normalizasyonun ilk ledger'ı](../artifacts/gated_clock_closure/development/20261127/helpers_feedback_width_112322_c9a9fb6f/input_binding.json) içindeki `normalized.json` dosyasıdır; ilk SHA'lar koşudan önce yeniden denetlendi. Tam kaynak/native modelleri korunur; bir core state cutpoint'i veya ortak-Q girişi üretilmez. F4-B clock0011, reset prefix'i ve dış giriş varsayımları aynı kalır.

204 karşılaştırma, 22 ifade grubudur: dört doğrudan root-clock örneği, bir terslenmiş root-clock örneği, 180 terslenmiş reset örneği ve 19 IRQ giriş örneği. Yinelenmiş kayıtlar nedeniyle bu sayıyı fiziksel FF sayısı, alan veya mimari state bitleriyle karıştırma.

| Deney | Gerçek hüküm | Süre |
|---|---|---:|
| Ortak primary-input örnekleri | PASS, base12+tümevarım | 9.585019 s |
| Reset sonrasında seçilmiş örneğin0/1 gözlemi | PASS, iki cover | 15.294131 s |
| Bir karşılaştırma gözlemi terslenmiş | Native FAIL, adım1/bit0 | 5.473190 s |
| Eski bütün joint yükümlülükleri +örnek ilişkileri +başlangıç faz yasası | base24 PASS, induction TIMEOUT | 90.001910 s |

[Sonuçlar](../artifacts/shared_samples/runs/20261127T115350Z_cbd1e98e/results.json), [PASS logu](../artifacts/shared_samples/runs/20261127T115350Z_cbd1e98e/positive/check/logfile.txt), [FAIL logu](../artifacts/shared_samples/runs/20261127T115350Z_cbd1e98e/negative/check/logfile.txt), [negatif VCD](../artifacts/shared_samples/runs/20261127T115350Z_cbd1e98e/negative/check/engine_0/trace.vcd), [joint TIMEOUT](../artifacts/shared_samples/runs/20261127T115350Z_cbd1e98e/joint/result.json).

Joint deneyinde projection'ın çıkardığı **her eski fiziksel/Q/D/kontrol/geçmiş assert'i ve cover'ı** geri kondu; yeni örnek ilişkileri de assert olarak kaldı. Daha önce ayrı kanıtlanan başlangıç sayaç/faz yasası da assert edildi. Eski ve yeni assume listeleri aynıdır. Bu eski proof'un sonucunu değiştirmez; taze, ek yükümlülüklü ve ayrı bütçeli bir TIMEOUT kaydıdır.

## Gate geri besleme ve örnekleme kuralları

Gerçek normalize gate geri besleme FF'inin D sürücüsü mux'tur. Kaynak ve native modelde bu mux'un edge seçimi, payload örneği ve önceki geri besleme Q'su bağlantıdan doğrulandı; yalnız ek gözlem portları çıkarıldı. Ayrı wrapper şu özellikleri assert eder:

1. İlk global örnekten sonra iki root-edge gözlemi eşittir.
2. Önceki adımda en az bir latch açık ve iki gerçek D gözlemi eşitse, mevcut payload örnekleri eşittir.
3. Önceki adımda iki edge de0 ve iki feedback Q eşitse, mevcut feedback Q eşittir.
4. Önceki adımda iki edge de1 ve iki payload örneği eşitse, mevcut feedback Q eşittir.

**İç veri/geçmiş eşitlikleri assume değildir; koşullu assert'lerin açık öncülleridir.** Bu öncüllerin tam çekirdekte her zaman sağlandığı bugün kanıtlanmadı. Özellikle latch açıkken enable/scan birleşiminden gelen kaynak/native D eşitliği ve reset sonrası geri besleme hizalamasının bileşimi açık kalır. Koşullu kurallar PASS olsa bile koşulsuz latch-Q/gated-clock veya core eşdeğerliği sonucu çıkarılmaz.

| Deney | Gerçek hüküm | Süre |
|---|---|---:|
| Dört gate olay kuralı | PASS, base16+tümevarım | 16.251495 s |
| Reset sonrası öncül erişimleri | PASS, üç cover; adım8/10 | 20.809941 s |
| Payload karşılaştırma gözlemi terslenmiş | Native FAIL; bağımsız önceki-D/mevcut-payload denetimi | 6.727999 s |

[Yerel PASS](../artifacts/shared_samples/gate_laws/20261127T115618Z_0e75f328/positive/result.json), [cover logu](../artifacts/shared_samples/gate_laws/20261127T115618Z_0e75f328/cover/check/logfile.txt), [negatif FAIL](../artifacts/shared_samples/gate_laws/20261127T115618Z_0e75f328/negative/result.json), [SV sözleşmesi](../artifacts/shared_samples/gate_laws/20261127T115618Z_0e75f328/positive/miter.sv), [açık öncüller](../artifacts/shared_samples/gate_laws/20261127T115618Z_0e75f328/positive/scope.json). Bu deney gömülü tam bağlamın eski assert'lerini çıkartan, açıkça sınırlanmış bir property projection'ıdır; tam joint sonucu değildir.

Son birleşik deneme bu dört yerel assert'i,204 ortak örnek ilişkisini ve başlangıç faz yasasını **eski bütün joint yükümlülükleriyle birlikte** çalıştırdı. Yeni koşul assume edilmedi; DUT hücre/init ve eski assume/physical/Q/D/geçmiş assert'leri korundu. Sonuç **base24 PASS / induction120 s TIMEOUT**, süre120.002007 s. [Birleşik sonuç](../artifacts/shared_samples/combined/20261127T120638Z_875f825c/result.json), [ham log](../artifacts/shared_samples/combined/20261127T120638Z_875f825c/check/logfile.txt), [ilk girdi ve native kanıt denetimi](../artifacts/shared_samples/development/20261127/combined_audit_120931_d1fd6729/audit.json). Bu, yerel kuralları tam bağlama yalnız assert olarak taşımanın mevcut bütçede sınırsız kapanış sağlamadığını gösterir; yeni FAIL, kaynak qualification veya core kabulü değildir.

## Bağımsız kanıt denetimi ve testler

[221 ilk/kanıt dosyasının denetimi](../artifacts/shared_samples/development/20261127/proof_audit_120005_2458dc87/audit.json) ve [hash ledger'ı](../artifacts/shared_samples/development/20261127/proof_audit_120005_2458dc87/evidence_binding.json): bütün native hükümler gerçek SBY durum/loglarından tekrar sınıflandırıldı, private native girdiler ilk girdilerle aynı bulundu. İki negatif iz bilinen/tam genişlikli gözlemlerden bağımsız okundu; eksik veya X/Z değer doldurulmadı. Ortak örnek negatifinde adım1'de yalnız karşılaştırma bit0 farklıdır. Gate negatifinde bir önceki açık/eşit D ve mevcut terslenmiş payload koşulu ayrı hesaplandı. Her iki FAIL de **gözlem kontrolüdür**, işlevsel upstream RTL çürütmesi veya optimizasyon değildir; original RTL replay NOT_RUN kalır.

İki post-reset binary örnek cover'ı ve üç gate öncül cover'ı VCD'deki gerçek değerlerle ayrıca denetlendi. Bu sonlu erişimler, öncüllerin bütün gelecek adımlarda sağlandığının ispatı değildir. İlk audit okuyucusu SMTBMC'nin yalnız step/clock işaretli terminal kaydını gerçek veri örneği sayıp KeyError verdi; böyle terminal kayıtlar atlandı, kısmi veya bilinmeyen gerçek örnekler hâlâ reddedilir. [İlk başarısız audit logu](../artifacts/shared_samples/development/20261127/audit_new_proofs.log) korunur; native model/log/VCD değiştirilmedi.

[17 yeni test](../tests/test_shared_samples.py) hedefli koşuda geçti: farklı parent tellerinin adla eşlenmemesi; iç tellerin öncül yapılmaması; bağımsız0/1 init'in korunması; ters giriş örneği; hatalı/ambiguous modellerin reddi; ilk seal/scope müdahalesi; gerçek SBY PASS, cover ve gözlem FAIL. [Hedefli log](../artifacts/shared_samples/development/20261127/targeted.log), [XML](../artifacts/shared_samples/development/20261127/targeted.xml).

Gerçek araç çağrıları Python3.12.3, Yosys0.70+219/git5053d0e26, SBYv0.70-9-g79fc9ed ve Bitwuzla0.9.1 kaydetti. Executable SHA'ları deneylerden önceki gözlemle aynı bulundu. [Araç kayıtları](../artifacts/shared_samples/development/20261127/tools/versions.json). Yeni araç, model veya kütüphane kurulmadı. Tablodaki süreler EDA işlem süreleridir; donanım gecikmesi veya yöntemler arası hız kazancı değildir.

Yeni `bash scripts/run_checks.sh` **kod0/PASS_WITH_WARNINGS** verdi: **624 test** (607 önceki+17 yeni), failures/errors/skipped=0; XML süresi565.172 s. [Pytest](../artifacts/validation/20261127T115356Z_4/pytest.log), [XML](../artifacts/validation/20261127T115356Z_4/pytest.xml), [tam özet](../artifacts/validation/20261127T115356Z_4/summary.json), [regresyon/tarihsel denetim](../artifacts/validation/20261127T115356Z_4/shared_samples_regression_audit.json).

Yedi gerçek teknoloji çiftinin bütün metrikleri önceki607-test koşusuyla aynı; **14 mapped/binding PASS ve yedi özgün kaynak negatif replay** korundu. Core generic24795/24938 ve236 lint tanısı aynı. Tam-kontrol dışındaki eski ek core-event/state-boundary pilotları NOT_RUN'dır; bu belgedeki yeni bağımsız joint deneyi TIMEOUT olarak ayrıca korunur. Alan/STA altyapısında yeni optimizasyon kazancı veya tam-core PPA ölçüldüğü iddia edilmez; güç ölçümü yoktur.

341 upstream dosya kaynak kilidiyle tekrar doğrulandı. Eski8150 ledger'da8144 dosya eşleşti; aynı altı yardımcı Git metadata ERROR'u dışında ek fark yoktur. Denetimin `regression_status=PASS` ile `historical_integrity=ERROR` ayrımı korunur; bu nedenle ayrı audit komutu kod2 verir. Ana `run_checks.sh` kod0'dır. Eski byte'lar geri yüklenmedi veya hash listesi değiştirilmedi. [Audit logu](../artifacts/shared_samples/development/20261127/regression_audit.log).

## Tekrarlama ve sonraki iş

```bash
.venv/bin/python -B -m pytest tests/test_shared_samples.py -q
.venv/bin/python -B -m artifacts.shared_samples.development.20261127.run_core
.venv/bin/python -B -m artifacts.shared_samples.development.20261127.prove_gate_transitions
.venv/bin/python -B -m artifacts.shared_samples.development.20261127.prove_combined
bash scripts/run_checks.sh
```

Dated sürücüler dondurulmuş girdileri denetleyip yeni timestamp/UUID dizinlerine yazar. Genel core/source kabul CLI'si değillerdir; native hüküm sonuç JSON'unda okunur, sürücünün işlem bitiş kodu tam-core kabulü değildir. Platforma özgü çıkarım bu deneyde kalır; generic API yalnız ortak primary input örneklerini destekler.

Sonraki iş, latch açıkken D/enable kaynak/native eşitliğinin ve feedback başlangıç ilişkisinin öncüllerini gerçek tam bağlamda kapatmaktır. Yalnız bundan sonra sınırsız joint/source qualification ve CG-C kabulü tekrar değerlendirilebilir. CG-D root-clock duruşu, CG-E teknoloji ICG/gated-clock STA ve tam-core PPA açıktır. Araştırma algoritması seçilmedi; LLM/strateji/UI/HKL/RAG/multicore uygulaması başlatılmadı.
