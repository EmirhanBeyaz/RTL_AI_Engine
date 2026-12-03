# EC-03 — CV32E40P decoder üzerinde canlı RTL optimizasyonu

3 Aralık 2026. Sabit `cv32e40p_v1.8.3` (360d272898d81806be3377193870dbf83a3ea79f) compressed decoder, RV32IMFC, `FPU=1`, `ZFINX=0`. Nangate45 typical 1,1 V/25 °C, kombinasyonel 10 ns SDC, Yosys/ABC ve OpenSTA. Bütün binary girdiler için sabit parametreli modül kapsamı. Amaç veri varış süresini azaltmak. Alan üst sınırı 255 µm², varış üst sınırı 5 ns ve setup/hold slack alt sınırları 0 ns.

| Ayrı mühendislik karşılaştırması | Alan (µm²) | Varış (ns) |
|---|---:|---:|
| Kilitli referans | 249,774 | 0,719303 |
| Hazır `boolean_control` | 253,232 | 0,669309 |

Hazır dosya ile varış farkı −0,049994 ns (%6,95). Alan farkı +3,458 µm². Hazır optimizasyon adayının dosyası ve ölçümü canlı model istemine veya önceki aday bağlamına alınmadı. Motor manifestteki aday listesini canlı işe başlamadan kaldırır. İsteme referans snapshot'ı ve motorun o işte ürettiği veya ayrı kontrol profilinde açıkça seçilen aday aktarılır. [Hazır aday tarayıcı kaydı](../artifacts/ui_validation/20261203-ui02-file-verified/browser-summary.json).

## İstem, strateji ve doğrulama sözleşmesi

- İstem hedef modülü, referans RTL'yi, port yönü ve bit genişliklerini, sabit parametreleri, optimizasyon hedefini, alan ve STA kısıtlarını, referans ölçümlerini ve son üç doğrulama sonucunun özetini içerir. HKL analiz planından `reference_interface` ve `required_checks` kullanılır. Kaynak paket dosyasının tamamı ve arşiv kayıtları modele aktarılmaz.
- `Independent Proposals` önceki aday RTL'sini isteme vermez. Sayısal ve durum geri bildirimi son denemeler özetinde kalır. `Refine from Evidence` uygun önceki aday RTL'sini ve snapshot kimliğini taşır. Onarım için EQY FAIL, tam giriş vektörü ve özgün kaynak replay PASS birlikte gerekir. Reviewer görüşü danışman niteliğindedir. Native verdict, kısıtlar ve sıralama motor tarafından belirlenir.
- `exact_edits_v1` tekil ve çakışmayan metin eşleşmelerini kullanır. `line_edits_v1` yalnız aktif düzenleme tabanına 1 tabanlı satır numarası koyar. Yanıt en çok üç çakışmayan aralık içerebilir. Aralık başına üst sınır 12 satırdır. Motor yanıtı mevcut hedef string üzerinde uygular ve tam materyalize RTL'yi scope, duplicate, lint, elaboration, arayüz, formal, sentez, mapped proof, STA, artefakt bağı ve seçim kapılarından geçirir. İki biçim yalnız LOCAL llama.cpp için operatörce açılır. Özgün araştırma algoritması seçimi açıktır.
- İş kaydı istem metnini yeniden yayınlamadan istem SHA-256'sını, referans snapshot SHA-256'sını, düzenleme tabanı SHA-256'sını ve örnekleme seed'ini bağlar. Aday kayıtları native kanıt ve log sürelerini taşır. Eksik süre, token ve metrik alanları boş kalır. Eşit metrikler ayrıca mapped Verilog baytları ve Yosys JSON'un port/hücre/bağlantı gösterimi üzerinden incelenir. Yapısal karşılaştırma kayıtlı isim ve bit indekslerini korur.

## Önceden sınırlandırılmış aileler

| Aile | Model ve bağlam | Aday / toplam / tek aday | Model çağrısı üst sınırı |
|---|---|---|---|
| Tam modül pilotu | 1,5B generator, 8.192 bağlam | 1 / 210 s / 150 s | 1 üretim, 2.048 çıktı token |
| Tekil metin eşleşmesi, her kol | 1,5B generator/repairer, 0,5B reviewer, 16.384 bağlam | 3 / 540 s / 150 s | 3 üretim veya onarım, en çok 3 inceleme, 768/256 token, inceleme en çok 60 s |
| Satır aralığı, her kol | Aynı iki model ve 16.384 bağlam | 3 / 540 s / 150 s | Aynı çağrı ve token bütçesi |
| Ayrı replay kontrolü | `incorrect_flag` dosya kontrolü ve iki yerel model, 16.384 bağlam | 2 / 350 s / 150 s | 1 onarım, en çok 2 inceleme, 768/256 token |

llama.cpp b12753, Qwen2.5-Coder-1.5B-Instruct Q4_K_M ve Qwen2.5-Coder-0.5B-Instruct Q4_K_M. Her servis 4 CPU iş parçacığı, tek paralel istek ve 0 GPU katmanıyla loopback'te çalışır. Düzenleme kollarında `temperature=0.25` ve `seed=20261203+attempt`. Eşit bütçeli kollar ortak servis içinde ardışık çalışır. İlk model çağrısının önbellek durumu sonraki çağrılardan farklı olabilir. Süreler tek koşunun gözlemidir.

## İlk deneylerden gözlenenler

Tam modül pilotu referansı yeniden ölçtü. Tek model çağrısı 138,511 saniyede `INVALID_RESPONSE` verdi. Tam replacement materyalize olmadı. Native adapter bu kayıtta geçersiz biçimi ve bitiş nedeni ayrıntısını ayrı vermedi. Aday metrikleri ve proof mevcut değil. [Pilot sonucu](../artifacts/ec03/20261203-pilot-full/summary.json) · [Çalıştırılan pilot kodu](../artifacts/ec03/20261203-pilot-full/run_pilot.py).

`exact_edits_v1` ailesinde her iki koldaki üçer deneme `EDIT_ANCHOR_AMBIGUOUS` olarak reddedildi. Aday snapshot'ı, formal verdict, Reviewer çağrısı veya aday ölçümü oluşmadı. İki iş de `NO_IMPROVEMENT` verdi. Tekrarlanan RTL ifadeleri, tekil metin tabanlı konumlandırmayı engelledi. Bu yüzden aynı aday ve süre bütçesiyle ayrı satır aralığı ailesi açıldı. [Aday muhasebesi](../artifacts/ec03/20261203-paired-browser/experiment-accounting.json) · [Tarayıcı kabulü](../artifacts/ec03/20261203-paired-browser/browser-summary.json).

### Satır aralığı kolları

İki kol referans snapshot'ını, model rotalarını, amaç/kısıtları, bütçeyi, teknoloji bağlamını ve ilk istem SHA-256'sını paylaştı. Bir aday çıktısı her kolda scope kapısına ulaştı. Native kontrol her ikisinde de hedef dosyanın tam olarak seçili tek modülü içermesi koşulunun karşılanmadığını bildirdi. Bu çıktılar için onaylı aday snapshot'ı veya biçimsel kanıt yok. Tam yanıt geçersizliği ve kapsam ihlali ayrı kaydedildi.

| Strateji | Aday 1 | Aday 2 | Aday 3 | Toplam |
|---|---|---|---|---:|
| Independent Proposals | `INVALID_EDITS`, 95,162 s model | Kapsam ihlali, 12,763 s model | `INVALID_RESPONSE`, 51,966 s model | 162,361 s |
| Refine from Evidence | `INVALID_RESPONSE`, 51,582 s model | Kapsam ihlali, 13,858 s model | `INVALID_RESPONSE`, 52,394 s model | 120,284 s |

Her iki ikinci çıktıda 8.860 giriş ve 144 çıktı token kaydedildi. Diğer dört çağrı için token sayısı native kayıtta mevcut değil. İki kol da `NO_IMPROVEMENT` ile referansı korudu. Onaylı aday oluşmadığı için her iki kolun aday lint, elaboration, EQY, mapped proof ve PPA aşamaları çalışmadı. Refine from Evidence'e bağlanabilir önceki aday veya replay oluşmadı. Bağımsız kollar Reviewer çağrısına da ulaşmadı. Bu sonuçlar, iki stratejinin doğrulanmış aday kalitesi veya PPA başarısı açısından karşılaştırılmasına yetmiyor. [Altı denemenin ayrıntılı tablosu](../artifacts/ec03/20261203-line-paired-browser/experiment-accounting.json) · [Tarayıcı özeti](../artifacts/ec03/20261203-line-paired-browser/browser-summary.json) · [AI Activity](../artifacts/ec03/20261203-line-paired-browser/activity-evidence.png).

Hazır aday 381 generic/249 mapped hücreye sahip. Referansta 373 generic/248 mapped hücre ölçüldü. Bağımsız canlı ailelerde ölçülebilir aday oluşmadığından canlı aday için eş alan, eş varış veya aynı mapped yapı sonucu çıkarılamaz. Farklı alan/timing sonucunun kaynağını araştırmak için hesaplama raporu her ölçülen adayın kanıt bağlı Verilog dosyasını ve Yosys JSON port/hücre/bağlantı gösterimini ayrı karşılaştırır.

### Ayrı negatif replay kontrolü

`incorrect_flag`, kaynakta 599. satırdaki `is_compressed_o` atamasında `!=` işlemini `==` ile değiştiren mevcut negatif kontroldür. Lint ve elaboration geçti. Native EQY 1,102 saniyede FAIL döndürdü. Özgün RTL replay, `instr_i=0` için referansta `is_compressed_o=1` ve negatif kontrolde `is_compressed_o=0` üretti. `illegal_instr_o=1` ve `instr_o=66579` iki tarafta da aynı kaldı.

0,5B Reviewer gerçek çağrıda 60 s sınırına ulaştı. Motor replay tanığını ve hatalı aday snapshot'ını 1,5B Repairer'a verdi. Onarım çağrısı 150 s aday sınırında `TIMEOUT` olarak sonlandı ve yeni bir RTL adayı üretmedi. Kontrol işi `NO_IMPROVEMENT` ile referansı korudu. Negatif aday ölçülmedi. Onarım başarısı, tamamlanmış Reviewer görüşü veya model üretimi kaynaklı iyileşme kaydedilmedi. [Kontrolün aday muhasebesi](../artifacts/ec03/20261203-replay-control-browser/experiment-accounting.json) · [Native EQY FAIL](../artifacts/ec03/20261203-replay-control-browser/engine/state/jobs/63e759f770f540f493956d71cc94d6fc/runs/20261203T154946Z_6f523ddf698a405f8cee8eb0ecf126f5/trials/candidate_0001/equivalence.log) · [Formel ekranı](../artifacts/ec03/20261203-replay-control-browser/formal.png).

Dört bağımsız ilk çağrı ve negatif kontrolün Repairer çağrısında istemi deney artefaktlarından yeniden oluşturan denetim, kayıtlı istem SHA'larıyla eşleşti. Portlar, parametreler, referans, kısıtlar ve kontrolün replay vektörü doğrulandı. Hazır optimize dosya canlı üretim çağrılarında bulunmadı. [İstem bağlamı denetimi](../artifacts/ec03/prompt-context-audit.json).

## Arayüz kabulü

Academic Demonstration iki canlı stratejiyi ve ayrı replay kontrolünü Optimization Studio'daki gerçek profillere bağlar. İş kimliği üzerinden Candidate Explorer, AI Activity, Formal Verification, Area & Timing, Evidence Center ve Hardware Explorer açıldı. Port ve parametre görüntüsü HKL kaydından, aday ve formal durumları native sonuçtan, referans ölçümleri kanıt bağlı ölçümden geldi. Farklı deney ailelerinde 40 API artefaktının boyutu ve SHA-256'sı ile 23 ekran görüntüsü denetlendi. Harici tarayıcı isteği ve sayfa hatası gözlenmedi. UI-02 ALU canlı üretim, iki model, onarım, model hatası, zaman aşımı, iptal ve izin kontrolü de tekrar geçti. [EC-03 artefakt ve ekran görüntüsü denetimi](../artifacts/ec03/browser-evidence-audit.json) · [UI-02 canlı regresyon](../artifacts/ui_validation/20261203-ec03-model-regression/browser-summary.json) · [22 rota ve dosya tabanlı decoder regresyonu](../artifacts/ui_validation/20261203-ec03-file-regression/browser-summary.json).

## Tam regresyon

`bash scripts/run_checks.sh` çıkış kodu 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. 749 Python testi geçti. Hata, başarısızlık ve atlama sıfır. 14 JavaScript testi geçti. UI-02'ye göre yedi teknoloji çifti eşleşti. 14 mapped/binding PASS, yedi replay ve 341 upstream kaynak dosyası doğrulandı. CV32E40P çekirdek generic sayımları 24795/24938 ve 236 lint tanısı korundu. CG-C PARTIAL. Tarihsel 8.150 girdinin 8.144'ü değişmedi. Bağımsız denetim mevcut altı metadata uyuşmazlığı nedeniyle `ERROR` ve çıkış kodu 2 verdi. [Tam EDA özeti](../artifacts/validation/20261203T154553Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261203T154553Z_2/pytest.xml) · [Teknoloji ve arşiv denetimi](../artifacts/validation/20261203T154553Z_2/ec03_regression_audit.json).

## Mühendislik ve araştırma gözlemi

Bu koşulda ilk darboğaz geçerli aday üretimi oldu. Tam yanıt sınırı, tekrarlanan ifadeler için konum belirsizliği ve hedef modülü koruma gereksinimi adayların EDA aşamasına ulaşmasını engelledi. Refine from Evidence'in doğal bir aday üzerinden sınanması için önce yeniden kullanılabilir kanıt üreten aday gerekir. Ayrı negatif kontrol, replay aktarımını doğruladı ve CPU üzerinde büyük çift RTL bağlamıyla çağrı zaman sınırını görünür kıldı. Ölçüm ve seçim, hazır RTL karşılaştırmasında çalıştı.

Sıradaki iş, HKL/elaborasyon bilgisinden çıkarılan küçük ve sabit kimlikli düzenleme bölgeleriyle geçerli aday oranını ölçmek. İlk karşılaştırma metrikleri geçerli aday, scope kabulü, EQY'ye ulaşma ve model duvar saati olmalı. Yeterli sayıda gerçek ölçümlü aday oluştuktan sonra aynı kaynak, model, bütçe ve repeat koşullarında PPA karşılaştırması anlamlı hale gelir. Bu gözlemler aday üretimi için test edilebilir hipotezler sağlar. SCI-E yöntem seçimi ve tam çekirdek CG-C yükümlülüğü açık.

## Yerel çalıştırma

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models --ec03 --output artifacts/ec03/workbench-local
```

`RTL_ENGINE_API_TOKEN` servis ortamında tanımlanır. Academic Demonstration ekranından canlı stratejiler ve ayrı replay kontrolü seçilebilir. Varsayılan `line_edits_v1` biçimidir. Önceki eşleşme ailesini tekrar etmek için `--ec03-format exact_edits_v1` verilir. Her başlatma ve tarayıcı koşusu yeni çıktı dizini kullanır.

```bash
node frontend/tests/browser-decoder-ai.mjs artifacts/ec03/browser-line line_edits_v1
node frontend/tests/browser-decoder-ai.mjs artifacts/ec03/browser-control line_edits_v1 control
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Tarayıcı komutları Playwright 1.57.0 ve Chromium headless kullanır. Kurulu modülün ve tarayıcının yolu gerekirse `RTL_PLAYWRIGHT_MODULE` ve `PLAYWRIGHT_BROWSERS_PATH` ile verilir. [Tarayıcı koşusu](../frontend/tests/browser-decoder-ai.mjs) · [Native aday muhasebesi komutu](../scripts/audit_decoder_ai.py).

## Sistem kapsamı

RTX 3050 Ti PCI üzerinde görüldü. Kurulu NVIDIA 580.178.04 modülü aygıta bağlı görünmüyor. `nvidia-smi` sürücüyle iletişim kuramadı ve `/dev/nvidia*` bulunmadı. Secure Boot etkin, modülün yerel imzalayan anahtarı kayıtlı MOK listesinde görünmedi. Bunlar salt okunur bulgulardır. Deneyler CPU'da kaldı. SERVER/CLOUD adaptörleri korunur ve bu deneylerde LOCAL yol kullanıldı. [GPU araç çıktısı](../artifacts/ec03/gpu-readonly-20261203.log) · [İmza ve MOK kontrolü](../artifacts/ec03/gpu-signer-20261203.log).
