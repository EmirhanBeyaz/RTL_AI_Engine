# Durum bağımlılıkları ve bölüm ispatları — 26 Kasım 2026

Çekirdeğin mevcut processed-source/native modellerinde **bir bitlik `fetch_enable_q` hizalaması base case + tümevarımla PASS** verdi. Bu, mevcut F4-B sözleşmesi altında yerel bir temsil ilişkisidir; ISA/specification veya tam çekirdek kabulü değildir. Bağlı büyük bileşen TIMEOUT, diğer beş bileşen açık bağımlılıkları nedeniyle NOT_RUN kaldı. **1/2438 state biti yerel olarak kanıtlandı; 2437 bit açık. CG-C PARTIAL.**

Yeni tam `bash scripts/run_checks.sh`: **524 test**, failures/errors/skipped=0, pytest XML süresi 544.079 s; komut kod 0/PASS_WITH_WARNINGS. [Özet](../artifacts/validation/20261126T161205Z_4/summary.json), [pytest](../artifacts/validation/20261126T161205Z_4/pytest.log), [bölüm kanıt denetimi](../artifacts/validation/20261126T161205Z_4/partition_evidence_audit.json), [PPA/tarihsel denetim](../artifacts/validation/20261126T161205Z_4/partition_regression_audit.json), [gerçek deney](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/results.json).

## Kaynak grafiği ne gösteriyor?

Saat/reset envanterindeki üç grup — root-clock 3 bit, gated-clock 2434 bit, latch 1 bit — bağımsız ispat sınırları değildir. Yeni [generic analiz](../rtl_engine/alignment_partitions.py), her state hücresinin D **ve clock/reset/enable** fan-in'ini gerçek kaynak JSON'unda izler. Q bitine ulaşınca o state hücresini bağımlılık olarak kaydeder; derived clock içindeki AND/mux veya latch bağımlılığı atlanmaz.

Eşit genişlikli mux/bitwise routing'de yalnız karşılık gelen bitler izlenir. Diğer primitive/genişliklerde bütün girişler konservatif olarak alınır; signed-extension/aritmetik için tahmin yapılmaz. Standart, iteratif SCC ayrıştırması kullanılır. Grafik semantik olarak en küçük bölümleme veya native yardımcı-history kapanış teoremi değildir. Kaynak bağımlılıklarının kapanması sadece çalışma planlama koşuludur; gerçek PASS yine bütün modeller üzerindeki SBY ispatından gelir.

[İlk SHA bağlı grafik](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/partitions.json) tüm 181 hücre/2438 Q bitini tam bir kez kapsar:

| Bileşen | Hücre | State bit | Ön koşul bileşenleri | Gerçek sonuç |
|---|---|---|---|---|
| scc_000 | 175 | 2367 | scc_006 | TIMEOUT |
| scc_001 | 1 | 2 | scc_000 | NOT_RUN |
| scc_002 | 1 | 3 | scc_000, scc_006 | NOT_RUN |
| scc_003 | 1 | 32 | scc_000, scc_004, scc_005 | NOT_RUN |
| scc_004 | 1 | 1 | scc_000 | NOT_RUN |
| scc_005 | 1 | 32 | scc_000, scc_004 | NOT_RUN |
| scc_006 | 1 | 1 | yok | PASS |

```mermaid
graph LR
  scc_000["scc_000: 2367 bit / TIMEOUT"]
  scc_001["scc_001: 2 bit / NOT_RUN"]
  scc_002["scc_002: 3 bit / NOT_RUN"]
  scc_003["scc_003: 32 bit / NOT_RUN"]
  scc_004["scc_004: 1 bit / NOT_RUN"]
  scc_005["scc_005: 32 bit / NOT_RUN"]
  scc_006["scc_006: 1 bit / PASS"]
  scc_006 --> scc_000
  scc_000 --> scc_001
  scc_000 --> scc_002
  scc_006 --> scc_002
  scc_000 --> scc_003
  scc_004 --> scc_003
  scc_005 --> scc_003
  scc_000 --> scc_004
  scc_000 --> scc_005
  scc_004 --> scc_005
```

Büyük SCC 175 hücre/2367 bit içerir ve dışarıdan `scc_006`'ya bağlıdır. Beş feedforward bileşendeki 70 bit, büyük SCC veya birbirlerine bağlıdır; bağımlılıkları kapanmadan çalıştırılmadı. NOT_RUN başarı veya TIMEOUT diye gösterilmez. Farklı sırada/ek bütçeyle çalışma bu kayıtları yeniden yazmaz.

## İspat sözleşmesi ve ilk bağlar

[Önceki bağlı hizalama modelleri](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json) salt okunur kullanıldı. Yeni source/native model hazırlanmadı; modellerde hücre, bağlantı, init veya port değiştirilmedi. Yalnız miter'ın assertion projeksiyonu değişir. Her bölüm **aynı iki tam model** ile çalışır; state cutpoint veya ortak-Q input eklenmez. Yerel olmayan state'ler serbest input yapılmaz.

Saat/reset/başlangıç/sabit-input varsayım listesi parent ile aynıdır. Source/native Q vektörünün seçilmiş bitleri reset prefix'i sonrası assert edilir. Daha önce PASS olmuş destek ilişkileri de yeni miter'da **yeniden assert** edilir; assume yapılmaz. Destek yalnız aynı parent receipt, model ve canonical miter'a bağlı gerçek native base+induction PASS ise kullanılabilir. Değiştirilmiş group/bit/target/status metadata'sı ilk request ve native loglardan tekrar denetlenir.

İstek/indeks/destek/model/context ve otomasyon hash'leri SBY'den önce `request_binding.json` ile sabitlenir. Native private-copy/miter/config ilk kayıtları mevcut backend'dedir. Son `first_binding.json` bunları log ve varsa VCD ilk hash'leriyle birleştirir; ilk request mühürü üzerine yazılmaz. Dolu proof dizinine tekrar yazılmaz.

Parent'taki iki reset cover'ı ve ilk VCD bağları miras alınır; bunlar bugün yeni cover/replay yapılmış diye raporlanmaz. Bu kapsam yalnız koşullu binary native/event modeldir; dört-değerli/timing eşitliği, root-clock duruşu veya teknoloji ICG/STA kabulü yoktur.

## Gerçek pozitif ve negatif kontroller

* `scc_006` — fetch_enable_q, 1 bit: **PASS**, base24 ve tümevarım; 16.952001 s. [Base logu](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/obligations/scc_006/proof/prove/engine_0/logfile_basecase.txt), [induction logu](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/obligations/scc_006/proof/prove/engine_0/logfile_induction.txt).
* `scc_000` — hedef 2367 bit + yeniden assert edilen 1 destek biti: base24 PASS, **induction TIMEOUT**, 60.001757 s. [Base](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/obligations/scc_000/proof/prove/engine_0/logfile_basecase.txt), [induction](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/obligations/scc_000/proof/prove/engine_0/logfile_induction.txt). Bu bileşen veya destekli 2368-bit union kanıtlanmış gösterilmez.
* Diğer beş grup: **NOT_RUN**; [açık bağımlılık gerekçeleri](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/results.json) kayıtta. max_proofs 2, her prove 60 s, depth 24; ayrı bütçeler tek 60 s karşılaştırması değildir. Önceki bütün-state 120 s deneyiyle hız/üstünlük iddiası yoktur.

Kasıtlı negatifte yalnız native modelin **gözlem portundaki** seçilmiş bit inverter'a bağlandı. Orijinal DUT hücre/bağlantı/init ve fiziksel davranış aynı kaldı; auditor inverter kaldırılıp gözlem geri bağlanınca JSON'un original modelle birebir aynı olduğunu doğrular. Native **FAIL**, VCD'de adım 8, ready 1, source observation 0/native observation 1 verdi. [Ham FAIL logu](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/negative/proof/prove/engine_0/logfile_basecase.txt), [VCD](../artifacts/alignment_partitions/runs/20261126T155501Z_260457db/negative/proof/prove/engine_0/trace.vcd).

Bu negatif **işlevsel RTL bug'ı değildir**; `original_rtl_replay=NOT_RUN`, `functional_rtl_disproof=false`. Yalnız tam genişlikli, bilinen, başlangıçtan kesintisiz post-reset gözlem farkı state witness sayılır. Eksik/X/Z/yanlış genişlikli iz doldurulmaz ve UNKNOWN kalır. Önceki fiziksel negatif/replay kanıtları ayrıca korunur.

## Otomasyon, regresyon ve sınırlar

Yeni 49 test; önceki 475 ile **524**. Hedefli kontrol 181 test/30.97 s geçti. Counter/sleep üzerinde bağımlılık sıralı gerçek proof bankaları, gözlem negatifleri, graph SCC/clock bağımlılığı, mux/bit routing, kapanmamış bağımlılık reddi, canonical miter ve metadata/hash reddi, NOT_RUN kapsamı ve eski dizin koruması sınandı. Son incelemede aynı parent/model kapsamı ve tam grafik kimliği için ek aggregate kontrolleri eklendi; farklı modelde geçerli bir proof'un bankaya katılması veya eksik grafiğin tam kabul edilmesi reddedilir. Çekirdek deneyinin ilk otomasyon arşivi korunur; yalnız aggregate guard sonra güçlendirildi, native miter/varsayım ve model hash'leri değişmedi. İlk 520-test koşusu bu değişiklikten önceydi; son 524-test koşusu son kodla çalıştı. İlk hedefli koşudaki 1 test hatası, sentetik derived-clock fixture'ında isimli clock alias eksikliğiydi; fixture düzeltildi, başarısız log korundu. Gerçek kaynak veya ispat koşulu gevşetilmedi.

Yedi karşılaştırılabilir blok teknoloji çiftinin bütün metrikleri aynı; **14 mapped/binding PASS ve yedi gerçek kaynak negatif replay** korundu. Generic core 24795/24938, 236 lint tanısı aynı. Bu yeni bölümleme ölçümsüzdür; fiziksel çıkışlar bu bölüm deneyinde ispatlanmadı. State bankası bütün bitlerde PASS verse bile otomatik full-core/ISA/PPA kabulü üretmez; `full_core_acceptance=NOT_RUN`, `physical_output_proof=NOT_RUN`, best/comparison_key=null, optimization_success=false.

341 upstream dosya doğrulandı. Önceki tam-state ve EC-01 native kanıtları yeni audit konumlarında tekrar denetlendi. Önceki 8150 ledger'da 8144 kayıt aynı, aynı altı yardımcı Git metadata istisnası dışında ek fark yok; devralınan **historical integrity=ERROR** onarılmadı. Native yeni kanıt/çalışan regresyon PASS ayrı raporlanır. [Önceki olay](EC01_CORE_FORMAL_DIAGNOSTICS.md).

Yosys 0.70+219/SBY v0.70-9-g79fc9ed/Bitwuzla 0.9.1, aynı kaynak ve F4-B context'i kullanıldı. Gerçek command/log/SHA kayıtları faz dosyalarında; kesilmiş timeout kaynak monitöründe RSS/CPU UNAVAILABLE ise sayı üretilmez. Yeni araç, model, PDK kurulmadı. Standart dependency/SCC ve sabit proof sıralaması SCI-E özgün algoritma olarak sunulmaz; bilimsel algoritma seçilmedi.

## Tekrarlama ve sonraki kapı

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_partitions --alignment-result artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json --timeout-seconds 60 --depth 24 --max-proofs 2
bash scripts/run_checks.sh
```

Bölüm deneyi kod 2/TIMEOUT; tam kontrol kod 0/PASS_WITH_WARNINGS verdi. [Motor](../rtl_engine/alignment_partitions.py), [platform sürücüsü](../scripts/run_cv32e40p_partitions.py), [49 test](../tests/test_alignment_partitions.py). Mevcut state-alignment/qualification kabulü, default F4/lint ve PPA/SQLite şemaları değiştirilmedi.

Sonraki kapı, 175 hücrelik bağlı bileşende source/native örnekleme geçmişi ve reset olayları için daha küçük, açık öncüllü yükümlülüklerdir. Destek ilişkisinin graph üzerinde mevcut olması kanıtlanmış olması değildir. CG-A/B önceki kapsamlarında PASS, CG-C PARTIAL, CG-D/E NOT_RUN kalır. LLM/UI/RAG/multicore veya seçilmemiş optimizasyon algoritması uygulamasına geçilmedi.
