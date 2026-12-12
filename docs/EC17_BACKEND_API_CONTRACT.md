# EC-17 backend API ve Stitch entegrasyon sözleşmesi

İstemci loopback `serve` adresini ve operatörün verdiği `Authorization: Bearer` başlığını kullanır. Tek sunucu süreci tek güvenilen operatör sınırıdır. Profiller, dosyalar, provider rotaları, endpoint’ler ve kapsam paketleri operatör tarafından sabitlenir. İstek gövdesinden dosya yolu, shell komutu, erişim anahtarı veya yeni endpoint alınmaz. Ayrı kullanıcılar için ACL ve dış ağ üzerinden çalışma bu sözleşmenin dışındadır.

## Uç noktalar

| Uç nokta | İstek ve yanıt |
|---|---|
| `GET /v1/profiles` | `profiles[]` içinde profil, `profile_sha256`, top, parametreler, izinli işlemler ve bütçe |
| `GET /v1/providers` | Onaylı provider ve orchestration rolleri, konum ve sınırlar |
| `POST /v1/provider-health` | `{profile, provider?}`. İş uygunluğu ve kaynak gözlemi. `NOT_LOADED` çıkarım kanıtı sayılmaz. |
| `GET /v1/instance-catalog?profile=...` | Profile bağlı `hierarchy`, `operations`, `profile_sha256`, `parameters` |
| `GET /v1/instance-catalog` | Opsiyonel operatörce kayıtlı statik katalog ve varsa kayıtlı kaynak kanıtı |
| `POST /v1/instance-impact` | `{profile,request}` ile bağlı preview. Statik katalogdaki eski gövde sözleşmesi de çalışır. |
| `POST /v1/jobs` | `{profile,operation,...}` ile HTTP 202 ve iş kimliği |
| `GET /v1/jobs?limit=20` | En son iş özetleri |
| `GET /v1/jobs/{id}` | Durum, zamanlar, `error_code`, uygun olduğunda `progress.stage`, native sonuç indirme tanımlayıcıları |
| `POST /v1/jobs/{id}/cancel` | Boş gövde. Etkin iş `CANCELLING`, bekleyen iş `CANCELLED`. |
| `GET /v1/jobs/{id}/result` | İşe ait SHA denetlenmiş native JSON |
| `GET /v1/jobs/{id}/artifacts/{artifact_id}` | SHA denetlenmiş iş dosyası. Format log, JSON, VCD veya ZIP olabilir. |
| `GET /v1/timing-analysis`, `GET /v1/physical-evaluation` | Operatörün açtığı kayıtlı ölçümler. Rapor konfigürasyonu ve kapsamı geçerlidir. |

Projeler operatör profiliyle kaydolur. `inspect` kaynak snapshot’ı, üst modül, parametre ve HKL hiyerarşisi oluşturur. İlgili dosyalar işin raporunda ve indirme listesinde görünür. Web üzerinden dosya yükleme ve kaynak değiştirme işlemi sunulmaz.

Instance işi açmak için operatörün profilinde `manifest`, `instance_bundle` ve `operations: ["inspect", "optimize_instance"]` bulunur. Bundle, native elaboration çıktısını, hiyerarşi kataloğunu, tip denetiminden geçmiş işlemleri, instance başına parametre bağlı varyantları ve referans bağlamının SHA’sını içerir. `scripts.check_ec17_http --prepare`, mevcut EC-13 işlemini kullanan tekrar üretilebilir örnek profil oluşturur. HTTP istemcisi yalnız katalogda ilan edilen işlem kimliğini seçer.

## Instance işi

`request`, `policy`, `scope` ve 1–32 `edits` içerir. `scope` nesnesinde `kind` ve `id` bulunur. Katalog kimlikleri `entire-design`, `module-definition`, `single-instance`, `instance-group` ve `selected-core` kapsamlarını tanımlar. Edit nesnesinde `operation`, `scope` ve `policy` bulunur. `shared` bütün uygun tanım örneklerini kapsamalı. `instance-specific` seçilmiş örnekle sınırlıdır. `hybrid` çakışmayan shared ve instance-specific edit’lerin aynı planda bulunmasını ister.

Preview `direct`, `indirect`, `protected`, `preview_sha256`, `design_sha256` ve `operations_sha256` döndürür. Submit aynı gövdeyi ve dönen karmayı kullanır.

```json
{
  "profile": "parametric",
  "operation": "optimize_instance",
  "instance_request": {
    "policy": "instance-specific",
    "scope": {"kind":"entire-design","id":"compare_array"},
    "edits": [
      {
        "operation":"typed_mux",
        "scope":{"kind":"single-instance","id":"compare_array/lanes[0].u_lane"},
        "policy":"instance-specific"
      }
    ]
  },
  "preview_sha256": "<returned preview_sha256>"
}
```

İş beklerken paket, kaynaklar, parametre/elaboration bağlamı, SDC veya teknoloji girdileri değişirse yeniden önizleme gerekir. Native specialization sabit elaboration parametrelerinden Verilog üretir. Tek iş tek birleşik aday değerlendirir. İlk performans/alan tercihi tam tasarımın ölçümü içindir, edit’in instance kapsamı ayrı kalır. Instance işi `bound_native_operations` deterministik provider’ını kullanır. Mevcut `optimize` işi onaylı CPU/GPU/model provider seçimlerini ve orchestration rollerini kullanır. İstemci instance gövdesinde model kimliği ile native edit otoritesini değiştiremez.

`objective_policy` EC-14 `schema_version:1` sözleşmesini kullanır. İsteğe bağlı override profil tavanlarını gevşetemez. `budget` sadece `candidates` ve `eda_evaluations` tavanlarını düşürür. Model profillerinde `model_provider` operatörün tanımladığı seçeneklerden biridir. `provider_budget` yalnız düşürülebilir. Yetkili uzak rota açık `allow_remote_source:true` ister. Varsayılan yerelde dışa aktarım kapalıdır.

## Durum, ilerleme ve dosyalar

`QUEUED` → `RUNNING` → `COMPLETED` işin yaşam döngüsüdür. Native sonuçtaki `IMPROVED`, `NO_IMPROVEMENT`, `NOT_EVALUABLE` ve `NO_FEASIBLE_SOLUTION` ayrı kullanıcı mesajlarıdır. `FAILED`, `TIMEOUT`, `CANCELLED`, `INTERRUPTED` durumları kabul edilebilir tasarım üretmez. `progress.stage`, instance işinde gerçek `materialize`, `reference`, `candidate_verification`, `selection`, `export_reimport` işaretlerinden oluşur. Oran ve süre tahmini yoktur. Loglar sonuçla birlikte işin kayıtlı dosyalarından okunur.

İstemci aynı gövde için isteğe bağlı `Idempotency-Key` başlığını kullanabilir. Aynı anahtar ve gövde mevcut işi döndürür. Farklı gövde 409 alır. `Retry-Of` yalnız aynı doğrulanmış istekle, başarısız/zamanaşımı/kesintili özgün iş için ve bir kez kullanılabilir. Yeni anahtar gerekir. Yeniden başlatma SQLite kuyruğunu korur ve yarıda kalan etkin işi `INTERRUPTED` sayar. Adayın model retry veya fallback bütçesi ayrı provider sözleşmesidir.

`design-export` seçili veya korunmuş referansın ZIP paketidir. Formel ve mapped geçitleri geçmiş fakat objective tarafından seçilmemiş instance adayı varsa `verified-candidate-export` ayrı dosya olarak sunulur. `selection_accepted:false` değerini görünür tut. Her ZIP bağımsız reimport denetiminden geçer. İptal edilen işin sonuç ve export dosyaları indirilemez. Statik receipt’lerdeki `recorded_evidence.origin`, önceki deneyi güncel çalıştırmadan ayırır.

Arayüz `objective_result.selected`, `observations[].gates`, `fully_accepted` ve `pareto_front` alanlarını ayrı gösterir. Standard-cell alanı ve mapped STA, fiziksel sign-off veya güç değildir. Power/varsayılan Balanced için aktivite tabanlı değer eksikse `NOT_EVALUABLE` göster. Eşlenmiş koşullarda area-delay ağırlıklı Balanced kullanılabilir. STA `critical_path...` kayıtları varsa tam yol kapsamını, `NOT_RUN` ve `UNRESOLVED` alanlarıyla birlikte göster. EQY FAIL ve özgün replay birbirinden ayrı statüler taşır. Model ABSTAIN veya onarım önerisi kabul edilen aday anlamına gelmez.

| HTTP | Anlam |
|---|---|
| 400 | Geçersiz sözleşme, scope, eski preview, yetkisiz profil seçimi veya bütçe |
| 401 / 403 | Kimlik doğrulanmadı veya loopback origin hatalı |
| 404 | İş ya da bu işe ilan edilmiş artefakt bulunamadı |
| 409 | Tekrar/anahtar çakışması ya da değişen dosya SHA’sı |
| 413 / 429 | İstek boyutu / kuyruk kapasitesi sınırı |

Disk ön denetimi yetersizse iş `INSUFFICIENT_DISK` ile başarısız olur. Bağlam, model ve EDA hata kodları alt kayıtlarda korunur. [HTTP kabul kayıtları](../artifacts/ec17/20261211-backend/final/http-evidence.json)
