# Adaptif çoklu LLM ile RTL optimizasyonu — araştırma ve mimari planı

Karar: **AMO-01**, 28 Ekim 2026. Durum: **araştırma adayı ve mimari gereksinim; uygulama, seçilmiş özgün algoritma veya üstünlük kanıtı yok**. Sekiz haftalık MVP ve SCI-E araştırma hedefi korunur. Kapsam [PROJECT_SCOPE](../PROJECT_SCOPE.md), bilimsel kabul [RESEARCH_CONTRACT](../RESEARCH_CONTRACT.md), çalışan bileşenler [architecture](../architecture.md) ile birlikte okunmalıdır.

Kaynak: kullanıcının bu tarihte ilettiği “Adaptif Çoklu LLM Orkestrasyonu ve SCI-E Araştırma Kararı” metni; SHA-256 `dec4aeb26c585740bc186f99a147912c6596a084267c5f57372eeb219af981f1`. Donanım kapasitesi kullanıcı beyanıdır: RTX 3050 Ti Laptop, 4 GB VRAM, 16 GB RAM; bu görevde donanım ölçülmedi.

## 1. Araştırma problemi ve bugünkü sınır

Araştırılan problem, RTL özellikleri ve geçmiş EDA sonuçları altında, sınırlı zaman/bellek/maliyet bütçesiyle en iyi **doğrulanmış ve karşılaştırılabilir** adayı bulmaya yönelik eylem dizisinin seçilmesidir. Bölge, dönüşüm, deterministik yöntem/LLM, model, sağlayıcı, rol, iş birliği, ek değerlendirme ve durdurma kararları ortak problem kapsamındadır. Bütün kararların ilk sürümde öğrenilmesi veya uygulanması zorunlu değildir.

Bugün motor, önceden hazırlanmış aday dosyalarını değerlendirir. Çok dosyalı snapshot, hiyerarşi, kaynak RTL proof/replay, generic sentez, SQLite ve belirli bloklarda teknoloji alan/STA ölçümü çalışır. Güncel ölçümlü sonuç v6/backend v2/post-map v1'dir. [27 Ekim kanıtında](../POSTMAP_VALIDATION.md) 209 test ve yedi ayarda 14 RTL→netlist PASS vardır; bunlar bu belge görevi sırasında yeniden çalıştırılmadı. LLM adaptörü, model yönlendiricisi, iş birliği yöneticisi, model yükleme/boşaltma ve öğrenen kontrolcü henüz yoktur.

Nangate45 standard-cell alanı ve OpenSTA post-synthesis STA mevcuttur. Güç, parazitik/post-route/sign-off, gated-clock STA ve tam çekirdek teknoloji PPA'sı ölçülmüş değildir. CV32E40P blok ve derleme pilotları tam çekirdek/ISA/multicore proof'u sayılmaz. [CG-01](../CORE_INTEGRATION_PROOF_CONTRACT.md) 28 Ekim'de tümüyle taslaktı. 31 Ekim'de [CG-A küçük model doğrulaması](../CLOCK_GATE_VALIDATION.md) ve ardından [izole CG-B sleep/gate](../SLEEP_UNIT_VALIDATION.md) tamamlandı; [CG-C envanter/decoder fizibilitesi](../CORE_INTEGRATION_FEASIBILITY.md) PARTIAL, CG-D/E NOT_RUN. CG-B tam kontrolünde 264 test geçti; bu H3 veya başka bir algoritmanın seçimi/üstünlüğü değildir.

## 2. Bilimsel hipotez ve yanlışlanma koşulu

**H3 araştırma hipotezi:** Yapısal görev özellikleri ve gerçek EDA geçmişini kullanan; model/rol/iş birliği sayısı ile devam/durdurma kararını toplam maliyet altında uyarlayan bir politika, aynı model havuzu ve karşılaştırılabilir toplam bütçede sabit tek model, standart yönlendirme ve sabit çoklu model zincirinden daha iyi doğrulanmış alan/zamanlama sonuçları üretebilir.

Bu hipotez henüz sınanmadı ve araştırma boşluğu kanıtlanmadı. Önce şu koşullar araştırılır:

- Tasarım aileleri arasında modellerin sıralaması değişiyor mu? Tek model her görevde baskınsa yönlendirme için gerekçe zayıflar.
- Başka bir modelin incelemesi/onarımı, aynı modele ek çağrıdan daha çok fayda sağlıyor mu? Üç rolün aynı modelle yürütülmesi ile üç farklı modelin iş birliği ayrı karşılaştırmalardır.
- Ek fayda, yükleme/değiştirme, inceleme ve ek proof/STA maliyetinden sonra sürüyor mu?
- Görev ve geçmiş EDA bilgisi çıkarıldığında avantaj kayboluyor mu? Basit sabit kural veya bilinen yönlendirici aynı sonucu veriyorsa yeni mekanizma gerekçelendirilmemiştir.

Eşleştirilmiş test tasarımlarında avantajın görülmemesi, bütçe eşitlenince kaybolması veya başka model/teknolojide tekrarlanmaması olumsuz sonuç olarak kaydedilir. Yalnız belirli ailelerde yarar varsa iddia o kapsamla sınırlandırılır. H1/H2 ile ilişkisi [research_notes](../research_notes.md) içinde tutulur; H3 bunları veya başka bir yöntemi seçilmiş katkıya dönüştürmez.

## 3. Sağlayıcı, model ve yürütme ayrımı

| Ortam | Planlanan destek | Kaydedilecek sınır |
|---|---|---|
| LOCAL | Ollama/llama.cpp gibi yerel çalışma zamanı adaptörleri; yapılandırılmış GPU/CPU kullanımı | Model dosya/sürüm/quantization kimliği, bağlam/KV maliyeti, gözlenen RAM/VRAM ve yaşam döngüsü yetenekleri |
| SERVER | Kurumun yönettiği vLLM/SGLang veya uyumlu endpoint | Endpoint kimliği, güven alanı, erişim izni, sunucunun raporladığı model/sürüm ve kaynak görünürlüğü |
| CLOUD | Kullanıcının tanımladığı API sağlayıcısı ve anahtar referansı | İzin verilen veri kapsamı, gerçek model sürümü mümkünse, kullanım/ücret tarifinin tarihli kaydı |
| HIBRID | İzin verilen LOCAL/SERVER/CLOUD çağrılarının aynı görevde birleştirilmesi | Her aktarımda veri politikası ve maliyet; hibrit ayrı bir sağlayıcı türü değildir |

`model_id`, `provider_id` ve dağıtım/çalıştırma konfigürasyonu farklı kimliklerdir. Aynı model birden çok endpoint'te sunulabilir; farklı quantization veya sürüm farklı deney koşuludur. OpenAI uyumlu protokol kullanmak model kalitesi, yetenekleri veya veri gizliliği hakkında garanti değildir. Model/sağlayıcı listeleri motora sabitlenmez.

Politika aynı soyut eylem sözleşmesini bütün ortamlarda kullanır; izinli model havuzu ve kaynak maliyetleri değişince aynı modeli veya eylem sırasını seçmesi beklenmez. Yerel sıralı yürütme bu politikanın bir çalışma koşuludur. SERVER/CLOUD paralelliği başka bir algoritma gerektirmez, fakat bütçe ve gecikme sonuçlarını değiştirir.

RTL'nin yanında patch, karşı örnek, waveform, kaynak yolları ve EDA özeti de hassas bilgi taşıyabilir. Gönderilecek alanlar sağlayıcı/güven alanı ve kullanıcı politikasıyla denetlenir; yalnız endpoint'in SERVER diye etiketlenmesi yeterli değildir. LOCAL/kurum içi kipte otomatik CLOUD fallback yoktur. Anahtarlar kaynak, prompt, rapor veya loga yazılmaz; ileride yalnız secret referansı saklanır. Bu belge bulut çağrısı veya RTL aktarımı izni vermez.

## 4. Göreve göre model ve strateji seçimi

RTL Task Profiler için taslak girdiler: kombinasyonel/sıralı yapı, modül sınıfı, operatörler ve genişlikleri, parametreler, FSM ve hiyerarşi özellikleri, saat/reset/proof kapsamı, sentez yapısı ve mevcut timing raporları. Model Capability Profiler, model/rol/görev ailesi başına deneme sayısı, PASS ve geçerli iyileşme, hata/timeout, toplam maliyet ve belirsizliği ayrı tutacak.

Mevcut kodun sağlamadığı FSM çözümlemesi, mantık derinliği veya kritik yolun RTL bölgesine güvenilir eşlemesi uygulanmış varsayılmaz. Eksik özellik `null` ve gerekçeyle taşınır. İlk profilleme mevcut snapshot/hiyerarşi/sonuçlardan türetilen küçük bir görünüm olabilir; HKL veya RAG kurulmasını gerektirmez.

Optimization Strategy Registry, ileride deterministik dönüşümler ile LLM tabanlı üretim/onarım seçeneklerini sürümlü önkoşul, değiştirilebilir bölge, proof gereksinimi ve maliyet bilgisiyle tanımlar. Rol ve model seçimi, hangi dönüşümün deneneceği kararından ayrıdır. Model önerisi yalnız öneridir; kayıt dışı bölgeye patch, proof varsayımını zayıflatma veya SDC'yi gevşeterek aynı deneyde başarı üretme kabul edilmez.

İlk pilotta sabit görev kuralları ve eğitim kümesinde seçilmiş model tablosu yeterli baseline'dır. Contextual bandit, Bayesian optimization, sequential decision-making, constrained/multi-objective optimization, cost-aware search ve adaptive computation allocation yalnız araştırılacak bilinen yöntem aileleridir; hiçbirisi seçilmedi.

## 5. Çoklu model iş birliği ve yapılandırılmış iletişim

Genişletilebilir roller: Candidate Generator, Optimization Planner, RTL Reviewer, Counterexample-Guided Repairer, Timing Optimization Advisor, Area Optimization Advisor ve Alternative Strategy Generator. Bir model farklı roller üstlenebilir; bir rol farklı modellere verilebilir. Her görevde üç model veya sabit bir sıra zorunlu değildir. İnceleme/ek model çağrısını atlama, aynı modele dönme, deterministik dönüşüm veya durdurma geçerli kararlardır.

Motor, model çıktısını kaydeder; patch'i ayrı snapshot'a uygular, uygun EDA kapılarına gönderir ve sonraki modele izinli bağlamı hazırlar. Reviewer görüşü proof değildir. Her yeni RTL adayı sürümlü başlangıç referansına karşı uygun kapsamda yeniden doğrulanır; yalnız bir önceki adaya benzemesi yeterli değildir. Parent aday ve patch zinciri izlenir. Modeller birbirine denetimsiz çağrı yapmaz ve native sonuçları değiştiremez.

Önerilen **FeedbackEnvelope v1 taslağı** aşağıdaki alan gruplarını içerir. Bu bir uygulanmış şema veya mevcut sonuç v6 değişikliği değildir.

| Alan grubu | İçerik / kabul koşulu |
|---|---|
| Kimlik ve bağlar | envelope sürümü; task/decision/call/run/trial/parent kimlikleri; referans ve aday snapshot SHA; hedef dosya/bölge/instance ve parametreler |
| Görev | Alan/timing hedefi; tanımlı metrik, birim, fizibilite; proof/measurement bağlam karmaları; kalan bütçe |
| Model çağrısı | Model, sağlayıcı, deployment ve rol; template/prompt/input/output karmaları; örnekleme ve varsa seed; kullanılan alanlar ve veri politikası kimliği |
| Öneri | Dönüşüm/patch referansı, modelin gerekçesi ve beklediği etki; bunlar doğrulanmış EDA sonucu olarak etiketlenmez |
| Gerçek kanıt | Lint, kaynak formal ve mapped formal durumları ayrı; proof kapsamı/varsayımları, native log/hash, replay ve karşı örnek referansları |
| Ölçüm | Geçerli alan/arrival/critical-path span/setup/hold alanları ve ölçüm seviyesi; ölçülmeyen güç veya uygulanamayan metrik `null` ve gerekçe |
| Karar | Kabul/red ve nedeni; model görüşü ile native kanıtın kökeni ayrı; sonraki modele talep edilen iş |
| Kaynak maliyeti | Kuyruk, yükleme, inference, boşaltma ve EDA süreleri; token/fiyat bilgisi; RAM/VRAM gözlemi, ölçüm kapsamı ve eksik değer nedeni |

Yerel dosya referansı gönderilebilir payload değildir. Context Builder, bu kayıttan boyut ve veri politikasıyla sınırlı bir aktarım üretir; kullanılan kaynak aralığı/karması kaydedilir. Kesilmiş log veya RTL alıntısı tam kanıtın yerine geçmez. `FAIL` yalnız gerçek karşı örnek/replay koşullarıyla, `UNKNOWN/TIMEOUT/ERROR` ayrı kalır. İspat tamamlanamadığında modelden “karşı örneği onarması” istenmez; tamamlanamama nedeni açıkça iletilir. Hatalı API cevabı EDA `FAIL` değildir.

## 6. Sıralı çalışma ve kaynak bütçesi

Model Execution Scheduler, politikanın izinli görev DAG'ını bağımlılık ve kapasiteye göre yürütür. İlk yerel profil için aynı anda en çok bir GPU modelinin resident olması hedeflenir. 4 GB VRAM beyanı herhangi bir modelin, bağlam uzunluğunun veya KV cache'in sığdığını kanıtlamaz; gerçek kullanılabilir bellek ve yapılandırma ölçülmelidir.

Önerilen olay sırası: uygun adaptörle A'yı hazırla/yükle → üretim/inceleme çıktısını kalıcı kaydet → gerektiğinde boşalt ve sonucu gözle → kaynak snapshot'ında EDA çalıştır → kanıtı kaydet → politikadan devam/değiştir/dur kararı al → gerekiyorsa B için aynı sırayı uygula. EDA ile inference'ın CPU/RAM paylaşımı da kaynak planına dahildir. Üretimden sonra EDA'ya geçmeden yapılan inceleme zincirinde her ara çıktının henüz doğrulanmadığı açık tutulur.

Load/unload her sağlayıcıda desteklenmez; adaptör yeteneği ve gözlenen durum ayrı tutulur. Endpoint'e unload isteği göndermek VRAM'in boşaldığını kanıtlamaz. Ölçüm veya boşaltma teyidi yoksa `unavailable/unconfirmed` kaydıyla kapasite politikası uygulanır; yeni modelin sığacağı varsayılmaz. OOM/timeout durumunda çıktı ve maliyet korunur; aynı çağrıyı sınırsız tekrar veya izinsiz sağlayıcı değişimi yapılmaz.

SERVER/CLOUD ortamında bağımlılığı olmayan işler izinli paralellik, kota ve kaynak bütçesiyle çalışabilir. Kullanıcıya görünen wall time, toplam CPU/GPU işi ve çağrı maliyeti ayrı ölçülür; paralel süreler toplanarak wall time oluşturulmaz, tepe bellekler toplanarak toplam tüketim iddia edilmez. Sunucu kaynakları görünmüyorsa yerel istemci ölçümü sunucu tüketimi diye yazılmaz.

## 7. Matematiksel problem taslağı

Bu formülasyon problem kapsamını belirtir; yeni bir çözüm algoritması tanımlamaz.

- `P0`: değişmez referans proje; `c`: parametre, araç, teknoloji/PVT/SDC ve proof sözleşmeleri.
- `h_t`: kaynak/aday, native sonuç ve kararların zaman damgalı geçmişi.
- `o_t = (phi(P_t,c), h_t, M_t, E_t, b_t)`: bilinen görev özellikleri, izinli model/deployment havuzu, gözlenen yürütme/residency durumu ve kalan bütçe. Gözlem tam durum bilgisi sayılmaz.
- `a_t = (r_t, s_t, m_t, p_t, role_t, u_t)`: hedef RTL bölgesi, dönüşüm stratejisi, model, sağlayıcı, rol ve eylem türü/sonraki iş. Deterministik dönüşümde model/sağlayıcı/LLM rolü boş olabilir. `u_t` üretim, inceleme, doğrulama, ölçüm, yeniden deneme, bölge değiştirme veya durdurmayı ayırır; bağımlı işler görev grafiğinde taşınır.
- `pi(a_t | o_t)`: henüz seçilmemiş karar politikası; veri politikası, desteklenen proof kapsamı, kapasite ve bütçeye uygun eylemlerle sınırlıdır.

Kabul edilebilir aday kümesi:

```text
V_t = {x: source_proof(P0,x,c)=PASS,
          postmap_proof(x,netlist_x,c)=PASS,
          artifact_binding(x,c)=PASS,
          comparable_measurement(x,c)=true,
          g_i(x,c) <= 0 ve kaynak/arayüz/lint kabul koşulları sağlanmış}
```

`g_i`, açık arrival/setup/hold gibi fizibilite sınırlarıdır. Farklı proof kapsamı veya teknoloji koşulunun PASS'i buraya taşınamaz. `P0` için kendi mapping/binding/ölçümü geçerli baseline `q0` ayrı başlangıç değeridir; kaynak adayına uygulanan referansa eşdeğerlik kapısını baseline için uydurulmuş bir proof kaydıyla doldurmayız.

```text
q_best(t) = max({q0} union {q(x;c): x in V_t})
max_pi E_pi[q_best(tau)]
subject to toplam wall time <= B_time,
           toplam gerçek ücret <= B_money,
           proof/ölçüm çağrıları <= ilgili B_calls,
           RAM_peak <= B_RAM, VRAM_peak <= B_VRAM,
           her aktarım için veri politikası ve iş bağımlılıkları.
```

Örnek araştırma amacı, aynı koşulda pozitif baseline alanı için `q(x)=1-A(x)/A0` ve timing sınırlarının sert tutulmasıdır. Bu, mevcut alan seçimiyle uyumlu bir başlangıçtır; sonuç veya yeni çok amaçlı algoritma değildir. Gecikme metriği önceden seçilir: motorun `delay_ns` alanı SDC input delay dahil max data arrival'dır, critical-path span ayrı alandır. Ölçülmemiş güçle üçlü PPA skoru hesaplanmaz. Çok amaçlı pilot seçilirse Pareto/hypervolume tanımı ve referans noktası önceden sabitlenir.

Yükleme, boşaltma, routing/profil çıkarımı, eğitim/kalibrasyon, bağlam hazırlama, reddedilen aday ve başarısız EDA maliyetleri ilgili deney bütçesine girer. Kontrol edilebilen çağrılar için süre/harcama rezervasyonu ve iptal planlanır; maliyet tahmini gerçek ücretin veya kesin kaynak üst sınırının ispatı değildir. Sağlayıcıdaki gecikmiş fatura/kota aşımı ayrıca raporlanır.

RTL düzenlemesi sonraki görev özelliklerini değiştirir, proof geri bildirimi gecikebilir ve model değiştirme maliyeti residency'ye bağlıdır. Bu nedenle bağımsız/sabit dağılımlı görev varsayımı kendiliğinden sağlanmaz. Bandit veya başka yöntemin garantileri ancak kendi varsayımları bu probleme bağlandıktan sonra tartışılabilir. Sonlu bütçeyle durma global optimum sağlamaz; yalnız gerçekten kabul edilen adaylarla `q_best`'in kötüleşmemesi basit bir kabul değişmezidir.

## 8. Birincil literatür karşılaştırması

Erişim/inceleme: 28 Ekim 2026. Aşağıdaki tablo belirtilen birincil metinlerin yöntem bölümlerine dayalı ön değerlendirmedir; sistematik tarama, teori denetimi ve kod replikasyonu tamamlanmadı. Yazarların başarı sayıları bu projede yeniden üretilmedi. “Gösterilmiyor” ifadesi yalnız incelenen kapsamı belirtir; yokluk veya özgünlük ispatı değildir.

| Çalışma / sabit kaynak | Hangi kararları alıyor? | İş birliği ve EDA geri bildirimi | Bizim için örtüşme / sınır — değerlendirmemiz |
|---|---|---|---|
| MasRouter, ACL 2025; [yayın kaydı](https://aclanthology.org/2025.acl-long.757/), [metin §3–4](https://aclanthology.org/2025.acl-long.757.pdf) | Kademeli kontrolcüyle iş birliği biçimi/ajan sayısı, rol ve model atamasını seçiyor; kalite-maliyet geri bildirimiyle eğitiliyor. | Göreve göre çok ajanlı yapı kuruyor. İncelenen değerlendirme genel dil/akıl yürütme/kod görevleri; RTL formal/teknoloji ölçümü döngüsü gösterilmiyor. | Dinamik model+rol+iş birliği seçimi doğrudan örtüşür; bu kararları bir araya getirmek başlı başına yeni değildir. RTL'deki gecikmiş kanıt ve maliyet koşullarına uyarlama ayrıca gerekçelendirilmeli. |
| CODMAS, [arXiv v1, 17 Mart 2026, §3–4](https://arxiv.org/html/2603.17204v1); ön baskı | Articulator dönüşüm planı kuruyor; Hypothesis Partner beklenti/sonuç farkını değerlendiriyor; DCA kod üretiyor; CEA değerlendiriyor. | Yapılandırılmış plan/hipotez ve derleme, testbench, sentez sonuçları iteratif düzeltmeye aktarılıyor. §4, formel eşdeğerliğin henüz eklenmediğini belirtiyor. Farklı model backend'leri deneylerde kullanılıyor. | Çok rollü RTL iş birliği ve EDA tabanlı revizyon yakın karşılaştırmadır. Backend'ler arasında deney yapmak, görev içinde adaptif heterojen model yönlendirme kanıtı değildir; model değiştirme politikası incelenen akışta gösterilmiyor. |
| WISERouter, [arXiv v1, 26 Temmuz 2026, §3–6 ve Ek A](https://arxiv.org/html/2607.23765v1); ön baskı | İş yükü düzeyinde beklenen maliyet bütçesiyle constrained contextual bandit; çevrimdışı istatistik veya çevrimiçi keşif ve adaptive LP kullanıyor. | Her query için tek modele yönlendirme; RouterBench/SWE-Bench değerlendirmesi. Çoklu model tartışması veya RTL EDA döngüsü değil. | Bütçe duyarlı yönlendirme/deneyden öğrenme zaten mevcut. Bağımsız ve durağan bağlam varsayımları, adayla değişen RTL geçmişine doğrudan aktarılmaz; makaledeki regret iddiası bizim garantimiz değildir. |
| ARES, [arXiv v2, 22 Ekim 2026, §3–4](https://arxiv.org/html/2607.27879v2); yazar metni ASP-DAC 2027 bilgisi taşır, etkinlik henüz gerçekleşmedi | İyileşme duraklayınca çağrı başına reasoning effort artırıyor; normalize maliyet ve hafıza düzenini değerlendiriyor. | RTL düzenle→kontrol→ölçüm döngüsü; RTL'de JasperGold sequential equivalence, netlistte testbench; DC/PrimeTime/Nangate45. İki model ailesine aktarım deneyleri var. | Kanıta dayalı bütçe/çaba uyarlaması yakın risktir. Model ailelerine ayrı uygulama, aynı görevde adaptif çoklu model iş birliğiyle aynı deney değildir; basit stall-escalation mutlaka baseline olmalı. |
| ASPEN, MLCAD 2025; [yazar PDF'i §III–IV](https://www.csl.cornell.edu/~zhiruz/pdfs/aspen-mlcad2025.pdf), [yayın kaydı](https://research.nvidia.com/labs/electronic-design-automation/publication/deng2025aspen/) | Yeni rewrite kuralı önerme/seçme ve gerçek sentez geri bildirimiyle e-node maliyetlerini ayarlama; iki seviyeli e-graph araması. | Rule proposal, rule selection ve PPA feedback rolleri var. Önerme o3, diğer iki rol GPT-4.1 ile yürütülüyor; kurallar theorem prover ile doğrulanıyor. | Farklı modellerin farklı mühendislik rolleri ve gerçek EDA ile iş birliği zaten mevcut. Göreve göre adaptif model sayısı/ataması ve kaynak yaşam döngüsü incelenen tarifte gösterilmiyor. |
| ROVER, [arXiv v1, 18 Haziran 2024, §III–VI](https://arxiv.org/html/2406.12421v1) | E-graph rewrites ile alternatifler; alan maliyet modeli ve ILP extraction; parametreye göre farklı uygulamalar. | LLM rol/iş birliği yok; endüstriyel sentez/EC ile ara RTL adımlarının verification certificate zinciri var. | Deterministik güçlü baseline ve dönüşüm etkileşimi için yakın çalışma. Eşdeğer dönüşüm araması, parametreye göre seçim veya proof zinciri tek başına yeni katkı değildir. |
| RTLRewriter, [arXiv v1, Eylül 2024, §3](https://arxiv.org/html/2409.11414v1); ICCAD 2024 kaydı | Partition, çok kipli analiz, retrieval/prompt stratejisi ve cost-aware MCTS; doğrulama örüntüsüne göre solver seçimi. | Sentez/eşdeğerlik sonuçları arama değerlerine geri dönüyor; hızlı doğrulamada test filtrelemesi de var. Adaptif heterojen rol-model havuzu incelenen yöntem değil. | “RTL özelliği + maliyetli arama + EDA geri bildirimi” çok yakın örtüşmedir. Özellikle proof/EDA maliyetini seçime katmak için ayrımın somut olması gerekir. |
| SymRTLO, NeurIPS 2025; [resmî metin §3](https://proceedings.neurips.cc/paper_files/paper/2025/file/479922a6341a8035f75bcc11598ae1a9-Paper-Conference.pdf) | Erişilen kurallar/AST şablonlarının seçimi ve sırası; sembolik FSM dönüşümü. | Başarısız sembolik işlemde şablon/strateji yeniden seçiliyor; formal ve test tabanlı doğrulama bileşenleri var. Adaptif model/sağlayıcı seçimi incelenen merkez mekanizma değil. | Yapısal temsil, kural hafızası ve hata geri bildirimiyle strateji değiştirmek özgünlük sağlamaz; HKL/RAG ile örtüşme ayrıca korunur. |
| Cedar, [yazar PDF'i §3–5, ICCAD ’26](https://www.csl.cornell.edu/~zhiruz/pdfs/cedar-iccad2026.pdf); etkinlik 8–12 Kasım 2026, henüz gerçekleşmedi | Tasarımlar arasında biriken Z3-doğrulanmış kurallar, geçmiş etkiye göre seçim, e-graph ve doğrudan RTL rewrite; sentez/güç geri bildirimiyle maliyet güncelleme. | Tek ajan iş akışında yeniden kullanılabilir kural havuzu; kural proof'u ile uçtan uca simülasyon veya functional-equivalence kanıtını ayırıyor. Snitch/MemPool bağlamlı bloklar da değerlendiriliyor. | Deney hafızası, doğrulanmış kural aktarımı ve gerçek IP/cluster bağlamı tek başına yeni değildir. Kural proof'u her aday/tam çekirdek için otomatik kapsamlı formal PASS sayılmaz. |

**Henüz doğrulanmamış boşluk adayı — çıkarımımız:** Bu kaynaklara karşı, proof/ölçüm kapsamını koruyan ve EDA maliyeti ile model değiştirme durumunu birlikte gözeten bölge/strateji/model/rol/iş birliği/durdurma mekanizmasının yeni ve faydalı olup olmadığı araştırılabilir. Bütün bileşenlerin tek yazılımda bulunması yöntemsel özgünlük kanıtı değildir. Ek routing/cascading, solver scheduling, constrained search ve EDA ajan literatürü taranmadan “ilk” veya “literatürde yok” denmez.

## 9. Baseline algoritmalar

Mevcut referans+sabit sentez bütün deneylerin ortak başlangıcıdır. Aşağıdaki yöntemler planlanmıştır; bu belgeyle uygulanmış sayılmaz.

| Kod | Yöntem | Eşit tutulacak / ayrıştırılacak etken |
|---|---|---|
| A | Tek sabit LLM, single-shot ve sabit iteratif alt deneyler | Aynı havuzdan seçilmiş model, bağlam ve üretim ayarları; en güçlü ve en ucuz makul model ayrı raporlanabilir |
| B | Görev ailesine göre önceden belirlenmiş LLM | Tablo yalnız eğitim/ayar kümesinde seçilir; test sonucuyla en iyi model seçilmez |
| C | Rastgele model seçimi | Aynı izinli havuz, rol/çağrı ve kaynak sınırları; seed kayıtlı |
| D | Standart model yönlendirme | Contextual bandit veya uygun yayımlanmış router; birebir replikasyon/uyarlama ayrımı, training/profil maliyeti dahil |
| E | Sabit sıralı çoklu LLM zinciri | Örneğin üret→incele→onar; aynı modelle çok rol ve farklı modellerle çok rol alt kontrolleri |
| F | Adaptif çoklu LLM iş birliği | Bilinen yöntem veya basit açıklanmış heuristic; özgün H ile karıştırılmayan routing/rol/sayı/dur baseline'ı |
| G | Deterministik RTL optimizasyonu | Uygulanabilir kural/arama uzayı; ortak sentez baseline'ını ikinci kazanç gibi saymama; random/greedy alt kontrolleri |
| H | İleride önerilecek özgün yöntem | Mekanizma henüz yok; D/F/ARES/ASPEN/CODMAS gibi yakın karşılaştırmalar karşısında açık fark ve ablation gerektirir |

Ücretsiz, bütün modelleri testte deneyip en iyisini seçen oracle deploy edilebilir baseline değildir. Analiz için kullanılırsa bütün deneme maliyeti ve erişilemez bilgi açıkça etiketlenir. Model havuzu veya dönüşüm uzayı farklıysa yöntem etkisi ve kapasite farkı aynı kazanç gibi yorumlanmaz.

## 10. Deneysel değerlendirme

İlk deney birimi ispat/ölçüm kapsamı desteklenen RTL bloklarıdır: ALU, decoder, aritmetik ve sıralı kontrol aileleri; mevcut küçük kontroller altyapı regresyonudur, tek başına yayın benchmark'ı değildir. Sonra seçilmiş CV32E40P blokları ve uygun entegrasyon kapıları; daha sonra gerçek single-core ve 2/4 çekirdekli donanım değerlendirmesi gelir. İleride interconnect/arbiter davranışı değişirse protokol/veri bütünlüğü/ilerleme sözleşmesi ayrıca gerekir. Çoklu LLM yürütmesi multicore donanım deneyi sayılmaz.

Metrikler ayrı tutulur: sözdizimi/lint kabul oranı; kaynak formal PASS; mapped formal/binding; geçerli optimizasyon başarısı; standard-cell alanı; önceden tanımlı timing metriği ve slack; toplam süre; çağrı/yükleme/değiştirme zamanı; token/API maliyeti; RAM/VRAM; formal ve ölçüm çağrı sayıları; görev başına farklı model ve toplam çağrı sayısı. PASS oranının paydası bütün üretilen adaylar ve proof'a ulaşan adaylar için ayrı açıklanır; timeout ve araç hataları sessizce çıkarılmaz. İş birliği ek faydası, aynı bütçeli tek-model/ek-çağrı kontrolüne göre ölçülür.

Deney sözleşmesi:

1. Referans commit/dosya/konfigürasyon, teknoloji/PVT/SDC, ölçüm/proof, araç/recipe, model sürüm/quantization, rol/prompt ve seed koşullarını dondur. Gizlilik yüzünden model havuzları farklıysa ayrı deney katmanı kullan.
2. Eğitim, profil/kalibrasyon, validation ve test kümelerini tasarım/IP ailesine göre ayır. Genişlik varyantlarını ve aynı IP alt modüllerini bağımsız yeni tasarım gibi dağıtma; kamu verisinin model tarafından görülmüş olabileceğini kaydet. Politika sadece o anda mevcut geçmişi kullanır; gelecekteki veya tutulmuş test tasarımının sonuçları başlangıç profiline sızmaz.
3. Ana bütçeyi önceden seç: eşit toplam wall time veya eşit toplam ücret. Eşit çağrı/adayı ayrıca incele; bunların eşdeğer bütçeler olduğunu varsayma. Yerel ve bulut ücretlerini hayalî dolar dönüşümüyle eşitleme. Offline öğrenme/profil maliyetini ayrı ve toplam olarak, amortisman varsayımıyla raporla.
4. Cold/warm model residency ve cache durumlarını kontrol et. Aynı LLM/parametre/bağlam boyu ve scheduler profiliyle politika etkisini ayır; başka ortam/parallel profilini ayrıca değerlendir. Cache hit ve tekrar kullanılan EDA kanıtı varsa kaynak/bağlam bağını ve gerçek maliyetini açıkça kaydet.
5. Tekrar sayısını pilot varyans, asgari anlamlı etki ve bütçeye göre önceden gerekçelendir. Tasarım bazlı eşleştirilmiş fark, etki büyüklüğü ve güven aralığı; gerekirse tasarım/aile bazlı bootstrap kullan. Aynı tasarımın adaylarını bağımsız örnek sayma; API seed desteği yoksa tekrarların tam deterministik olmadığını belirt.
6. Bütçeye karşı en iyi doğrulanmış kalite eğrisi, fizibil aday/PASS oranı ve toplam maliyeti birlikte ver. Uygun çok amaçlı deneyde Pareto cephesi ve sabit referanslı hypervolume ekle. Başarısızlıklar, ücretli reddedilen çağrılar ve araç timeout'ları korunur.
7. Ablation: görev özelliği yok; EDA geçmişi yok; model sabit; rol/sayı sabit; iş birliği yok; aynı modelle çok rol; durdurma sabit; switching maliyeti hesaba katılmıyor. Her çıkarımda diğer bütçe/üretim koşullarını eşleştir. Bellek sınırı ve veri politikası deney uğruna kaldırılmaz.

## 11. Mevcut mimariye genişletme planı

Aşağıdaki sorumluluklar mantıksaldır; dokuz ayrı servis/paket zorunlu değildir. İlk uygulamada model/provider kataloğu, profiller, iş birliği/context builder ve scheduler küçük modüllerde birleştirilebilir. Var olan EDARunner/measurement/store çoğaltılmaz.

| Sorumluluk | Taslak arayüz / çıktı | Var olan bağlantı ve geliştirme etkisi |
|---|---|---|
| Model Registry | Model/deployment kimliği, yetenek, sürüm, bağlam, maliyet bilgisi | Yeni küçük yapılandırma; sağlayıcı ve rol alanları model kimliğine gömülmez |
| Provider Adapter Layer | `generate(request)`, capabilities; desteklenirse `load/unload/cancel/usage` | Gelecek CandidateGenerator'ın inference bağımlılığı; hiçbir proof/ölçüm sonucu belirleyemez |
| RTL Task Profiler | Snapshot/hiyerarşi/sonuç → kanıta bağlı TaskProfile | Mevcut SourceSnapshot, hierarchy ve artefakt referanslarını okur; eksik analiz uydurulmaz |
| Model Capability Profiler | Görev/rol/deployment geçmişi → sürümlü performans ve belirsizlik profili | ExperimentStore kayıtlarından türetilecek; eğitim/test kapsamı ve model sürümü korunur |
| Optimization Strategy Registry | Dönüşüm/üretici seçeneği, önkoşul, proof kapsamı | Gelecek OptimizationStrategy/CandidateGenerator sınırını genişletir; deterministik seçenekler desteklenir |
| Multi-Model Collaboration Manager | Rol/bağımlılık planı ve FeedbackEnvelope'dan sınırlı ContextBundle | Model görüşünü native kanıttan ayırır; sonraki çağrının payload'ını kurar; RAG zorunlu değildir |
| Model Execution Scheduler | İzinli görev grafiği → çağrı/yaşam döngüsü ve kaynak olayları | `execution.py` EDA subprocess yardımcılarının üzerine model süreci sorumluluğu bindirilmez; gerekiyorsa ortak düşük seviye yardımcılar kullanılır |
| Structured Feedback Store | Sürümlü karar/çağrı/kaynak olayları, run/trial/artefakt SHA bağları | Mevcut kalıcı run dizini ve SQLite geçmişine bağlanır; kanıtın aslı native artefaktta kalır |
| Adaptive Optimization Controller | `decide(observation, allowed_actions)` → sonraki iş veya stop | Genel Strategy sorumluluğundaki araştırma politikası; scheduler'a plan verir, formal/ölçüm kapısını değiştiremez |

CandidateGenerator, izinli hedef için aday patch/snapshot ve köken üretir; Provider Adapter model çağrısını gerçekleştirir. Reviewer/planner çıktısı her zaman RTL adayı değildir, bu nedenle bütün roller aday üreten fonksiyona zorlanmaz. Strateji algoritması, sağlayıcı protokolü, model residency ve EDA kabulü ayrı sorumluluklardır.

```mermaid
flowchart LR
    OBS["Snapshot, TaskProfile ve gerçek deney geçmişi"] --> CTRL["Karar politikası / Strategy (plan)"]
    CTRL --> PLAN["Rol, bağlam ve iş bağımlılıkları (plan)"]
    PLAN --> SCHED["İzin, kapasite ve yürütme scheduler'ı (plan)"]
    SCHED --> ADAPT["LOCAL / SERVER / CLOUD adaptörleri (plan)"]
    ADAPT -->|"Üretim veya onarım"| CAND["Aday patch ve ayrı snapshot"]
    ADAPT -->|"İnceleme veya plan önerisi"| PLAN
    CTRL --> DET["Deterministik üretici (plan)"]
    DET --> CAND
    CAND --> EDA["Mevcut lint, source proof, mapping, post-map/binding ve STA"]
    EDA --> STORE["Mevcut deney deposu ve native kanıtlar"]
    STORE --> OBS
    STORE --> PLAN
```

Bu diyagram hedef mimaridir. Mevcut source snapshot/EDA/store ile planlanan otomatik çağrı döngüsü ayrıdır. Gelecekte HKL, ContextBundle için kanıta bağlı ek görünüm sağlayabilir; scheduler/politika HKL/RAG kurulumuna bağımlı yapılmaz.

Şema etkisi: ileride ayrı namespace/sürümlü orchestration decision/call/feedback olayları ve run/trial bağları tasarlanacak. Gerçek SQL migration yalnız ihtiyaç netleşince yapılır. Bugünkü v6, comparison key, araç/hash kabulü ve eski v5 sonuçları bu belgeyle değiştirilmez. Gelecekte EDA karşılaştırma bağlamına ek olarak politika/model/bütçe/scheduler koşulları da bilimsel yöntem karşılaştırmasında eşleştirilmelidir; EDA anahtarının eşitliği tek başına adil algoritma karşılaştırması değildir.

## 12. Maliyet ve gelecekteki geliştirme sırası

Kişi-gün aralıkları tek geliştirici için ilk plan tahminidir; süre ölçümü, takvim taahhüdü veya mevcut sekiz haftaya ek teslim sözü değildir. Sağlayıcı erişimi, gerçek bellek davranışı ve araştırma boşluğu belirsizdir. Aşamalar bağımsız işler gibi toplanıp kesin bitiş tarihi çıkarılmaz.

| Kapı / sıra | Teslim ve kabul kanıtı | Durum / ilk efor tahmini |
|---|---|---|
| AMO-01 | Bu karar, birincil kaynak ön incelemesi, problem/hipotez ve mimari etki | Bu görevde belge düzeyinde tamamlandı; algoritma/literatür boşluğu kabulü değil |
| PPA/proof devamı | Mevcut post-map kapısını koru; hedefe gereken clock/reset/ölçüm sınırını açık seç | 31 Ekim CG-A ve izole CG-B tamamlandı; CG-C envanter/decoder fizibilitesi PARTIAL. Bütün-top olay/bütçe ardından denendi, safety TIMEOUT kaldı. Sonraki iş CG-C tümevarım/backend fizibilitesi; CG-D/E NOT_RUN; gated-clock STA/çekirdek PPA açık. AMO uygulaması başlamadı |
| AMO-02 | Öncelikli PPA/proof hedefinin kabulünden sonra küçük registry/adaptör sözleşmesi ve yerel/kurum/bulut veri politikası | Planlandı; ortak sözleşme/katalog 2–4 kişi-gün, ilk gerçek adaptör ve hata/usage kontrolü 2–4 kişi-gün |
| AMO-03 | Kaynak sınırlı yerel seri scheduler; load/unload yeteneği, gerçek RAM/VRAM, OOM/timeout/cancel ve maliyet kaydı | Planlandı; bir yerel backend'de 3–6 kişi-gün; başka provider adaptörü yaklaşık 1–3 kişi-gün/sağlayıcı, API farkına bağlı |
| AMO-04 | Sürüm/kanıt bağlı feedback ve benchmark split/bütçe koşucusu; tek sabit model/deterministik başlangıç ölçümleri | Planlandı; 4–7 kişi-gün; veri hazırlama ve gerçek EDA/API koşu süreleri ayrıca |
| AMO-05 | Sabit çok rol/sıralı iş birliği, aynı model/farklı model kontrolleri ve basit yönlendirme baseline'ları | Planlandı; 3–6 kişi-gün; uygulamadan önce AMO-04 maliyet verisi gerekir |
| AMO-06 | Kaynaklı boşluk, açık mekanizma, matematiksel varsayımlar ve eşit bütçeli H3 pilotu; yarar yoksa eleme | Araştırma kapısı; algoritma seçilmedi, güvenilir süre tahmini yok |
| AMO-07 | Seçilen yöntemin tekrar/ablation/genelleme; uygun single-core ve ileride gerçek multicore değerlendirmesi | İleri hedef; ilgili IP/proof/ölçüm kapıları ve fizibiliteye bağlı |

PPA/adaptör geçiş kapısı seçilen hedefte tekrar üretilebilir alan/STA, source ve post-map/binding doğruluğu, karşılaştırma bağlamı ve olumsuz kontrollerin açık kabulüdür. Gated-clock hedefi seçilirse ilgili açık kapılar önce karşılanır; şu an desteklenen blok alan/STA kapsamı ayrı raporlanır. Bütün fiziksel tasarım/güç/tam çekirdek işlerinin bitmiş olduğu varsayılmaz. İlk adaptörün çalışması üç ortamın tamamlandığı anlamına gelmez.

## 13. SCI-E özgünlük riskleri ve kararın korunması

En yüksek çakışma riski, MasRouter'ın yapı/rol/model seçimi, CODMAS'ın RTL diyalektiği, ASPEN'in çok model/rol ve EDA döngüsü, ARES'in çaba-maliyet uyarlaması, WISERouter'ın bütçeli öğrenen routing'i ve RTLRewriter'ın maliyetli aramasıdır. Kural/deney hafızası Cedar/SymRTLO ile ayrıca örtüşür. Sıralı model boşaltıp yüklemek önemli mühendislik desteğidir; tek başına yeni optimizasyon algoritması değildir.

Yayın kararı için açık yeni mekanizma, en yakın yöntemden ayrım, varsayımları tanımlı matematiksel model, uygulanabilirse teorik analiz, eşit koşullu gerçek deneyler, confidence interval/ablation ve olumsuz sonuçlar gerekir. Mevcut mantıksal doğrulama altyapısının sağlamlığı veya IP ölçeği tek başına SCI-E katkısı sayılmaz. Kabul/üstünlük/global optimum veya bütün ortamlara genelleme garantisi yoktur.

Bu görevde kod modülü, EDA konfigürasyonu, sonuç şeması, SQLite kaydı veya RTL değiştirilmez; model indirme/fine-tuning, gerçek LLM çağrısı, RAG, UI ve multicore geliştirmesi başlatılmaz. Sonraki kararlar tarih, gerekçe, kaynak/karşı kanıt ve etkilenen kabul ölçütüyle ana kapsam ve araştırma notlarına işlenir.

Belge bağlantıları, kapsam alanları ve korunan dosya karmaları için [28 Ekim belge kontrol kaydı](../../artifacts/validation/20261028_AMO01_DOCUMENTATION/summary.json) tutulur. Bu kontrol EDA/formal test koşusu veya H3 deney sonucu değildir.
