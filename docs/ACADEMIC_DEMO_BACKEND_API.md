# Akademik demo Faz D — backend API

2 Aralık 2026. `serve`, mevcut RTL analiz, değerlendirme ve optimizasyon akışlarını yerel HTTP üzerinden asenkron çalıştırır. İş kimlikleri, durumları, zamanları ve kanıt karmaları ayrı `jobs.sqlite3` dosyasında tutulur. Mevcut deney deposunda native EDA raporları ve trial kayıtları kalır. [İş kuyruğu](../rtl_engine/job_queue.py), [EDA bağlayıcısı](../rtl_engine/job_service.py), [HTTP taşıması](../rtl_engine/job_api.py).

## Çalıştırma

```bash
export RTL_ENGINE_API_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
bash scripts/run_engine.sh serve --profiles configs/demo_job_profiles.json
```

Varsayılan adres `http://127.0.0.1:8765`. API `Authorization: Bearer` başlığını bekler. Profil listesi, izinli işlemleri ve her profilin SHA-256 kimliğini gösterir. İstemci yalnız profil ve işlem adı seçer. Kaynak dosyaları, CLI komutları, bütçe, sağlayıcı uç noktaları ve anahtar değişkenleri sunucu tarafındaki profilde tanımlanır. Uzak bir model rotası bulunan iş için `allow_remote_source: true` açıkça gönderilir. Referans RTL iş başladığında mevcut kaynak snapshot mekanizmasıyla sabitlenir. Beklerken manifest veya model rota dosyası değişen iş `PROFILE_CHANGED` ile sonuçlanır. [Demo profilleri](../configs/demo_job_profiles.json).

UI-02 ile profile eklenen `optimization.model_routing`, mod ve roller için model/sağlayıcı/konum/deployment özeti döndürür. LOCAL bağlantılarda loopback portu, uzak bağlantılarda operatör tarafından yapılandırılmış HTTPS bilgisi sunulur. Operatörün isteğe bağlı `replay_control` alanı aynı manifestte beklenen sonucu FAIL olan bir aday adı alır. İş, kontrol dosyasının ilk SHA'sına ve açık LOCAL Repairer rotasına bağlıdır. [UI-02 profilleri ve deney sözleşmesi](ACADEMIC_DEMO_UI_02.md).

| HTTP uç noktası | Sonuç |
|---|---|
| `GET /v1/profiles` | Kullanılabilir profil ve işlem listesi |
| `POST /v1/jobs` | `profile` ve `operation` alanlı JSON, kabulde HTTP 202 ve iş kimliği |
| `GET /v1/jobs?limit=20` | Son işler ve durumları |
| `GET /v1/jobs/{id}` | Tek işin durumu, native sonuç ve kanıt kimlikleri |
| `POST /v1/jobs/{id}/cancel` | Kuyrukta veya etkin işte iptal |
| `GET /v1/jobs/{id}/result` | Kaydedilmiş native sonuç JSON'u |
| `GET /v1/jobs/{id}/artifacts/{artifact_id}` | Kayıtlı lint, elaborasyon, EQY, sentez ve STA logları, varsa karşı örnek VCD ve RTL farkı |

İşçi işleri sırayla alır. Bekleyen iş doğrudan `CANCELLED` olur. Çalışan iş `CANCELLING` durumuna geçer ve mevcut süreç grubu temizleme mekanizmasıyla iptal edilir. Süre bütçesi dolduğunda `TIMEOUT` döner. `COMPLETED` iş durumudur, asıl `PASS`, `IMPROVED` ve `NO_IMPROVEMENT` native sonuçta görünür. Yeniden açılışta bekleyen işler sürer. Tamamlanmamış etkin kayıtlar `INTERRUPTED` olarak işaretlenir ve otomatik yeniden çalıştırılmaz. Sonuç ve kanıt indirilirken içerik karması yeniden denetlenir. RTL farkı, eşleşen mantıksal dosyalar veya tek dosyalı aday çifti için kaynak karmaları doğrulanarak üretilir. Büyük kanıtlar deney dizininde saklanır.

## Gerçek EDA ve HTTP kabulü

Canlı CLI servisi üzerinden ALU yapısal analizi ve değerlendirmesi, ardından CV32E40P RV32IMFC compressed decoder optimizasyonu tamamlandı. ALU'da eşdeğer aday PASS, kasıtlı hatalı aday EQY FAIL ve özgün RTL replay PASS aldı. Kimliği doğrulanmış istemci RTL farkı, karşı örnek VCD, HKL ve OpenSTA logunu indirdi ve kayıtlı içerik karmalarını doğruladı.

Decoder adayı EQY ve mapped-netlist ispatından geçti. Standart hücre alanı 249,774 → 253,232 µm² oldu ve profilin 255 µm² sınırı sağlandı. Veri varış süresi 0,719303 → 0,669309 ns ölçüldü. Bu deney blok düzeyinde sentez sonrası ölçüm kullanır.

İkinci decoder işinde API `CANCELLING` ve `CANCELLED` döndürdü. Yosys analiz komutunun kaydı `CANCELLED` oldu. Ayrı bir düşük bütçe kontrolü `TIMEOUT` verdi. Sunucu yeniden açıldığında tamamlanan ve iptal edilen işler yeniden okunabildi. [Gerçek HTTP deneyi ve artefakt SHA kayıtları](../artifacts/api_validation/acceptance_ClGUA8/live_summary.json), [servis logu](../artifacts/api_validation/acceptance_ClGUA8/serve.log).

Ayrı bir HTTP işinde 1.5B yerel üretici ve 0.5B yerel inceleyici çalıştı. Üretilen ALU adayı EQY, mapped-netlist ve STA'dan geçti. Eşit ölçümlerle iş `NO_IMPROVEMENT` döndürdü ve referans korundu. Model süreçleri çevrimdışı CPU kullandı. RTX 3050 Ti aygıtına bağlı sürücü görülmediği için CUDA kabulü ve VRAM ölçümü açık. [Canlı model işi](../artifacts/api_validation/acceptance_ClGUA8/live_model_job/summary.json).

Salt okunur GPU tanısında Secure Boot açık, NVIDIA modülü 580.178.04 ve `nvidia-smi -L` çıkış kodu 9. Yerel MOK sertifikasının seri numarası modül imzasıyla eşleşti. Sertifika kayıtlı MOK listesinde görülmedi. Bu bulgu sürücü bağlanma sorununa işaret ediyor. [GPU tanı kaydı](../artifacts/api_validation/acceptance_ClGUA8/gpu_read_only_probe.json).

API deneylerinde SQLite sonuçları, native EQY durumları, karşı örnekler ve job artefaktları 95 dosya üzerinden denetlendi. 26 odaklı test geçti. [Kanıt denetimi](../artifacts/api_validation/acceptance_ClGUA8/api_evidence_audit.json), [odaklı test çıktısı](../artifacts/api_validation/acceptance_ClGUA8/focused.log).

`bash scripts/run_checks.sh` 732 test ve `PASS_WITH_WARNINGS` ile tamamlandı. Çıkış kodu 0. Beş yeni test dâhil hata, başarısızlık ve atlama sayısı sıfır. JUnit süresi 768,286 saniye. Önceki yedi teknoloji karşılaştırmasının metrikleri birebir aynı. 14 mapped proof ve artefakt bağı PASS, yedi kaynak negatif replay PASS. 341 upstream dosya doğrulandı. Tarihsel denetim aynı altı metadata uyuşmazlığını gösterdi. CG-C PARTIAL. [Tam kontrol](../artifacts/validation/20261202T123052Z_3/summary.json), [JUnit](../artifacts/validation/20261202T123052Z_3/pytest.xml), [regresyon karşılaştırması](../artifacts/validation/20261202T123052Z_3/backend_api_regression_audit.json).
