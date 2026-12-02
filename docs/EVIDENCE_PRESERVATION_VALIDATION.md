# Kaynak kontrolü kanıtlarının korunması — 27 Kasım 2026

**Mevcut eş zamanlı yazma hatası düzeltildi.** İki kaynak kontrolü aynı boş log dizinine girebiliyordu; ikisi de PASS dönerken ilk çalışmanın altı komut metadata dosyası yeniden yazılabiliyordu. Yeni koruma dizini atomik olarak tek yazara ayırır. Bu, eski altı metadata dosyasının özgün byte'larını geri getirmez: eski olay için birebir yedek bulunamadı ve tarihsel bütünlük ERROR olarak korunur.

## Yeniden üretilen hata ve düzeltme

Önceki dolu-dizin kontrolü, iki çağrının aynı anda henüz boş dizini görmesini engellemiyordu. [Kontrollü yeni denemede](../artifacts/evidence_preservation/development/20261127/race_before.json) gerçek Git çağrılarıyla iki yazar PASS aldı; altı metadata kaydının önceki içerikleri üzerine yazıldı. Bu deneme yalnız yeni development dizinindedir; tarihsel kanıtlar değiştirilmedi. Eski 8 Kasım olayının kayıtlı nedeni farklıdır: eski audit çıktı yolunun yeniden kullanılması. O olayın nedeni geriye dönük olarak değiştirilmedi.

Sonraki [tekrarda](../artifacts/evidence_preservation/development/20261127/race_before_replay.json) önceki helper'ın tam byte'ları, 600-test pilotunda kayıtlı SHA ile eşleşerek ayrı snapshot'a alındı; yarış bu sabit sürümde yeniden üretildi. [Kaynak snapshot doğrulaması](../artifacts/evidence_preservation/development/20261127/race_source_before.json). Bu kaynak kod sürümü doğrulamasıdır; kayıp metadata'nın kurtarılması değildir.

[verify_checkout](../scripts/run_cv32e40p_pilot.py) artık:

* Mevcut dosya, dolu dizin ve yaprak symlink'i yazmadan reddeder.
* Üst yol alias'larını canonical dizine çözer.
* İlk Git komutundan önce `.source_verification.claim.json` dosyasını exclusive `x` moduyla oluşturur. Aynı dizini ancak bir çağrı alabilir.
* Claim'i başarılı, başarısız veya kesilmiş denemeden sonra saklar. Tekrarlar yeni dizin/UUID kullanır; claim kaldırılarak otomatik yeniden deneme yapılmaz.

Claim bir kaynak/PASS kararı değildir; yalnız dizinin ilk kullanımını kaydeder. Git sürüm/tag/tree/remote/cleanliness ve 341 dosyanın SHA kontrolleri korunur. Boş dizinle mevcut çağrı biçimi ve dönen kaynak kontrolü alanları değişmez. Native proof, RTL/clock/reset varsayımları, ölçüm/SQLite şemaları veya aday seçimi değiştirilmedi.

## Gerçek doğrulama

[Yedi yeni test](../tests/test_cv32e40p_pilot.py) ile hedefli set **19 test PASS** verdi: [pytest](../artifacts/evidence_preservation/development/20261127/tests_1.log), [XML](../artifacts/evidence_preservation/development/20261127/tests_1.xml). Yeni/önceden oluşturulmuş boş dizinde iki eş zamanlı çağrı, üst yol alias'ı, normal/kırık symlink, ilk Git çağrısından önce kesilme ve mevcut dosyanın korunması sınandı. Önceki dolu-dizin/ilk metadata değişmezliği testleri korundu.

[Ayrı süreç denemesinde](../artifacts/evidence_preservation/development/20261127/race_after.json) ilk gerçek Python süreci 341 dosya kontrolüyle PASS aldı. İkinci süreç, ilk süreç henüz Git logu yazmadan reddedildi. Claim hash'i değişmedi ve yalnız ilk yazarın altı komut metadata dosyası oluştu. Bu paralel EDA işleri için kanıt korumasıdır; multicore RTL donanım desteği değildir.

Yeni `bash scripts/run_checks.sh` **kod0/PASS_WITH_WARNINGS** verdi: **607 test** (600 önceki +7 yeni), failures/errors/skipped=0; pytest XML süresi **571.849 s**. [Pytest](../artifacts/validation/20261127T102623Z_3/pytest.log), [XML](../artifacts/validation/20261127T102623Z_3/pytest.xml), [özet](../artifacts/validation/20261127T102623Z_3/summary.json), [PPA/tarihsel denetim](../artifacts/validation/20261127T102623Z_3/evidence_preservation_regression_audit.json).

Yedi karşılaştırılabilir teknoloji çiftinin tüm metrikleri önceki 600-test koşusuyla aynı; **14 mapped/binding PASS ve yedi gerçek kaynak negatif replay** korundu. Core generic sayımları 24795/24938 ve 236 lint tanısı değişmedi. 341 upstream dosya doğrulandı. Yeni donanım kazancı veya tam core PPA iddiası yoktur.

8150 eski dosyanın 8144'ü ilk SHA ile eşleşti; aynı altı yardımcı metadata istisnası dışında ek fark yok. [Düzeltme/diagnostic kanıt denetimi](../artifacts/evidence_preservation/development/20261127/fix_evidence_audit.json) ve [önceki çapraz-model kanıt denetimi](../artifacts/evidence_preservation/development/20261127/previous_cross_history_audit.json) PASS verdi. Tarihsel integrity ERROR, çalışan regresyon ve yeni kanıt bütünlüğünden ayrı saklanır.

## Eski altı dosya neden hâlâ ERROR?

[Yeni salt okunur arama](../artifacts/evidence_preservation/development/20261127/recovery_search.json) home altındaki ilgili metadata dosya adlarını, VS Code yerel geçmişini ve uygun ZIP girdilerini taradı: **7.687 aday, üç arşiv, sıfır okuma hatası**. Kaydedilmiş özgün SHA'larla eşleşen kopya bulunamadı. Araç/cache/tarayıcı/kimlik bilgisi dizinleri dışarıda tutuldu; bu bir silinmiş disk verisi kurtarma çalışması değildir. [Ek kayıt aramasında](../artifacts/evidence_preservation/development/20261127/recorded_payload_recovery.json) ilgili tarihin erişilebilir oturum kaydı da bulunamadı.

Altı dosyanın mevcut hash'leri, kayıtlı olayda korunan gözlenen hash'lerle aynıdır. Bu turda eski dosyalar, [ilk 8150 SHA listesi](../artifacts/ec01/development/20261108/historical_inputs_sha256.json) veya [olay kaydı](../artifacts/ec01/development/20261108/historical_integrity_incident.json) değiştirilmedi. Tarih/süre uydurulmadı; aynı Git komutlarını bugün tekrar çalıştırmak özgün metadata'yı geri getirmiş sayılmadı. İleride yalnız beklenen ilk SHA ile birebir eşleşen bir kopyadan geri yükleme yapılabilir.

Bu istisna native model/proof/replay/PPA kanıtlarından ayrı raporlanır. Güncel geliştirme devam edebilir; bütün tarihsel kayıtların kusursuz korunduğu iddia edilemez.

## Formel doğrulamaya devam

Önceki kaynak/native gözlemleri, bu metadata hatasından dolayı FAIL olmuş değildir; ilgili ispatlar TIMEOUT'tur. Aynı bağlı tam modellerde kaynak ve native olay-yasası **adaylarını ek assert** olarak birlikte sınayan yeni sabit bütçeli [çevrimdışı deneme](../artifacts/evidence_preservation/development/20261127/both_model_laws_102842_940cb40d/result.json) yapıldı. Base24 PASS, induction **120.001736 s TIMEOUT** verdi. [Base logu](../artifacts/evidence_preservation/development/20261127/both_model_laws_102842_940cb40d/proof/prove/engine_0/logfile_basecase.txt), [induction logu](../artifacts/evidence_preservation/development/20261127/both_model_laws_102842_940cb40d/proof/prove/engine_0/logfile_induction.txt).

Bu aday ilişkiler assume edilmedi, ispatlanmış lemma bankası sayılmadı ve üretim kabulüne taşınmadı. Girdi/miter/native kopya/log bağları yeni dizinde saklanır; source/normalization/full-core kabulü NOT_RUN, optimization_success false'dur. Ek süre önceki tek bütçeyle hız/üstünlük karşılaştırması değildir. SCI-E algoritması seçilmedi.

CG-C PARTIAL; sonraki ispat kapısı gated-clock üretimi ile reset sonrası çapraz-model FF örnekleme geçmişinin kapanışıdır. İç Q/enable eşitliği veya CG-B dış-port faz varsayımı eklenerek PASS üretilmez. CG-D/E, core teknoloji PPA ve ISA/protokol/workload kabulü açık kalır.

## Değişen uygulama ve tekrar

Uygulama değişikliği yalnız [kaynak kontrolü helper'ı](../scripts/run_cv32e40p_pilot.py) ve [testleridir](../tests/test_cv32e40p_pilot.py). Referans RTL, eski native kanıtlar ve ölçüm tarifleri korunur.

```bash
.venv/bin/python -B -m pytest tests/test_cv32e40p_pilot.py -q
bash scripts/run_checks.sh
```

Yeniden çalışma mevcut deney dizinine yönlendirilmez. Bu düzeltme mühendislik/yeniden üretilebilirlik altyapısıdır; özgün optimizasyon algoritması veya yeni bir donanım kazancı değildir.
