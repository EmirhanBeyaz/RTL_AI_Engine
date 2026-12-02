# Akademik demo Faz B — canlı üretim ve onarım

2 Aralık 2026. Canlı LOCAL model, gerçek ALU adayları üretti ve EQY'nin replay ile doğruladığı hatalı tasarımı onardı. Üretilen eşdeğer adaylar mevcut Nangate45 ve OpenSTA akışında ölçüldü. İki canlı koşu da `NO_IMPROVEMENT` ile referansı korudu. [Akademik demo takvimi](PROJECT_SCOPE.md#27-aralık-akademik-demo).

## Kontrolcünün davranışı

- İlk model isteği sabit referans modülü, parametreler, optimizasyon hedefi ve kısıtları içerir. Sonraki istekler temel ölçümleri ve son üç denemenin sınırlı formel/ölçüm özetini de taşır.
- `RefineFromEvidence` stratejisi, gerçek RTL replay ile doğrulanan `FAIL` durumunda önceki aday snapshot'ı ve karşı örneği onarım isteğine ekler. Giriş ve çıkış vektörlerinin kapsamı, genişliği ve gerçek farkı denetlenir. `UNKNOWN`, `TIMEOUT` ve doğrulanmamış tanık, onarım kanıtı sayılmaz.
- Formelden ve teknoloji ölçümünden geçen aday, sonraki iterasyonda kendi ölçümleriyle birlikte iyileştirme girdisi olabilir. Geçici sağlayıcı veya lint hatası son kanıtlı bağlamı silmez. Kaynak hash'i tekrar denetlenir. Her yeni aday yeniden mevcut formal ve post-map kapılarından geçer ve orijinal referansa göre sıralanır.
- Model ürettiği RTL dosyasında son satır sonu bırakmazsa adaptör tek bir LF ekler. Lint ve EQY tam bu snapshot'ı kullanır. İlk canlı onarımda doğru değişiklik, `EOFNEWLINE` lint tanısına takıldı. Sonraki koşu değişikliği mevcut lint kurallarıyla doğruladı. [İlk denemenin lint kaydı](../artifacts/optimization/phase_b/repair_4fd87b2e990744dd9dcee247ff7cbc6c/runs/20261202T092850Z_94daa8ac56614c298f2a1c6ea7d5752d/trials/candidate_0002/lint.log).
- İstek ve ham model cevabı arşivlenmez. Kabul edilen adayın dosyası, model kimliği, varsa token sayıları, onarım/iyileştirme niyeti ve kaynak snapshot'ı deney geçmişinde kalır.

## Canlı deney sonuçları

Kullanılan model Qwen2.5-Coder-1.5B-Instruct Q4_K_M. llama.cpp b12753 CPU paketi `--offline` ve `127.0.0.1` ile çalıştı. Yayıncı arşiv ve model karmaları doğrulandı. Başlatıcı, açılmış çalışma zamanı dosyalarını arşive karşı yeniden doğrular ve model servisini deney sonunda kapatır. [Yerel kilit dosyası](../configs/demo_local_model.lock.json), [Qwen model dosyası](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/blob/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf), [llama.cpp sürümü](https://github.com/ggml-org/llama.cpp/releases/tag/b12753).

| Koşu | Gerçek kanıt | Seçim |
|---|---|---|
| Aday üretimi | Üç canlı model adayı lint, elaborasyon, EQY, RTL → mapped netlist ve artefakt bağından geçti. Son iki isteğe önceki aday ve ölçümler girdi. | Üçü de 86,450 µm² ve 0,615191 ns. NO_IMPROVEMENT. |
| Karşı örnekle onarım | İlk aday, mevcut kasıtlı hatalı kaydırma kontrolü. EQY FAIL ve özgün RTL replay, `a=5, b=4, op=5` için referans `y=5` ve aday `y=4` farkını verdi. Modelin onarılmış adayı EQY ve mapped proof PASS aldı. İki sonraki model yanıtı adayla aynı hash'e sahipti. | Tamir edilen aday 86,450 µm² ve 0,615191 ns. NO_IMPROVEMENT. |

Ölçümler parazitiksiz sentez sonrası standart hücre alanı ve veri varış süresidir. ALU referansı ve onarım adayı Nangate45 eşlemesinde 79 hücre verdi. Deneyde Yosys 0.70+219, EQY v0.70-1-gfb8b211, OpenSTA 3.1.0, SBY v0.70-9-g79fc9ed ve Bitwuzla 0.9.1 kullanıldı. Faz A'nın CV32E40P decoder ölçümü hazır aday ile yapıldı. Faz B'nin canlı modelle başarılı aday ve onarım kanıtı ALU4 seviyesindedir. [Üretim sonucu](../artifacts/optimization/phase_b/generation_aedadec0d9a64b26a759ea803695c184/summary.json), [onarım sonucu](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/summary.json), [778 dosyanın kanıt denetimi](../artifacts/optimization/phase_b/final_Q0ys3k/live_evidence.json).

Onarımın ham EDA kayıtları. [İlk adayın EQY FAIL logu](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/runs/20261202T093017Z_9e214f022a184448a7fba1f7fa8a0405/trials/candidate_0001/eqy/logfile.txt), [onarımın EQY PASS logu](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/runs/20261202T093017Z_9e214f022a184448a7fba1f7fa8a0405/trials/candidate_0002/eqy/logfile.txt), [RTL → mapped netlist proof](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/runs/20261202T093017Z_9e214f022a184448a7fba1f7fa8a0405/trials/candidate_0002/technology/postmap/proof/logfile.txt), [Yosys hücre istatistikleri](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/runs/20261202T093017Z_9e214f022a184448a7fba1f7fa8a0405/trials/candidate_0002/technology/stat.json), [OpenSTA logu](../artifacts/optimization/phase_b/repair_0b39268a6e5249dcab698ae1e3dfebf4/runs/20261202T093017Z_9e214f022a184448a7fba1f7fa8a0405/trials/candidate_0002/technology/sta.log).

Gerçek CV32E40P popcount modülünde dört canlı yanıt alındı. İki aday lint'te örtük sinyal veya bit genişliği tanılarıyla reddedildi. Son iki yanıt referansın birebir tekrarıydı. Modelden bu modül için doğrulanmış farklı aday çıkmadı. Denetleyici 157,206 µm² ve 1,071197 ns ölçülen referansı korudu. [CV32E40P canlı deneme kaydı](../artifacts/optimization/phase_b/popcnt_fQfPXe/results.json).

## Sağlayıcı durumları

| Kip | Durum |
|---|---|
| LOCAL | Pinlenmiş llama.cpp modeliyle canlı üretim, onarım ve ölçüm geri bildirimi doğrulandı. Yerel Ollama adaptörü de ortak istek yapısını kullanır. |
| SERVER | HTTPS Chat Completions adaptörü, bu makinede gerçek TLS ve yerel modelle doğrulandı. Sertifika ve test anahtarı kapısından geçen iki istekte bir aday EQY ve mapped proof PASS aldı, ikinci aday tekrar olarak elendi. Kullanıcı sunucusundaki canlı koşu açık. |
| CLOUD | Aynı taşıma adaptörü, HTTPS ve ortam değişkenindeki anahtar ile çalışır. Gerçek bulut koşusu açık. |

Uzak iki kip, açık `--allow-remote-source` izni gerektirir. Aktarılan kapsam hedef RTL, gerekli önceki aday ve sınırlı yapılandırılmış EDA bağlamıdır. Bağlantı yönlendirmeleri, URL içine gömülü kimlik bilgileri, tool çağrılı cevaplar ve kesik çıktılar reddedilir. Anahtar yalnız kimlik doğrulama başlığına eklenir. Anahtar loga, model istemine, deney kaydına veya EDA süreç ortamına geçirilmez. Uzak protokolün hata ve güvenlik testleri test amaçlı yanıtlarla çalıştı. [llama.cpp Chat Completions](https://github.com/ggml-org/llama.cpp/tree/master/tools/server#post-v1chatcompletions-openai-compatible-chat-completions-api), [OpenAI Chat Completions sözleşmesi](https://platform.openai.com/docs/api-reference/chat/create).

SERVER taşıma deneyi geçici loopback TLS kapısına bağlandı. Rastgele test anahtarı yalnız ortam değişkeninden okundu ve sonuç kaydında bulunmadığı denetlendi. Gerçek TLS ve model aktarımı bu makinede kaldı. [Yerel TLS deney özeti](../artifacts/optimization/phase_b/tls_b9822b06f9c5470aa92c2364bc09a1dc/summary.json).

## Tekrarlama ve kalan backend işleri

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode generation --candidates 3
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode repair --candidates 4
"$RTL_ENGINE_PYTHON" -m pytest -q tests/test_model_optimization.py tests/test_optimization.py
bash scripts/run_checks.sh
```

`run_local_model_demo` için kilitteki proje içi CPU paketi ve model gerekir. Canlı örneklerin kayıtlı snapshot ve ispatı, sonraki stokastik model cevabından bağımsız olarak denetlenebilir. Son kodda **38 odaklı test** geçti. [Test logu](../artifacts/optimization/phase_b/test_JSGi9v/pytest.log).

Tam kontrol **706 test** ve `PASS_WITH_WARNINGS` ile tamamlandı, çıkış kodu 0. Yeni 15 test dâhil hata, başarısızlık ve atlama sayısı sıfır. JUnit süresi 892,751 saniye. Faz A ile yedi teknoloji konfigürasyonunun ölçümleri birebir eşleşti. 14 mapped-netlist ve artefakt bağı PASS, yedi kaynak negatif replay PASS. 341 CV32E40P upstream dosyası kaynak kilitiyle eşleşti. Çekirdeğin 236 lint uyarısı sürüyor. [Tam çıktı](../artifacts/optimization/phase_b/final_Q0ys3k/full_checks.log), [JUnit kaydı](../artifacts/validation/20261202T093010Z_4/pytest.xml), [koşu özeti](../artifacts/validation/20261202T093010Z_4/summary.json).

Regresyon denetimi PASS. Tarihsel bütünlük denetimi, daha önce kaydedilmiş altı metadata uyuşmazlığı nedeniyle yine ERROR verdi. 8.144 dosya ilk karmalarıyla eşleşti. [Karşılaştırma ve tarihsel denetim](../artifacts/validation/20261202T093010Z_4/model_optimization_regression_audit.json).

Backend'de sırada Hardware Knowledge Layer V1, AI analiz/planlama, hibrit yönlendirme ve model inceleme akışı var. Ardından asenkron iş yönetimi ve frontend'i besleyecek API gelir. Tam çekirdek CG-C ve SCI-E yöntem seçimi ayrı açık yükümlülüklerdir.
