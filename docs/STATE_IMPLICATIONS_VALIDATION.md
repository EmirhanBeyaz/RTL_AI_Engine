# State portu öncülleri ve iki taraflı geçiş kuralları

1 Aralık 2026, CG-C devamı. **Kaynak/normalize modellerde 12 yerel yükümlülük PASS; genel motora bit düzeyinde koşullu state-port ispatı eklendi. Tam joint base24 PASS / induction180 s TIMEOUT, CG-C PARTIAL.** Yeni koşullu sonuçlar 83 mimari state bitinin eşitliğini ispatlamaz; önceki 1/2438 kapsamı kendiliğinden genişlemez. SCI-E algoritması seçilmedi.

## Motora eklenen işlem

[state_implications.py](../rtl_engine/state_implications.py), ilk SHA ile bağlı cross-history ve kaynak state envanterinden bir `D`, `CLK`, `ARST` veya `EN` portunu besleyen Q bitlerini çıkarır. Bit kimlikleri kaynak JSON'una aittir; başka elaborasyonun bit numarası kopyalanmaz. Q sınırında durur; eş genişlikli mux/bit işlemleri/routing dışında bütün hücre girişlerini konservatif toplar. X/Z sabitlerini bilinen0 yapmaz; bağımlılık metadata'sında kaydeder ve gerçek model formal araca gider.

`derive_role_obligation` hedef/port/genişlik/guard ve Q indekslerini kapalı kaynak zincirinden türetir. `role_implication_miter` önermeyi yeniden türetir, ortam ve arayüzü denetler; öncül/guard/kapsam değişikliğini reddeder. Oluşturduğu miter önermenin SHA'sını da taşır. `verify_role_proof` gerçek native hükmü, ilk girdi kopyalarını, canonical miter'ı, model/port bağlarını, paketli Q ile hücre başına Q gözlemlerinin eşleşmesini ve evidence SHA'larını tekrar doğrular.

Matematiksel kapsam, `ready ∧ Q_dependencies_equal ∧ observation_active ⇒ target_gold = target_gate` biçimindedir. Q eşitliği bir **assert öncülüdür**, input/internal assume değildir. Eşitlik öncülünü bağımsız kapatmadan bu koşullu teoremden koşulsuz state/çekirdek eşdeğerliği çıkarılamaz.

Latch-D yalnız iki taraftan en az biri açıkken karşılaştırılır. Kapalı gözlem kolunda kullanılan0 karşılaştırma maskesidir; DUT state'i, ilk durum veya eksik VCD verisi doldurulmaz. Q, reset veya saat eşitliği varsayıma çevrilmez. Bu ayrı property projection'ında üst deneyin koşulsuz fiziksel/state karşılaştırması çalıştırılmış sayılmaz. Zaman/reset/çevre assume listesi mevcut F4-B ile aynıdır.

Bu işlem mevcut EDARunner/native JSON/SBY backend'ini kullanır. Yeni sonuç önermesi v1 `conditional_state_role_obligation`, pilot v1 `cv32e40p_conditional_role_pilot` olur. Genel evaluate/verify-sequential, PPA v6/backendv2/post-mapv1 ve SQLite şeması değişmedi. Kaynak/core/normalizasyon kabulü NOT_RUN, best/comparison_key null, optimization_success false kalır. Öncül çıkarımı standart proof mühendisliğidir; seçilmiş araştırma algoritması değildir.

## Gerçek CV32E40P pilotu

[Profil](../configs/cv32e40p_role_implications.json), önceki normalizasyonun ilk SHA zincirini ve cross-history receipt'ini sabitler. Upstream v1.8.3 referansına yazılmaz. IP'ye özgü hücre adları profildedir; genel modül CV32E40P isimlerini içermez. [Sürücü](../scripts/run_cv32e40p_role_implications.py) yeni UTC/UUID dizini, kaynak öncesi/sonrası doğrulama, model/uygulama snapshot'ı, gerçek pozitif/cover/negatif proof üretir. Boş, yinelenen veya yol içeren hedef adları başarıya dönüşmez.

| Hedef | Açık öncül | Gerçek hüküm |
|---|---|---|
| Latch-D | Gözlem açıkken 9 hücrenin seçilmiş 83 Q biti eşit | Base12+tümevarım PASS |
| Gated CLK | Tek latch-Q biti eşit; aynı F4-B reset/başlangıç koşulu | Base12+tümevarım PASS |

Her hedefte beş cover PASS: reset sonrası, yeniden reset, aktif öncül, aktif öncülde hedef0 ve hedef≠0. Bu erişim tanıkları öncüllerin bütün gelecekte doğru olduğunu kanıtlamaz. Negatifler yalnız hedef gözlemini tersler; upstream/hardware hücreleri ve init korunur. İkisinde native FAIL ve adım8'de bilinen/tam genişlikli maskeli gözlem farkı doğrulandı; özgün RTL replay NOT_RUN, işlevsel upstream bug iddiası yoktur.

[Gerçek pilot sonucu](../artifacts/transition_closure/tests/20261201T181522Z_38f10421/results.json). Native hüküm PASS ile pilotun negatif beklentisinin karşılanması ayrı tutulur; bunlar optimizasyon başarısı değildir.

| Latch-D öncülündeki kaynak hücresi | Seçilen Q biti |
|---|---:|
| mie_q | 32 |
| alu_operand_a_ex_o | 32 |
| alu_operand_b_ex_o | 12 |
| csr_access_ex_o | 1 |
| csr_op_ex_o | 2 |
| controller debug_mode_q / debug_req_q | 1 + 1 |
| sleep core_busy_q / fetch_enable_q | 1 + 1 |
| Toplam | 83 |

İlk hücre düzeyindeki prototip aynı 9 hücrenin 103 bitini öncül yaptı. Yeni bit düzeyindeki çıkarım ALU-B'nin yalnız 12 bitini seçtiği için 83 bit yeterli oldu; aynı hedef teoremi gerçek araçla yeniden sınandı. İlk testin eski 103 sayısını beklemesi bir assertion hatası üretti; test beklentisi gerçek bağlantılara göre düzeltildi. Önceki başarısız test logu silinmedi. Bu20 bitlik fark donanım alan/kazanç veya20 state bitinin ispatı değildir.

İki frozen native modelde kaynak tarafı 726 global FF/5240 bit, karşı taraf 363 global FF/4877 bit içerir. Bunlar normalizasyon yardımcı kayıtlarıdır; 181 kaynak state hücresi/2438 Q biti veya fiziksel alan ile karıştırılmaz.

## Bağımsız yerel kurallar ve başlangıç tanısı

[İki taraflı geçiş bankası](../artifacts/transition_closure/runs/20261201T174659Z_b017af29/results.json), her modelde ayrı reset/sample/hold/latch ailesini base8+tümevarım ile PASS doğruladı. Her banka 181 kaynak hücresi sözleşmesini kapsar; iki modelin Q başlangıçları eşitlenmez. Bu standalone modellerde çevre assume'u yoktur. [Aktivasyon kontrolleri](../artifacts/transition_closure/activation/20261201T180648Z_833bc645/results.json), model başına altı temsilî reset/reset-release/sample/hold/latch-open/latch-closed hedefini PASS verdi; bu her hücrenin ayrı cover'landığı anlamına gelmez.

[Saat–latch tutarlılığı](../artifacts/transition_closure/clock_consistency/20261201T175126Z_92d251e6/results.json) iki modelde `ready ⇒ gated_clock = root_clock ∧ observed_latch_Q` için base12+tümevarım PASS aldı. Bunlar mevcut F4-B bağlamında tek-model yükümlülükleridir. Generic normalizer clock tüketicisi ile gözlem latch-Q için ayrı yardımcı kayıtlar üretebilir; native_history'deki mevcut seen-low ayrımıyla tutarlıdır, yeni bir bilimsel yöntem değildir.

Bu guard'ın neden gerekli olduğu ayrıca gerçek native izde görüldü: ortam/prefix uygulanmayan adım0'da root=1/reset=1, bütün 2438 Q biti ve iki latch-Q=1 eşitken clock gözlemleri 0/1 ayrıştı. [Tam/bilinen vektörlerin bağımsız denetimi](../artifacts/transition_closure/development/20261201/startup_witness.json), [ham VCD](../artifacts/transition_closure/combinational/20261201T174818Z_92d783f5/controls/check/engine_0/trace.vcd). Bu iz başlangıç root=0/reset prefix'i olan F4-B'yi sağlamaz; core RTL karşı örneği değildir. İlişkiyi assume yapmak yerine doğru kapsamda tek-model ispatı yapıldı.

Aynı çevresiz modelde `bütün Q eşitse ⇒ 13 fiziksel çıkış eşit` koşullu ilişki base2+tümevarım PASS; bütün D için benzer büyük koşul60 s TIMEOUT verdi. [Tanı sonuçları](../artifacts/transition_closure/combinational/20261201T174818Z_92d783f5/results.json). Fiziksel çıkış için koşullu PASS, başlangıç/state hizalamasını veya koşulsuz çekirdek kabulünü kapatmaz.

## Tam joint sonucu ve kalan iş

İlk tam joint, orijinal fiziksel/Q/D/kontrol/geçmiş assert'lerini koruyarak iki geçiş bankasını ekledi: **base24 PASS / induction180 s TIMEOUT**. Sonraki [güçlendirilmiş tam deney](../artifacts/transition_closure/strengthened/20261201T175548Z_afe59b52/result.json), bunlara iki saat tutarlılığı, iki koşullu ilişki (hücre prototipindeki103-bit latch-D öncülüyle), startup fazı ve erken reset-Q ilişkisini yalnız assert olarak ekledi; yine **base24 PASS / induction180 s TIMEOUT**. DUT hücre/init'leri ve bütün eski assume/assert'ler aynı kaldı. Hiçbir lemma assume veya ortak Q girişine çevrilmedi. Daha sonraki 83-bit motor pilotu ayrı bir property projection'ıdır; bu eski joint koşusuna sonradan uygulanmış sayılmaz.

Dolayısıyla yeni koşullu öncüller tek başına kapanış sağlamadı. **CG-C/M2/M5 PARTIAL**; CG-D/E'nin önceki izole probe kabulü korunur, tam-core root-clock/ICG/STA/PPA/ISA/protokol/liveness NOT_RUN kalır.

Sonraki hedef,83 bitlik öncülün açık state/feedback ilişkilerini ve latch başlangıç/örnekleme bileşimini bağımsız ya da birlikte tümevarımlı yükümlülüklerle kapatmaktır. Önceden kanıtlanan fetch bitinin yeni83-bit kümeye dâhil olması, diğer 82 biti kapatmaz. Bağımlılık grafiği veya cover erişimi, döngüsel proof öncüllerini teoreme dönüştürmez. Herhangi bir kısmi PASS parent hükmüne otomatik yükseltilmez.

## Tekrarlama ve testler

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_role_implications
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_state_implications.py
bash scripts/run_checks.sh
```

Yeni 23 kontrol; rol bazında fan-in, konservatif geniş hücre bağımlılığı, X sabitinin korunması, gerçek iki proof/cover/negatif, metadata/öncül/guard/kapsam değişikliklerinin reddi ve hatalı hedef listelerini kapsar. [İlk hedefli test logu](../artifacts/transition_closure/development/20261201/targeted.log) eski 103 beklentisi nedeniyle 1 başarısız/21 başarılıdır; [ek konservatif fan-in kontrolü](../artifacts/transition_closure/development/20261201/conservative_fanin.log) ayrıca geçti. Düzeltmeden sonraki gerçek `bash scripts/run_checks.sh` **668 test** (645+23), failures/errors/skipped=0, XML 749.710 s ve kod0/PASS_WITH_WARNINGS verdi. [Pytest](../artifacts/validation/20261201T180710Z_3/pytest.log), [JUnit](../artifacts/validation/20261201T180710Z_3/pytest.xml), [özet](../artifacts/validation/20261201T180710Z_3/summary.json).

[796 dosyanın ilk model/log/native verdict/negatif tanık denetimi](../artifacts/transition_closure/development/20261201/audit_181814_1e90b00d/audit.json) PASS; yeni pilotun native girdileri, gerçek durumları ve orijinal hücre/init'lerinin korunduğu yeniden doğrulandı. Önceki 645-test koşusu veya ilk başarısız test yeni PASS olarak etiketlenmedi. Temel komutun dış deneysel core-event/state-boundary koşuları NOT_RUN; bu belgedeki iki yeni joint TIMEOUT ayrı koşulardır.

[PPA/tarihsel karşılaştırma](../artifacts/validation/20261201T180710Z_3/state_implications_regression_audit.json): önceki 645-test baseline ile yedi teknoloji çiftinin bütün metrikleri aynı;14 mapped/binding PASS ve yedi özgün kaynak negatif replay korundu. Core generic 24795/24938 ve 236 lint tanısı aynı. Yeni native koşullu aşamada ölçüm NOT_RUN ve aday seçimi yoktur.

341 upstream dosya doğrulandı. Eski 8150 dosyada 8144 eşleşme, aynı altı yardımcı Git metadata ERROR ve sıfır ek tarihsel fark vardır. Orijinal metadata byte'ları veya hash listesi değiştirilmedi. Regresyon audit'inde regression_status=PASS/historical_integrity=ERROR ayrımı korunur; ayrı audit komutu bu nedenle kod2 verir.

Araçlar yeni koşuda tekrar kaydedildi: Python 3.12.3, pytest 8.4.2, Yosys 0.70+219/5053d0e26, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Verilator 5.053, OpenSTA 3.1.0 ve Icarus 14.0 devel. [Gerçek sürüm komutları](../artifacts/transition_closure/development/20261201/tools_181733_72da0ef3/versions.json), [önce/sonra denetlenen binary SHA listesi](../artifacts/transition_closure/development/20261201/tools_181733_72da0ef3/first_binaries.json). Yeni araç veya sistem paketi kurulmadı.
