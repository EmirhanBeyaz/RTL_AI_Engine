let current = "en";

export const language = () => current;
export function setLanguage(value) { current = value === "tr" ? "tr" : "en"; }
export function t(message) { return current === "tr" && typeof message === "string" ? tr.get(message) ?? message : message; }
export function format(message, ...values) {
  return t(message).replace(/\{(\d+)\}/g, (_, index) => String(values[Number(index)] ?? ""));
}

const tr = new Map(String.raw`
Language|Dil
More|Diğer
Workbench|Çalışma alanı
Workspaces|Çalışma alanları
Run inspector|Çalışma ayrıntıları
Skip to workspace|Çalışma alanına geç
EXPLORER|GEZGİN
WORKSPACE|ÇALIŞMA ALANI
DESIGN & EVIDENCE|TASARIM VE KANIT
SYSTEM & RESEARCH|SİSTEM VE ARAŞTIRMA
LOCAL WORKBENCH|YEREL ÇALIŞMA ALANI
Module scope|Modül kapsamı
{0} active in recent jobs|Son işlerde {0} etkin çalışma
{0} job accepted.|{0} işi kuyruğa alındı.
{0} candidates · {1} s total · {2} s per candidate|{0} aday · toplam {1} sn · aday başına {2} sn
AI Model Manager|Yapay Zekâ Model Yöneticisi
Academic Demo|Akademik Demo
Academic Demonstration|Akademik Gösterim
Acceptance|Kabul
Acceptance gates|Kabul denetimleri
Access token rejected. Enter the engine token again.|Erişim anahtarı reddedildi. Motor anahtarını tekrar girin.
Actions|İşlemler
Activity-qualified power|Aktiviteye dayalı güç
Actual provider calls|Gerçek sağlayıcı çağrıları
Affected ancestors|Etkilenen üst yapılar
Affected path|Etkilenen yol
Algorithm Registry|Algoritma Kataloğu
Applicability|Uygulanabilirlik
Application|Uygulama
Area & Timing|Alan ve Zamanlama
Area (µm²)|Alan (µm²)
Area cap|Alan üst sınırı
Area weight|Alan ağırlığı
Arrival (ns)|Varış (ns)
Arrival weight|Varış ağırlığı
Artifact|Kanıt dosyası
Artifacts|Kanıt dosyaları
Attempt|Deneme
Attention required|Dikkat gerekiyor
Authorize sharing the target RTL with the original remote route for this retry?|Bu tekrar için hedef RTL’nin önceki uzak sağlayıcıyla paylaşılmasına izin veriyor musunuz?
Authorize sharing the target RTL with this profile’s configured remote provider.|Hedef RTL’nin bu profildeki uzak sağlayıcıyla paylaşılmasına izin ver.
Authorized|İzin verildi
Availability|Kullanılabilirlik
Awaiting engine|Motor bekleniyor
Binary value at cursor|İmleçteki ikili değer
Bound preview|Bağlı önizleme
Browse current engine jobs|Mevcut motor işlerini incele
Budget|Bütçe
Bytes|Bayt
Call result|Çağrı sonucu
Call status applies to the selected recorded run|Çağrı durumu, seçili kayıtlı koşuya aittir
Cancel job|İşi iptal et
Cancel this engine job?|Bu motor işi iptal edilsin mi?
Candidate|Aday
Candidate / Source|Aday / Kaynak
Candidate Explorer|Aday Gezgini
Candidate attempts|Aday denemeleri
Candidate check|Aday denetimi
Candidate constraint result|Aday kısıt sonucu
Candidate data arrival|Aday veri varışı
Candidate limit|Aday sınırı
EDA evaluation limit|EDA değerlendirme sınırı
Candidate outcome|Aday sonucu
Candidate policy|Aday politikası
Candidate provenance|Adayın kökeni
Candidate source|Aday kaynağı
Capability status|Yetenek durumu
Catalog regions|Katalog bölgeleri
Cell area (µm²)|Hücre alanı (µm²)
Check the selected objective, hard constraints and profile budget limits.|Seçilen hedefi, kesin kısıtları ve profil bütçe sınırlarını denetleyin.
Checking scope…|Kapsam denetleniyor…
Choose Verilog/SystemVerilog files or a single ZIP.|Verilog/SystemVerilog dosyalarını veya tek bir ZIP seçin.
Choose a recorded artifact to view its contents.|İçeriğini görmek için kayıtlı bir kanıt dosyası seçin.
Choose a target for every edit before requesting an impact preview.|Etki önizlemesinden önce her düzenleme için bir hedef seçin.
Choose an approved instance-optimization profile from Project Launcher.|Proje Başlatıcı’dan onaylı bir örnek optimizasyonu profili seçin.
Choose an available engine profile.|Kullanılabilir bir motor profili seçin.
Choose profile|Profil seçin
Choose target…|Hedef seçin…
Choose up to 48 sources, 256 KiB each and 2 MiB total, or one ZIP up to 2 MiB.|Her biri en çok 256 KiB ve toplamda en çok 2 MiB olan 48 kaynak veya 2 MiB’a kadar tek bir ZIP seçin.
Class|Sınıf
Collapse inspector|Ayrıntı panelini daralt
Collapse navigation|Gezinmeyi daralt
Comparison unavailable without matching measurement context and proof bindings.|Karşılaştırma için ölçüm bağlamı ve ispat bağları eşleşmelidir.
Compile configuration|Derleme yapılandırması
Configure decoder run|Kod çözücü koşusunu yapılandır
Configure optimization|Optimizasyonu yapılandır
Configured model profiles|Yapılandırılmış model profilleri
Connect|Bağlan
Connect to engine|Motora bağlan
Connect to the local engine to load available profiles.|Profilleri yüklemek için yerel motora bağlanın.
Connecting to the local engine…|Yerel motora bağlanılıyor…
Connecting…|Bağlanılıyor…
Connection|Bağlantı
Constrained Minimum|Kısıtlı en küçük değer
Context digest|Bağlam özeti
Core acceptance scope|Çekirdek kabul kapsamı
Core boundaries|Çekirdek sınırları
Critical path delay (ns)|Kritik yol gecikmesi (ns)
Data arrival (ns)|Veri varışı (ns)
Declared parameter|Tanımlı parametre
Defaults to path order|Varsayılan olarak dosya yolu sırası
Defines|Tanımlar
Defines (JSON)|Tanımlar (JSON)
Definition|Tanım
Demo acceptance scope|Demo kabul kapsamı
Deployment|Dağıtım
Design|Tasarım
Design Analysis|Tasarım Analizi
Design digest|Tasarım özeti
Design or core scope|Tasarım veya çekirdek kapsamı
Design scope|Tasarım kapsamı
Desktop connection|Masaüstü bağlantısı
Detail|Ayrıntı
Deterministic analysis plan|Deterministik analiz planı
Deterministic region transformations|Deterministik bölge dönüşümleri
Deterministic transformation attempt|Deterministik dönüşüm denemesi
Deterministic transformation candidate|Deterministik dönüşüm adayı
Deterministic transformations|Deterministik dönüşümler
Digital waveform plot|Dijital dalga şekli
Direct edits|Doğrudan düzenlemeler
Direction|Yön
Disconnect|Bağlantıyı kes
Disk free (GiB)|Boş disk alanı (GiB)
Doctor origin|Ortam denetiminin kaynağı
Doctor receipt|Ortam denetimi kaydı
Download artifact|Kanıt dosyasını indir
Driver|Sürücü
Duplicate of|Tekrarı
Duration / Tokens|Süre / Token
Duration and tokens|Süre ve token sayısı
Each input is evaluated independently.|Her giriş bağımsız değerlendirilir.
Elaborated instance hierarchy|Elabore örnek hiyerarşisi
Elaboration|Elaborasyon
Elapsed|Geçen süre
End|Bitiş
Engine access token|Motor erişim anahtarı
Engine connected|Motor bağlı
Engine connection|Motor bağlantısı
Engine disconnected|Motor bağlantısı yok
Engine selection|Motor seçimi
Engine unavailable. Check the local service and reconnect.|Motora ulaşılamıyor. Yerel hizmeti kontrol edip yeniden bağlanın.
Enter a valid HDL identifier for the top module.|Üst modül için geçerli bir HDL tanımlayıcısı girin.
Environment|Ortam
Environment / Deployment|Ortam / Dağıtım
Evaluate|Değerlendir
Evidence|Kanıt
Evidence Center|Kanıt Merkezi
Execution mode|Yürütme modu
Existing RTL control + live repair model|Hazır RTL kontrolü + canlı onarım modeli
Existing RTL file|Mevcut RTL dosyası
Expand navigation|Gezinmeyi genişlet
Experiment / Native SHA-256|Deney / Özgün SHA-256
Experiment History|Deney Geçmişi
Explore expression regions|İfade bölgelerini incele
Export and reimport the accepted selection|Kabul edilen seçimi dışa aktar ve tekrar içe al
Expression diversity|İfade çeşitliliği
Expression proposal|İfade önerisi
Expression type check|İfade tür denetimi
External SERVER / CLOUD|Harici sunucu / bulut
Feedback|Geri bildirim
File provider|Dosya sağlayıcısı
Filter hierarchy|Hiyerarşiyi filtrele
First objective|Birinci hedef
Formal / Replay|Formel / Tekrar oynatma
Formal Verification|Formel Doğrulama
Free VRAM (MiB)|Boş VRAM (MiB)
Free-form AI attempt|Serbest biçimli yapay zekâ denemesi
Free-form AI candidate|Serbest biçimli yapay zekâ adayı
Free-form region candidate|Serbest biçimli bölge adayı
Frontend|RTL ön ucu
Full-core RTL → mapped and CG-C remain open.|Tam çekirdeğin RTL → eşlenmiş netlist ispatı ve CG-C yükümlülüğü açık.
Gates / constraints|Kabul denetimleri / kısıtlar
Generator|Üretici
Generator route|Üretici rotası
Hardware Explorer|Donanım Gezgini
Hide inspector|Ayrıntıları gizle
Historical archive audit is independent of the selected job and has no API feed.|Tarihsel arşiv denetimi seçili işten bağımsızdır ve bir API akışı yoktur.
Historical catalogue|Tarihsel katalog
Historical experiment receipt|Tarihsel deney kaydı
Historical published receipt|Yayımlanmış tarihsel kayıt
Hold slack (ns)|Tutma payı (ns)
Host inventory|Sistem envanteri
Host inventory shows device visibility. Workflow shows measured inference and offload.|Sistem envanteri aygıt görünürlüğünü gösterir. Ölçülen çıkarım ve GPU aktarımı iş akışında yer alır.
Hybrid|Hibrit
Import a local RTL project|Yerel RTL projesi içe aktar
Import a revision|Bir revizyon içe aktar
Include directories|Include dizinleri
Independent Proposals|Bağımsız Öneriler
Inference|Çıkarım
Inputs|Girişler
Inspect Design|Tasarımı İncele
Inspect counterexample|Karşı örneği incele
Inspect design|Tasarımı incele
Inspector|Ayrıntılar
Inspector width|Ayrıntı paneli genişliği
Instance|Örnek
Instance impact preview|Örnek etkisi önizlemesi
Instance path or module|Örnek yolu veya modül
Instance planning|Örnek planlaması
Instance policy|Örnek politikası
Instance workflow|Örnek iş akışı
Instance-specific|Örneğe özgü
Instances|Örnekler
Integrity scope|Bütünlük kapsamı
Invalid or unsupported structural evidence.|Yapısal kanıt geçersiz veya desteklenmiyor.
Invalid region catalog|Geçersiz bölge kataloğu
Job Monitor|İş İzleyici
Job details|İş ayrıntıları
Lifecycle|İş durumu
Live CV32E40P decoder experiments|Canlı CV32E40P kod çözücü deneyleri
Live acceptance pending|Canlı kabul bekleniyor
Live model|Canlı model
Live model route|Canlı model rotası
Load analysis plan|Analiz planını yükle
Load expression regions|İfade bölgelerini yükle
Load hardware knowledge|Donanım bilgisini yükle
Load historical evidence|Tarihsel kanıtı yükle
Load instance catalogue|Örnek kataloğunu yükle
Load recorded report|Kayıtlı raporu yükle
Load saved projects|Kayıtlı projeleri yükle
Load the sealed instance catalogue for this profile.|Profilin mühürlü örnek kataloğunu yükleyin.
Load transformation catalog|Dönüşüm kataloğunu yükle
Loading…|Yükleniyor…
Local only|Yalnız yerel
Local workbench|Yerel çalışma alanı
Location|Konum
Mapped cells|Eşlenmiş hücreler
Mapped proof|Eşlenmiş netlist ispatı
Mapped reference area (µm²)|Eşlenmiş referans alanı (µm²)
Mapped reference arrival (ns)|Eşlenmiş referans varışı (ns)
Max data arrival|En geç veri varışı
Maximum area (µm²)|En büyük alan (µm²)
Maximum arrival (ns)|En geç varış (ns)
Maximum data arrival comparison|En geç veri varışı karşılaştırması
Maximum power (mW)|En yüksek güç (mW)
Measurement|Ölçüm
Measurement binding|Ölçüm bağı
Measurement scope unavailable.|Ölçüm kapsamı bulunamadı.
Measurement stage|Ölçüm aşaması
Metadata discrepancies|Meta veri uyuşmazlıkları
Metric|Ölçüt
Minimize cell area|Hücre alanını azalt
Minimize data arrival|Veri varış süresini azalt
Minimum hold slack (ns)|En düşük tutma payı (ns)
Minimum setup slack (ns)|En düşük kurulum payı (ns)
Mismatch reproduced|Uyuşmazlık yeniden üretildi
Model / Provider|Model / Sağlayıcı
Model manager|Model yöneticisi
Model operation selection attempt|Modelin işlem seçme denemesi
Model response|Model yanıtı
Model-generated RTL|Modelin ürettiği RTL
Model-selected operation candidate|Modelin seçtiği işlem adayı
Module|Modül
Multi-Model Workflow|Çok Modelli İş Akışı
Multicore Architecture|Çok Çekirdekli Mimari
Native objective decision|Motorun hedef kararı
Native optimization is limited to supported combinational regions. Run Inspect Design to check elaboration and hierarchy.|Optimizasyon desteklenen kombinasyonel bölgelerle sınırlıdır. Elaborasyon ve hiyerarşi için Tasarımı İncele’yi çalıştırın.
Native outcome|Motor sonucu
Native result|Motor sonucu
Next instances|Sonraki örnekler
Not available|Kullanılamıyor
Objective|Hedef
Observed module hierarchy|Gözlenen modül hiyerarşisi
Omit|Atla
Open RTL diff|RTL farkını aç
Open counterexample VCD|Karşı örnek VCD’sini aç
Open evidence|Kanıtı aç
Open instance preview|Örnek önizlemesini aç
Open native evidence|Motor kanıtını aç
Open the recorded structural artifact.|Kayıtlı yapısal kanıtı açın.
Open workflow and calls|İş akışını ve çağrıları aç
Operation|İşlem
Operations|İşlemler
Operator-registered evidence. Scope, stage and native status apply to the original run.|Operatörün kaydettiği kanıt. Kapsam, aşama ve durum özgün koşuya aittir.
Operator-registered receipt|Operatörün kaydettiği makbuz
Operators|Operatörler
Optimization Preview|Optimizasyon Önizlemesi
Optimization Studio|Optimizasyon Stüdyosu
Optimization target|Optimizasyon hedefi
Optimize Instances|Örnekleri Optimize Et
Optimize project|Projeyi optimize et
Orchestration mode|Model yürütme modu
Origin|Kaynak
Original RTL counterexample replay|Özgün RTL karşı örnek tekrarı
Other available demo profiles|Diğer kullanılabilir demo profilleri
Other configured roles|Diğer yapılandırılmış roller
Outcome|Sonuç
Outputs|Çıkışlar
Outside constraints|Kısıtların dışında
Panel width|Panel genişliği
Parameters|Parametreler
Parent|Üst örnek
Pareto front|Pareto cephesi
Plan status|Plan durumu
Policy|Politika
Port|Port
Power (mW)|Güç (mW)
Power estimate (W)|Güç tahmini (W)
Power scope|Güç kapsamı
Power weight|Güç ağırlığı
Preview digest|Önizleme özeti
Preview impact|Etkiyi önizle
Preview limited. Download the complete engine artifact.|Önizleme sınırlıdır. Kanıt dosyasının tamamını indirin.
Previous instances|Önceki örnekler
Prior evaluated candidate|Önceden değerlendirilen aday
Probe profile|Profili sına
Process VRAM released|Sürecin VRAM’i serbest bırakıldı
Profile|Profil
Profile / Job ID|Profil / İş kimliği
Profile default|Profil varsayılanı
Profile digest|Profil özeti
Profile-backed RTL experiments with formal and technology evidence.|Formel ve teknoloji kanıtlarına dayalı profil tabanlı RTL deneyleri.
Profiles advertised|Bildirilen profiller
Project / Revision|Proje / Revizyon
Project Import Wizard|Proje İçe Aktarma Sihirbazı
Project Launcher|Proje Başlatıcı
Project export|Proje dışa aktarımı
Project name|Proje adı
Project profile|Proje profili
Proof|İspat
Proof scope|İspat kapsamı
Proposed replacement|Önerilen değişiklik
Protected instances|Korunan örnekler
Provider|Sağlayıcı
Provider call limit|Sağlayıcı çağrı sınırı
Published experiment evidence|Yayımlanmış deney kanıtı
Queue capacity|Kuyruk kapasitesi
RTL Diff & Waveforms|RTL Farkı ve Dalga Şekilleri
RTL Editor|RTL Editörü
Read host inventory|Sistem envanterini oku
Reading the native engine result…|Motor sonucu okunuyor…
Reading the verified artifact…|Doğrulanmış kanıt okunuyor…
Receipt SHA-256|Makbuz SHA-256
Recent jobs|Son işler
Recent jobs in this engine database|Motor veritabanındaki son işler
Recorded|Kayıt tarihi
Recorded artifacts|Kayıtlı kanıt dosyaları
Recorded call in this run|Bu koşudaki kayıtlı çağrı
Recorded candidate edit|Kayıtlı aday düzenlemesi
Recorded critical path and source associations|Kayıtlı kritik yol ve kaynak ilişkileri
Recorded expression regions|Kayıtlı ifade bölgeleri
Recorded model provenance|Kayıtlı model kökeni
Recorded physical evaluation|Kayıtlı fiziksel değerlendirme
Recorded timing analysis|Kayıtlı zamanlama analizi
Reference|Referans
Reference and candidates|Referans ve adaylar
Reference data arrival|Referans veri varışı
Reference expression|Referans ifade
Reference retained|Referans korundu
Reference vs selected snapshot|Referans ve seçili kaynak kopyası
Refine from Evidence|Kanıta Dayalı İyileştirme
Refresh|Yenile
Refresh engine data|Motor verilerini yenile
Refresh provider inventory|Sağlayıcı envanterini yenile
Region|Bölge
Region ID|Bölge kimliği
Register project|Projeyi kaydet
Registered core hierarchy|Kayıtlı çekirdek hiyerarşisi
Registering…|Kaydediliyor…
Registration|Kayıt
Reimport|Tekrar içe aktarma
Reload instance catalogue|Örnek kataloğunu yenile
Remote RTL sharing|Uzak RTL paylaşımı
Repaired candidate|Onarılan aday
Repairer|Onarıcı
Replay control|Tekrar oynatma kontrolü
Replay negative control|Negatif tekrar kontrolü
Replayed counterexample|Tekrar oynatılan karşı örnek
Replayed mismatch|Tekrar oynatılan uyuşmazlık
Research Lab|Araştırma Laboratuvarı
Research method|Araştırma yöntemi
Resources|Kaynaklar
Restart the local engine from the application menu.|Uygulama menüsünden yerel motoru yeniden başlatın.
Result and fallback|Sonuç ve yedek sağlayıcı
Result width|Sonuç genişliği
Retry original request|Özgün isteği tekrar dene
Review measurement|Ölçümü incele
Review proof|İspatı incele
Reviewer|İnceleyici
Reviewer feedback is advisory. Native formal and measurement results determine eligibility.|İnceleyicinin geri bildirimi tavsiye niteliğindedir. Uygunluğu formel doğrulama ve ölçüm belirler.
Role|Rol
Role / Model|Rol / Model
Role / candidate|Rol / Aday
Run|Koşu
Run Inspect Design to generate structural evidence.|Yapısal kanıt üretmek için Tasarımı İncele’yi çalıştırın.
Run area cap|Koşunun alan üst sınırı
Run configuration|Koşu yapılandırması
Run context|Koşu bağlamı
Run overview|Koşu özeti
Saved project revisions|Kayıtlı proje revizyonları
Scope|Kapsam
Scope validation|Kapsam doğrulaması
Search strategy|Arama stratejisi
Second objective|İkinci hedef
See actual model calls in Workflow|İş akışında gerçek model çağrılarını inceleyin
Select a completed region-based job to inspect its recorded source regions.|Kaydedilen kaynak bölgelerini incelemek için tamamlanmış bir bölge tabanlı iş seçin.
Select a job|İş seçin
Select a job to inspect its result.|Sonucunu incelemek için bir iş seçin.
Select a job with recorded tool evidence. Full environment Doctor is available through the local release CLI.|Araç kanıtı olan bir iş seçin. Tam ortam denetimi yerel sürüm komut satırında bulunur.
Select a module optimization job to inspect its workflow.|İş akışını incelemek için bir modül optimizasyon işi seçin.
Select a recorded optimization job with model calls to inspect its execution evidence.|Yürütme kanıtı için model çağrısı içeren kayıtlı bir optimizasyon işi seçin.
Select a trusted project profile from the connected engine.|Bağlı motordan güvenilen bir proje profili seçin.
Select an artifact for this snapshot.|Bu kaynak kopyası için bir kanıt dosyası seçin.
Select an inspection or evaluation job with recorded source files.|Kaynak dosyaları kayıtlı bir inceleme veya değerlendirme işi seçin.
Selected|Seçilen
Selected candidate|Seçilen aday
Selected job|Seçilen iş
Selected snapshot|Seçilen kaynak kopyası
Selection|Seçim
Selection policy|Seçim politikası
Selects a proven improvement that satisfies the run constraints.|Koşu kısıtlarına uyan doğrulanmış bir iyileştirmeyi seçer.
Setup slack (ns)|Kurulum payı (ns)
Shared|Paylaşımlı
Show inspector|Ayrıntıları göster
Sign-off|Nihai onay
Signal|Sinyal
Signal group|Sinyal grubu
Signed|İşaretli
Single-Core Architecture|Tek Çekirdekli Mimari
Site|Bölge
Slack (ns)|Zamanlama payı (ns)
Snapshot|Kaynak kopyası
Snapshot / Source|Kaynak kopyası / Kaynak
Snapshot SHA-256|Kaynak kopyası SHA-256
Snapshot comparison and trace|Kaynak kopyası karşılaştırması ve iz
Snapshot sources|Kaynak kopyası dosyaları
Snapshots and RTL diffs are read-only. Import edited files to create a separate revision.|Kaynak kopyaları ve RTL farkları salt okunur. Ayrı bir revizyon için düzenlenmiş dosyaları içe aktarın.
Source RTL|Kaynak RTL
Source access|Kaynak erişimi
Source digest|Kaynak özeti
Source file|Kaynak dosyası
Source order (one path per line)|Kaynak sırası (satır başına bir yol)
Source path|Kaynak yolu
Source start|Kaynak başlangıcı
Stage|Aşama
Standard-cell area|Standart hücre alanı
Start|Başlangıç
Start Optimization|Optimizasyonu Başlat
Start a job or select one from recent activity.|Bir iş başlatın veya son işlerden birini seçin.
Start instance optimization|Örnek optimizasyonunu başlat
Start job|İşi başlat
State|Durum
Status|Durum
Stop reason|Duruş nedeni
Structure|Yapı
Structure-aware expression regions|Yapı bilgisine bağlı ifade bölgeleri
Submitted impact|Gönderilen etki
Submitting…|Gönderiliyor…
Target|Hedef
Target file|Hedef dosya
Task order|Görev sırası
The ZIP is corrupted or contains an unsupported member.|ZIP bozuk veya desteklenmeyen bir üye içeriyor.
The engine recorded no model calls for this job.|Motor bu iş için model çağrısı kaydetmedi.
The engine rejected this artifact because its recorded integrity check failed.|Bütünlük denetimi başarısız olduğu için motor bu kanıt dosyasını reddetti.
The engine returned an invalid response.|Motor geçersiz bir yanıt döndürdü.
The engine verifies the recorded digest before serving these artifacts.|Motor kanıt dosyalarını sunmadan önce kayıtlı özetlerini doğrular.
The job did not start or stopped at the configured disk reserve.|Disk rezervi nedeniyle iş başlamadı veya durdu.
The job is still active. Evidence appears when the engine records the result.|İş etkin. Motor sonucu kaydettiğinde kanıtlar görüntülenir.
The local engine has no model-enabled profiles configured.|Yerel motorda model kullanan profil yapılandırılmamış.
The operator has not registered historical instance evidence.|Operatör tarihsel örnek kanıtı kaydetmemiş.
The original request has already been retried or is ineligible for retry.|Özgün istek daha önce tekrarlandı veya tekrara uygun değil.
The profile changed on disk. Restart the service with the intended profile.|Profil diskte değişti. Hizmeti istenen profille yeniden başlatın.
The project exceeds the supported file count or size.|Proje desteklenen dosya sayısı veya boyut sınırını aşıyor.
The published experiment receipt is unavailable.|Yayımlanmış deney kaydına ulaşılamıyor.
The queue is full. Wait for an active job to finish.|Kuyruk dolu. Etkin bir işin bitmesini bekleyin.
The region catalog could not be read.|Bölge kataloğu okunamadı.
The result could not be matched to the selected job.|Sonuç seçilen işle eşleştirilemedi.
The sealed impact preview is stale. Refresh the catalogue and preview the scope again.|Mühürlü etki önizlemesi güncel değil. Kataloğu yenileyin ve kapsamı tekrar önizleyin.
The selected edits extend beyond the chosen design scope.|Seçilen düzenlemeler tasarım kapsamını aşıyor.
The selected job is unavailable in this engine database.|Seçilen iş bu motorun veritabanında bulunamadı.
The source differs from the sealed catalogue. Ask the operator to reload the profile.|Kaynak mühürlü katalogdan farklı. Operatörün profili yeniden yüklemesi gerekiyor.
The token is held in this tab’s memory.|Anahtar bu sekmenin belleğinde tutulur.
The trace declares no timescale. The axis uses raw VCD ticks.|İzde zaman ölçeği yok. Eksen VCD’nin ham adımlarını gösterir.
The two strategies start from the pinned reference. The replay control begins with the declared failing RTL file.|İki strateji de sabitlenmiş referanstan başlar. Tekrar kontrolü tanımlanan hatalı RTL dosyasıyla başlar.
The upload exceeds the HTTP body limit.|Yükleme HTTP gövde sınırını aşıyor.
A declared include file is missing from the upload.|Yüklemede tanımlı bir include dosyası eksik.
The worker restarted before the job finished.|İş tamamlanmadan işleyici yeniden başladı.
This RTL uses a directive outside the local import profile.|RTL, yerel içe aktarma profili dışında bir direktif kullanıyor.
This RTL uses a system function outside the local import profile.|RTL, yerel içe aktarma profili dışında bir sistem işlevi kullanıyor.
This RTL uses text or syntax outside the local import profile.|RTL, yerel içe aktarma profili dışında metin veya sözdizimi kullanıyor.
This artifact is unavailable for the selected run.|Bu kanıt dosyası seçilen koşu için kullanılamıyor.
This job evaluated existing RTL files.|Bu iş mevcut RTL dosyalarını değerlendirdi.
This profile requires explicit permission to share RTL with its remote providers.|Bu profil uzak sağlayıcılarla RTL paylaşımı için açık izin gerektirir.
This result schema is unsupported by the workbench.|Bu sonuç şeması çalışma alanında desteklenmiyor.
This saved revision no longer matches its sealed source.|Kayıtlı revizyon mühürlü kaynağıyla artık eşleşmiyor.
This view uses an operator-registered historical catalogue.|Bu görünüm operatörün kaydettiği tarihsel kataloğu kullanır.
This workspace displays recorded experiments. Research execution is unavailable until a method is selected.|Bu alan kayıtlı deneyleri gösterir. Bir yöntem seçilene kadar araştırma yürütülemez.
Timing metric|Zamanlama ölçütü
Tool|Araç
Tool receipts|Araç kayıtları
Top|Üst modül
Top / Target|Üst modül / Hedef
Top module|Üst modül
Top parameters (JSON)|Üst modül parametreleri (JSON)
Total VRAM (MiB)|Toplam VRAM (MiB)
Trace cursor|İz imleci
Track jobs and retrieve the recorded engine result.|İşleri takip edin ve kayıtlı motor sonucunu açın.
Transformation|Dönüşüm
Transformation family|Dönüşüm ailesi
Transformation-guided AI|Dönüşüm güdümlü yapay zekâ
Transformation-guided AI attempt|Dönüşüm güdümlü yapay zekâ denemesi
Transformation-guided AI candidate|Dönüşüm güdümlü yapay zekâ adayı
Trial outcome|Deneme sonucu
Trusted project profiles|Güvenilen proje profilleri
Typed transformation catalog|Tür denetimli dönüşüm kataloğu
Unified RTL diff|Birleşik RTL farkı
Unique proposal or abstain|Benzersiz öneri veya çekilme
Unit|Birim
Use a relative source path without parent traversal.|Üst dizine çıkmayan göreli bir kaynak yolu kullanın.
Use loose Verilog/SystemVerilog files or a ZIP to preserve subdirectories. The engine seals each source and the compile configuration as a revision.|Verilog/SystemVerilog dosyalarını doğrudan seçin veya alt dizinleri korumak için ZIP kullanın. Motor kaynakları ve derleme ayarlarını bir revizyon olarak mühürler.
Use the RV32IMFC decoder profile to inspect the module, optimize the input candidates and examine the corresponding proof and measurement.|RV32IMFC kod çözücü profiliyle modülü inceleyin, adayları optimize edin ve ispat ile ölçümlerini karşılaştırın.
Uses measured candidate context or a replay-confirmed counterexample when available.|Varsa ölçülen aday bağlamını veya tekrar oynatmayla doğrulanmış karşı örneği kullanır.
Value|Değer
Values|Değerler
Verification obligations|Doğrulama yükümlülükleri
Verification scope|Doğrulama kapsamı
Verified project archive. Download to reimport its source manifest.|Doğrulanmış proje arşivi. Kaynak manifestini yeniden içe aktarmak için indirin.
Verified, outside objective selection|Doğrulandı, hedef seçiminin dışında
Version|Sürüm
View evidence|Kanıtı görüntüle
View native JSON|Motor JSON’unu görüntüle
View receipt metrics and acceptance records|Makbuz ölçümlerini ve kabul kayıtlarını görüntüle
View workflow|İş akışını görüntüle
Width|Genişlik
Within constraints|Kısıtlara uygun
Workflow execution|İş akışı yürütme
Worst hold slack|En kötü tutma payı
Worst setup slack|En kötü kurulum payı
Zoom in|Yakınlaştır
Zoom out|Uzaklaştır
Area|Alan
Performance|Performans
Power|Güç
Balanced|Dengeli
Custom|Özel
Pareto|Pareto
Reference measurement|Referans ölçümü
Measure reference|Referansı ölç
Measure reference again|Referansı tekrar ölç
Reading reference evidence…|Referans kanıtı okunuyor…
Reference measurement is active.|Referans ölçümü çalışıyor.
Measure the current source before applying constraints. This uses the same mapping, STA and proof chain and does not start optimization.|Kısıt uygulamadan önce mevcut kaynağı ölçün. Bu işlem aynı eşleme, STA ve ispat zincirini kullanır.
No verified reference measurement is available for this source and configuration.|Bu kaynak ve yapılandırma için doğrulanmış referans ölçümü bulunmuyor.
Verified reference measurement|Doğrulanmış referans ölçümü
Open reference evidence|Referans kanıtını aç
Clock period (ns)|Saat periyodu (ns)
Clock model|Saat modeli
Virtual clock|Sanal saat
Technology corner|Teknoloji köşesi
Technology library|Teknoloji kütüphanesi
Source files|Kaynak dosyaları
I/O ports|Giriş/çıkış portları
Measurement date|Ölçüm tarihi
Mapped, pre-route|Eşlenmiş, yönlendirme öncesi
Power not measured|Güç ölçülmedi
Profile RTL overrides|Profilde ayarlanan RTL parametreleri
Profile optimization defaults|Profilin varsayılan optimizasyon ayarları
No explicit RTL parameter overrides|Açık RTL parametre değişikliği yok
Default timing ceiling (ns)|Varsayılan zamanlama üst sınırı (ns)
Default setup floor (ns)|Varsayılan kurulum payı alt sınırı (ns)
Default hold floor (ns)|Varsayılan tutma payı alt sınırı (ns)
Reference-only EDA|Yalnız referans EDA
Reference defaults|Referans varsayılanları
Starting-point suggestions|Başlangıç ayarı önerileri
Rules based on the measured reference and fixed profile limits. Check the draft before starting optimization.|Öneriler ölçülen referansa ve sabit profil sınırlarına dayanır. Optimizasyonu başlatmadan önce taslağı inceleyin.
Use Area starting point|Alan başlangıç ayarını kullan
Use Performance starting point|Performans başlangıç ayarını kullan
Local AI advice|Yerel yapay zekâ önerisi
Ask local AI|Yerel yapay zekâya sor
Apply AI suggestion|Yapay zekâ önerisini uygula
Use one of the measured starting points above.|Yukarıdaki ölçüme dayalı başlangıç ayarlarından birini kullanın.
This profile has no local analysis route. The measured suggestions above are available without a model.|Bu profilde yerel analiz rotası bulunmuyor. Yukarıdaki ölçüme dayalı öneriler model gerektirmez.
Model advice is advisory. Only the engine can verify improvement.|Model önerisi tavsiye niteliğindedir. İyileşmeyi motor doğrular.
Reference is unavailable. Reload the project profile.|Referans kullanılamıyor. Proje profilini yeniden yükleyin.
No result was recorded for this job.|Bu iş için bir sonuç kaydedilmedi.
No profiles available.|Kullanılabilir profil yok.
No records in the selected run.|Seçili koşuda kayıt yok.
48 files maximum, 256 KiB per source, 2 MiB expanded total.|En fazla 48 dosya, kaynak başına 256 KiB, açılmış toplam 2 MiB.
AI activity|Yapay zekâ etkinliği
CPU threads|CPU iş parçacığı sayısı
CV32E40P module walkthrough|CV32E40P modül kılavuzu
GPU device observation|GPU aygıt gözlemi
No RTL diff or replay-backed waveform was recorded for this snapshot.|Bu kaynak kopyası için RTL farkı veya tekrar oynatmaya dayalı dalga şekli kaydedilmedi.
No job selected.|İş seçilmedi.
No matching instances.|Eşleşen örnek yok.
No user RTL projects have been registered.|Kullanıcı RTL projesi kaydedilmedi.
No verified operation is registered.|Doğrulanmış işlem kaydedilmedi.
RAM available (MiB)|Kullanılabilir RAM (MiB)
RTL / mapped proof|RTL / eşlenmiş netlist ispatı
RTL files or ZIP|RTL dosyaları veya ZIP
RTL proof|RTL ispatı
RTL reference vs candidate|RTL referansı ve adayı
RTL semantics|RTL semantiği
RTL vs mapped netlist|RTL ve eşlenmiş netlist
Local desktop models|Yerel masaüstü modelleri
Load desktop models|Masaüstü modellerini yükle
Setting ID|Ayar kimliği
Model identity|Model kimliği
Managed llama.cpp|Yönetilen llama.cpp
Loopback chat completions|Yerel sohbet tamamlama
Context tokens|Bağlam token sayısı
GGUF path under .tools|.tools altındaki GGUF yolu
Device|Aygıt
CPU threads|CPU iş parçacığı
RAM limit (bytes)|RAM sınırı (bayt)
VRAM limit (bytes)|VRAM sınırı (bayt)
GPU layers|GPU katman sayısı
Loopback port|Yerel port
Save model|Modeli kaydet
Workflow ID|İş akışı kimliği
Unassigned|Atanmamış
GPU failure CPU fallback|GPU hatasında CPU'ya geç
Call timeout (s)|Çağrı süre sınırı (sn)
Allow native fallback|Motorun yerel dönüşümlerine geçişe izin ver
Save workflow|İş akışını kaydet
Check availability|Kullanılabilirliği denetle
Test inference|Gerçek çıkarımı dene
Registers installed runtimes and GGUF files. No download is started.|Kurulu çalışma zamanlarını ve GGUF dosyalarını kaydeder. İndirme başlatılmaz.
Saved workflows|Kayıtlı iş akışları
Outside providers remain operator-configured. These settings use only local models.|Uzak sağlayıcıları operatör yapılandırır. Buradaki ayarlar yerel modelleri kullanır.
Desktop workflow|Masaüstü iş akışı
Profile default|Profil varsayılanı
Inspect only|Yalnız inceleme
Discover source files and tops|Kaynakları ve üst modülleri keşfet
Detected top candidates|Bulunan üst modül adayları
Automatically order package dependencies|Paket bağımlılıklarına göre otomatik sırala
Import size limit|İçe aktarma boyut sınırı
Reference upper bound|Referanstan türetilen üst sınır
Profile upper bound|Profil üst sınırı
Unchanged timing floor|Profil zamanlama alt sınırı
Request budget within profile limits|Profil sınırları içindeki iş bütçesi
User objective and timing/area trade-off|Kullanıcı hedefi ve alan-zamanlama dengesi
Model choice|Modelin seçimi
Measured fallback|Ölçüme dayalı varsayılan
Suggested value|Önerilen değer
Basis|Dayanak
Apply all suggestions|Tüm önerileri uygula
The reference has a timing violation. Its proof and timing constraints remain in force.|Referansta zamanlama ihlali var. İspat ve zamanlama kısıtları geçerliliğini koruyor.
Input token budget|Girdi token bütçesi
Output token budget|Çıktı token bütçesi
Total model time (s)|Toplam model süresi (sn)
Power requires an activity-based measurement.|Güç hedefi için aktivite tabanlı ölçüm gerekir.
Clock frequency (MHz)|Saat frekansı (MHz)
License files|Lisans dosyaları
Native cell and pin summary|Hücre ve pin özeti
Clock domains across modules|Modüller arası saat alanları
Critical timing paths|Kritik zamanlama yolları
Register bits|Yazmaç bitleri
Latch bits|Latch bitleri
Memories|Bellekler
Operators|Operatörler
Clock and reset pins|Saat ve sıfırlama pinleri
Maximum loads / drivers|En yüksek yük / sürücü sayısı
Help|Yardım
Help and user guide|Yardım ve kullanım rehberi
Close help|Yardımı kapat
First time here|İlk kez kullanıyorum
Run your first experiment|İlk deneyimi yapmak istiyorum
Use a local AI model|Yapay zekâyı nasıl kullanırım?
Import a processor|İşlemci nasıl yüklenir?
Choose optimization goals|Optimizasyon hedefleri ne anlama geliyor?
Read your results|Sonuçları nasıl yorumlarım?
Recover from an error|Bir hata aldım
Status meanings|Durumlar ne anlama geliyor?
What it means|Anlamı
Technical terms|Teknik terimler
Term|Terim
Formal equivalence|Formel eşdeğerlik
Synthesis|Sentez
Counterexample|Karşı örnek
Welcome to RTL AI Engine|RTL AI Engine'e hoş geldiniz
Open beginner guide|Başlangıç rehberini aç
Dismiss introduction|Tanıtımı kapat
Prepare the ALU area experiment|ALU alan deneyini hazırla
Prepare the faulty ALU check|Hatalı ALU kontrolünü hazırla
Start with the 4-bit ALU|4 bitlik ALU ile başlayın
The ALU performs small calculations. The area experiment compares prepared circuits. The faulty-candidate check shows an input where the outputs differ.|ALU küçük hesaplamalar yapar. Alan deneyi hazır devreleri karşılaştırır. Hatalı aday kontrolü, çıkışların hangi girişte ayrıldığını gösterir.
RTL is the source description of a circuit. Start with a prepared block and compare the original circuit with a proposed change.|RTL, bir devrenin kaynak tarifidir. Hazır bir blok seçip özgün devreyi bir değişiklik önerisiyle karşılaştırın.
The 4-bit ALU is a small calculation block. Prepare an area experiment, review the settings and start it. Open Area & Timing to compare the two circuits.|4 bitlik ALU küçük bir hesaplama bloğudur. Alan deneyini hazırlayın, ayarları inceleyin ve başlatın. İki devreyi karşılaştırmak için Alan ve Zamanlama ekranını açın.
Load the installed models, check availability, then run a real inference test. Save a workflow with at least a generator. Select that workflow in the Optimization Studio.|Kurulu modelleri yükleyin, kullanılabilirliği denetleyin ve gerçek çıkarımı deneyin. En az bir Üretici atayıp iş akışını kaydedin. Optimizasyon Stüdyosu'nda bu iş akışını seçin.
Choose a ZIP with Verilog or SystemVerilog. Discover the modules, choose the top and enable Inspect only for a processor. Run Inspect Design to create the hierarchy.|Verilog veya SystemVerilog içeren ZIP'i seçin. Modülleri keşfedin, üst modülü seçin ve işlemci için Yalnız inceleme'yi açın. Hiyerarşiyi oluşturmak için Tasarımı İncele'yi çalıştırın.
Measure the reference before setting limits. Choose the value to improve and any limits the new circuit must satisfy. Applying a suggestion fills the form.|Sınırları belirlemeden önce referansı ölçün. İyileştirilecek değeri ve yeni devrenin uyması gereken sınırları seçin. Öneriyi uygulamak formu doldurur.
Open Formal Verification for behavior and Area & Timing for measurements. A passed proof allows comparison. A smaller area or earlier data arrival can still involve a trade-off.|Davranış için Formel Doğrulama'yı, ölçümler için Alan ve Zamanlama'yı açın. Başarılı ispat karşılaştırmaya izin verir. Alan küçülürken verinin varışı gecikebilir.
Open the job for its exact result. Check Environment for missing tools and free disk. A stopped proof has no equivalence verdict. On an idle desktop, Restart engine reconnects the local service.|Kesin sonucu iş kaydından okuyun. Eksik araç ve disk alanı için Ortam'ı açın. Yarıda kalan ispat eşdeğerlik kararı vermez. Uygulama boşta iken Motoru yeniden başlat düğmesi yerel bağlantıyı yeniler.
The model is configured and has yet to be loaded.|Model yapılandırıldı ve henüz belleğe yüklenmedi.
The model completed its call without making a proposal.|Model çağrıyı tamamladı ve öneri sunmaktan çekildi.
The model output did not fit the required response format.|Model çıktısı beklenen yanıt biçimine uymadı.
The indicated check passed within its stated scope.|İlgili kontrol, belirtilen kapsamda geçti.
No accepted candidate improved the selected goal. The reference was kept.|Kabul edilen adaylardan hiçbiri seçilen hedefi iyileştirmedi. Referans korundu.
Read the failed check. For an equivalence failure, open the counterexample to see which inputs produce different outputs.|Hangi kontrolün başarısız olduğunu okuyun. Eşdeğerlik hatasında karşı örnek, farklı çıkış üreten girişleri gösterir.
The tool did not decide whether the two circuits agree.|Araç, iki devrenin aynı davranıp davranmadığına karar veremedi.
The operation stopped at its time limit.|İşlem süre sınırına ulaştı.
The measurement required to evaluate that objective is unavailable.|Bu hedefi değerlendirmek için gereken ölçüm mevcut değil.
A tool, setup or input error prevented completion.|Araç, kurulum veya girdi hatası işlemin tamamlanmasını engelledi.
The original circuit used for the comparison.|Karşılaştırmanın başlangıcındaki özgün devre.
A proposed change to the circuit.|Devre için önerilen değişiklik.
Turning the circuit description into a network of logic cells.|Devre tarifini birbirine bağlı mantık hücrelerine dönüştürme.
The sum of the mapped cell areas in the chosen library.|Seçilen kütüphanede kullanılan mantık hücrelerinin toplam alanı.
The measured arrival time of the signal under the configured timing conditions.|Ayarlanmış zamanlama koşullarında sinyalin hedefe ulaştığı süre.
A mathematical check that the two circuit descriptions behave the same within the proof scope.|İki devre tarifinin tanımlı kapsamda aynı davrandığını matematiksel olarak kontrol etme.
Inputs that reveal a difference between the original and changed circuit.|Özgün ve değiştirilen devre arasındaki farkı gösteren girişler.
Power, performance and area. Check which quantities were actually measured.|Güç, performans ve alan. Sonuçta hangilerinin gerçekten ölçüldüğünü kontrol edin.
A saved assignment of local models to tasks. Leave the profile default for the prepared ALU experiment.|Yerel modellerin görevlere kaydedilmiş dağılımı. Hazır ALU deneyi için profil varsayılanını kullanın.
Choose what to improve. Area minimizes mapped cell area. Performance can target earlier data arrival.|İyileştirilecek değeri seçin. Alan modu hücre alanını azaltır. Performans modu verinin daha erken varmasını hedefleyebilir.
Choose which timing quantity to compare. Earlier arrival and larger setup or hold margins are different goals.|Karşılaştırılacak zamanlama ölçüsünü seçin. Erken varış ile daha yüksek kurulum veya tutma payı farklı hedeflerdir.
The largest allowed mapped cell area, in square micrometres.|Kabul edilen en büyük toplam hücre alanı, mikrometrekare cinsinden.
The latest allowed signal arrival, in nanoseconds, under the same timing conditions.|Aynı zamanlama koşullarında kabul edilen en geç sinyal varışı, nanosaniye cinsinden.
The minimum time margin before the receiving clock edge. A negative value indicates a setup violation.|Alıcı saat kenarından önce kalması gereken zaman payı. Eksi değer kurulum ihlalini gösterir.
The minimum time margin after the receiving clock edge. A negative value indicates a hold violation.|Alıcı saat kenarından sonra kalması gereken zaman payı. Eksi değer tutma ihlalini gösterir.
A power limit requires a comparable activity-based power measurement.|Güç sınırı için sinyal etkinliğine dayalı karşılaştırılabilir bir ölçüm gerekir.
The maximum number of alternatives the engine may try.|Motorun deneyebileceği en fazla alternatif sayısı.
The number of alternatives that may consume a real verification and measurement run.|Gerçek doğrulama ve ölçüm için değerlendirilebilecek en fazla alternatif sayısı.
Try a prepared circuit first. Help is always available in the top bar.|Önce hazır bir devre deneyin. Yardıma üst çubuktan her zaman ulaşabilirsiniz.
`.trim().split("\n").map(line => line.split("|")));
