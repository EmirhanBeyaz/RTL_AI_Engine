# EC-09 — CV32E40P tam çekirdek entegrasyonu ve formel doğrulama

8 Aralık 2026. Aday, EC-08'deki `c01` düzenlemesidir. `instr_i[12:5] == 8'b0` koşulu `~|(instr_i[12:5])` olarak yazılır. EC-09'un kabul kapsamı sabit CV32E40P v1.8.3, FPU=0, COREV_PULP=0, COREV_CLUSTER=0, ZFINX=0 ve NUM_MHPMCOUNTERS=1 tam çekirdek profilidir. Upstream kaynak yerinde değiştirilmedi. Ölçüm ve ispatlar ayrı snapshot'larda yürütüldü. Yerel LLM önceki isteğe bağlı sağlayıcı olarak bu işin dışında kaldı.

**EC-09 PARTIAL.** FPU=0 blok ispatı, gerçek örnek bağlama ve tek ifade değişiminin bileşim ispatı tamamlandı. Bağımsız başlangıçlı tam çekirdek RTL ispatı ve iki RTL→mapped ispatı zaman aşımına ulaştı. İki netlistte de hold ihlali ölçüldü. Tam çekirdek optimizasyonu için kabul verilmedi.

## A. FPU=0 decoder ve örnek bağlama

FPU=0 ve ZFINX=0 için yeni blok EQY, RTL → mapped ispatı, artefakt bağı ve gerçek Nangate45 STA çalıştırıldı. Aday kaynak dosyasının SHA-256'sı EC-08 kanıtıyla eşleşti. İki blokta paket/dosya sırası, parametre, define ve include bağları aynı. Hatalı bayrak kontrolü gerçek EQY FAIL ve özgün replay verdi. FPU=1 ölçümü bu aşamada girdi kabul kanıtı olarak kullanılmadı.

| FPU=0 blok | EQY | Mapped / binding | Alan (µm²) | Data arrival (ns) |
|---|---|---|---:|---:|
| Referans | Başlangıç | PASS / PASS | 258,020 | 0,636938 |
| c01 | PASS | PASS / PASS | 257,222 | 0,588922 |

Varış %7,54 ve alan %0,31 azaldı. FPU=0 blok manifestinin mevcut ölçüm sözleşmesi kullanıldı. EC-08'in FPU=1 sıralamasındaki 255 µm² araştırma sınırı bu FPU=0 ölçüm kapısından ayrıydı.

Aday gerçek `cv32e40p_top/core_i/if_stage_i/compressed_decoder_i` örneğine tek dosya değişimiyle bağlandı. Değişmeyen 28 kaynak, isimlendirilmiş parent port bağlantıları ve sleep/clock bağlantıları eşleşti. Gerçek çekirdek hiyerarşisinden çıkarılan leaf EQY PASS aldı. Negatif leaf kontrolünde tam birincil girişle özgün RTL replay PASS. [FPU=0 native blok kanıtı](../artifacts/ec09/20261208-c01-core/block/20261208T132233Z_02bb9fb7/results.json) · [Çekirdek örneği ve context-leaf sonucu](../artifacts/ec09/20261208-c01-core/integration/20261208T133214Z_c0c873ab/results.json).

## B. Referans ve aday tam çekirdek RTL ilişkisi

Bileşim denetimi, Slang/Yosys tarafından elaborated edilen gerçek çekirdek modellerini karşılaştırdı. Decoder'ın elaborated örneği çıkarıldığında dış modül gövdeleri, bağlantılar, state ve init özellikleri yalnız `attributes.src` konum verileri hariç birebir aynıydı. Doğrudan kaynak denetimi tam değişimin kanıtlı tek ifadeye eşit olduğunu doğruladı. İlgili 8 bit için **65.536 dört değerli girdi** özgün iki ifade yazımıyla Icarus'ta sınandı ve bütün değerler eşleşti. Bu sonuç, aynı başlangıç durumu eşlendiğinde aynı geçiş sistemini sağlayan bir yer değiştirme kanıtıdır. CG-C'nin bağımsız başlangıçtan reset sonrası bütün çıkış eşitliği yükümlülüğünü kapatmaz. [Bileşim ve dört değerli kaynak kanıtı](../artifacts/ec09/20261208-c01-core/composition-v2/results.json).

Ayrı monolithic deney gerçek c01 çekirdek snapshot'ına bağlandı. Mevcut CG-C dört fazlı serbest çalışan root-clock sözleşmesi, iki reset çevrimi, altı sabit dış profil girişi, bağımsız DUT başlangıçları, 13 fiziksel çıkış/113 bit ve dört gözlemi korudu. Tam yardımcı state ilişkisi assert olarak kaldı. **Base24 PASS, 150 s bütçede induction TIMEOUT.** Yedi cover hedefi ve altı özgün RTL cover replay'i geçti. Scan kullanılmadan normal fetch erişilebilirliği doğrulandı. Kasıtlı olarak terslenen fiziksel `core_sleep_o` kontrolü adım 8'de native SBY FAIL ve özgün RTL replay PASS verdi. Adayda doğrulanmış işlevsel hata görülmedi. Bu koşu CG-C'yi kapatmadı. [Bağımsız başlangıçlı c01 ve negatif kontrol](../artifacts/ec09/20261208-c01-core/core-event/20261208T133253Z_c2a5d68f/results.json).

## 83 bitlik state ve latch örnekleme yükümlülüğü

İlk bağlı eski kaynak/native normalization modeli yeniden denetlendi. Nangate45 netlist'leri veya c01'in kendi source proof'ları bu tanısal modelin yerine geçirilmedi. Latch D'nin açık öncülünü oluşturan dokuz gerçek hücre aşağıda. Sayılar o hücrenin öncüldeki Q bitlerini gösterir.

| Kaynak modül | State sinyali | Bit | Yapısal feedback |
|---|---|---:|---|
| cs_registers | mie_q | 32 | Ortak feedback bileşeni |
| id_stage | alu_operand_a_ex_o | 32 | Ortak feedback bileşeni |
| id_stage | alu_operand_b_ex_o | 12 | Ortak feedback bileşeni |
| id_stage | csr_access_ex_o | 1 | Ortak feedback bileşeni |
| id_stage | csr_op_ex_o | 2 | Ortak feedback bileşeni |
| id_stage/controller | debug_mode_q | 1 | Ortak feedback bileşeni |
| id_stage/controller | debug_req_q | 1 | Ortak feedback bileşeni |
| sleep_unit | core_busy_q | 1 | Ortak feedback bileşeni |
| sleep_unit | fetch_enable_q | 1 | Kendi sticky state döngüsü |

Kaynak-Q kesitli D, CLK, ARST ve latch EN fan-in'inde ortak bileşen 175 state hücresini içerir. Bu muhafazakâr yapısal sonuç her kenarın davranışsal olarak duyarlı olduğunu göstermez. Gated CLK açık öncülü yalnız latch-Q'dur. Latch-D ilişkisi ise yukarıdaki state/feedback ve gerçek düşük-faz örneklemesine bağlıdır. Bu iki yükümlülük ayrı kalır.

Yeni yerel assertion denemeleri, iki sleep state bitinin ve 83 Q bitinin reset sonrası source/native eşitliğini ayrı ayrı sınadı. İkisi de base24 PASS ve induction TIMEOUT verdi. Bütçeler 60 s ve 120 s. Aynı dış faz/reset kuralları ve bağımsız DUT başlangıçları kullanıldı. İç Q, latch girişi ve enable için yeni assume eklenmedi. Bu tanılar erişilebilir fiziksel RTL hata kanıtı üretmedi. Eksik feedback/örnekleme invariant'ı ve solver maliyeti açık. Bir kök nedenin ötekinden bağımsız olarak ispatlandığı söylenemez. [Bit/rol envanteri](../artifacts/ec09/20261208-c01-core/state-diagnostics/obligations.json) · [Native yerel tanılar](../artifacts/ec09/20261208-c01-core/state-diagnostics/results.json) · [Önceki koşullu lemalar](STATE_IMPLICATIONS_VALIDATION.md).

## C ve D. Kendi RTL'sinden gerçek eşlenmiş netlist'e

Referans ve aday modelleri ayrı ayrı aynı Nangate45 typical ile eşlendi. Yosys hiyerarşiyi koruyarak sentez ve ABC çalıştırdı, eşleme sonunda netlist düzleştirildi. Aynı `BUF_X1`, 5 fF hedef yükü ve ABC 1000 ps hedefi kullanıldı. Generic sleep gate yalnız teknoloji eşlemesi için Liberty'den modellenen bir `CLKGATETST_X1` ile temsil edildi. Her koşuda kaynak snapshot'ı, gerçek netlist V/JSON/stat, kütüphane ve hücre modelleri ayrı bağlandı. Yosys'in kullandığı her fonksiyonel teknoloji hücresi tekrar doğrulandı. [Referans teknoloji kanıtı](../artifacts/ec09/20261208-c01-core/technology/reference-v2/results.json) · [Aday teknoloji kanıtı](../artifacts/ec09/20261208-c01-core/technology/candidate-v3/results.json).

Proof, 13 fiziksel çıkışın 113 bitini karşılaştıran pausable-root dört fazlı miter kullandı. İki reset çevrimi, sabit saat fazında dış veri/reset değişimi ve resetin düşükte bırakılması açık koşullardır. Top veri girişleri sabitlenmedi, iç state zorlanmadı ve fairness eklenmedi. Referansın ilk ispat denemesinde Yosys dışa aktarımı `$bwmux` hücresini yeniden okunabilir hale getirmemişti. Native sonuç ERROR olarak saklandı. Referans tekrarında `bwmuxmap` eklendi ve ayrı bir dizinde gerçek solver aşamasına ulaşıldı. [İlk referans proof logu](../artifacts/ec09/20261208-c01-core/technology/reference/mapped_proof/check.log).

Her iki nihai mapped denemede SBY, Yosys modelini hazırladı ve Bitwuzla'yı başlattı. 180 saniye bütçede base veya induction sonucu oluşmadı. İlk native girdiler bozulmadı. Böylece referansın kendi RTL→mapped sorunu aday değişikliğinden bağımsız olarak gözlendi. İki sonuç `TIMEOUT`. Bu denemeler 83-bit normalization alt yükümlülüğünü mapped modele otomatik devretmez. Açık native kaynak/eşlenmiş state ve latch köprüsü ayrıca geliştirilmelidir.

| İlişki | Sonuç | Kabul kapsamı |
|---|---|---|
| A · FPU=0 decoder RTL → c01 RTL | PASS | EQY, aday mapped/binding ve asli negatif replay tamam |
| B · Tam çekirdek referans RTL → c01 çekirdek RTL | PARTIAL | Bileşim PASS, bağımsız başlangıçlı base24 PASS, induction TIMEOUT |
| C · Referans çekirdek RTL → referans netlist | TIMEOUT | Native mapper, model ve bağ denetimleri geçti. Formel base ve induction açık |
| D · c01 çekirdek RTL → c01 netlist | TIMEOUT | Native mapper, model ve bağ denetimleri geçti. Formel base ve induction açık |

## Tanısal tam çekirdek teknoloji ve zamanlama karşılaştırması

Her iki koşuda aynı SDC ve tool binary SHA değerleri denetlendi. 10 ns propagated root clock ve gerçek `CLKGATETST_X1/GCK` generated clock kullanıldı. Dış arayüzler için erken/geç giriş gecikmeleri ve çıkış yükü, asenkron reset için düşük-faz bırakma sınırı tanımlandı. Ölçüm yerleşim ve yönlendirme öncesidir, parazitik içermez. Direkt root saatli 3 ve gated saatli 2.346 FF'nin tamamına beklenen clock bağlandı. Bütün FF'ler doğrudan aktif-düşük resetli. İki netlistte ek eşlenmiş veri latch'i görülmedi, ICG'nin latch semantiği kendi Liberty modelinde korundu. OpenSTA `check_setup` port/clock kapsamı PASS ve STA loglarında uyarı görülmedi. `report_checks -unconstrained` aramasının grup başına 20 yolla sınırlı çıktısında yalnız `asynchronous`, `root_clk` ve `core_clk` grupları raporlandı. Hold kontrolünün sonucu FAIL. [Referans yol kapsamı](../artifacts/ec09/20261208-c01-core/technology/reference-v2/unconstrained_paths.log) · [Aday yol kapsamı](../artifacts/ec09/20261208-c01-core/technology/candidate-v3/unconstrained_paths.log).

| Metrik | Referans | c01 |
|---|---:|---:|
| Standard-cell area (µm²) | 52.216,598 | 52.215,268 |
| Gerçek hücre sayısı | 37.321 | 37.325 |
| En kötü setup yolunda data span (ns) | ≈0,770 | ≈0,770 |
| Aynı yolun data arrival değeri (ns) | ≈8,270 | ≈8,270 |
| Worst setup slack (ns) | +0,683806 | +0,683806 |
| Setup WNS / TNS (ns) | 0 / 0 | 0 / 0 |
| Hold WNS (ns) | −5,485157 | −5,485157 |
| Hold TNS (ns) | −7792,829102 | −7792,800781 |
| Sentez duvar süresi (s) | 8,341 | 9,193 |
| RTL→mapped proof duvar süresi (s) | 180,002 | 180,002 |

Kritik setup yolu iki tarafta da `debug_req_i → instr_addr_o[2]`. Eşlenmiş ağın 34 decoder çıkış bitine bakılarak gerçek STA yolundaki 34 net çözüldü. Yol iki tarafta da decoder çıkış sınırını geçmiyor. Decoder'dan geçen yolların ayrı aktif-clock raporunda gözlenen en kötü setup slack yaklaşık +6,74 → +6,72 ns. Bu karşılaştırma OpenSTA'nın JSON rapor hassasiyetindedir. Hold darboğazı 2.346 FF tüketen pre-layout generated clock ile root FF arasında. Fiziksel CTS ve parazitik kabul henüz yoktur. Hold ihlalleri için false path veya slack istisnası eklenmedi. [Birleşik PPA/timing tanısı](../artifacts/ec09/20261208-c01-core/technology-comparison-v2/results.json) · [Referans STA logu](../artifacts/ec09/20261208-c01-core/technology/reference-v2/sta.log) · [Aday STA logu](../artifacts/ec09/20261208-c01-core/technology/candidate-v3/sta.log).

## Kazanç aktarımı ve sıradaki kapı

FPU=0 bloktaki %7,54 yerel varış kazanımı, bu tam çekirdek eşleme koşusunda kritik setup yolunu iyileştirmedi. Kritik yol decoder dışındaydı ve iki koşuda aynı kaldı. Eşlemede toplam alan 1,330 µm² düştü, hücre sayısı dört arttı. Bağımsız kaynak doğrulaması ve hold kabulü tamamlanmadığından bu farklar tanısal ölçümdür. Yerel kazanımın artık global sentez tarafından kesin olarak yok edildiği ya da çekirdeğe frekans kazancı getirdiği sonucuna varılamaz. Bu deneyde gözlenen aktarım darboğazı, farklı modüldeki setup yolu ile referansta da mevcut gerçek generated-clock hold sorunudur.

Sonraki kapı, 83-bit ortak feedback bileşenindeki kapalı yerel clock/latch önermelerini bağımsız olarak doğrulamak ve gerçek core clock dağıtım modelini kurmaktır. Ardından C ve D için ayrı RTL→mapped ispatı ve geçerli zamanlama yeniden denenir. Yalnız bütçeyi artıran aynı solver koşusu kapanış planı sayılmaz.

## Tekrarlama ve araçlar

```bash
source scripts/environment.sh
rtl_ec09_out=artifacts/ec09/reproduction
rtl_ec09_recorded=artifacts/ec09/20261208-c01-core
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_core prepare "$rtl_ec09_out"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_core block "$rtl_ec09_out"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_core_technology "$rtl_ec09_out" reference
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_core integrate "$rtl_ec09_out"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_context "$rtl_ec09_out" composition
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_context "$rtl_ec09_out" state
rtl_ec09_integration=$("$RTL_ENGINE_PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["result_path"])' "$rtl_ec09_out/integration/latest.json")
"$RTL_ENGINE_PYTHON" -m scripts.run_cv32e40p_core_event --config "$rtl_ec09_recorded/core-event-profile.json" --integration-result "$rtl_ec09_integration" --output-root "$rtl_ec09_out/core-event" --db "$rtl_ec09_out/core-event.sqlite3"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_core_technology "$rtl_ec09_out" candidate
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec09_core_technology "$rtl_ec09_out"
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
```

Referans/aday teknoloji komutlarında kod 2 `PARTIAL` sonucu, core-event komutunda kod 2 tamamlanmamış ispat durumunu bildirir. Araçlar Yosys 0.70+219, Verilator 5.053, EQY v0.70-1, SBY v0.70-9, Bitwuzla 0.9.1 ve OpenSTA 3.1.0. Slang eklentisi, gerçek Icarus/sv2v sürümleri, Liberty SHA-256 ve bütün komutlar deney kayıtlarındadır. Proof durumları kademe başına tavanla sınırlandı. Mapped solver 180 saniyede sonlandırıldığı için bu iki koşuda native RAM raporu tamamlanmadı. [Araç sürüm kaydı](../artifacts/ec09/20261208-c01-core/technology/reference-v2/tool_versions.json) · [Core-event çalıştırma manifesti](../artifacts/ec09/20261208-c01-core/core-event-profile.json).

Bağımsız kanıt denetimi 288 entegrasyon ve 568 core-event dosyasını, iki mapped proof için ilk girdileri ve native kayıtları yeniden doğruladı. İlk entegrasyon çalıştırmasında bağımlı FPU=0 manifestinin göreli yolu yanlış dizinde çözüldü. EC-09 bağlam manifesti deney kökünden verilerek aynı kayıtlara bağlı context-leaf koşusu tekrarlandı. [Kanıt denetimi](../artifacts/ec09/20261208-c01-core/evidence-audit.json) · [İlk entegrasyon denemesi](../artifacts/ec09/20261208-c01-core/integration/20261208T133127Z_6f3055bd/results.json).

## Regresyon

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` verdi. 799 Python testinde hata, başarısızlık veya atlama yoktu. 15 JavaScript testi geçti. Chromium ilk koşuda klavye odağı kontrolünde `BODY` sonucu verdi. Uygulama kodu değişmeden yapılan yeni koşuda 22 rotanın tamamı geçti. [Tam koşu](../artifacts/validation/20261208T133747Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261208T133747Z_2/pytest.xml) · [JavaScript çıktısı](../artifacts/ec09/20261208-workbench-js.log) · [Chromium sonucu](../artifacts/ec09/20261208-22-routes-retry/browser-summary.json).

EC-08 ile karşılaştırılan yedi teknoloji çiftinin ölçümleri birebir eşleşti. 14 RTL→mapped/artefakt bağı ve yedi kaynak negatif replay geçti. 341 upstream dosya doğrulandı. Tarihsel envanterde 8.150 dosyanın 8.144'ü aynı ve bilinen altı metadata uyuşmazlığı `ERROR` olarak açık. Bağımsız denetimde regresyon `PASS`, tarihsel bütünlük `ERROR` ve CG-C `PARTIAL`. [Regresyon ve tarihsel denetim](../artifacts/validation/20261208T133747Z_2/ec09_regression_audit.json) · [EC-09 kanıt SHA listesi](../artifacts/ec09/evidence.sha256).
