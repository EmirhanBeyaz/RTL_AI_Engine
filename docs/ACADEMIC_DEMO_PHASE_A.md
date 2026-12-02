# Akademik demo Faz A — 2 Aralık 2026

Modül optimizasyon denetleyicisi, dosyadan alınan adayları gerçek EDA ile değerlendirir ve kazanan snapshot'ı seçer. Altyapı gerçek LLM adaylarını aynı doğrulama zincirine almak için hazır. Canlı model üretimi bu ortamda doğrulanamadı. Demo hedefi 27 Aralık 2026. [Teslim takvimi](PROJECT_SCOPE.md#27-aralık-akademik-demo).

| Bileşen | İşlev |
|---|---|
| `rtl_engine/optimization.py` | Tek referans snapshot'ı, aday ve zaman bütçeleri, lint/elaborasyon, EQY, replay, sentez, teknoloji ölçümü, seçim ve JSON/SQLite kaydı. |
| `rtl_engine/candidate_providers.py` | LOCAL/SERVER/CLOUD kimlikleri, yapılandırılmış istek ve aday cevabı, kullanım alanları, dosya sağlayıcısı ve yerel Ollama adaptörü. |
| `rtl_engine/candidate_scope.py` | Yanıtı onaylı dosyada tek üst modül ile sınırlar. Tool yönergeleri, dosya erişimi, formal direktifler ve kapsam dışı kaynak sözdizimi reddedilir. |
| `rtl_engine/execution.py` | Kontrolcü bütçesini mevcut EDA çağrılarına taşır. İptal ve süre aşımında araç süreç grubuna TERM/KILL uygular. |
| `rtl_engine/__main__.py`, `rtl_engine/configuration.py` | `optimize` girişi. Bu girişte model sağlayıcısı, hazır aday listesi boş olan manifestle çalışabilir. |
| `tests/test_optimization.py` | Gerçek EDA kabul/replay, incumbent, sıra, tekrar, aday ve toplam bütçe, durum ayrımı, iptal, sağlayıcı hatası, kapsam ve bütünlük. |

`SearchStrategy` sonraki isteği üretir veya durur. `RankingPolicy`, geçerli ölçümlerden kısıtlara uyanları sıralar ve referansa karşı iyileşme eşiğini uygular. `CandidateProvider` yalnızca aday üretir. `Feedback`, önceki denemenin sonucu, formal hükmü ve erişilebilen metrikleri taşır. Varsayılan strateji her adayı aynı referansla değerlendirir. Eşit metrikte referans seçilir. Adayın hem RTL proof'u hem kendi ölçülmüş netlist'ine ilişkin post-map proof'u kabul edilmelidir. Son seçimden önce snapshot, ölçüm ve reçete hash'leri tekrar denetlenir. Mevcut EDA motorları ve SQLite tablo şeması kullanılır. 

Faz A kapsamı, manifestte bildirilen kombinasyonel üst modülün tek dosya değişimidir. Güvenilen proje manifestinden derleme sırası, bağımlılıklar, parametreler ve SDC alınır. Model yalnız hedef dosyanın içeriğini alır. Bu profil üretilen kaynaktaki include/makro, tool öznitelikleri, hiyerarşik erişim ve dosya işlemleri gibi özellikleri reddeder. Bütün kaynak proof'ları mevcut kombinasyonel sözleşmeyi kullanır. Sağlayıcı ve strateji adaptörleri güvenilen uygulama kodudur. EDA aracının işletim sistemi izolasyonu ve bellek kotası Faz A profilinin parçası değildir.

## Gerçek EDA deneyleri

Nangate45 typical, 1.10 V ve 25 °C. Varış süresi, aynı 10 ns sanal saat ve aynı I/O kısıtları altında OpenSTA ile ölçülen en büyük veri varışıdır. ALU alan hedefinde üst varış sınırı 5 ns. Bütün ölçülen altı RTL snapshot'ı için mapped-netlist proof ve artefakt bağı PASS. Her fiziksel büyüklük parazitiksiz sentez sonrası modele aittir. Güç alanı `null`.

| Deney | Alan, referans → aday (µm²) | Varış, referans → aday (ns) | Seçim |
|---|---:|---:|---|
| ALU4, zamanlama kısıtlı alan hedefi | 86,450 → 80,066 | 0,615191 → 0,634165 | IMPROVED · alan %7,38 daha düşük |
| CV32E40P compressed decoder RV32IMFC, alan ≤255 µm² | 249,774 → 253,232 | 0,719303 → 0,669309 | IMPROVED · varış %6,95 daha kısa |
| CV32E40P compressed decoder RV32IMC, alan ≤260 µm² | 258,020 → 258,020 | 0,636938 → 0,669009 | NO_IMPROVEMENT · referans korundu |

Üç deneyde de ölçülen aday EQY PASS aldı. İkinci adayların üçü de EQY FAIL aldı ve aynı girişle özgün RTL'lerde farklı çıkış yeniden üretildi. Bu adaylar ölçüme ve sıralamaya girmedi. [ALU sonucu](../artifacts/optimization/phase_a/final_79g0Q3/alu_area.json), [RV32IMFC sonucu](../artifacts/optimization/phase_a/final_79g0Q3/decoder_imfc_timing.json), [RV32IMC sonucu](../artifacts/optimization/phase_a/final_79g0Q3/decoder_imc_no_gain.json).

[Kanıt denetimi](../artifacts/optimization/phase_a/final_79g0Q3/demo_evidence.json) SQLite ve JSON eşitliğini, gerçek EQY hükmünü, hedef dışı hash'leri, EQY reçetesi ile kaynak/konfigürasyon bağını, mapped proof girdilerini ve aynı ölçüm bağlamını denetledi. Dört denemeden 1.452 dosya hash'i kayıtlıdır. Pozitif seçimler hazır dosyalarla üretildi. Başarısız veya elenen denemeler ayrı durumla saklandı.

## Sağlayıcı ve Faz B

Ollama adaptörü yapılandırılmış JSON yanıt, model kimliği, varsa giriş/çıkış token sayıları ve sabit hata kodları kullanır. RTL göndermeden önce 127.0.0.1 üzerindeki servisin `/api/status` cevabında bulutun kapalı olduğunu doğrular. Cevap doğrulanamazsa isteği durdurur. İptal edilebilir istemci işlemi, zaman sınırında bağlantıyla birlikte kapatılır. Model istekleri, ham model cevapları ve sağlayıcı istisna metinleri deney kayıtlarına yazılmaz. Kabul edilen aday RTL'si ölçüm ve tekrar üretim için saklanır. [Ollama Generate API](https://docs.ollama.com/api/generate), [yerel mod ayarı](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features), [durum uç noktası](https://github.com/ollama/ollama/blob/main/api/client.go).

Bu bilgisayarda `ollama` çalıştırılabilir dosyası bulunmadı. Salt okunur yerel sürüm yoklamasında `127.0.0.1:11434` bağlantısı kurulamadı ve curl kodu 7 döndü. Sağlayıcı denemesi `LOCAL_ENDPOINT_UNAVAILABLE` kaydetti. Pozitif protokol testi test amaçlı bir HTTP yanıtı kullandı. SERVER ve CLOUD için ortak sözleşme ve açık paylaşım izni kapısı mevcut. Bu modların gerçek adaptörleri Faz B'de. [Yerel sağlayıcı denemesi](../artifacts/optimization/phase_a/final_79g0Q3/local_provider_probe.json), [sürüm yoklaması](../artifacts/optimization/phase_a/final_79g0Q3/local_endpoint_check.json).

İncelemeden sonraki öncelik çalışan bir LOCAL servis ve yüklü model ile tek bir gerçek RTL adayının baştan sona kanıtlanması. Ardından yapılandırılmış karşı örnek geri bildirimi ve onarım döngüsü sınanabilir. CG-C PARTIAL, eski 83 bitlik öncül ve altı tarihsel metadata hatası proje kayıtlarında açık yükümlülüklerdir. Faz A'daki kısıtlı minimum seçimi demo baseline'ıdır.

## Tekrarlama

```bash
bash scripts/run_engine.sh optimize configs/alu4_ppa_validation.json --target-file reference.sv
bash scripts/run_engine.sh optimize configs/cv32e40p_compressed_decoder_rv32imfc.json \
  --target-file rtl/cv32e40p_compressed_decoder.sv --objective timing --max-area-um2 255
bash scripts/run_engine.sh optimize configs/cv32e40p_compressed_decoder_rv32imc.json \
  --target-file rtl/cv32e40p_compressed_decoder.sv --objective timing --max-area-um2 260
bash scripts/run_engine.sh optimize configs/alu4_ppa_validation.json \
  --target-file reference.sv --ollama-model YEREL_MODEL_ADI --max-candidates 1
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_optimization.py
bash scripts/run_checks.sh
```

Son kodda 23 odaklı test geçti. İlk denemede aday kapsam denetimi normal bir sentez yorumunu gereksiz yere reddetti. Ayrım düzeltildi ve özgün aday dosyasıyla prova yeniden geçti. Süreç temizliği testinde SIGKILL sonrasındaki asenkron süreç durumu için kısa bir yoklama eklendi. Test, TERM'i yok sayan alt sürecin sonlandığını doğruladı. [Odaklı test logu](../artifacts/optimization/phase_a/final_79g0Q3/focused.log).

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. Pytest XML kaydı **691 geçti, 0 hata, 0 başarısız, 0 atlanan** ve 739,655 saniye gösteriyor. Önceki 668 test ile birlikte 23 yeni test çalıştı. Yedi eski teknoloji konfigürasyonunun metrikleri birebir aynı, 14 mapped proof ve artefakt bağı PASS. 341 upstream dosya kilitle eşleşti. Tarihsel denetim 8.150 dosyada 8.144 eşleşme ve önceden kayıtlı altı metadata ERROR buldu. Ek tarihsel değişiklik yok. Bu denetimin kendi kodu 2, regresyon komutunun kodu 0. [Tam koşu logu](../artifacts/optimization/phase_a/final_79g0Q3/full_checks.log), [JUnit](../artifacts/validation/20261202T085603Z_4/pytest.xml), [regresyon denetimi](../artifacts/validation/20261202T085603Z_4/optimization_regression_audit.json).
