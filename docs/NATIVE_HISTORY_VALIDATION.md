# Native saat/latch geçmişi lemaları — 8 Kasım 2026

Gerçek CV32E40P modelinde dört bağımsız **assert** ailesi base case + tümevarımla PASS verdi. Beş native cover ve iki bozuk yardımcı kayıt için erişilebilir native FAIL izi alındı. Kaynak/native köprüye yalnız bu kanıtlanmış ilişkiler ek assert olarak eklendi: base24 PASS, induction **TIMEOUT** (60.001753 s). **CG-C PARTIAL**; sınırsız source/native veya referans/adayı karşılaştıran tam çekirdek eşdeğerliği tamamlanmadı.

Yeni tam `bash scripts/run_checks.sh` koşusu **449 test**, failures/errors/skipped=0, 557.66 s pytest, komut kod0/PASS_WITH_WARNINGS verdi. [Koşu özeti](../artifacts/validation/20261108T185615Z_4/summary.json), [pytest](../artifacts/validation/20261108T185615Z_4/pytest.log), [native kanıt denetimi](../artifacts/validation/20261108T185615Z_4/native_history_evidence_audit.json), [PPA/tarihsel denetim](../artifacts/validation/20261108T185615Z_4/native_history_regression_audit.json).

## Model, bağımsız yükümlülükler ve kapsam

Önceki EC-01'in [ilk SHA bağlı hazırlığı](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/preparation/preparation_result.json) **salt okunur** kullanıldı. Yeni inceleme için modelin ayrı kopyasına yalnız sekiz output alias'ı eklendi; hücreler, bağlantılar, bütün eski port/netler ve init nitelikleri birebir aynı kaldı. Bu deney eski hazırlığı yeni yapılmış saymaz. Asıl kaynak hâlâ kilitli v1.8.3, 29 dosyalı doğrudan top'tur; 181 raw state hücresi/2438 bit, 726 global FF/5240 native bit bu tarife aittir ve alan metriği değildir.

R=root, G=gated, L=orijinal latch gözlemi, E=iç clock enable, S=scan, V=bir önceki global örnek mevcut, H=daha önce en az bir R=0 örneği görüldü olsun. V ve H yalnız harness geçmişidir; DUT durumunu başlatmaz veya sürmez.

| Aile | Kanıtlanan ilişki |
|---|---|
| samples | V ⇒ her Sample_R/G/L(t) = R/G/L(t−1) |
| gate | (!R veya H) ⇒ G = R AND L |
| transparent | !R ⇒ L = E OR S |
| hold | V ve R ⇒ L(t) = L(t−1) |

Sample register'lar üretilmiş hücre adları veya başka elaborasyondan bit ID'siyle eşleştirilmez: gerçek `$ff.D` bağlantıları seçilen sinyale eşitse bütün ilgili Q'lar gözlemlenir. **4 root + 177 gated + 1 latch =182** tek bitlik örnekleme kaydı, sekiz alias/187 gözlem biti vardır. Bağımsız miter **tek native model** içerir; ikinci modelle ortak state/eşitlik varsayımı yoktur. Clock/reset/scan/data için ilave `assume` yoktur. Native başlangıç nitelikleri olduğu gibi kalır, ilk örnekten önce previous-value eşitliği iddia edilmez. Generic phase sonuçlarındaki proof_context çağıranın F4-B ayar kaydıdır; bu bağımsız custom miter ortam kısıtlarını kullanmaz. Gerçek assume listesi boş olan ilk SHA bağlı miter ve denetimi etkilidir. İspat binary native formal semantiğindedir; IEEE dört-değerli/timing eşitliği iddia edilmez. Kapalı latch'in kullanılmayan X içerebilen D kolu gözlemlenmez; DUT mantığı maskelenmez veya değiştirilmez.

Bu, keyfî giriş geçmişleri üzerindeki **yerel native geçiş lemalarıdır**. Bağımsız kaynak/native Q hizalaması, reset sonrası bütün mimari state ilişkisi ve tam event-history bileşimi henüz kapanmadı. Bu lemalar ISA/protokol/liveness, source dönüşüm qualification'ı, CG-D durmuş-root kabulü veya CG-E teknoloji ICG/STA kanıtı değildir. İzole sleep modelinde gated clock tüketicisi olmadığından gated sample sayısı sıfırdır ve yok olan bir kayıt kanıtlanmış gösterilmez.

## Gerçek araç sonuçları

Son native deney: [results.json](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/results.json). Her faz gerçek SBY/SMTBMC/Bitwuzla loglarını, miter/config/native-copy ilk SHA'larını ve mevcut kaynak kullanımını ayrı saklar. Depth24 ve her prove/cover için 60 s bütçe kullanıldı; dört lemaya ayrılan bütçeler tek bir 60 s karşılaştırması değildir.

| Aile | Native hüküm | Base | Induction | Duvar süresi (s) |
|---|---|---|---|---|
| samples | PASS | PASS | PASS | 41.156 |
| gate | PASS | PASS | PASS | 36.135 |
| transparent | PASS | PASS | PASS | 44.957 |
| hold | PASS | PASS | PASS | 32.233 |

Beş cover: root_low, root_high, gate_high, hold_high, scan_low; hepsi PASS. Bunlar [native cover izleri](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/cover/cover/engine_0/logfile.txt) olup yeni özgün-source replay'i veya önceki yedi core cover'ının yeniden çalışması diye sunulmaz.

| Negatif kontrol | Gerçek değişiklik | Sonuç ve bağımsız iz denetimi |
|---|---|---|
| samples | Bir root-sample FF'nin D'si 0 yapılır | native FAIL; önceki root ile örneklenen Q farkı VCD'de doğrulandı |
| hold | Latch-history FF'sinin D'si scan'e bağlanır | native FAIL; yüksek fazda L(t)≠L(t−1) VCD'de doğrulandı |

Bu iki FAIL'in kapsamı **bozulmuş native yardımcı kayıt** ve ilgili assertion'dır. Özgün RTL replay'i yapılmış fiziksel çekirdek hatası değildir; `source_equivalence=NOT_RUN` kalır. [Ham sample FAIL](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/negatives/samples/prove/engine_0/logfile_basecase.txt), [ham hold FAIL](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/negatives/hold/prove/engine_0/logfile_basecase.txt); ilk VCD SHA'ları ve bağımsız örnekler [kanıt denetiminde](../artifacts/validation/20261108T185615Z_4/native_history_evidence_audit.json).

Son araç sürümleri native proof'un `tools` loglarında ve tam regresyonda kaydedildi: Yosys0.70+219 (5053d0e26), SBYv0.70-9-g79fc9ed, Bitwuzla0.9.1; mevcut EQY, Verilator, Icarus, sv2v ve OpenSTA kurulumu değiştirilmedi. Yeni araç/model/PDK indirilmedi.

## İlk başarısız deneme ve açık başlangıç öncülü

[İlk kısa fizibilite koşusunda](../artifacts/native_history/development/20261108/probe_36e0ba08/gate/prove/engine_0/logfile_basecase.txt), koşulsuz G=R AND L assert'i keyfî başlangıcın adım0'ında native FAIL verdi. Hazırlıktaki [normalize.log](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/preparation/normalize.log) otomatik clock-gate peephole dönüşümünü gösterir: gate tüketimi için ek örnekleme kaydı oluşur, orijinal latch alias'ı da kalır. İlk keyfî durumda bu iki kayıt aynı olmak zorunda değildir. Bu nedenle ilişki **ilk düşük örneğin ardından veya mevcut root düşükken** ispatlandı. H başlangıçta0'dır, root hiç düşük olmazsa H=1 varsayılmaz; bu kapsam dışı başlangıca ilişkin iddia üretilmez. Geçerli F4-B köprü zaten root=0 ile başlar, fakat bağımsız lemma bu ortam varsayımını kullanmaz.

Bu davranış kaynak RTL bug'ı veya normalizasyonun işlevsel çürütülmesi diye yorumlanmadı. Resmî [clk2fflogic belgeleri](https://yosyshq.readthedocs.io/projects/yosys/en/latest/cmd/index_formal.html#clk2fflogic-convert-clocked-ffs-to-generic-ff-cells) otomatik `peepopt -formalclk` adımını açıklar. Tarihsel recipe değiştirilmedi, `-nopeepopt` ile yeni model oluşturulmadı. İlk relative-path probe'u GNU time log yolunda ERROR verdi; sürücü mutlak yeni UUID çalışma dizini kullanır. Bu başarısız geliştirme kayıtları korunur.

## Güçlendirilmiş kaynak/native köprü

[Son köprü](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/strengthened_bridge/formal_result.json), aynı bağlı processed source Verilog'u ile observation eklenmiş native JSON'u karşılaştırır. **13 fiziksel çıkış/113 bit** ve mevcut reset/0011/faz/altı sabit girdi sözleşmesi korunur. İlk native model ve kaynak hash'leri değişmez. Lemalar yalnız native tarafta ek **assert** olur; `assume`, state cutpoint, Q eşitliği, enable sabitleme veya DUT init forcing eklenmez. Builder bütün dört ailenin gerçek base+induction PASS'ini, aynı model SHA'sını, miter içeriğini ve ilk native/log bağlarını tekrar denetler. Eksik, TIMEOUT veya ilgisiz proof güçlendirme olarak kullanılamaz.

Native sonuç TIMEOUT, base24 PASS, induction tamamlanmadı. [Base logu](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/strengthened_bridge/prove/engine_0/logfile_basecase.txt), [induction logu](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/strengthened_bridge/prove/engine_0/logfile_induction.txt), [ilk bağ kaydı](../artifacts/native_history/runs/20261108T185706Z_eab94fd6/strengthened_bridge/input_binding.json). Bu deneme bağımsız source cover/replay qualification'ı yapmaz; `bridge_acceptance=NOT_RUN`, core source equivalence NOT_RUN, optimization_success=false, best/comparison_key=null. Yerel lemaların tam-core solver maliyetini düşürdüğü gösterilmedi.

Upstream sleep latch alias'ı `clk_en`, core generic modeldeki alias `enable_latched` olduğundan bu isimler yalnız platform/test adaptörlerinde seçilir; genel motora IP adı eklenmedi. İzole gerçek upstream sleep modelinde aynı güçlendirme **base+induction PASS** verdi; bu test tüm fiziksel sleep çıkışlarını korur. Tam çekirdek kabulüne yükseltilmez.

## Regresyon, değişmezlik ve mevcut sınırlar

**21 yeni test**, eski428 ile toplam449: gerçek dört proof/cover, iki native negatif, sleep köprüsü, kaynak/init değişmezliği, yanlış alias/receipt/lemma reddi, mevcut gözlem dizinine yazmama ve çevre/çıkış assertion'ını zayıflatma reddi. Odak kontrolü 118 test/21.80 s; [log](../artifacts/native_history/development/20261108/targeted_4.log). Tam kontrol bütün eski testleri ve mevcut EDA pilotlarını çalıştırdı.

Yedi karşılaştırılabilir PPA çiftinin bütün alan/STA metrikleri öncekiyle aynı; **14 mapped/binding PASS ve yedi gerçek kaynak negatif replay** korundu. Generic core 24795/24938,236 lint tanısı aynı. Bu yeni lemma deneyi ölçümsüzdür; mevcut blok PPA tekrarları full-core teknoloji PPA'sı veya yeni optimizasyon kazancı değildir. Dış experimental_core_event/state_boundary pilotları varsayılan tam komutta NOT_RUN kalır.

341 upstream dosya doğrulandı. Yeni model/miter/config/log ilk SHA denetimi PASS. EC-01'den devralınan altı yardımcı Git command metadata istisnası **tarihsel integrity=ERROR** olarak korunur; orijinal SHA listesi değiştirilmedi ve bu koşu olayı onarılmış saymaz. Önceki8150 listesinde8144 dosya aynı, aynı altı istisna dışında yeni değişiklik yok. [Önceki olay](EC01_CORE_FORMAL_DIAGNOSTICS.md); ayrı regresyon ve native kabul durumları [denetim JSON'larında](../artifacts/validation/20261108T185615Z_4/native_history_regression_audit.json).

Çalışan kod: [native_history.py](../rtl_engine/native_history.py), [native_preparation.py](../rtl_engine/native_preparation.py), [platform sürücüsü](../scripts/run_cv32e40p_history.py), [21 yeni test](../tests/test_native_history.py). Genel evaluate/F4/post-map/PPA/SQLite ve source/native qualification kabul kuralları korunur. Motor içinde IP adı yoktur; alias'lar platform sürücüsündedir.

## Tekrarlama ve sonraki kapı

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_history --baseline-result artifacts/ec01/runs/20261108T174903Z_aaf23ad3/results.json --timeout-seconds 60 --depth 24
bash scripts/run_checks.sh
```

İlk komut yeni UUID dizini oluşturur ve bu denemede kod2/TIMEOUT verdi; ikincisi kod0/PASS_WITH_WARNINGS. Önceki native modeller/proof dizinleri üzerine yazılmaz. Ön koşul mevcut source-preparation ilk SHA'larının doğrulanmasıdır; eksik araç/girdi PASS olmaz.

Sonraki tek iş: **işlenmiş kaynak state'i ile native history/state arasındaki reset sonrası hizalama ilişkilerini açık, bağımsız assert yükümlülükleri olarak tanımlayıp mekanik kapanışını sınamak.** Bu çalışmadaki tek-model lemaları o çapraz-model öncülleri kapatmış sayılmaz; kapanmadan assume-guarantee/core PASS kabulü yoktur. CG-A/B önceki sınırlı kapsamlarında PASS, CG-C PARTIAL, CG-D/E NOT_RUN. SCI-E algoritması seçilmedi; LLM/UI/RAG/multicore veya optimizasyon politikası uygulaması başlatılmadı.

26 Kasım [state alignment devamı](STATE_ALIGNMENT_VALIDATION.md) bütün processed-source Q bitlerini native alias'larına bağladı ve gerçek state/physical assert deneyi çalıştırdı. Küçük kontroller PASS; core 2438 bit base 24 PASS/induction TIMEOUT. Tek-model history lemaları veya tam Q listesi tek başına çapraz-model unbounded kabul değildir.
