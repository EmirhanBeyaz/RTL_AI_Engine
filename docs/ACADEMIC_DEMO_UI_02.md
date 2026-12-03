# UI-02 — Canlı model entegrasyonu

3 Aralık 2026. Akademik demo, ALU modülünde canlı LOCAL aday üretimi, özgün RTL replay'inden beslenen onarım ve ikinci modelle danışman incelemesi için mevcut optimizasyon motorunu kullanır.

## Çalıştırma ve tekrar

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models --output artifacts/ui_validation/local-demo
```

Mevcut `RTL_ENGINE_API_TOKEN` servis ortamında tanımlı olmalıdır. `http://127.0.0.1:8765/workbench/` adresinde anahtarla bağlanıp `alu4_local_models` veya `alu4_replay_repair` profilini seçin. Her açılış için yeni bir çıktı dizini kullanın. Başlatıcı, mevcut GGUF ve llama.cpp kilitlerini doğrular, iki loopback sürecini CPU kipinde açar ve işçi kapandığında süreçleri sonlandırır. Dizin sürüm ve SHA kayıtları, model servis logları, profiller, SQLite deney dizini ve gerçek EDA artefaktlarını içerir. İnternet bağlantısı ve çalışma zamanında Node bağımlılığı gerekmez.

```bash
node frontend/tests/workbench.test.js
node frontend/tests/browser-models.mjs artifacts/ui_validation/browser-models
node frontend/tests/browser-check.mjs artifacts/ui_validation/browser-file-regression
bash scripts/run_checks.sh
```

İki tarayıcı komutu kurulu Playwright 1.57.0 ve Chromium headless kullanır. Playwright farklı bir konumdaysa `RTL_PLAYWRIGHT_MODULE` ve gerekirse `PLAYWRIGHT_BROWSERS_PATH` verilir. Model kabulü iki pinned modeli ve üç ek kontrol profilini ayrı çıktı dizininde çalıştırır. Hata kontrolü loopback'te dinleyicisi bulunmayan bir porta gider. Timeout kontrolü çalışan yerel model için düşük aday süresi kullanır. Uzak izin kontrolü karışık LOCAL/SERVER rota tanımlayıp izin olmadan istek gönderir. Modellerin örneklemesi koşudan koşuya farklı RTL üretebilir. Kabul, çıktı metni yerine kaydedilen kanıtları denetler.

## API, model ve kanıt bağları

- `GET /v1/profiles` salt okunur aday kaynağı, strateji ve rol dağılımını sunar. Model rolü, sağlayıcı, konum, deployment SHA-256 ve izinli loopback portu gösterilir. Uzak profil için yalnız operatörce ayarlanmış HTTPS bağlantısı bilgisi görünür. Kimlik ve endpoint ayarları sunucuda kalır. `POST /v1/jobs` mevcut profil, işlem ve açık uzak paylaşım izni alanlarını kullanır.
- `replay_control` yalnız operatörün profil dosyasında seçilir. Kontrol, manifestte `expected_equivalence=FAIL` olarak tanımlı ve SHA bağıyla sabitlenen dosya adayıdır. Tüm model rotaları LOCAL olmalı ve Repairer açıkça atanmalıdır. İşlem mevcut motorun gerçek EQY FAIL ve özgün RTL replay PASS koşulundan sonra model onarımına geçer. Negatif kontrolün beklenen sonucu bir eşdeğerlik kanıtı yerine geçmez.
- Dosya profilleri `Independent Proposals` kullanır. Model profilleri `Refine from Evidence` kullanır. Uygun durumda önceki ölçüm veya replay tanığı model girdisine bağlanır. `Constrained Minimum` proof, teknoloji ölçümü, kısıtlar ve hedefte kesin iyileşme arar. Aday üretimi, formel verdict, ölçüm kabulü ve referans/aday seçimi ayrı sonuçlardır.
- AI Activity, native attempt kaydını aynı isimli trial ve kaynak snapshot SHA'sıyla ilişkilendirir. Replay bağlantısı hem önceki adayın SHA'sını hem FAIL/replay PASS durumunu gerektirir. Sonuç bölümünde gerçek bağlanmış alan ve varış süresi gösterilir. Reviewer danışman görüşü, ilgili aday ve deployment ile görünür. Model çağrısı yoksa süre veya token sayısı gösterilmez. Ekranlar sonuç işlendiğinde kanıtı okur. Aktif iş boyunca API'nin kuyruk durumu ve geçen süre gösterilir.

## 22 rotanın durumu

| Rota | Durum | İşlev |
|---|---|---|
| `launcher` | Çalışıyor | Sunucudan gelen güvenilir profil listesi ve iş seçimi. |
| `studio` | Çalışıyor | Dosyadan veya canlı modelle iş başlatma, aday kökeni ve AI Activity. |
| `jobs` | Çalışıyor | İş geçmişi, kuyruk hayat döngüsü ve iptal. |
| `demo` | Çalışıyor | CV32E40P decoder gösterimi ve deney bağlantıları. |
| `hardware` | Çalışıyor | Hash bağlı HKL yapısı ve portlar. |
| `analysis` | Çalışıyor | Kaydedilmiş yapısal analiz ve hedef planı. |
| `candidates` | Çalışıyor | Dosya/model kökeni, aday durumları, proof ve ölçüm. |
| `formal` | Çalışıyor | EQY, mapped proof, bağ ve özgün replay sonuçları. |
| `metrics` | Çalışıyor | Referans ve adayın aynı bağlamdaki standard-cell alanı ve post-synthesis STA ölçümü. |
| `diff` | Çalışıyor | Gerçek RTL farkı ve replay VCD. |
| `evidence` | Çalışıyor | SHA ve boyutu denetlenen native JSON ve loglar. |
| `history` | Salt okunur | Mevcut servis veritabanındaki son işler. |
| `models` | Salt okunur | İzinli profil, deployment, rol ve seçili koşunun kayıtlı çağrı durumu. |
| `environment` | Salt okunur | Engine bağlantısı, profil sayısı ve seçili koşunun EDA kanıtı. |
| `workflow` | Salt okunur | Kayıtlı Generator, Repairer ve Reviewer yürütmesi, aday ilişkilendirme, süre, token, replay ve politika sonucu. |
| `editor` | Planlı | Ayrı aday kopyasında düzenleme bekliyor. |
| `import` | Planlı | Tarayıcıdan kullanıcı projesi içe aktarma bekliyor. |
| `preview` | Planlı | Tahmin doğrulaması ve yöntem seçimi açık. |
| `algorithms` | Planlı | Özgün araştırma algoritması seçimi açık. |
| `research` | Planlı | Deney tasarımı ve istatistiksel karşılaştırma arayüzü bekliyor. |
| `single-core` | Planlı | Tam çekirdek doğrulama yükümlülükleri açık. |
| `multicore` | Planlı | Küme topolojisi, arbitraj ve iş yükü deneyleri açık. |

## Gerçek kabul sonuçları

Chromium headless 143.0.7499.4 ve Playwright 1.57.0 kullanıldı. CPU üzerinde llama.cpp b12753 ile Qwen2.5-Coder-1.5B-Instruct (Generator, Repairer) ve Qwen2.5-Coder-0.5B-Instruct (Reviewer) iki ayrı loopback deployment olarak çalıştı. Ölçüm Nangate45 typical 1,1 V/25 °C, Yosys 0.70+219/ABC 1.01 ve OpenSTA 3.1.0 ile yapıldı. RTL için EQY v0.70-1, mapped proof için SBY v0.70-9 ve Bitwuzla 0.9.1 kullanıldı. Alan standard-cell toplamıdır. Zamanlama parazitik içermeyen sentez sonrası ölçümdür. [Model ve araç varlıklarının hash'leri ve artefakt kanıtları](../artifacts/ui_validation/20261203-ui02-verified/evidence-audit.json).

| Deney | Gerçek sonuç |
|---|---|
| A – LOCAL üretim | 1,5B modelinden iki ayrı aday native proof ve ölçümden geçti. Üçüncü çıktı aynı RTL karmasına sahip olduğu için `DUPLICATE` olarak kaydedildi. İlk üretim 10,715 s, 597 giriş/236 çıktı token. |
| B – Formel doğrulama | Her iki canlı adayda EQY PASS, RTL → mapped netlist PASS ve artefakt bağı PASS. |
| C – Replay ile onarım | `shift_bug` dosya kontrolü EQY FAIL ve özgün RTL replay PASS. `a=5, b=4, op=5` ile referans `y=5`, kontrol `y=4` verdi. Bağlı replay 1,5B Repairer girdisine eklendi. Onarım 12,168 s, 932 giriş/216 çıktı token. Onarılan RTL'de EQY PASS, mapped proof PASS, artefakt bağı PASS. |
| D – İki model | 0,5B Reviewer, 1,5B modelinin ürettiği ve onardığı adayları inceledi. Hatalı dosyada da `NO_CONCERNS` bildirdi. Aynı kayıtta EQY FAIL ve replay PASS kaldı. |
| E – Ölçüm ve seçim | Üretilen ve onarılan adayların ölçümleri referansla eşleşti. **79 mapped hücre, 86,450 µm², 0,615191 ns**. İki canlı işte `NO_IMPROVEMENT` ve `best=reference`. |
| F – Hata, zaman aşımı ve iptal | Kapalı loopback portunda `PROVIDER_ERROR / LOCAL_ENDPOINT_UNAVAILABLE`. Çalışan modelde 0,15 s aday bütçesi `TIMEOUT` verdi. Kullanıcının aktif model çağrısındaki iptali hem iş hem çağrı için `CANCELLED` kaydetti. İlk iki iş referansı korudu ve çağrı hatası native iş özetinde ayrı kaldı. |
| G – Paylaşım izni | İzin kutusu boşken arayüz başlatmayı engelledi. Aynı profil doğrudan HTTP üzerinden izin olmadan `400 REMOTE_SOURCE_PERMISSION_REQUIRED` döndürdü ve yeni iş oluşmadı. |

İlk uçtan uca koşu iki yerel modelle gerçek eşdeğer aday üretti. Model Manager'da iş kimliği hem panelde hem inspector'da bulunduğu için tarayıcı testinin tekil seçicisi durdu. Seçici ana panele sınırlandı ve iki ayrı tam kabul koşusu geçti. Son koşuda tarayıcı konsol hatası ve harici tarayıcı isteği sıfır. Kanıt denetimi, API'nin sunduğu 58 dosyanın SHA ve boyutunu ve 11 ekran görüntüsünün SHA'sını doğruladı. [Son tarayıcı özeti](../artifacts/ui_validation/20261203-ui02-verified/browser-summary.json), [ilk tam kabul](../artifacts/ui_validation/20261203-ui02-final/browser-summary.json).

- [Optimization Studio](../artifacts/ui_validation/20261203-ui02-verified/studio-local.png) · [Model Manager](../artifacts/ui_validation/20261203-ui02-verified/model-manager.png) · [Model deployment ve roller](../artifacts/ui_validation/20261203-ui02-verified/recorded-models.png).
- [Workflow](../artifacts/ui_validation/20261203-ui02-verified/workflow-repair.png) · [Onarım ve Reviewer çağrıları](../artifacts/ui_validation/20261203-ui02-verified/activity-repair.png) · [Replay ekranı](../artifacts/ui_validation/20261203-ui02-verified/formal-replay.png) · [Ölçüm ekranı](../artifacts/ui_validation/20261203-ui02-verified/repaired-metrics.png).
- [Model servis hatası](../artifacts/ui_validation/20261203-ui02-verified/acceptance_model_error.png) · [Çağrı zaman aşımı](../artifacts/ui_validation/20261203-ui02-verified/acceptance_model_timeout.png) · [Aktif çağrı iptali](../artifacts/ui_validation/20261203-ui02-verified/cancelled-model.png) · [Uzak izin kontrolü](../artifacts/ui_validation/20261203-ui02-verified/remote-consent.png).
- [Gerçek EQY FAIL](../artifacts/ui_validation/20261203-ui02-verified/engine/state/jobs/e922f16afd2b4f11bfa9f0bf918bcc66/runs/20261203T122545Z_4f9e6cea8293452c823d340fb86248a3/trials/candidate_0001/equivalence.log) · [Onarım EQY PASS](../artifacts/ui_validation/20261203-ui02-verified/engine/state/jobs/e922f16afd2b4f11bfa9f0bf918bcc66/runs/20261203T122545Z_4f9e6cea8293452c823d340fb86248a3/trials/candidate_0002/equivalence.log) · [Onarım STA](../artifacts/ui_validation/20261203-ui02-verified/engine/state/jobs/e922f16afd2b4f11bfa9f0bf918bcc66/runs/20261203T122545Z_4f9e6cea8293452c823d340fb86248a3/trials/candidate_0002/technology/sta.log).

Dosya tabanlı tarayıcı regresyonunda 22 rota ve üç masaüstü boyutu geçti. Gerçek CV32E40P RV32IMFC decoder adayı EQY ve mapped proof PASS ile seçildi. Aday 253,232 µm² ve 0,669309 ns ile `IMPROVED` verdi. Decoder negatif kontrolü replay PASS ile doğrulandı. Bu CV32E40P koşusunda adaylar mevcut RTL dosyalarından geldi. [CV32E40P tarayıcı regresyonu](../artifacts/ui_validation/20261203-ui02-file-verified/browser-summary.json).

Tam `bash scripts/run_checks.sh` koşusu çıkış kodu 0 ve `PASS_WITH_WARNINGS` verdi. 739 Python testi geçti. Hata, başarısızlık ve atlama sıfır. 14 JavaScript testi geçti. Önceki kabul koşusuyla yedi teknoloji çifti eşleşti. 14 mapped/binding PASS, yedi negatif kaynak replay'i ve 341 upstream kaynak dosyası denetlendi. CG-C PARTIAL kaldı. Tarihsel denetimde 8.150 girdiden 8.144'ü aynı ve daha önce kaydedilmiş altı metadata uyuşmazlığı `ERROR` olarak açık. Bağımsız denetim bu nedenle kod 2 döndürdü. [Tam koşu](../artifacts/validation/20261203T121712Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261203T121712Z_2/pytest.xml) · [Karşılaştırma ve tarihsel denetim](../artifacts/validation/20261203T121712Z_2/ui02_regression_audit.json).

## Sıradaki mühendislik işi

UI-03 için canlı model akışını sabit parametreli gerçek CV32E40P decoder modülü üzerinde yeniden üretilebilir biçimde doğrulamak ve bu çalışmayı Academic Demo içinden ALU onarım kanıtıyla birlikte erişilebilir kılmak. Uzak SERVER/CLOUD çalıştırma, RTX 3050 Ti üzerinde GPU kabulü ve tarayıcıda model yapılandırması ayrı kapsamlar olarak açıktır.
