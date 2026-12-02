# Root-clock ve teknoloji clock-gate doğrulaması

1 Aralık 2026. **CG-D ve CG-E, izole COREV_CLUSTER=0 sleep birimi + 8 bit gated kayıt probu kapsamında PASS. CG-C sınırsız tam çekirdek ispatı PARTIAL/TIMEOUT.** Kullanıcının 1 ve 2 numaralı işleri birlikte tamamen bitmiş değildir. Bu deney bir optimizasyon başarısı veya tam-core teknoloji kabulü değildir.

## Kaynak ve kanıtlar

Sabit CV32E40P v1.8.3, commit `360d272898d81806be3377193870dbf83a3ea79f`; 341 upstream dosya işlem öncesi/sonrası doğrulandı. Referans sleep/gate kaynaklarına yazılmadı. Yeni probe ve teknoloji wrapper'ı `platforms/cv32e40p/` altında, IP'ye özgü deney sürücüsü `scripts/` altındadır.

- [Kanonik gerçek sonuç](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/results.json)
- [850 dosyalı kaynak/model/native/replay/STA denetimi](../artifacts/clock_extension/development/20261201/audit_173132_180c0f46/audit.json)
- [İlk girdiler manifesti](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/first_manifest.json)
- [Araç sürümleri ve binary SHA](../artifacts/clock_extension/development/20261201/tool_versions_v2.json)
- [CG-C tanı/23.378 dosya denetimi](../artifacts/cg_closure/development/20261201/audit_173505_6a487d08/audit.json)

Native girdiler ve SBY kopyaları, ilk model/miter/config SHA'ları, replay kaynak/TB/binary ve gerçek mapped Verilog/JSON/stat/Liberty/SDC/Tcl ayrı bağlanır. Çalışmanın sonunda hash'lerin değişmediği denetlendi. Eski native kayıtlar yeni koşu olarak etiketlenmedi.

## CG-D: açık durabilen root-clock modeli

`rtl_engine/root_clock_events.py` yeni `pausable_four_phase_global_clock/v1` zaman sözleşmesini uygular. Başlangıçta iki reset çevrimi, sekiz mikro-adım `00110011` vardır. Bundan sonra faz 0'da düşük, faz 2'de yüksek root clock keyfî süre durabilir; `__root_advance` ile yeniden başlar. Fairness veya “sonunda clock yürür” varsayımı yoktur. Faz 1/3 geçişleri zorunlu ilerler; bu profil keyfî zamanlı analog clock modeli değildir.

Dış veri ve reset assertion yalnız **gerçek root değeri sabitken** değişebilir; reset deassertion ayrıca düşük seviyede olmalıdır. İç busy/wake/clock_en veya DUT Q eşitliğine assume eklenmez. DUT FF/latch başlangıçları keyfî kalır; yalnız harness faz/başlangıç/geçmiş kayıtlarının init'i tanımlıdır. Karşılaştırma başlangıç resetinden sonra bütün çıkışlarda yapılır. Scan override ve yüksek seviyede park edilmiş pulse korunur; anında gated=0 şartı yoktur.

Probe upstream sleep+gate'e 8 bit asenkron resetli gated kayıt ekler. Beş çıkış/12 bit karşılaştırılır: üç sleep/gate çıkışı, 8-bit `probe_q_o` ve salt gözlem `probe_busy_o`. Sonuncusu gerçek `sleep_i.core_busy_q` gözlemidir; ek **assert** yükümlülüğüdür. İlk görünür çıkışlarla yapılan tümevarım, clock süresiz durunca gizli busy başlangıç ilişkisini kapatamadı. Gözlem eklemek bu ilişkiyi ispat yükümlülüğüne kattı; state eşitliği varsayılmadı. Bu 10 FF biti + bir gate latch'i, tam çekirdeğin 2438 state biti değildir.

| Deney | Gerçek native sonuç | Özgün kaynak replay |
|---|---|---|
| Upstream gate ↔ generic gate, bütün probe çıkışları | Base+tümevarım PASS, depth 48 | Sekiz cover hedefi PASS, üretilen bütün izlerde PASS |
| Upstream gate ↔ Liberty tablosundan teknoloji modeli | Base+tümevarım PASS, depth 48 | Sekiz cover hedefi PASS, üretilen bütün izlerde PASS |
| Asenkron reseti senkrona çeviren kontrol | Erişilebilir FAIL | Gerçek fark PASS |
| Wake için busy gerektiren hatalı kontrol | Erişilebilir FAIL | Gerçek fark PASS |

Cover depth 64: `park_low` adım17, `park_high`/`scan_park_high`/`reset_park_high` adım19, `wake_park_low`/`sleep_park_low`/`reset_park_low` adım21, `resume_after_wake` adım23. Her iki pozitif modelde aynı hedefler erişildi. Park hedefleri en az sekiz mikro-adım sabit root değeri ister; bu sonlu tanıklık safety ispatındaki süresiz duruş serbestliğini kısıtlamaz. Wake/yeniden başlama erişimi genel liveness veya yazılım boot/ISA ispatı değildir.

İki negatif, park/reset/wake olayını hedefleyen açık karşılaştırma guard'ı kullanır. Pozitif safety miter'ı bütün ready adımlarında bütün çıkışları karşılaştırmayı sürdürür. Guard'lı negatif kontrol, pozitif kapsamın daraltılması değildir.

Replay doğrudan snapshot kaynaklarıyla Icarus kullanır; settled örnekleri native trace ile karşılaştırır. Reset öncesi keyfî/X başlangıç state'i zorlanmaz veya 0 yapılmaz. Karşılaştırma başladıktan sonra eksik/bilinmeyen değer UNKNOWN'dur. Son SMTBMC step-only bitiş kaydı veri frame'i sayılmaz; gerçek eksik frame doldurulmaz. Girdi fazı, sabit portlar, reset ve advance geçmişi bağımsız denetlenir.

## CG-E: gerçek ICG modeli ve mapped kanıt

Nangate45 typical, 1.1 V/25 °C Liberty SHA-256:
`8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1`.

`rtl_engine/liberty_icg.py`, `CLKGATETST_X1` hücresinin gerçek `statetable`, pin rolleri ve `state_function` alanlarından binary/zero-delay modeli çıkarır. CK düşükken IQ = E|SE, yüksekken tutma; GCK = CK&IQ. Pin rolleri, bütün sekiz binary kombinasyon, state/output bağı, kütüphane SHA ve desteklenmeyen yapılar doğrulanır. Model için bağımsız araç qualification, IEEE dört değerli/timing eşitliği iddiası yoktur.

Mapping sırasında gerçek macro blackbox tanımı kullanılır; formal kontrol blackbox'ı kabul etmez. Kullanılan ordinary hücreler ve ICG için tam işlevsel model zorunludur. Actual `netlist.v` yeniden okunur, ilk JSON/stat ile port/hücre/alan karşılaştırılır. Netlist'teki gerçek instance adlarıyla ICG CK=root, GCK=gated çıkış, sekiz gated capture FF ve iki root FF bağı denetlenir.

| Kontrol | Sonuç |
|---|---|
| Özgün upstream probe RTL → gerçek mapped Verilog + Liberty modelleri | Base+tümevarım PASS |
| Aynı post-map modelinde sekiz park/wake/reset/scan cover | PASS; bütün özgün RTL ↔ actual mapped replay'leri PASS |
| Actual mapped netlist'te core_sleep_o sabit0 negatif kontrolü | Erişilebilir native FAIL; özgün RTL ↔ bozulmuş netlist replay PASS |
| İlk mapping/proof/STA artefakt bağları | PASS |

Post-map pozitif [native log](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/postmap/proof/check.log), [mapped sonuç](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/result.json). Aynı modelden türetilen kontrol hatası gerçek upstream bug veya optimizasyon değildir.

### Sentez ve STA

Yosys/ABC reçetesi gerçek `read_liberty`, `synth -noabc`, `dfflibmap`, ABC driving `BUF_X1`, load5 ve target1000 ps kullanır. Tam [mapping komutları](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/mapping.ys) ve [sentez logu](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/mapping.log) korunur.

| Hücre | Adet |
|---|---:|
| CLKGATETST_X1 | 1 |
| DFFR_X1 | 10 |
| INV_X1 | 2 |
| NOR3_X1 / OAI21_X1 / OR2_X1 / OR4_X1 | Her biri 1 |
| Toplam | 17 |

**Standard-cell alanı 63.042 µm²**; ICG hücresinin Liberty alanı 3.99 µm². Bu, sleep+probe alanıdır; tam-core, fiziksel çip alanı veya kazanç değildir. Karşılaştırmalı optimizasyon adayı seçilmedi.

OpenSTA root_clk periyodu10 ns; ICG'nin gerçek GCK pininde root kaynaklı divide-by1 `gated_clk`, ikisi de propagated. Sekiz fiziksel capture CK pininin generated clock'a bağlı olduğu ayrıca sorgulanır. Generated clock çıkarılan test ERROR üretir; eksik clock kabul edilmez.

`quarter_cycle_stable_controls_reset_low_v1` [SDC](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/constraints.sdc): veri girişleri root yükseliş/düşüşünden 2.5 ns sonra, reset yalnız root düşüşünden 2.5 ns sonra; giriş geçişi0.05 ns, çıkış max1/min0 ns, load5 fF, setup uncertainty0.05/hold0 ns. Yol kapatan false-path veya case-analysis istisnası eklenmedi. Bu açık ideal çevre profili, bütün ortamlar için elektriksel garanti değildir.

| STA ölçümü | Gerçek sonuç |
|---|---:|
| Max tarafı en kötü slack (34 raporlanan yol) | +1.363944 ns |
| Min tarafı en kötü slack (34 raporlanan yol) | +0.050887 ns |
| Clock ağları / gated capture FF | 2 / 8 |
| Süre / en yüksek RSS | 0.214420 s / 47.880 KiB |

[Ham STA logu](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/sta.log), [Tcl](../artifacts/clock_extension/tests/254e88b7a8314c61a3843ee9cda3bb22/20261201T173026Z_b7a66163/technology_measurement/sta.tcl). Raporlarda setup/hold, recovery/removal ve clock-gating yolları, ayrıca capture CK pulse-width kontrolü vardır. Pulse/period report_check_types çağrıları yapılır; raporda bulunmayan kontrol her hücre/pinde yapılmış sayılmaz. Örneğin ICG CK pininde değiştirilmiş pulse tablosu bu OpenSTA koşusunda ayrı raporlanmadı; ICG'nin bütün timing arc'ları bağımsız qualified değildir. Bu active-clock post-synthesis analizidir; root-clock'un durduğu analog geçişlerin sign-off'u değildir. Parazitik/route/CTS/PVT sweep/power yoktur; güç null kalır.

Son ek güvence: OpenSTA exit0 olsa ve max/min yol slack'leri pozitif kalsa bile report_check_types içindeki gerçek VIOLATED sonucu FAIL verir. Ayrı negatif kopyada yalnız DFFR_X1 CK low-pulse gereksinimi6 ns yapıldı: aynı pozitif +1.363944/+0.050887 ns yol slack'lerine rağmen gerçek pulse slack **−1.005070 ns**, süreç exit0, değerlendirme FAIL oldu. Bu değiştirilmiş test Liberty'si kanonik ölçüm veya karşılaştırma değildir; yalnız olumsuz kontrol altında tutulur. [Gerçek ihlal logu](../artifacts/validation/20261201T173014Z_3/workspace/test_actual_sta_rejects_captur0/technology_measurement/sta.log).

İlk yanlış reset SDC'si root yükselişinden0.2 ns sonra reset bıraktı ve **−0.101344 ns removal** verdi. [Gerçek başarısız log](../artifacts/clock_extension/runs/20261201T164538Z_ba2fa845/technology_measurement/sta.log) değişmeden korunur. Düzeltme reseti tanımlı düşük-faz çevre sözleşmesine aldı; RTL hız kazancı değildir. Ayrıca netlist private JSON adları yerine exported Verilog adları, desteklenen OpenSTA pin-clock sorgusu ve parametresiz mapped-top replay düzeltildi.

## CG-C: hâlâ tamamlanmayan tam çekirdek işi

Tam çekirdek için iç veri/enable/reset feedback hizalaması kapatılmadı. Önceki tek mimari bit/2438 kapsamı ve 204 yardımcı örnek ilişkisi genişlemiş sayılmaz. Yeni profil bütün 13 fiziksel çıkış/113 bit ve raw2438 Q assertion'larını, orijinal DUT hücre/init'lerini ve bütün çevre assume'larını korur. Yardımcı sample assertion'ları konservatif gözlenebilirlik guard'ı alır; **iki ek mevcut/önceki D-history assertion'ı çıkarılmıştır**. Bu yüzden eski joint ile aynı profil veya onun daha güçlü sonucu diye sunulmaz. Erken reset FF eşitliği ve harness faz ilişkisi yalnız assert'tir.

| Çevrimdışı tanı | Gerçek sonuç / yorum |
|---|---|
| EQY varsayılan partition | 180 s TIMEOUT; partition üretimi tamamlanmadı |
| EQY opt_clean + tek collect grubu | Native partition FAIL, adım0 `raw_irq_ack_o`; arbitrary startup'ta ham/internal matching yükümlülüğü. Süreç kod2/ERROR; özgün replay NOT_RUN; kaynak hükmü UNKNOWN, fiziksel core FAIL kabul edilmedi |
| clk2fflogic -nopeepopt | Normalizasyon ERROR; check -assert altı logic-loop reddetti; proof NOT_RUN |
| Gözlenebilirlik guard'lı yardımcı profil v1/v2 | İkisinde base24 PASS, induction180 s TIMEOUT; v2 bilinmeyen sabitleri konservatif care1 ele alır |
| Yalnız mevcut fiziksel/raw-Q gözlenebilirliğiyle helper guard'ı | Base24 PASS/induction180 s TIMEOUT; global-FF gelecek D uçları seed edilmez, gelecek gözlenebilirlik teoremi iddiası yok; fiziksel/Q assert ve çevre assume'ları aynı |
| Aynı v2 SMT üzerinde sabit k8 induction | 120 s TIMEOUT; induction-only tanı, parent kabulü yok |
| 27 Kasım'dan kesilmiş SAT denemesi | Tamamlanmış verdict/result yok: INTERRUPTED/UNKNOWN; yeni TIMEOUT veya işlevsel FAIL olarak yazılmadı |

[V2 gerçek sonuç ve ilk bağlar](../artifacts/cg_closure/diagnostics/care_v2_20261201T170356Z_60d802d4/result.json), [native log](../artifacts/cg_closure/diagnostics/care_v2_20261201T170356Z_60d802d4/prove.log), [bağımsız audit](../artifacts/cg_closure/development/20261201/audit_173505_6a487d08/audit.json). EQY stratejisinde xprop off; async2sync ile saat/reset davranışı gizlenmedi. Bu denemeler üretim backend qualification'ı veya SCI-E algoritması değildir. Solver zaman aşımı RTL hatası olduğuna kanıt değildir.

Sıradaki iş bütçeyi körlemesine büyütmek yerine büyük feedback bileşenindeki latch-açık D/enable ve reset sonrası FF örnekleme öncüllerini ayrı, kapalı yükümlülükler olarak ispatlamaktır. Sonra aynı tam fiziksel/state bağlamında sınırsız kaynak/native köprüsü ve referans/aday core kabulü gerekir. İç Q/enable eşitliği assume yapılamaz. Tam-core root-clock/ICG/STA/PPA, ISA/protokol/workload/liveness bu kanıtlar tamamlanmadan kabul edilmez.

## Otomasyon, sürümler ve regresyon

| Yeni dosya | Görevi |
|---|---|
| `rtl_engine/root_clock_events.py` | Açık durabilen root zaman sözleşmesi, miter ve bağımsız trace doğrulaması |
| `rtl_engine/liberty_icg.py` | Gerçek Liberty tablosundan sınırlı ve fail-closed ICG işlevsel modeli |
| `rtl_engine/event_validation.py` | İlk SHA bağlı SBY proof/cover ve özgün olay replay yardımcıları |
| `platforms/cv32e40p/cv32e40p_clock_probe.sv` | Sleep + gated kayıt ve salt busy gözlem wrapper'ı |
| `platforms/cv32e40p/technology/nangate45_clock_gate.sv` | Actual ICG bağlantısı |
| `scripts/run_cv32e40p_clock_extension.py` | Platform profili, taze kaynak snapshot ve pozitif/negatif pilot |
| `scripts/cv32e40p_icg_measurement.py` | Actual mapping, post-map/binding ve generated-clock STA alt profili |
| `tests/test_clock_extension.py` | 21 gerçek araç/olumsuz girdi regresyonu |

Güncellenen belgeler: bu rapor, AGENTS, PROJECT_SCOPE, CORE_INTEGRATION_PROOF_CONTRACT, architecture, development ve validation_results. Çevrimdışı tanı/audit betikleri `artifacts/cg_closure/development/20261201/` ve `artifacts/clock_extension/development/20261201/` altında kanıtla birlikte saklandı; üretim araştırma politikası değildir.

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_clock_extension
"$RTL_ENGINE_PYTHON" -B -m scripts.run_cv32e40p_clock_extension --root-only
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_clock_extension.py
bash scripts/run_checks.sh
```

Her pilot yeni UUID dizinine yazar. `--root-only` CG-E'yi NOT_RUN bırakır. Tam pilot exit0 yalnız kendi dar kapsamı PASS olduğunda verilir; full_core_acceptance/source_equivalence NOT_RUN, CG-C PARTIAL, optimization kabulü yoktur. Genel F4-B, `verify-sequential`, ölçümlü v6/backendv2/post-mapv1/SQLite ve aday seçimi değişmedi. Bu özel pilotun sonucu v1 `cv32e40p_clock_extension_probe`'dur; mevcut yedi teknoloji karşılaştırmasının yerine kullanılamaz. Yeni fixture pytest üzerinden tam kontrole dahildir.

Python 3.12.3, pytest 8.4.2, Yosys 0.70+219/5053d0e26, Verilator 5.053/1838b6ed0, EQY v0.70-1-gfb8b211, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1, Icarus 14.0 devel/s20260301-670-g2b8d42dc0, OpenSTA 3.1.0. Mevcut proje içi araçlar kullanıldı; sistem kurulumu yok. Sürüm toplamada ilk venv-symlink probe'u sistem Python'una giderek pytest bulamadı; v2 kayıt doğru venv yoluyla pytest 8.4.2'yi doğrular. Bu, test koşusunun araç eksikliği değildir.

Yeni 21 test: gerçek root/generic/teknoloji proof'ları, cover/replay/negatifler, bozuk zaman izleri/Liberty rolleri/modeli, ilk SHA bağları, actual post-map/STA ve eksik generated-clock reddi. Hedefli 21 test geçti; ardından **645-test tam kontrol** (624+21), failures/errors/skipped=0, XML 578.376 s, kod0/PASS_WITH_WARNINGS.

[Pytest logu](../artifacts/validation/20261201T173014Z_3/pytest.log), [JUnit](../artifacts/validation/20261201T173014Z_3/pytest.xml), [baseline özeti](../artifacts/validation/20261201T173014Z_3/summary.json), [karşılaştırma/tarihsel denetim](../artifacts/validation/20261201T173014Z_3/clock_extension_final_regression_audit.json).

Yedi karşılaştırılabilir teknoloji çiftinde alan/arrival ve diğer metrikler birebir aynı; 14 mapped/binding PASS ve yedi kaynak negatif replay korundu. Core generic 24795/24938 ve 236 lint tanısı aynı. Yeni probe lint'i ayrı: referans162/teknoloji164 uyarı, PASS_WITH_WARNINGS/lint_clean=false; ham COMBDLY/latch/case/unused tanıları saklandı, genel katı lint politikası gevşetilmedi. `-Wno-fatal` yalnız bu açık tanısal koşudadır.

8150 eski dosyada8144 eşleşme; aynı altı tarihsel yardımcı Git metadata ERROR, ek tarihsel fark0. İlk hash listesi değiştirilmedi; tarihsel olay onarılmış sayılmaz. Bu nedenle regresyon audit'inin regression_status=PASS, toplam historical-integrity status=ERROR ayrımı korunur. Yeni scoped kanıt audit'i PASS'tir.

Etkin proje aşaması **M2/M5–CG-C PARTIAL**. CG-D/E için yukarıdaki yerel kapılar kapanmıştır; tam-core entegrasyonları NOT_RUN'dır. Sekiz haftalık kapsam ve SCI-E hedefi korunur; algoritma seçilmedi. LLM/UI/HKL/RAG/optimizasyon politikası/multicore uygulaması başlatılmadı.
