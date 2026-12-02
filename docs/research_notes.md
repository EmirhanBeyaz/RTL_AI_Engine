# Yakın literatür ve araştırma hazırlığı

Kalıcı araştırma koşulları [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md), ürün/MVP ve single-core/multicore kapsamı [PROJECT_SCOPE](PROJECT_SCOPE.md) içindedir. Bu dosya değişebilen literatür ve hipotez notlarını tutar; aşağıdaki araştırma adayları seçilmiş özgün algoritma değildir. Sistem farkındalığı veya multicore değerlendirmesi için de ayrıca literatür boşluğu doğrulanmalıdır.

İlk kontrol tarihi: 25 Ekim 2026; sonraki incelemeler aşağıda kendi tarihleriyle ayrılır. Bu dosya başlangıç taramasıdır; sistematik literatür taraması ve kod replikasyonu tamamlanmadı. Yöntem özetleri birincil kaynakların özet/metod bölümlerine dayanır; raporlanan başarılar bu bilgisayarda yeniden üretilmedi.

## Doğrulanan kaynaklar

| Çalışma | Erişilen kaynak / statü | Yakın mekanizma | Projemiz açısından sonuç — değerlendirmemiz |
|---|---|---|---|
| ROVER, 2024 | [arXiv v1](https://arxiv.org/abs/2406.12421v1); ön baskı kaydı | E-graph, karma hassasiyetli dönüşümler, maliyet modeli ve ILP çıkarımı, doğrulama sertifikası | Dönüşüm sıralaması ve eşdeğer alternatifleri arama tek başına yeni değildir. |
| RTLRewriter, 2024 | [Makale v1](https://arxiv.org/html/2409.11414v1); arXiv kaydında ICCAD2024 | Devre bölümleme, bilgi erişimi, maliyet duyarlı MCTS ve hızlı doğrulama | “LLM + sentez geri bildirimi + maliyet duyarlı arama” özgünlük iddiası için yetersizdir. |
| SymRTLO, 2025 | [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2025/hash/479922a6341a8035f75bcc11598ae1a9-Abstract-Conference.html); NeurIPS 2025 | Kural erişimi, AST şablonları, sembolik FSM optimizasyonu ve doğrulama | Yapısal şablon ve sembolik destek de yakın yöntemlerle karşılaştırılmalıdır. |
| ASPEN, 2025 | [NVIDIA yazar sayfası](https://research.nvidia.com/labs/electronic-design-automation/publication/deng2025aspen/), [yazar PDF'i](https://www.csl.cornell.edu/~zhiruz/pdfs/aspen-mlcad2025.pdf); MLCAD 2025 | LLM ile e-graph kural önerme/seçme ve EDA ölçüm geri bildirimi | Kural seçimi ve gerçek ölçüm geri bildirimi tek başına katkı sayılmaz. |
| RTL-OPT, 2026 | [arXiv v1](https://arxiv.org/html/2601.01765v1); ön baskı | 36 tasarım çifti ve işlev/PPA değerlendirme altyapısı | Benchmark sürümü, sentez akışı ve insan referansı ayrı kaydedilmeli. |
| Dr. RTL, 2026 | [arXiv v2](https://arxiv.org/html/2604.14989v2); ön baskı | Kritik yol analizi, araç destekli ajan döngüsü ve yeniden kullanılabilir beceri öğrenimi | Araç geri bildirimi kullanan ajan veya hafıza tek başına yeni değildir. |
| ARES, 2026 | [arXiv v2](https://arxiv.org/html/2607.27879v2), 22 Ekim 2026 güncellemesi; ön baskı | Normalize LLM maliyeti ve ilerleme durduğunda akıl yürütme çabasını artıran politika | Genel bütçe uyarlaması fikri güçlü bir yakın karşılaştırmayla sınanmalı. |
| Cedar, 2026 | [Cornell yazar PDF'i](https://www.csl.cornell.edu/~zhiruz/pdfs/cedar-iccad2026.pdf); üzerinde ICCAD '26 ve DOI bilgisi var | Tasarımlar arasında biriken doğrulanmış kurallar, e-graph ve güç duyarlı çıkarım | Kural hafızası, aktarım ve ortak PPA hedefleri de mevcut çalışma alanıdır. |

ASPEN'in devir belgesindeki ACM adresi 403 hatası verdi; çalışma yazarların NVIDIA/Cornell kaynaklarıyla doğrulandı. Cedar PDF'inde konferans tarihi 8–12 Kasım 2026 yazıyor; bugünkü tarihe göre etkinlik henüz gerçekleşmedi. Bu belge, kaynağın varlığıyla etkinliğin gerçekleşmesini birbirine karıştırmaz.

RTL-OPT v1 36 tasarım bildirirken Cedar kendi deneyinde 40 RTL-OPT tasarımı kullanıldığını bildiriyor. Bu farkın nedeni bu incelemede çözümlenmedi. Tasarım sayısı ve içerik, kullanılacak gerçek veri deposu commit'i üzerinden doğrulanmalıdır.

## 26 Ekim 2026 — Hardware Knowledge Layer ek taraması

SymRTLO, CROP, LongRTL, VeriRAG ve UniRTL için birincil kaynak ön incelemesi [HKL teknik taslağının literatür tablosuna](HARDWARE_KNOWLEDGE_LAYER.md) kaydedildi. Önceki 25 Ekim taramasının yerine geçmez; replikasyon veya tamamlanmış özgünlük analizi değildir. Özellikle bilgi grafiğiyle RTL/SVA üreten VeriRAG ile DFT onarımı yapan aynı adlı çalışma ayrı tutuldu. RAG, yapısal erişim ve ortak kod/graf temsili bilinen mekanizmalardır; HKL kararı H1/H2'den birini veya başka bir araştırma algoritmasını seçmez. Sonraki araştırma kararı gerçek IP/proof/ölçüm pilot verisine bağlıdır.

## 28 Ekim 2026 — Adaptif çoklu LLM araştırma kararı

Kullanıcının yeni AMO-01 talimatı [ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION](research/ADAPTIVE_MULTI_LLM_RTL_OPTIMIZATION.md) belgesine işlendi. Dokuz birincil metnin sürüm/statü ve karar/iş birliği/EDA karşılaştırması orada tutulur; algoritma seçimi veya sistematik özgünlük kanıtı tamamlanmadı. Yerel/sunucu/bulut/hibrit aynı soyut politikaya bağlanacak; sıralı yerel yürütme ayrı scheduler gereksinimidir. Donanım için 4 GB VRAM/16 GB RAM kullanıcı beyanı kullanıldı, ölçüm yapılmadı.

Ön incelemenin önemli bulguları: [MasRouter'ın yayımlanmış yöntemi](https://aclanthology.org/2025.acl-long.757.pdf) iş birliği biçimi/ajan sayısı, rol ve modeli seçiyor. [CODMAS v1 §3–4](https://arxiv.org/html/2603.17204v1) plan/hipotez/kod/değerlendirme rollerine gerçek araç geri bildirimi aktarıyor ve formel eşdeğerlik kontrolünü henüz kullanmadığını belirtiyor. [ASPEN §III–IV](https://www.csl.cornell.edu/~zhiruz/pdfs/aspen-mlcad2025.pdf) farklı modelleri farklı rollerde kullanıyor. Bunlar “çok model + EDA” fikrini özgün katkı saymayı engelleyen somut örtüşmelerdir; bizim değerlendirmemizdir.

[WISERouter v1](https://arxiv.org/html/2607.23765v1) bütçeli routing için önemli karşılaştırmadır; bağımsız/durağan query varsayımı, geçmiş adayla değişen RTL görevine otomatik taşınmaz. [ARES v2 §4](https://arxiv.org/html/2607.27879v2) RTL'de JasperGold sequential equivalence ve netlistte testbench kontrolünü ayrı bildirir. 25 Ekim tablosunun kısa yöntembilgisine bu sürüm ayrımı eklenmiştir; bizim v6 mapped proof'umuz veya LLM sonucu değildir. Yazar metnindeki ASP-DAC 2027 etkinliği henüz gerçekleşmedi. Cedar'ın Kasım 2026 etkinliği de erişim tarihinde ileridedir.

Çıkarım/boşluk adayı: gerçek proof ve ölçüm maliyeti, model switching/residency ve adayla değişen görev durumunu birlikte gözeten bölge/strateji/model/rol/iş birliği/durdurma mekanizmasının faydası ve mevcut yöntemlerden ayrımı araştırılabilir. Bu bir yokluk/ilk olma iddiası değildir. H3 ve yanlışlanma koşulları yeni belgede tanımlıdır; karşı kanıt olarak model sıralamalarının değişmemesi, aynı modele ek çağrının aynı faydayı vermesi veya switching maliyetinin kazancı tüketmesi özellikle korunacak.

Sonraki araştırma kanıtı: eğitim/test ailesi ayrımıyla model-görev heterojenliği ve toplam maliyet pilotu; tek model, standart router, sabit çoklu zincir ve bilinen adaptif yöntemle eşit bütçeli karşılaştırma. Yeni politika henüz yazılmaz. Mevcut PPA/proof önceliği ve CG-A sırası korunur; adaptör/benchmark uygulaması seçilen hedefin kabulünden sonra gelir. Bu belge görevinde yeni deney çalıştırılmadı; 209 test/14 mapped PASS 27 Ekim'in tarihsel kanıtıdır.

## Henüz seçilmemiş araştırma soruları

31 Ekim mühendislik kaydı: [CG-A model doğrulaması](CLOCK_GATE_VALIDATION.md) standart SBY/Bitwuzla event modeli, base+tümevarım ve özgün kaynak replay ile tamamlandı. 237 test ve aynı koşullarda yeniden üretilmiş yedi yapılandırma/14 mapped PASS vardır; eski/yeni v6 compare alan/arrival farkı sıfırdır. Bu altyapı regresyonu ve dijital model güven kapısıdır; H1/H2/H3 deneysel üstünlüğü, yeni algoritma veya yeni PPA kazancı değildir. İlk COMBDLY lint reddi ve gerçek negatif/missing-tool/timeout/hash bozulma kontrolleri saklandı. Sıradaki CG-B, sleep/reset/gated-clock çevre sözleşmesidir; tam çekirdek/teknoloji ICG hâlâ açık.

31 Ekim sonraki CG-B kaydı: [izole sleep/gate doğrudan proof'u](SLEEP_UNIT_VALIDATION.md) 15 cover/14 özgün replay, üç gerçek negatif ve iki çevrim durmuş saatte kenarsız reset karşı örneğiyle tamamlandı. İç enable parent kenarında değişebildiği için CG-A dış giriş varsayımı bu sinyale taşınmadı. Reset sırasında yüksek pulse tamamlanması ve scan açıkken sleep ile gated clock'un birlikte 1 olması gerçek RTL/replay ile korundu. 264 testlik tam kontrol aynı yedi v6 PPA çiftini ve 14 mapped PASS'i yeniden üretti. Bunlar doğrulama/tekrarlanabilirlik sonuçlarıdır; seçilmiş algoritma veya istatistiksel PPA üstünlüğü değildir. WFI/controller/ISA, root-clock duruşu, downstream FF'ler ve teknoloji ICG/STA açık kapsamdır.

27 Ekim mühendislik gözlemi: [decoder pilotunda](CV32E40P_DECODER_PILOT.md) eşdeğer bir Boolean kontrol değişimi FPU=0/ZFINX=0 bloğunda aynı standart hücre alanı ve daha yüksek arrival verdi. FPU=1/ZFINX=0'da alan arttı/arrival azaldı; FPU=0 çekirdek generic sentezinde 24795 → 24938 hücre ölçüldü. Koşullar ve olumsuz sonuçlar korunuyor. Bu sınırlı kontrol, genel parametrik/sistem farkındalıklı algoritma hipotezini kanıtlamaz; yeni mekanizma seçimi, istatistiksel üstünlük veya fiziksel alan sonucu değildir.

27 Ekim post-map maliyet gözlemi: popcount RTL/netlist tek-parça SAT ispatı 120 s sınırına ulaştı; otomatik EQY eşleşmesi tek büyük partition bıraktı. Native ABC CEC yaklaşık 61–97 s, seçilen SBY/Bitwuzla proof'u son referans/adayı için 20.660/31.132 s ölçüldü. [Ham koşullar/loglar](POSTMAP_VALIDATION.md). Bunlar farklı araç/işlem yollarının pilot gözlemleridir; eşit toplam maliyetli algoritma karşılaştırması, istatistiksel üstünlük veya seçilmiş formal-aware optimizasyon mekanizması değildir. Ölçüm/SDC tarifleri değiştirilmedi; yeni strateji geliştirilmedi.

### H1 — Formal kanıt maliyetiyle birlikte EDA çağrısı seçimi

Soru: Sabit toplam çalışma süresinde, bir adayın beklenen alan/gecikme kazanımıyla formel kanıt süresini birlikte değerlendirmek daha iyi **kanıtlanmış** sonuçlar üretir mi?

İncelenebilecek mekanizma: RTL yapısı ve önceki koşulardan çıkarılan özelliklerle bir sonraki işlemi seçmek; örneğin yeni aday üretmek, mevcut adayı sentezlemek veya zaman aşımına uğrayan kanıtı ek bütçeyle yeniden denemek. Tahmini eşdeğerlik olasılığı hiçbir zaman gerçek formel PASS yerine geçmez.

Bu soru, ARES'in LLM çaba seçimi ve RTLRewriter'ın maliyet duyarlı aramasıyla karşılaştırılmalıdır. Multi-fidelity optimization, formal solver scheduling ve proof-aware optimization literatürü ayrıca taranmadan “yeni” denemez. H1 önerisi bu incelemenin hipotezidir; doğrulanmış boşluk değildir.

Önce sınanacak koşul: Formal süre ve başarısızlıklar pilot tasarımlarda anlamlı maliyet oluşturuyor mu? Oluşturmuyorsa H1'i ana katkı olarak sürdürmek için gerekçe zayıflar.

### H2 — Sentez koşulları değiştiğinde aday sıralamasının kararlılığı

Soru: Sabit seçilmiş kütüphane/köşe/kısıt kümesinde, bir koşulda en iyi görünen RTL adayı diğer koşullarda ne kadar sık geriliyor?

İncelenebilecek mekanizma: Koşullar arasındaki sıralama belirsizliğini ölçüp ek ölçümleri buna göre seçmek. Önce gerçek sıralama değişimi ölçülmeli; robust optimization ve teknolojiye bağlı RTL optimizasyonuyla örtüşme ayrıca araştırılmalıdır. H2 de seçilmiş algoritma değildir.

İlk H1/H2 planında pilot veri, literatür ayrımı ve laptop maliyetiyle tek yönün seçilmesi veya ikisinin de elenmesi öngörülüyordu. 28 Ekim AMO-01 ile H3 de adaydır; H1/H2/H3'ün tümü ilk sürüme eklenmez. H3'ün proof maliyeti ve koşul özelliklerinden yararlanabilmesi H1/H2'yi seçilmiş alt algoritmaya dönüştürmez; kaynaklı boşluk ve gerçek pilotla daraltma kapısı korunur.

## Deney protokolü taslağı

- Baseline: aynı sentez tarifiyle orijinal RTL; aynı aday uzayında random ve greedy; aynı sağlayıcı/modelle single-shot ve sabit bütçeli iteratif LLM. Araştırma yöntemine göre en yakın yayınlanmış yöntem eklenmeli. Birebir replikasyon mümkün değilse uyarlama açıkça işaretlenmeli.
- Eğitim/ayar ve test tasarımları ayrı tutulmalı. Aynı tasarımın yalnız genişliği farklı kopyalarının iki kümeye dağıtılması veri sızıntısı olarak ele alınmalı. Kamu benchmarklarının model eğitiminde görülmüş olabileceği ayrı sınırlılıktır.
- Hem toplam duvar saati hem EDA çağrıları ve LLM maliyeti raporlanmalı; eşit aday bütçesi ile eşit süre bütçesi ayrı deneyler olabilir. Hatalı ve zaman aşımına uğramış koşuların maliyeti de sayılmalı.
- Alan ve gecikme tanımlıysa `J(x) = (A(x)/A0) * (D(x)/D0)` kullanılabilir; değerler pozitif ve aynı tariften olmalı. Sert gecikme sınırı varsa önce fizibilite denetlenmeli. Ölçülmemiş metrikler için J hesaplanmamalı.
- Kazanç yanında alan/gecikme Pareto cephesi, PASS oranı, timeout, araç hataları ve bütçeye karşı en iyi kanıtlanmış sonuç eğrisi raporlanmalı.
- Tekrarlanan çalışmalarda eşleştirilmiş tasarım bazlı karşılaştırma ve güven aralıkları kullanılmalı; tekrar sayısı pilot varyans ve hesaplama bütçesiyle belirlenmeli. İlişkili adaylar bağımsız örnekler gibi sayılmamalı.
- Ablation: önerilen maliyet/kanıt bileşeni çıkarılmalı; aday üreticisi ve diğer bütçeler mümkün olduğunca eşit tutulmalı. Böylece kazancın yeni mekanizmadan gelip gelmediği sınanabilir.
- Küçük ALU bir doğrulama başlangıcıdır. Yayın iddiası farklı devre aileleri ve sentezin zaten kolayca optimize edemediği gerçek örneklerle desteklenmeli.

## Matematiksel olarak ne söylenebilir?

Referansın ölçümü geçerli, kabul edilen her aday tanımlı kapsamda PASS ve ölçümü karşılaştırılabilir olsun. Küçük değer daha iyiyse:

`J_best(t+1) = min(J_best(t), J(accepted_candidate))`

Kabul edilen aday yoksa mevcut değer korunur. Böylece en iyi bulunan amaç değeri kötüleşmez. Bu, seçim kuralının basit değişmezidir; global optimum, yenilik veya diğer yöntemlerden üstünlük ispatı değildir. Yeni yöntemin daha güçlü önermeleri ancak yöntem ve varsayımları tanımlandıktan sonra incelenebilir.

Yayın hedefi için karar kapısı: literatürden açık ayrım + pilotta ölçülen darboğaz + tanımlı mekanizma + karşılaştırma/ablation + yeniden çalıştırılabilir artefaktlar. Bunlar hazırlık ölçütleridir; SCI/SCI-E kabul garantisi değildir.

31 Ekim CG-C mühendislik fizibilitesi: [core kaynaklarından gerçek tüketici envanteri ve decoder çıkarma/proof](CORE_INTEGRATION_FEASIBILITY.md) tamamlandı. State sayısı temizleme öncesi/sonrası ayrı tutuldu; controller debug_req_q'nun ungated tüketimi ve ölü cluster kaydı koruma/temizleme farkı gösterildi. Decoder yerel serbest girdi ispatı tam core erişim/olay ispatına yükseltilmedi. CG-B busy/wake faz öncüllerinin core feedback'te kapanışı NOT_PROVEN. 288 test ve önceki metriklerle eşit 14 mapped PASS altyapı regresyonudur; özgün yöntem veya H1/H2/H3 seçimi değildir.

31 Ekim sonraki mühendislik kaydı: [bütün-top olay fizibilitesi](CORE_EVENT_VALIDATION.md), core'un 13 fiziksel çıkış/113 bitini ve gerçek gated/ungated feedback'ini modelledi. Icarus dil engeli sabit sv2v→Icarus özgün kaynak replay'iyle aşıldı; genel sentez ortamı değişmedi. Bounded base case geçti, çıktı-only/reflexive ve Q-assert güçlendirme denemeleri süre sınırında kaldı; TIMEOUT eşdeğersizlik değildir. Altı cover izinde kaynak replay ve kasıtlı fiziksel çıkış hatasında FAIL/replay alındı. Fetch cover'ındaki önceki scan katkısı ayrı normal-fetch kanıtı olmadığını gösterdi. Bunlar hipotez/algoritma seçimi veya yeni PPA kazancı değildir; CG-C PARTIAL ve CG-D/E açık kalır.

1 Kasım v2 gözlemi: [normal-fetch cover](CORE_EVENT_NORMAL_FETCH.md), scan prefix0..15=0 ve gerçek gated yükseliş14 ile iki özgün kaynakta replay PASS verdi. V1'in geçmiş scan katkılı izi kendi eski kapsamıyla korunur. Safety varsayımları eşit kaldı. Ayrı frozen-model --syn denemesi hazırlamada, PDR 30/PDR 120 solver aşamasında TIMEOUT kaldı; derinlik/duvar bütçesi/solver süresi eş tutulup üstünlük iddia edilmedi. Aşama logları kök neden veya proof değildir. Son tam kontrol 313 test; core induction hâlâ tamamlanmadı. Bilimsel algoritma seçimi yapılmadı.
