# Akademik demo Faz C — model yönlendirme ve aday inceleme

2 Aralık 2026. Modül analiz planından sonra optimizasyon oturumu üretim, onarım ve inceleme rollerine açık sağlayıcı ataması yapabilir. Üretim ve onarım birer RTL önerisi verir. İnceleme, adayın SHA-256 kaydına bağlı yapılandırılmış görüş üretir. Algoritma seçimi SCI-E araştırma sözleşmesinde açıktır. [HKL V1](HARDWARE_KNOWLEDGE_LAYER.md), [araştırma sözleşmesi](RESEARCH_CONTRACT.md).

## Rol ve veri akışı

- Üretim ve ölçümlü aday üzerindeki iyileştirme isteği `generate` rolüne gider. Doğrulanmış özgün RTL replay tanığıyla hazırlanan onarım isteği `repair` rolüne gider. Atanmamış onarım rolü baştan üretim sağlayıcısıyla eşleştirilir.
- `review` rolü, EQY ve ölçümden geçen veya erişilebilir işlevsel farkı replay ile doğrulanan adaylar için çağrılır. İnceleme isteminde referans RTL, aday RTL, hedef ve kısıtlar bulunur. Sonraki isteğe aynı snapshot'a bağlı ve tamamlanmış incelemenin sınırlı görüşü eklenebilir.
- İnceleme yanıtı `NO_CONCERNS`, `CONCERNS` veya `UNSURE` ve sabit kategori listesi içerir. Referans eşdeğerliğini EQY, teknoloji eşlenmiş netlist geçerliliğini ayrı post-map ispatı ve aday seçimini ölçüm kısıtları belirler. İnceleme hatası kendi olayında kalır. Bir çağrının süresi ortak aday ve koşu bütçelerine bağlıdır.
- Deney kaydında rol, sağlayıcı, model ve varsa konuşlandırma karması ayrı alanlardadır. Her model çağrısının süresi ve sağlayıcının bildirdiği geçerli token sayısı saklanır. İnceleme kaydı aday dosyası ve snapshot karmasını içerir. Ham cevap, istem ve erişim anahtarı deney kaydı dışında tutulur.
- Her uzak rota, uç noktası manifestte açıkça seçilmişse ve `--allow-remote-source` verilmişse kullanılabilir. Farklı izinli ortamlar birlikte seçildiğinde koşu `HYBRID` olarak kaydedilir. Arıza halinde çağrı başka sağlayıcıya aktarılmaz. [Uygulama](../rtl_engine/model_routes.py), [kontrolcü](../rtl_engine/optimization.py).

## Kullanım

Model rota manifesti sürüm 1. Yerel `llama_cpp` ve `ollama` adaptörleri model ve isteğe bağlı loopback portuyla çalışır. `server` ve `cloud` adaptörleri açık HTTPS Chat Completions adresi ve gereken durumlarda bir ortam değişkeni adı alır. Örnek iki yerel servisin belirtilen portlarda hazır olduğunu varsayar.

```json
{
  "schema_version": 1,
  "generate": {"adapter": "llama_cpp", "model": "qwen-coder-demo", "port": 8080},
  "review": {"adapter": "llama_cpp", "model": "qwen-review-demo", "port": 8081},
  "review_seconds": 25
}
```

```bash
bash scripts/run_engine.sh optimize configs/alu4_ppa_validation.json \
  --target-file reference.sv --model-routes model_routes.json
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode repair --candidates 4 --review
"$RTL_ENGINE_PYTHON" -B -m scripts.run_local_model_demo --mode generation --candidates 3 --review
```

Demo, proje içindeki Qwen2.5-Coder 1.5B ve 0.5B modellerini sabit dosya karmalarıyla doğrular. İki llama.cpp süreci yalnız 127.0.0.1 üzerinde CPU ile çalışır. Çağrılar sırayla yürütülür ve servisler deney sonunda kapanır. [Üretim modeli kilidi](../configs/demo_local_model.lock.json), [inceleme modeli kilidi](../configs/demo_local_reviewer.lock.json), [Qwen 0.5B yayın dosyası](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/blob/main/qwen2.5-coder-0.5b-instruct-q4_k_m.gguf).

İlk canlı denemede düz JSON kipindeki bazı inceleme yanıtları sözleşmeye uymadığı için reddedildi. Yerel model için llama.cpp şema kısıtı eklendi. Diğer Chat Completions uç noktaları, aynı alanları uygulamada doğrulayan düz JSON kipini kullanır. [İlk onarım denemesi](../artifacts/optimization/phase_c/repair_6b0a8b9505314c0d9903f0f0d4a18d27/summary.json), [llama.cpp b12753 taşıma sözleşmesi](https://github.com/ggml-org/llama.cpp/blob/b12753/tools/server/README.md#post-v1chatcompletions-openai-compatible-chat-completions-api).

## Canlı sonuçlar

| Koşu | Model görüşü ve gerçek doğrulama | Aday seçimi |
|---|---|---|
| İki yerel model ile üretim | İlk aday için 0.5B incelemesi `NO_CONCERNS`. EQY, mapped proof ve STA PASS. İkinci aday referansla aynı hash'e sahip, üçüncü yanıt `INVALID_RESPONSE` verdi. | `NO_IMPROVEMENT`, referans. |
| İki yerel model ile onarım | Kasıtlı hatalı adayda inceleme `NO_CONCERNS`, EQY `FAIL`. Özgün RTL replay `a=5, b=4, op=5` için referans `5`, aday `4` verdi. 1.5B model onardı. Onarım EQY, mapped proof ve STA PASS, 0.5B inceleme `NO_CONCERNS`. | `NO_IMPROVEMENT`, referans. |
| CLI ile `SERVER` üretimi ve `LOCAL` inceleme | İzin bayrağı verilmeden CLI kod 2 döndü ve TLS geçidi hiç çağrı almadı. İzinli koşuda aynı makinedeki TLS geçidine üç kimliği doğrulanmış istek gitti. Bir aday gerçek EQY, mapped proof ve STA ile doğrulandı ve yerel inceleme tamamlandı. Diğer iki çıktı hash tekrarlarıydı. | `HYBRID`, `NO_IMPROVEMENT`, referans. |

Üç koşuda eşdeğer adaylar 79 standart hücre, 86,450 µm² ve 0,615191 ns ile referansla aynı ölçüldü. İlk iki adaylık onarım koşusunda model referansın birebir kopyasını döndürdü. Dört aday bütçeli tekrarda farklı ve doğrulanmış onarım üretildi. 109 dosyanın karması, aday–inceleme bağları, SQLite kayıtları ve native doğrulama logları denetlendi. Gerçek uzak SERVER ve CLOUD koşuları açık. [Üretim sonucu](../artifacts/optimization/phase_c/generation_537544cd0e8c41d59bbf4af04d6b7100/summary.json), [başarılı onarım](../artifacts/optimization/phase_c/repair_91cd2be00fbe47b5aabea23142457025/summary.json), [gerçek yerel TLS deneyi](../artifacts/optimization/phase_c/acceptance_MJgJuK/hybrid_16bcddbcfcdb4222ac0e5c8821e80940/summary.json), [kanıt denetimi](../artifacts/optimization/phase_c/acceptance_MJgJuK/model_evidence.json).

53 odaklı test geçti. Kontrollü model yanıtları bir adayın gerçek FAIL sonucunu iyimser görüşle değiştiremedi ve bir doğrulanmış alan iyileşmesini kötümser görüşle veto edemedi. [Pytest logu](../artifacts/optimization/phase_c/acceptance_MJgJuK/focused_final.log).

Gerçek CV32E40P popcount modülünde iki hazır RTL kontrol adayı yerel modelle incelendi. Operand sırası adayı EQY ve mapped proof PASS aldı. 157,206 µm² alan ve 1,071197 ns varış süresi referansla eşleşti. Kasıtlı hatalı bit adayı, özgün RTL tekrarında doğrulanmış EQY FAIL aldı. Model iki adayda da `NO_CONCERNS` bildirdi. Bu koşuda model inceleme rolündeydi. [CV32E40P sonucu](../artifacts/optimization/phase_c/acceptance_MJgJuK/cv32e40p_popcnt/summary.json), [18 kanıt dosyasının denetimi](../artifacts/optimization/phase_c/acceptance_MJgJuK/cv32e40p_popcnt/evidence_audit.json).

`bash scripts/run_checks.sh` 727 test ve `PASS_WITH_WARNINGS` ile tamamlandı. Çıkış kodu 0. Yeni 15 test dâhil hata, başarısızlık ve atlama sayısı sıfır. JUnit süresi 775,657 saniye. Yedi teknoloji çiftinde ölçümler birebir eşleşti. 14 mapped proof ve artefakt bağı PASS, yedi kaynak negatif replay PASS. 341 upstream dosya doğrulandı. Tarihsel denetim aynı altı metadata uyuşmazlığını gösterdi. CG-C PARTIAL. [Tam kontrol](../artifacts/validation/20261202T110525Z_3/summary.json), [JUnit](../artifacts/validation/20261202T110525Z_3/pytest.xml), [regresyon karşılaştırması](../artifacts/validation/20261202T110525Z_3/phase_c_regression_audit.json).

Backend'de sırada asenkron iş yönetimi ve API var. Frontend backend kabulünden sonra başlar.
