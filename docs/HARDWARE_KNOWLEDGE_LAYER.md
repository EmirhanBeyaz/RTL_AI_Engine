# Hardware Knowledge Layer

**HKL-01** mimari kararı 26 Ekim 2026'da alındı. Sekiz haftalık MVP ve SCI-E hedefi sürüyor. Özgün optimizasyon algoritması henüz seçilmedi. Görev durumu [PROJECT_SCOPE](PROJECT_SCOPE.md) içinde tutulur.

## HKL V1 ve modül analiz planı

2 Aralık 2026. `capture_knowledge` mevcut Yosys hiyerarşisini kaynak snapshot'ı, derleme sırası, bağımlılıklar, elaborasyon ayarları ve araç çıktısıyla bağlar. `hardware_knowledge.json` modül tanımlarını ve instance'ları ayrı kimliklerle tutar. Bir dosyada tanımlanan modülün birden fazla kullanımı ayrı yollar ve port bilgileriyle görünür. Yosys'in vermediği instance parametreleri `null` kalır. Beyan edilen kaynak revizyonu `declared_revision` alanındadır. CV32E40P için doğrulanmış Git kaydı ayrıca pilotun provenance alanındadır.

```bash
bash scripts/run_engine.sh inspect-design configs/hierarchical_datapath_validation.json \
  --target-file rtl/bitwise_unit.sv
bash scripts/run_engine.sh inspect-design configs/cv32e40p_compressed_decoder_rv32imfc.json \
  --target-file rtl/cv32e40p_compressed_decoder.sv
bash scripts/run_cv32e40p_pilot.sh
```

`inspect-design`, kapalı referans snapshot'ında hiyerarşiyi koruyarak elaborasyon yapar. Aday denemesi ve veritabanı kaydı açmadan `results.json`, yapısal görünüm ve istenirse `analysis_plan.json` üretir. Her proof ve ölçüm alanı `NOT_RUN` olur. Hedef dosya için tanım yeri görülmediyse plan `UNRESOLVED` gösterir. CV32E40P pilotu aynı görünümü kendi elaborasyon çıktısından üretir.

`optimize` planı lint, elaborasyon, sentez, referans RTL → mapped-netlist ispatı ve STA tamamlandıktan sonra, ilk üretim isteğinden önce oluşturur. Plan hedef instance'ları ve portları, sabit parametreleri, ölçüm kısıtları ve bütçeyi, referans alan/varış süresini ve aday kapılarını içerir. Referans ölçüm, mapped proof ve STA artefaktları ilk karmalarıyla bağlanır. Aday kapıları gerçek değerlendirme tamamlandığında kendi trial kayıtlarında sonuçlanır. Model istemine arayüz ve gerekli kontroller eklenir. Yerel dosya yolları ve ham kanıtlar deney dizininde kalır.

V1 JSON belgeleri üretir. Protokol ve saat/reset alanı analizi, tam bağlantı grafiği, lisans çözümleme ve geçmiş deney sorgusu açık işlerdir. Aşağıdaki modeller ve arayüzler sonraki genişletmeler için mimari taslaktır. [Uygulama](../rtl_engine/hardware_knowledge.py), [geliştirme komutları](development.md#kaynağa-bağlı-modül-analizi).

### Doğrulanan koşular

- Çok dosyalı datapath, 4 derleme girdisi ve 1 header ile elaborate edildi. `rtl/bitwise_unit.sv` iki generate instance'ında bulundu. Her iki hedefin çıkışı 8 bit, üst modülün çıkışı 16 bit. [Çok dosyalı sonuç](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/multifile.json).
- CV32E40P compressed decoder modülünün `FPU=0, ZFINX=0` ve `FPU=1, ZFINX=0` koşuları ayrı bağlam karmaları üretti. Tam çekirdek pilotu 29 kaynak dosyasından üst modül ve 24 alt instance kaydetti. Decoder, `cv32e40p_top/core_i/if_stage_i/compressed_decoder_i` yolunda ve 32 bit `instr_i` arayüzüyle bulundu. Pilot `PASS_WITH_WARNINGS` verdi. Tam çekirdek eşdeğerliği ve fiziksel PPA `NOT_RUN`. [RV32IMC](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/decoder_rv32imc.json), [RV32IMFC](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/decoder.json), [çekirdek pilotu](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/core/20261202T103024Z_d4ad76c3/results.json).
- ALU onarımında yapısal planla çalışan çevrimdışı model, özgün RTL'de replay edilen EQY karşı örneğinden yeni aday üretti. Aday EQY, mapped proof ve STA'dan geçti. 86,450 µm² ve 0,615191 ns ile referans korundu. 117 dosyanın kanıt karması ve deney bağlamları doğrulandı. [Canlı onarım sonucu](../artifacts/optimization/phase_b/repair_e9c37b3e65fb447eae5481163c31ec35/summary.json), [kanıt denetimi](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/evidence_audit.json).
- `bash scripts/run_checks.sh` 712 test ve `PASS_WITH_WARNINGS` ile tamamlandı. Altı yeni test dâhil sıfır hata, başarısızlık ve atlama var. Çıkış kodu 0. Yedi teknoloji çiftinde metrikler birebir aynı, 14 mapped proof ve artefakt bağı PASS, yedi kaynak negatif replay PASS. Tarihsel denetim aynı altı metadata uyuşmazlığını gösterdi. CG-C PARTIAL. [44 odaklı test](../artifacts/inspection/hkl_v1/acceptance_bh1ta3/focused.log), [tam kontrol](../artifacts/validation/20261202T103012Z_5/summary.json), [JUnit](../artifacts/validation/20261202T103012Z_5/pytest.xml), [karşılaştırma](../artifacts/validation/20261202T103012Z_5/hkl_v1_regression_audit.json).

## 1. Veri modeli ve mevcut kaynaklar

Katman, donanım bilgisini sürümlü ve kaynağı izlenebilir bir görünüm olarak sunacak. Mevcut `source_manifest.json`, `hierarchy.json`, `results.json` ve ExperimentStore kayıtları başlangıç girdileridir. Ham RTL, araç logları ve doğrulama sonuçları kendi depolarında asıl kanıt olarak kalır; bilgi katmanı bunlara referans verir.

| Varlık grubu | Taslak içerik |
|---|---|
| ProjectRevision / IPResource / SourceUnit | Kaynak kümesi ve dosya karmaları, derleme sırası, bağımlılıklar; IP adresi, beyan edilen sürüm ve ayrıca doğrulanmış commit; lisans kimliği/metni/kanıtı |
| ModuleDefinition / ElaboratedVariant / Instance | Kaynak tanımı, parametreyle uzmanlaşmış modül, tam instance yolu, üst-alt ilişkisi; bunlar ayrı kimliklerdir |
| Port / Parameter / Connection / ProtocolConstraint | Yön, genişlik, parametre değeri; bağlantı uçları, protokol ve bağlantı kısıtları, adres/bellek erişim ilişkileri |
| ClockReset / StructuralFeature | Saat alanı, reset kutbu/senkronluğu ve ilişkileri; kanıtı varsa arbiter, interconnect, bellek bankı veya başka yapısal özellik |
| Measurement | Metrik, birim, ölçüm seviyesi, araç/tarif/teknoloji/köşe/kısıt kimlikleri; sentez, zamanlama ve ileride güç sonuçları |
| FormalEvidence / OptimizationTrial | Gerçek proof durumu, hedef/kapsam/varsayımlar, log/karşı örnek/replay; referans-aday, patch, yöntem, bütçe ve önceki denemeler |

İlişkiler `instantiates`, `depends_on`, `connects_to`, `constrained_by`, `measured_by`, `verified_under` ve `derived_from` gibi tipli kenarlarla temsil edilebilir. RDF veya belirli bir graf/veritabanı seçimi yapılmadı.

Her kayıt/ilişki; şema sürümü, kimlik, kaynak kümesi ve konfigürasyon kimliği, varsa instance kapsamı, kanıt yolu/karması, üretici/araç sürümü ve köken türü (`observed`, `declared`, `inferred`) taşımalı. LLM özeti türetilmiş içerik olarak işaretlenir; kanıt yerine geçmez. Eksik/çelişkili bilgi açıkça işaretlenir. Kaynak etiketi doğrulanmış commit, bulunan lisans metni doğrulanmış kullanım izni sayılmaz.

**Mevcut sınır:** [hierarchy.py](../rtl_engine/hierarchy.py) instance/port grafiği üretir; tam sinyal bağlantı grafiği veya CDFG üretmez. Slang'ın vermediği alt modül parametreleri `null` kalır. Protokol, clock/reset ve lisans çözümlemesi yoktur. Bu alanları taslakta göstermek, bugün çıkarıldıkları anlamına gelmez.

## 2. Diğer modüllerle arayüzler

| Planlanan arayüz | Girdi → çıktı / sorumluluk |
|---|---|
| `ingest(artifact_refs, context)` | SourceSnapshot/hiyerarşi, EDARunner ve ExperimentStore kanıtları → sürümlü bilgi görünümü; ham sonuçları değiştirmez |
| `get_entity(id)` / `get_relations(id, filters)` | Kaynak/konfigürasyon/instance ile sınırlandırılmış yapısal sorgu → varlıklar ve ilişkiler |
| `get_evidence(id)` | İddia/sonuç kimliği → asıl artefakt, kapsam ve köken |
| `build_context(target, filters, budget)` | Gelecekte Strategy/CandidateGenerator isteği → kanıt referansları, eksik alanlar ve seçilmiş bağlam içeren ContextBundle |

Bunlar Python API'si veya sonuç şeması değişikliği değildir. EDARunner proof/ölçüm üretmeye, ExperimentStore deney geçmişini tutmaya devam eder. Aday kabulü yine gerçek proof ve karşılaştırılabilir ölçümle yapılır. Bilgi katmanında bulunan bir PASS, başka kaynak/parametre/instance veya sisteme otomatik taşınamaz.

CV32E40P ve ileride multicore için aynı modülün farklı çekirdek instance'ları ayrılmalı; interconnect uçları, request/grant, arbitraj politikası, bellek bankı/adres haritası ve saat/reset alanları kaynaklarıyla temsil edilebilmeli. Çevrim davranışını değiştiren arbitraj optimizasyonunda uygun refinement/protokol, veri bütünlüğü ve ilerleme/fairness sözleşmesi ayrıca gerekir. Bilginin temsil edilmesi bu özelliklerin ispatı değildir; mevcut kombinasyonel EQY akışının kapsamını genişletmez.

## 3. Gelecekte RAG için genişletme noktaları

İsteğe bağlı bir `RetrievalProvider`, aynı ContextBundle sözleşmesinin arkasında kesin kimlik/yapısal sorgu veya ileride anlamsal/karma erişim sunabilir. Embedding modeli, vektör deposu ve RAG kullanımı seçilmedi. Basit kaynak/instance sorgusu için bunlar ön koşul değildir.

Olası indeksler yeniden üretilebilir türevler olmalı; kaynak, derleme/proof/ölçüm bağlamı veya çıkarıcı değişince ilgili kayıtlar geçersizleşmeli. Erişim kaydı sorgu, seçilen kanıtlar, indeks/model sürümü ve bütçeyi taşımalı. Lisans/gizlilik filtreleri bulut, yerel ve kurum sunucusu seçeneklerinde korunmalı; yerel/kurum içi kip otomatik buluta geçmemeli. Test tasarımı ve optimizasyon geçmişi üzerinden veri sızıntısı ayrıca denetlenmeli.

## 4. Geliştirme maliyeti ve öncelik

Aşağıdaki maliyetler mühendislik ön tahminidir; ölçülmüş süre veya takvim taahhüdü değildir.

| İş | Göreli maliyet / karar |
|---|---|
| Bu taslak ve kapsam kaydı | Düşük; bu görevde tamamlandı |
| Mevcut JSON/SQLite kanıtlarından görünüm ve yapısal sorgu | Düşük–orta; kimlik, kaynak takibi, sürümleme ve testler gerektirir; ileri görev |
| Gerçek IP bağlantı/protokol/clock-reset/lisans bilgisi | Orta–yüksek; ön yüz/adaptör farkları ve kullanıcı beyanlarının doğrulanması baskın maliyet |
| İndeks güncelleme, RAG ve kontrollü karşılaştırma | Yüksek ve belirsiz; veri kümesi, model, erişim kalitesi, maliyet ve ablation çalışması gerektirir; ertelendi |

MVP'ye yeni kabul kapısı veya kurulum bağımlılığı eklenmez. Öncelik çok dosyalı desteğin gerçek IP'ye taşınması, sabit CV32E40P pilotu, formel doğrulama ve karşılaştırılabilir PPA akışıdır. İleride küçük bir kanıt görünümü için mevcut JSON/SQLite kullanılabilir; ikinci veritabanı zorunlu değildir.

## 5. Literatürle çakışma riski

26 Ekim 2026 birincil kaynak ön incelemesi; yöntemler burada yeniden uygulanmadı. Son sütun proje için değerlendirmemizdir, özgünlük boşluğu kanıtı değildir.

| Çalışma / kaynak | Mevcut mekanizma ve çakışma değerlendirmesi |
|---|---|
| [SymRTLO, NeurIPS 2025](https://proceedings.neurips.cc/paper_files/paper/2025/hash/479922a6341a8035f75bcc11598ae1a9-Abstract-Conference.html) | Optimizasyon kurallarına/AST şablonlarına erişim ve sembolik FSM muhakemesi. Kural veya yapısal bağlam getirmek tek başına yeni katkı değildir. |
| [CROP, arXiv:2507.02128v2](https://arxiv.org/abs/2507.02128v2) | RTL temsilleri, benzer devre erişimi ve RAG destekli EDA parametre araması. Önceki tasarım/deney bilgisini kullanmakla örtüşür; parametre ayarı ile RTL yeniden yazımı aynı problem değildir. |
| [LongRTL, arXiv:2606.08944v1](https://arxiv.org/abs/2606.08944v1) | AST graf benzerliğiyle bölümleme, AST/RTL destekli RAG ve Graph-RAG ile yeniden birleştirme. Yapısal erişimle uzun RTL optimizasyonu iddiasında yüksek örtüşme riski vardır. |
| [VeriRAG: A Knowledge Graph-Augmented RAG for Verilog and Assertion Generation — yazar kaydı](https://mason.gmu.edu/~rsaravan/projects/VeriRAG/VeriRAG.html) | RDF donanım bilgisi, vektör erişimi ve SPARQL ile RTL/SVA üretimi. Genel “donanım bilgi grafiği + RAG” iddiasında doğrudan ve yüksek örtüşme vardır. |
| [UniRTL, arXiv:2605.31040v1](https://arxiv.org/abs/2605.31040v1) | RTL kodu/CDFG ortak temsil öğrenimi; performans tahmini ve kod erişimi. Kod ve grafı birlikte temsil etmek yeni değildir; çalışma tek başına tam optimizasyon döngüsü değildir. |

**Ad ayrımı:** [VeriRAG: A Retrieval-Augmented Framework for Automated RTL Testability Repair, arXiv:2507.15664v3](https://arxiv.org/abs/2507.15664v3) farklı bir çalışmadır; yapısal benzerlik erişimiyle DFT onarımı yapar. Yukarıdaki bilgi grafiği/RTL-SVA çalışmasıyla birleştirilmez.

Karar: Hardware Knowledge Layer yeniden kullanılabilir mimari gereksinimdir; SCI-E katkısı olarak seçilmedi. Gelecekte erişim bir araştırma bileşeni olursa erişimsiz, yapısal erişimli ve uygun RAG baseline'ları eşit bütçe/kanıt koşulunda karşılaştırılmalı; indeks/LLM/EDA maliyeti ve ablation dahil edilmelidir. Algoritma seçimi [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md) kapılarına bağlı kalır.
