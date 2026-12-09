# EC-07 — Tip denetimli RTL dönüşümü seçimi

8 Aralık 2026. EC-06'da model, uygun decoder bölgelerinde farklı ifadeler üretti. Bazı yeni ifadeler karşılaştırmayı tersine çevirdi veya kapsamını daralttı. EC-07, serbest ifade üretimi ile kaynak ve tipe bağlı işlemin model tarafından seçilmesini gerçek decoder, EQY ve teknoloji ölçümü üzerinden karşılaştırır.

## Sözleşme ve kapsam

`region_operation_v1` yerel llama.cpp üretici rotasında iki yanıtı kabul eder. `PROPOSE` için `region_id` ve `operation`, `ABSTAIN` için gerekçe gerekir. Model yanıtının şeması yalnız o çağrıda teklif edilen bölge ve işlem çiftlerini içerir. Sunucu seçimi mevcut elaborated Slang kataloğundan ayrıca doğrular. Serbest RTL ve ek parametre alanları kabul edilmez. Geçersiz işlem ya da bölge EDA öncesinde reddedilir.

Motor seçilen işlemi, deterministik sağlayıcının kullandığı aynı tip ve ifade kurallarıyla kaynak snapshot'ına uygular. Özgün ifade, genişlik, signedness, ortak elaboration örnekleri ve SHA-256 bağları korunur. Yapısal çeşitlilik, lint, elaboration, EQY, mapped proof, artefakt bağı ve sıralama kapıları çalışır. Bu deneyde her slot tek bölge ve tek uygun işlem sunar. Modelin kararı, mevcut işlemi uygulamak veya çekilmektir.

Workbench'te `--ec07` yeni deney profillerini açar. AI Activity seçilen işlemi ve model çağrısını kaydeder. Aday kökeni modelin işlemi seçtiğini, uygulamanın motor tarafından yapıldığını gösterir. Önceki serbest bölge seçimi ve onarım akışları kendi sözleşmelerini kullanır.

## Deney düzeneği

- CV32E40P v1.8.3 RV32IMFC compressed decoder, FPU=1 ve ZFINX=0. EC-06'daki sabit altı slot ve kaynak snapshot'ı tekrar kullanıldı. D kolu üç model kolundan önce bütün bölgeleri EQY, mapped proof ve artefakt bağıyla doğruladı.
- A serbest bölge ifadesi, C aynı bölgeye rehberli ve serbest RTL ifadesi, T tip denetimli işlem seçimi, D model çağrısı içermeyen deterministik sağlayıcı. Ana kıyas C ve T arasındadır. C ve T aynı rehber ailesini ve tür koşullarını görür. T, RTL metni yerine işlem kimliğini seçer. Kollar yalnızca kendi önceki denemelerinden geri bildirim alır. Deterministik değiştirme metni veya D ölçümleri model girdisine konmaz.
- Üç model kolu aynı çevrimdışı Qwen2.5-Coder 1.5B Instruct Q4_K_M, llama.cpp b12753, dört CPU thread, 16.384 context, 768 çıktı token sınırı, sıcaklık ve seed dizisini kullanır. Altışar deneme, aday başına 110 s ve kol başına 690 s. Ölçüm aynı Nangate45 typical/SDC ile 255 µm² alan sınırı altında data arrival minimizasyonudur.
- Altışar deneme, tek modül, tek aile ve tek model. Bu düzenek, modelin birden fazla geçerli işlem arasında seçim yapmasını sınamaz. Çalışma sırası, istem uzunlukları ve önbellek zaman sonuçlarını etkileyebilir. İstatistiksel genelleme için çoklu modül, işlem ailesi ve tekrar gerekir. [Ön kayıt](../artifacts/ec07/20261208-operation-selection/pre-registration.json) · [Sabit bölge listesi](../configs/cv32e40p_ec06_region_schedule.json).

## Gerçek sonuçlar

| Ölçüm | A · Serbest | C · Rehberli ifade | T · Tip denetimli | D · Deterministik |
|---|---:|---:|---:|---:|
| Model çağrısı | 6 | 6 | 6 | 0 |
| Geçerli yapılandırılmış yanıt | 6/6 | 6/6 | 6/6 | 6/6 |
| PROPOSE | 6/6 | 4/6 | 6/6 | 6/6 |
| ABSTAIN | 0/6 | 2/6 | 0/6 | 0/6 |
| Birebir referans tekrarı | 5/6 | 1/6 | 0/6 | 0/6 |
| Kapsam PASS | 6/6 | 4/6 | 6/6 | 6/6 |
| Farklı ve kapsamı geçerli aday | 1/6 | 3/6 | 6/6 | 6/6 |
| Kabul edilen lint ve elaboration PASS | 1/6 | 3/6 | 6/6 | 6/6 |
| EQY giriş | 1/6 | 3/6 | 6/6 | 6/6 |
| EQY PASS / FAIL | 0/1 / 1/1 | 1/3 / 2/3 | 6/6 / 0/6 | 6/6 / 0/6 |
| Mapped proof ve artefakt bağı PASS | 0/6 | 1/6 | 6/6 | 6/6 |
| Doğrulanmış iyileşme / ölçülmüş eşitlik | 0/6 / 0/6 | 0/6 / 1/6 | 5/6 / 1/6 | 5/6 / 1/6 |

Payda çekilme ve tekrarlar dahil bütün denemelerdir. EQY verdict için payda gerçekten çalıştırılan EQY sayısıdır. UNKNOWN, TIMEOUT ve ERROR oluşmadı. Lint PASS_WITH_WARNINGS mevcut UNUSEDPARAM sözleşmesine dayanır. A ve C'nin üç EQY FAIL kararı özgün RTL replay ile doğrulandı. Bu iki ifade kolu, EC-06 ile deneme düzeyinde aynı adayları, token sayılarını ve sonuçları üretti. [Karşılaştırma ve paydalar](../artifacts/ec07/20261208-operation-selection/browser/comparison.json) · [Özgün replay, 18 istem ve 169 mapped kanıt dosyası denetimi](../artifacts/ec07/20261208-operation-selection/native-evidence-audit.json).

T altı bölgede de sunulan `comparison_reduction` işlemini seçti. D ile konum başına karşılaştırmada altı hedef dosyası bayt düzeyinde, aday snapshot SHA'ları ve teknoloji ölçümleri birebir eşleşti. En iyi aday 71. satırdaki `instr_i[12:5] == 8'b0` ifadesini `~|(instr_i[12:5])` olarak uygular. Data arrival **0,719303 ns → 0,648357 ns** (%9,86 azalma), alan **249,774 µm² → 250,838 µm²** (%0,43 artış) ve 249 standard-cell. Alan sınırı 255 µm². İlk üç slot aynı en iyi ölçümü üretti. Kazanç, mevcut motor dönüşümünün canlı model seçimiyle de uygulanabildiğini gösterir. Bu pilotta modelin ek PPA katkısı gözlenmedi.

| Kol | Girdi / çıktı token toplamı | Model süresi (s) | Aday EDA süresi (s) | Koşu süresi (s) |
|---|---:|---:|---:|---:|
| A | 4.144 / 404 | 24,151 | 1,516 | 28,175 |
| C | 4.661 / 316 | 24,831 | 5,716 | 33,051 |
| T | 4.694 / 319 | 24,975 | 17,970 | 45,562 |
| D | — | — | 17,830 | 20,368 |

Altı çağrının tamamında model kullanımı kayıtlı. D'nin işlem süresi 0,003164 s, model çağrısı sıfır. T, D'ye göre aynı altı adayı yaklaşık 25 s ek model süresiyle değerlendirdi. Referans EDA kollar arasında 1,901–1,945 s. Üç model kolu CPU'da çalıştı. Tarayıcı kabulünde dış istek veya tarayıcı hatası yok. 141 API kanıtı ve sekiz ekran görüntüsü denetlendi. [Seçilen model işlemleri](../artifacts/ec07/20261208-operation-selection/browser/activity-typed.png) · [RTL editörü](../artifacts/ec07/20261208-operation-selection/browser/editor.png) · [Tarayıcı özeti](../artifacts/ec07/20261208-operation-selection/browser/browser-summary.json).

## Tekrarlama

```bash
source scripts/environment.sh
node frontend/tests/browser-region-study.mjs artifacts/ec07/browser-reproduction ec07
"$RTL_ENGINE_PYTHON" -m scripts.audit_transformation_study artifacts/ec07/browser-reproduction
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Playwright 1.57.0 için `RTL_PLAYWRIGHT_MODULE` ve `PLAYWRIGHT_BROWSERS_PATH` kullanılabilir. Workbench deney için ayrı bir loopback API ve SQLite deposu açar. `"$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models --ec07 --output artifacts/ec07/local-workbench` modeli ve aynı profilleri elle kullanım için açar.

## Regresyon

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. **788 Python testi** (784 önceki, 4 yeni), **15 JavaScript testi** ve **22 Chromium rotası** geçti. Hata, başarısızlık ve atlama sıfır. EC-06'nın yedi teknoloji çifti birebir eşleşti. 14 mapped/binding PASS, yedi negatif özgün replay ve 341 upstream dosya doğrulandı. 8.144 tarihsel dosya aynı. Bağımsız tarihsel denetim aynı altı metadata uyuşmazlığı için `ERROR` ve kod 2 verdi. CG-C `PARTIAL`. [Tam koşu](../artifacts/validation/20261208T120517Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261208T120517Z_2/pytest.xml) · [Bağımsız denetim](../artifacts/validation/20261208T120517Z_2/ec07_regression_audit.json) · [22 rota](../artifacts/ec07/20261208-22-routes/browser-summary.json) · [Kanıt SHA listesi](../artifacts/ec07/evidence.sha256).

## Sıradaki mühendislik işi

Modelin seçim değerini ölçebilmek için bir çağrıda birden fazla uygun bölge/işlem çifti verilmeli ve EDA bütçesi bütün çiftleri değerlendirmeye yetmeyecek şekilde sabitlenmeli. Önceden belirlenmiş deterministik sıralama ve model sıralaması aynı bütçede kıyaslanabilir. Farklı bölgeler ve aileler arası transfer ancak gerçek EQY, STA ve eşit tekrarlı ölçümle değerlendirilmeli. SCI-E algoritması açık ve CG-C PARTIAL.
