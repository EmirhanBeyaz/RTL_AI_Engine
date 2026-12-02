# Kaynak/native durum hizalaması — 26 Kasım 2026

Motor artık işlenmiş kaynak RTL ile normalize model arasındaki **bütün state bitlerini ve fiziksel çıkışları birlikte** sınayan bağımsız bir akışa sahiptir. Sayaç ve izole sleep/gate kontrollerinde base case + tümevarım PASS, reset cover'ları ve özgün kaynak replay'leri PASS; fiziksel negatifler gerçek FAIL/replay verdi. Gerçek CV32E40P için 181 state hücresi/2.438 bitin tamamı eşleştirildi. Base24 PASS; induction **TIMEOUT** (120.001724 s). **CG-C PARTIAL** kaldı.

Yeni tam `bash scripts/run_checks.sh`: **475 test**, failures/errors/skipped=0, pytest XML süresi 573.394 s, komut kod 0/PASS_WITH_WARNINGS. [Özet](../artifacts/validation/20261126T152505Z_4/summary.json), [pytest](../artifacts/validation/20261126T152505Z_4/pytest.log), [yeni deney](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/results.json), [kanıt denetimi](../artifacts/validation/20261126T152505Z_4/state_alignment_evidence_audit.json), [regresyon ve PPA denetimi](../artifacts/validation/20261126T152505Z_4/state_alignment_regression_audit.json).

## Teslim edilen motor bileşeni

[State alignment modülü](../rtl_engine/state_alignment.py), mevcut kapalı kaynak/native hazırlığını ilk SHA'larıyla doğrular; iki JSON için bit başına ortak, görünür alias ilişkisi çıkarır. Parçalanmış register alanları ve geniş bus içindeki Q bitleri de kapsanır. Bit ID'leri farklı elaborasyonlar arasında kopyalanmaz. Bütün mevcut alias'lar aynı native hedefe çözülmelidir; eksik, çelişen, X/Z veya desteklenmeyen gözlem ERROR olur. Bilinen 0/1 sabit hedefler ancak gerçek assert ispatından geçerse kabul edilebilir.

Her modele yalnız `rtl_alignment_state_o` output alias'ı eklenir. Geriye kalan hücreler, portlar, bağlantılar ve native 0/1/X init nitelikleri aynı kalır. Kaynak tarafında gerçek `$adff/$dff/$dlatch`, native tarafta gerçek global `$ff` kayıtları korunur. Ortak-Q cutpoint, iç state/enable assume veya DUT state forcing kullanılmaz. İki model bağımsız başlangıçlarla çalışır; Q eşitliği yalnız belirtilen reset prefix'inden sonra **assert yükümlülüğüdür**.

Tam miter bütün fiziksel çıkışların yanı sıra state vektörünü karşılaştırır. F4-B dış varsayımları, root 0011, iki reset çevrimi, faz 1/3 giriş değişimleri ve mevcut sabit port değerleri aynıdır. Reset-prefix sayaç sınırları da **ek assert yükümlülükleri** olarak sınanır; varsayım veya çekirdekte kapanmış invariant gibi kullanılmaz. Kapalı latch'in kullanılmayan D kolu gözlemlenmez; DUT mantığı değiştirilmez.

Türetme inputları/export tarifi ilk `derivation_binding.json` ile, gerçek proof/cover logları ve VCD'ler ayrı ilk `evidence_binding.json` ile mühürlenir. Sonradan dönen bir hash listesi bu kayıtların yerini alamaz. Native source-copy/miter/config bağları da ayrıca doğrulanır. Eski veya dolu deney dizinine yazılmaz; her platform koşusu yeni UUID dizini oluşturur.

Bu temsil ve ispat altyapısı bir bilimsel optimizasyon yöntemi değildir. SCI-E algoritması seçilmedi; Strategy/CandidateGenerator, LLM, UI, HKL/RAG veya multicore uygulaması geliştirilmedi.

## Gerçek çekirdek deneyi

26 Kasım koşusu, [8 Kasım hazırlığını](../artifacts/ec01/runs/20261108T174903Z_aaf23ad3/preparation/preparation_result.json) salt okunur yeniden kullanır; bu hazırlık bugün yeniden yapılmış sayılmaz. Kaynak dosyalarından taze snapshot alınmış ve eski 29-dosyalı kaynak hash'leriyle karşılaştırılmıştır. Pinned CV32E40P v1.8.3 kaynakları değiştirilmedi. Aynı tarife ait 181 raw state hücresi/2438 bit ve 726 native FF/5240 bit fiziksel alan veya önceki observer modellerinin sayımı değildir.

| Kontrol | Gerçek sonuç | Kabul sınırı |
|---|---|---|
| Tüm state eşlemesi | 181 hücre, 2438 bit; eksik/çelişkili bit yok | Yapısal gözlem ilişkisi; tek başına davranışsal PASS değil |
| State + 13 fiziksel çıkış/113 bit | base 24 PASS; induction TIMEOUT | 0..23 sonlu prefix; karşılaştırma 8..23; sınırsız eşdeğerlik yok |
| Reset release/reassert cover | 2 PASS | Startup/reset erişimi; boot/ISA/liveness değil |
| Özgün kaynak/native cover replay | 2 PASS | Kilitli sv2v → dört değerli Icarus; fiziksel çıkışlar karşılaştırılır |
| Kasıtlı core_sleep_o inversion | native FAIL, 12.189 s | Native model negatif kontrolü; upstream kaynak bug'ı değil |
| Negatif özgün kaynak replay | PASS; adım 8/faz 0 core_sleep_o farkı | Gerçek fiziksel çıkış karşı örneği; eksik girdi/state doldurulmadı |

[Base logu](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/positive/proof/prove/engine_0/logfile_basecase.txt), [induction logu](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/positive/proof/prove/engine_0/logfile_induction.txt), [fiziksel negatif logu](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/negative/proof/prove/engine_0/logfile_basecase.txt), [özgün negatif replay](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/negative_replay/replay_result.json), [tam eşleme planı](../artifacts/state_alignment/runs/20261126T152507Z_32cdd6b3/positive/plan.json).

Bağımsız bitlerin tek tek ispatlandığı veya 2438 sınırsız lemma kapandığı iddia edilmez: bu, bütün Q ilişkisini birlikte sınayan bir **invariant adayıdır**; core induction tamamlanmadı. Aynı generic akış iki küçük kontrolde sınırsız PASS vermiştir. Kaynak/native state ilişkisi, referans/adayı karşılaştıran core eşdeğerliği veya ISA/specification kabulü değildir. Standalone phase `normalization_equivalence/source_equivalence=NOT_RUN` tutar; platform deneyi source replay'leri de kaydederek normalization TIMEOUT raporlar. Best/comparison_key null, optimization_success=false, measurement NOT_RUN'dır.

## Bütçe ve tamamlanmayan ispat

Üretim akışı SMTBMC/Bitwuzla, depth24, faz başına 120 s kullanır. Önceki 60 s koşusuyla hız veya başarı üstünlüğü karşılaştırması yapılmaz. Aynı state vektörlü ilk düz miter ve sayaç-assert miter'i 120 s'de TIMEOUT kaldı; eski deneyler korunur. Sabit offline ABC/PDR tanısı da [60 s'de TIMEOUT](../artifacts/state_alignment/development/20261126/pdr_2626e47c/result.json) verdi. Kısmi PDR iç ilerlemesi tam ispat sayılmaz; native sonuç, production kabulü ve araştırma algoritması değişmez. PDR prove'da depth24 sınırlı BMC iddiası üretilmez.

Kullanılan Yosys/SBY/Bitwuzla sürümleri gerçek faz loglarında; Yosys0.70+219, SBYv0.70-9-g79fc9ed, Bitwuzla0.9.1. Yosys binary/Slang ve sv2v path/SHA bağları eski origin ve yeni replay kayıtlarında tekrar denetlenmiştir. Araç/model/PDK kurulmadı. Ölçülmeyen timeout RSS/CPU alanları UNAVAILABLE kalır; sayı üretilmez.

Açık teknik sorun, kaynağın gerçek state'i ile normalize modelin yardımcı örnekleme geçmişleri arasındaki sınırsız tümevarım kapanışıdır. Bütün Q alias'larını bulmak bu semantik öncülü kendiliğinden kapatmaz. İç Q'ları veya internal clock enable'ı eşitleyen assume eklenmedi.

## Regresyon ve tarihsel kayıtlar

**26 yeni test**, eski 449 ile toplam 475. Hedefli kontrol 144 test/28.20 s geçti. Yeni testler gerçek state/çıkış proof'ları, cover/özgün replay, fiziksel negatif/replay, bus içi bit eşlemesi, hücre/init değişmezliği, belirsiz/eksik gözlem reddi, ilk ledger ve VCD bağları, eski dizine yazmama ve geçersiz origin reddini kapsar.

Yedi karşılaştırılabilir teknoloji çiftinin bütün metrikleri aynı; **14 mapped/binding PASS ve yedi kaynak negatif replay** korundu. Core generic 24795/24938 ve 236 lint tanısı aynı. PASS_WITH_WARNINGS temiz lint değildir. Bu state deneyi yeni core alan/gecikme/güç ölçümü veya optimizasyon kazancı üretmez. Tam kontrolün dış core-event/state-boundary pilotları varsayılan komutta NOT_RUN; ayrı bu deney TIMEOUT'tur.

341 upstream dosya doğrulandı. Önceki EC-01/native history kanıtları yeni audit çıktılarında yeniden denetlendi. Önceki 8150 kayıt listesinde aynı altı yardımcı Git command metadata istisnası dışında ek fark yok; 8144 kayıt aynı. Devralınan **tarihsel integrity=ERROR** onarılmış sayılmaz. Native ilk kanıt bağları ve yeni deney evidence audit'i PASS, çalışan regresyon PASS olarak ayrı tutulur. [Önceki olay](EC01_CORE_FORMAL_DIAGNOSTICS.md).

## Çalıştırma ve değişen dosyalar

```bash
.venv/bin/python -B -m scripts.run_cv32e40p_alignment --baseline-result artifacts/ec01/runs/20261108T174903Z_aaf23ad3/results.json --timeout-seconds 120 --depth 24
bash scripts/run_checks.sh
```

İlk komut bu koşuda kod 2/TIMEOUT; ikincisi kod 0/PASS_WITH_WARNINGS. [Yeni platform sürücüsü](../scripts/run_cv32e40p_alignment.py), [generic motor](../rtl_engine/state_alignment.py), [26 test](../tests/test_state_alignment.py). Mevcut qualification, F4/CLI lint sınırları, post-map/PPA ve SQLite şemaları değiştirilmedi; yeni iç sonuç kendi v1 şemasındadır. IP isimleri yalnız platform/test adaptöründedir.

Sonraki tek kapı, tam state adayını yeni varsayım eklemeden daha küçük, başlangıç/reset/clock-history öncülleri açık **bağımsız yükümlülüklere** ayırmanın fizibilitesidir. Yerel kabulü bütün-core kabulüne yükseltmeden bu öncüller kapatılmalıdır. CG-A/B önceki kapsamlarında PASS, CG-C PARTIAL, CG-D/E NOT_RUN kalır.

Sonraki [bağımlılık bölümlemesi](ALIGNMENT_PARTITIONS_VALIDATION.md), 7 SCC'den 1-bit fetch ilişkisini sınırsız yerel PASS ile kapattı. Büyük SCC TIMEOUT, bağımlı beş grup NOT_RUN; bu belgedeki tam-state TIMEOUT yeniden yazılmadı veya PASS'e yükseltilmedi.
