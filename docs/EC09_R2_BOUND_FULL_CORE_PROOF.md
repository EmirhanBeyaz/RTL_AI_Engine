# EC-09-R2 — Kaynağa bağlı tam çekirdek formel durum

9 Aralık 2026. **EC-09’un son formel revizyonu `PARTIAL`.** Değişmemiş CV32E40P referansının gerçek sentez zinciri checkpoint’lere ayrıldı ve önceki netlist bayt düzeyinde yeniden üretildi. Reset/enable normalizasyonuna kadar bütün yerel kesitler geçti. Sentezin sonraki aşamalarında açık durum, erişilebilirlik ve tanımlı değer yükümlülükleri kaldı. R1’de kabul edilen source→source ve placement/CTS sonuçları geçerliliklerini koruyor. [Sabit deney bütçesi](../artifacts/ec09_r2/20261209-reference/budget.json) · [Aşama bağları](../artifacts/ec09_r2/20261209-reference/stages/results.json) · [EC-09-R1](EC09_R1_FULL_CORE_CLOSURE.md).

## Kabul tablosu

| Ölçüt | Durum | Kapsam |
|---|---|---|
| Decoder RTL eşdeğerliği | **PASS** | Sabit FPU=0 `c01` ve EQY. |
| Decoder RTL→mapped | **PASS** | Maskelenmemiş FPU=0 blok ispatı ve artefakt bağı, EC-09 kaydı. |
| Tam çekirdek RTL eşdeğerliği | **PASS, R1 reset profili** | Bağımsız başlangıçlar, aktif asenkron reset ve yerleşmiş düşük root fazından sonra ortak geçiş sistemi. |
| Referans RTL→generic | **PARTIAL** | Exact checkpoint ve yerel ispatlar var. Tam durumlu zincir açık. |
| Aday RTL→generic | **NOT_RUN** | İstenen referans-kapanış önkoşulu karşılanmadı. R1 ara aday kanıtları korunuyor. |
| Generic→mapped | **PASS, R1 alt zinciri** | Her iki modelde 25 DFF, 25 ABC yerel geçiş kanıtı, actual Liberty FF modelleri ve flatten bağlantı denetimi. Kapsam bağlı generic başlangıçtır. |
| Tam çekirdek RTL→mapped | **PARTIAL** | Uçtan uca bileşim ancak source→generic kapısından sonra kurulabilir. İki EC-09 tam native TIMEOUT kaydı tarihsel olarak korunuyor. |
| Mapped→fiziksel netlist | **PASS** | R1 exact export→CTS ve onarılmış netlist bağlantısı, SHA tekrar denetimi. |
| Placement/CTS zamanlama | **PASS, 10 ns placement RC** | Aynı SDC’de setup/hold WNS/TNS 0. Aşağıda gerçek pozitif paylar. |
| Nihai fiziksel sign-off | **AÇIK** | Ayrıntılı routing, çıkarılmış parazitik, çok köşe ve bağımsız ICG timing arc qualification açık. |
| Tarihsel feedback/latch | **PARTIAL, CG-C PARTIAL** | Üç yeni yerel lemma PASS. Normalizasyon modellerindeki 82 bitin sürekli state eşitliği ve bileşimi açık. |

## Değişmemiş referansın RTL→generic aşamaları

Sabit Slang elaboration aynı 29 kaynak, include/define/parametre, top ve gerçek ASIC clock-gate adaptörüyle yeniden çalıştı. Native `elaborated.il` process lowering öncesinde tutuldu. Yosys `synth -noabc` içinde kullanılan geçişler ayrı checkpoint olarak kaydedildi. `design -save` aktif çalışma sırasını korudu ve ara JSON’lar final export sonrasında yazıldı. Generic checkpoint ve R1’in `before-dff.json` dosyası aynı SHA-256. `before-abc.json`, `after-abc.json`, `netlist.v`, `netlist.json`, `stat.json` da bayt düzeyinde eşleşti. Bu denetim, elaboration ve process lowering çıktılarının gerçek sentez zincirine ait olduğunu doğrular. Slang dil semantiği için bağımsız bir frontend ispatı bu adımın dışında kalır. R1’in simülasyon→generic→Liberty ICG ispatı aynı adapter ve Liberty snapshot’ına bağlıdır. [Native Tcl/recipe ve giriş dosyaları](../artifacts/ec09_r2/20261209-reference/stages/staged_mapping.ys) · [Native sentez logu](../artifacts/ec09_r2/20261209-reference/stages/staged_mapping.log) · [Saat kapısı ispatı](../artifacts/ec09_r1/20261209-c01-closure/icg-v2/results.json).

| Bağlı checkpoint geçişi | 25 yerel modül/instance tanımında sonuç | Gözlenen dönüşüm |
|---|---|---|
| `lowered → pre_fsm` | **25 PASS** | `$aldff` sabit async load, `$adff` ve resetli durum budaması. |
| `pre_fsm → width` | **22 PASS**, 1 PARTIAL, 1 REF. ONLY, 1 TIMEOUT | FSM recoding, mux/enable, width reduction ve state sabitleri. |
| `width → coarse` | **24 PASS**, 1 TIMEOUT | Aritmetik yeniden yazımı, paylaşım ve üç ROM. |
| `coarse → pre_techmap` | **23 PASS**, 1 REF. ONLY, 1 TIMEOUT | ROM→logic ve state/width temizliği. |
| `pre_techmap → generic` | **17 PASS**, 5 REF. ONLY, 3 TIMEOUT | Generic kapı ve bit-FF dönüşümleri, bazı tanımsız kesit değerlerinin somutlaşması. |

Kesitler gerçek Q alias’larını bit düzeyinde eşledi. Pozitif kenar, asenkron reset değeri, clock/reset ve enable korunarak hesaplanan next-state fonksiyonu, modül çıkışları ve çocuk instance portları doğrulandı. Eşlenmiş Q ve çocuk çıkışları lemma için serbest ve ortak girdilerdi. Bu arayüzdeki koşullu kesit önermeleri tam çekirdek iç state assume’una dönüştürülmedi. Sürekli eşdeğerliğe geçişte resetin bu ilişkileri kurması ve tüm geçiş lemalarının kapanması gerekir. [İlk 125 kesitin sonuçları ve SHA’ları](../artifacts/ec09_r2/20261209-reference/transition/results.json).

- Silinen Q bitleri için ilgili hedef alias’ın gerçek reset değerine dönüştüğü ve kaynak next-state’in bu değeri koruduğu ayrı SAT ile doğrulandı. Register file’ın 32 bit `x0` durumu ve başka reset-sabit dilimleri bu yolla kapandı. COREV_CLUSTER=0 sleep hücresinin silinen `p_elw_busy_q` biti kaynak snapshot’ta hiçbir hücre girişi ve çıkış portuna bağlı değildi. Bu ölü state çıkarıldığında iki sleep kesiti ve clock gate sınırı eşleşti. [Reset-sabit lemalar](../artifacts/ec09_r2/20261209-reference/alternates/results.json) · [Sleep bağlantı ve geçiş kanıtı](../artifacts/ec09_r2/20261209-reference/sleep/results.json).
- Üç one-hot FSM’nin eski/yeni reset kodları tabloları kurdu. Divider ve aligner’da legal FSM geçişi ile diğer yerel port ve state geçişleri birlikte PASS. Multiplier’da FSM geçişi PASS, diğer modül portları ve state geçişi TIMEOUT. Controller için FSM çıkarımı denendi ve native logda başarılı one-hot recoding yok. İlk FSM miter denemesi yardımcı fonksiyonu process lowering’den geçirmediği için Yosys `check -assert` hatası verdi. `proc` eklenerek aynı native checkpoint’lerle ayrı reçetede tekrarlandı. [Encoding tabloları ve ispatlar](../artifacts/ec09_r2/20261209-reference/fsm-v2/results.json) · [İlk ERROR](../artifacts/ec09_r2/20261209-reference/fsm/results.json).
- Register file’daki üç ara `$mem_v2`, tek asenkron okuma portlu ve yazmasız 32×32 bit ROM. Her INIT adresi tanımlı. Bu tablolar saptanan pin ve bit sırasıyla bağımsız lookup olarak çözüldü. Register file’ın ROM oluşturma ve mantık olarak eşleme komşu kesitleri PASS aldı. [Üç ROM ve iki SAT bağı](../artifacts/ec09_r2/20261209-reference/rom/results.json).
- İlk native SAT kesitlerindeki sekiz soyut fark tanığında bilinen bitler arasında 0↔1 farkı görünmedi. Yedi kesitte yönlü tanımlı-kaynak refinement geçti, multiplier’da refinement TIMEOUT. Bu sonuçlar kesitteki X/Z ve yasal next-state erişilebilirliği ayrımı gerektirir. Bunlardan özgün kaynak hatası veya koşulsuz eşdeğerlik çıkarılmadı. Son generic kapıda ALU, multiplier ve popcount için açık TIMEOUT var. [Soyut VCD farkları ve sınırlı refinement](../artifacts/ec09_r2/20261209-reference/alternates/results.json).

Yosys 0.70+219, SBY v0.70-9 ve Bitwuzla 0.9.1 kullanıldı. Kesit SAT’ları Yosys’in native SAT motorunda ilk turda parça başına en çok 4 s ile yürüdü. Aşamalar 47,36 s, açık kesit alternatifleri 18,53 s, exact checkpoint sentezi 9,48 s ve 500.404 KiB tepe RSS. FSM, ROM ve sleep alt koşularının ayrı sınırları ve ölçümleri gerçek loglarda. Referans tam zinciri açık kaldığında aday için yeni RTL→generic zinciri başlatılmadı. Ara ispatların hangi kapsamda birleşebileceği, hash’leri, ortak Q kesitleri ve hazır reset sınırı birlikte gözden geçirildi. [R1 zinciri ve SHA denetimi](../artifacts/ec09_r2/20261209-reference/scope-audit.json).

## Tarihsel 82 bit ve latch

Tarihsel source→normalize çiftinin dosyaları R1 native proof SHA’larıyla denetlendi. R2 fiziksel-clock sentez checkpoint’leriyle ortak bir ara artefakt yok. Tarihsel çiftte formal global-step FF ve gözlem sinyalleri bulunuyor. Gerçek sentez zinciri FF, clock gate, FSM, ROM ve generic kapı dönüşümlerini içeriyor. Aynı RTL modüllerinin görülmesi iki açık yükümlülüğün tek bir neden olduğunu göstermiyor. [Kaynak/hedef bit ve alias envanteri](../artifacts/ec09_r2/20261209-reference/feedback-v2/cover-and-state-audit.json).

Üç bağımsız Bitwuzla lemması değişmeyen dış çevre varsayımlarıyla base15 ve tümevarım PASS verdi. İlk lemma aktif reset altında 83 bitin iki tarafta gerçek async reset değerlerine geldiğini doğruladı. İkincisi aynı düşük fazda latch Q’nun scan girişine eşitliğini, üçüncüsü yüksek fazda latch Q’nun tutulmasını doğruladı. Tepe RSS sırasıyla 183.936, 180.644, 180.532 KiB ve duvar süreleri 10,94, 10,99, 10,84 s. Ayrı cover işlerinin genel hükmü 14 s sınırında `TIMEOUT`. İstenen yerel guard’ların her biri native log ve tamamlanmış VCD ile adım 9, 9 ve 11’de bağımsız doğrulandı. Başka cover hedeflerinin batch sonucu değiştirilmedi. [Proof ve hedef, solver, reset, enable, bağımlılık, SCC ve maliyet matrisi](../artifacts/ec09_r2/20261209-reference/feedback-v2/results.json) · [Yerel cover denetimi](../artifacts/ec09_r2/20261209-reference/feedback-v2/cover-and-state-audit.json).

Sürekli post-reset Q ilişkisi R1’den gelen sonuçlarla aynı kapsamda açık. `mie_q` 32, ALU-A 32, ALU-B 12, CSR erişimi 1, CSR op 2, debug mode 1, debug request 1 ve core busy 1 bit için önceki base case PASS ve tümevarım TIMEOUT. `fetch_enable_q` tek bit sürekli PASS. Yeni reset/latch lemaları bu 82 bit için reset sonrasındaki keyfî çalışma süresini kapsamaz ve latch D’nin değişen feedback altındaki sürekli ilişkisini kapatmaz.

## Korunan fiziksel profil

R1’den exact Verilog, SDC, LEF/Liberty/RC ve post-repair logları tekrar bağlandı. Fiziksel deney yeniden koşulmadı. Aynı 10 ns propagated-clock placement/CTS profilinde en düşük raporlanan setup ve hold payları şöyledir.

| Son R1 raporu | Referans | c01 |
|---|---:|---:|
| En düşük setup slack | +0,379073 ns | +0,402651 ns |
| En düşük hold slack | +0,001874 ns | +0,002000 ns |
| Setup WNS/TNS | 0 / 0 ns | 0 / 0 ns |
| Hold WNS/TNS | 0 / 0 ns | 0 / 0 ns |

Setup uçları referansta `debug_req_i → instr_addr_o[2]`, adayda `debug_req_i → instr_addr_o[3]`. Her rol için setup ve hold’da ayrı 24 native yol kaydı, start/end ve clock-group kırılımı bulundu. Küçük pozitif paylar bu yerleşim RC profiline aittir. Ayrıntılı routing, çıkarılmış parazitik ve ICG timing arc kapıları açık. R1’in kayıtlı CTS uyarıları duruyor. [Native paylar ve fiziksel/mapped SHA bağları](../artifacts/ec09_r2/20261209-reference/scope-audit.json).

## Sonraki kapsam

[EC-10 teknik hazırlığı](EC10_CRITICAL_PATH_READINESS.md) yol çıkarımı, RTL provenance, kritik-yakını sınıflama, atomik çok dosyalı düzenleme ve formel/fiziksel seçim kapılarını değerlendirir. Bu çalışma EC-09’un otomatik yeni revizyonunu veya EC-10 uygulamasını başlatmadı. Yeni LLM deneyi, RTL adayı ve SDC değişikliği yapılmadı.

## Regresyon

Tam `bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` verdi. 799 Python testi 831,61 s’de tamamlandı. Pytest hata, başarısızlık ve atlama sayıları sıfır. 15 JavaScript testi geçti. Chromium ilk koşuda mevcut klavye odağı kontrolünde `BODY` hatasını tekrar üretti. Uygulama kodu değişmeden yeni koşu 22 rotayı geçti. Yedi PPA çifti R1 ile birebir eşleşti. 14 mapped/binding, yedi özgün negatif kaynak replay ve 341 upstream dosya denetimi geçti. 8.150 tarihsel dosyanın 8.144’ü eşleşti. Aynı altı metadata `ERROR` nedeniyle bağımsız denetim kod 2 verdi ve regresyon alt durumu PASS oldu. CG-C `PARTIAL`. [Tam koşu](../artifacts/validation/20261209T144544Z_6/summary.json) · [Regresyon denetimi](../artifacts/validation/20261209T144544Z_6/ec09_r2_regression_audit.json) · [Chromium ilk hata](../artifacts/ec09_r2/20261209-reference/browser.log) · [Chromium tekrar](../artifacts/ec09_r2/20261209-reference/browser-retry/browser-summary.json) · [Makine tarafından doğrulanan kabul kaydı](../artifacts/ec09_r2/20261209-reference/acceptance.json).

## Tekrarlama

```bash
source scripts/environment.sh
ec09_source=artifacts/ec09/20261208-c01-core
ec09_r1=artifacts/ec09_r1/20261209-c01-closure
ec09_r2_new=artifacts/ec09_r2/reproduction
mkdir "$ec09_r2_new"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_synthesis "$ec09_r1/proof/reference-v2" "$ec09_r2_new/stages"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_transition "$ec09_r2_new/stages" "$ec09_r2_new/transition"
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec09_r2_open "$ec09_r2_new/stages" "$ec09_r2_new/transition" "$ec09_r2_new/alternates"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_fsm "$ec09_r2_new/stages" "$ec09_r2_new/fsm"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_rom "$ec09_r2_new/stages" "$ec09_r2_new/rom"
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_rom "$ec09_r2_new/stages" "$ec09_r2_new/sleep" --sleep-dead-state
"$RTL_ENGINE_PYTHON" -m scripts.run_ec09_r2_feedback "$ec09_r1" "$ec09_r2_new/stages" "$ec09_r2_new/feedback"
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec09_r2_feedback "$ec09_r2_new/feedback"
"$RTL_ENGINE_PYTHON" -m scripts.audit_ec09_r2_scope "$ec09_r1" "$ec09_source" "$ec09_r2_new"
```
