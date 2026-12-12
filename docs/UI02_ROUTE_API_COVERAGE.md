# UI-02 rota ve API kapsamı

Stitch Workbench’in 22 rota kimliği, ortak uygulama kabuğu, koyu tema, Inspector, gezinme ve mevcut bileşenler korunur. Görünüm durumu şu kapsamlarla raporlanır. **Canlı** yürütülmüş yerel API ve native çıktı, **salt okunur** onaylı profil veya kayıtlı sonuç görünümü, **koşullu** cihaz veya operatör kaydı gereken işlev, **desteklenmiyor** mevcut backend’de yetkili iş akışı bulunmayan özellik.

| Rota | Durum | Gerçek sözleşme ve temel etkileşim |
|---|---|---|
| Project Launcher | Canlı | `GET /v1/profiles` ve `GET /v1/jobs`. Top, profil seçimi ve son iş bağlantısı. Kullanıcı kaynakları kendi proje adıyla görünür. |
| Optimization Studio | Canlı | `POST /v1/jobs`. İzinli profil, amaç, sert kısıt, aday/EDA bütçesi, onaylı generator seçimi, provider çağrı sınırı, koşullu RTL paylaşımı, export isteği. Native seçim ve durum sonucu. |
| Job Monitor | Canlı | `GET /v1/jobs/{id}` ile gerçek aşama. `POST …/cancel` ve `POST …/retry`. Kuyruk, timeout, iptal, tek retry ve kayıtlı loglara erişim. |
| Academic Demo | Canlı | Operatör profillerini açar. Sadece API’de bulunan ALU, decoder, instance ve model profillerinin düğmeleri gösterilir. |
| Hardware Explorer | Canlı | `inspect` işi, `hardware_knowledge`, SHA bağlı snapshot dosyaları, 30 satırlık hiyerarşi sayfaları, instance/modül filtresi, isteğe bağlı port tablosu ve uygun profilde native instance kataloğu. |
| Design Analysis | Canlı | İşe ait `analysis_plan` artefaktı. Kaynak hiyerarşisi ve mevcut analiz kapsamı. |
| Candidate Explorer | Canlı | Native trial, amaç kararı, Pareto, aday/proof/ölçüm, reddedilen aday ve referans ayrımı. Tablodaki aday seçimi ayrıntı görünümünü değiştirir. |
| Formal Verification | Canlı | İş sonucu. Ayrı RTL eşdeğerliği, RTL→mapped, binding ve özgün replay durumları. |
| Area & Timing | Canlı ve koşullu | Native matched-context STA, alan ve slack. İzinli `GET /v1/timing-analysis` ve `GET /v1/physical-evaluation` ile tarihsel mapped, placement/CTS, post-route ve kritik yol. Vectorless güç ayrı ve koşulludur. |
| RTL Diff & Waveforms | Canlı | İş sahipli RTL diff ve özgün replay VCD. Yakınlaştırma, zaman imleci, klavye ve indirme. |
| Evidence Center | Canlı | Native JSON, log ve kaynakların SHA bağlı indirmesi. Seçili tasarım ZIP’i ve ayrıca doğrulanmış, objective dışında kalan instance ZIP’i. |
| Experiment History | Salt okunur | Yerel iş kuyruğunun güncel ve geçmiş iş dizini. Bilimsel arşiv ayrı. |
| AI Model Manager | Canlı ve koşullu | `GET /v1/providers` ile ilan edilen rotalar, `POST /v1/provider-health` ile güvenli durum denetimi. Operatör rolleri ve model kimlikleri; uzak seçenekler yalnız önceden onaylı profilde. |
| Environment | Canlı ve koşullu | `GET /v1/environment`, gerçek CPU/RAM/disk/GPU/VRAM, kuyruk kapasitesi ve izinli Doctor makbuzu. CUDA aygıt durumu, inference makbuzundan ayrı. |
| Multi-Model Workflow | Canlı | Native `orchestration.events`, görev, model, çağrı süresi, token, fallback, offload ve salım. Reviewer danışman. |
| RTL Editor | Salt okunur | İş sahipli kaynak, diff ve mevcut bölge kanıtı. Salt okunur kaynak ve diff. Yeni dosyalar import ile bağımsız revizyon olarak kaydedilir. |
| Project Import Wizard | Canlı | Yetkili `GET/POST /v1/projects`. Gevşek dosyalar veya ZIP, top/target/sıra/include/define/parametre, hash bağlı revizyon, tasarım inceleme ve optimizasyon başlatma. |
| Optimization Preview | Canlı | Profil bağlı instance kataloğu, `POST /v1/instance-impact`. Shared, Instance-specific ve iki editli Hybrid formu. Doğrudan, korunan ve ata kapsamı. Geçerli önizleme kimliğiyle native işe geçiş. |
| Algorithm Registry | Salt okunur | `GET /v1/algorithms`. Slang tabanlı beş dönüşüm ailesi, uygulanabilirlik, doğrulama kapıları ve onaylı provider rolleri. |
| Research Lab | Salt okunur | `GET /v1/research-evidence`. Yayınlanmış ALU ve decoder deneyleri, mapped metrikleri, kabul durumları ve kayıt SHA’sı. |
| Single-Core Architecture | Koşullu | Operatörce kayıtlı katalog ve seçim kapsamı. Tam çekirdek RTL→mapped ve CG-C geçitleri görünür. |
| Multicore Architecture | Koşullu | `GET /v1/instance-catalog` ve `POST /v1/instance-impact` ile tarihsel SHA bağlı hierarchy, seçilmiş çekirdek ve canlı kapsam önizlemesi. |

## Form ve kabul sınırları

- Alan, performans, güç, dengeli, özel ve Pareto hedefleri mevcut `objective_policy v1` sözleşmesine gönderilir. Dengeli form alan ve varış ağırlıklarını 1, güç ağırlığını 0 ile açar. Güç ağırlığı kullanıcı tarafından artırılabilir. Yalnız mapped canlı ölçüm desteklenir. Kayıtlı fiziksel ölçüm başka bir geçittir.
- Module ve core seçimi izinli kullanıcı arayüzünden yapılır. Instance edit formu katalog tanımına bağlıdır. Uyuşmazlıkta backend isteği reddeder. Katalog ve profil değiştiğinde önizleme yeniden istenir.
- Yerel CPU/GPU ve sıralı modeller ilan edilen profillerle çalışır. Serbest provider endpoint, API key ve rol rotası düzenleme kullanıcı arayüzünde sunulmaz. Uzak çağrı sözleşmesi ayrı izin ister. Canlı uzak kabul açık.
- `NO_IMPROVEMENT`, `NOT_EVALUABLE` ve `NO_FEASIBLE_SOLUTION` native kararlardır. Tarayıcı, adayın native kabul kapılarını veya ölçüm yeterliliğini bağımsız olarak yükseltmez.
- ZIP indirme browser üzerinden çalışır. Yeniden içe aktarmanın bağımsız doğrulaması mevcut CLI/export mekanizmasını kullanır. Kaynak ZIP’i içe alımı ve motorun doğrulanmış tasarım ZIP’inin bağımsız reimport’u ayrı sözleşmelerdir.
- Backend bağlantısı aynı origin ile sınırlandırılır. Kimlik bilgisi sekme belleğindedir. Yenilemede kullanıcı yeniden giriş yapar ve URL’deki iş kimliğiyle native sonuca döner.

## Kullanılan API sözleşmeleri

| Sözleşme | UI davranışı |
|---|---|
| `GET /v1/projects` | Yerel kuyrukla aynı state root altında değişmez proje revizyonları. Bozuk kaynak kaydı `ERROR` döner ve profil olarak açılmaz. |
| `POST /v1/projects` | Yetkili, aynı origin JSON. `files` (göreli yol ve base64) veya `archive` (base64 ZIP). Sabit alanlar `name`, `top`, isteğe bağlı `target`, `order`, `include_dirs`, `defines`, `parameters`. `201 REGISTERED`, elaboration `NOT_RUN`. |
| `GET /v1/algorithms` | Native dönüşüm ailesi kimlikleri, uygulanabilirlik ve yerel kabul kapıları. Provider kabiliyetleri yapılandırma bilgisidir. |
| `GET /v1/research-evidence` | Sabit paket içi yayınlanmış makbuz, tarih ve SHA-256. |
| `POST /v1/jobs`, `export_selected:true` | Sadece `optimize` modu. Kabul edilmiş native seçimin SHA bağlı snapshot’ından ZIP üretilir. Bağımsız elaboration ve synthesis PASS sonrasında `design-export` indirme listesinde görünür. Export durumu `result.export` altında, objective kararından ayrı gösterilir. |
| `GET /v1/jobs/{id}`, `outcome.sources` | İşin kayıtlı dosya kimliğini `{snapshot,file}` ile eşler. İçerik mevcut artefakt endpoint’inden ve kayda bağlı SHA denetimiyle okunur. |
| `GET /v1/jobs/{id}`, `progress.stage` | Aktif işte motorun yazdığı aşama işaretidir. Aşama yoksa arayüz yalnız kuyruk durumunu gösterir. |
| `POST /v1/jobs/{id}/retry` | Gövdesiz. `Idempotency-Key` zorunlu. Başarısız, kesilmiş veya süre aşmış özgün işin kabul edilmiş isteği tekrar kullanılır. Uzak kaynak izni olan iş için `Allow-Remote-Source: true` ayrıca gerekir. İkinci yeni retry isteği 409 alır. |
| `GET /v1/environment` | `hardware` ve `queue_capacity` canlı envanterdir. `doctor` alanı operatör kayıtlı ise ayıklanmış araç sürümleri ve kontrol durumlarını içerir. Model çıkarımı bu yanıtın kapsamı dışında. |

Gezinme bağlantıları iş ve snapshot kimliğini taşır. Inspector genişliği, VCD zaman imleci ve yakınlaştırma yerel görünümdür. Dosya içeriği, zaman serisi ve sonuç kararları kimlik doğrulamalı servis artefaktlarından gelir. Kaydırılabilir ölçüm tabloları klavye odağı ve sütun adlarıyla erişilebilir.

[Backend sözleşmesi](EC17_BACKEND_API_CONTRACT.md) · [Genel release sınırları](EC18_RELEASE_CAPABILITIES.md)
