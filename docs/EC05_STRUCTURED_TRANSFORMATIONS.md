# EC-05 — Yapılandırılmış RTL dönüşümleri ve aday çeşitliliği

7 Aralık 2026. Gerçek CV32E40P RV32IMFC compressed decoder üzerinde üç yerel model kolunun 18 çağrısı benzersiz, kapsamı geçerli aday üretmedi. LLM'siz kol altı denemede dört adayla EQY ve eşlenmiş netlist ispatına ulaştı. Bir aday zamanlama hedefinde %9,86 iyileşme sağladı. [Karşılaştırma ve ham denemeler](../artifacts/ec05/20261207-matched-browser/comparison.json).

## Aday üretimi ve kapsam

- Serbest `region_edits_v1` kolu EC-04 sözleşmesini kullanır. Yeni `region_unique_v1` ve `region_guided_v1` yanıtları kapalı JSON şemasıyla `PROPOSE` veya gerekçeli `ABSTAIN` döndürür. `ABSTAIN` bir sağlayıcı denemesi olarak kaydedilir. Aday snapshot'ı ve EDA işi oluşturmaz. Model çağrısı, zaman ve varsa token kullanımı bütçeye girer.
- EC-04 decoder kataloğundaki 83 bölge, kaynak bağı, bölge kimliği, bayt konumu ve SHA-256 denetimi korunur. Motor birebir tekrarı ve yalnız boşluk/yorum değişikliğini ayrı tanır. Yalnız desteklenen Slang düğümlerinde tip, operatör, operand sırası ve sembol bilgisiyle yapısal karşılaştırma yapar. Geçersiz ifade ile desteklenmeyen dönüşüm ayrı kaydedilir. Operandları permüte eden veya ifadeyi cebirsel olarak yeniden düzenleyen değişiklikler kaynak düzeyinde eşdeğer sayılmaz. Aynı yapısal parmak izi ancak aynı kaynak bölgesi içinde aday tekrarını engeller.
- Rehberli istem, uygun bölgede aileyi ve gerekli tip koşullarını taşır. Dönüşüm sağlayıcısının üreteceği ifade isteme konmaz. Sağlayıcı aileyi, bölgenin elaboration kapsamına göre seçer. Model yanıtının izlediği semantik yöntem veya kazanç ayrıca araç çıktısıyla sınanır.
- `region_deterministic_v1` mevcut `CandidateProvider` üzerinden çalışır. Uygun bölge bulunamazsa gerekçeli `ABSTAIN` verir. Uygun düzenleme, model adaylarıyla aynı kaynak uygulama, lint, elaboration, EQY, sentez, mapped proof, artefakt bağı, STA ve seçim kapılarından geçer.
- İlk üç aile açık genişlikli unsigned sıfır/tüm-bir karşılaştırmalarını reduction operatörleriyle değiştirme, tek bitli `(a & b) | (a & c)` ortak çarpanını ayırma ve tek bitli mux seçicisini tersleyip aynı genişlikteki unsigned kolları yer değiştirmedir. Ortak kaynağın bütün elaboration örnekleri aynı öneriyi vermelidir. Bu kapsam decoder koşulu sadeleştirmesini içerir. Genel ifade dengeleme, kapsamlar arası ortak ifade paylaşımı ve çok kollu mux factoring açılmadı. Üç aile küçük gerçek araç kontrollerinde EQY, mapped proof ve artefakt bağı PASS aldı. Decoder deneyinde gerçekleşen dört dönüşüm de karşılaştırma → reduction ailesindeydi.
- Kaynak düzeyindeki farklılık donanım farklılığını garanti etmez. Adayın kabulü, bilinen girdiler altında native EQY ve RTL → mapped kanıtlarının kapsamıyla sınırlıdır. Aileler hazır `boolean_control` çözümüne erişmeden uygulanır. Bu deneme SCES uygulaması veya seçilmiş SCI-E yöntemi içermez.

Dört yeni katalogdaki 83 bölgenin eski alanları, kimlik ve konum bilgileriyle birlikte EC-04 kataloğuyla birebir eşleşti. Dört deterministik adayın 52 mapped kanıt dosyasının SHA-256 değeri yeniden hesaplandı. Üretilen dosyaların SHA'ları hazır `boolean_control` dosyasından farklıydı. [Katalog ve native ispat denetimi](../artifacts/ec05/20261207-matched-browser/source-and-proof-audit.json).

## Eşit koşullu tarayıcı deneyi

CV32E40P v1.8.3, FPU=1, ZFINX=0, aynı referans snapshot'ı, aynı dört bölgeli teklif listeleri, aynı Nangate45 typical ve SDC. Politika `constrained_minimum` ile data arrival süresini azaltırken alanı 255 µm² altında tutar. Altı sabit deneme, kol başına 690 s, aday başına 110 s. A–C aynı llama.cpp b12753 ve yerel Qwen2.5-Coder 1.5B Instruct Q4_K_M, CPU, dört thread, 16.384 context ve 768 çıktı token sınırı ile aynı seed sırasını kullandı. D aynı bölge listelerini kullanıp ilk uygun bölgeyi kendi kuralıyla seçti. Reviewer çağrısı yoktu. 18 canlı model çağrısı ile altı deterministik deneme toplam 24 gözlem verdi. Ayrı eşit-duvar-saati deneyi yürütülmedi. Koşu sırası, olası prefix cache etkisi ve başlangıçta eşzamanlı çalışan kontroller süre kıyasını etkileyebilir. Altışar deneme, tek modül ve tek model ile oranlar keşif amaçlıdır.

| Metrik | A · Serbest | B · Benzersiz / ABSTAIN | C · Rehberli | D · Deterministik |
|---|---:|---:|---:|---:|
| Sağlayıcı denemesi / model çağrısı | 6 / 6 | 6 / 6 | 6 / 6 | 6 / 0 |
| PROPOSE | 6/6 | 3/6 | 5/6 | 4/6 |
| ABSTAIN | 0/6 | 3/6 | 1/6 | 2/6 |
| Geçerli yapılandırılmış yanıt | 6/6 | 6/6 | 6/6 | 6/6 |
| Birebir referans tekrarı | 6/6 | 2/6 | 3/6 | 0/6 |
| Yalnız boşluk/yorum / yapısal tekrar | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 0/6 |
| Uygulanmış metin değişikliği | 0/6 | 0/6 | 0/6 | 4/6 |
| Yapısal olarak farklı / benzersiz ve geçerli | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 0/6 | 4/6 / 4/6 |
| Scope PASS | 6/6 | 2/6 | 3/6 | 4/6 |
| Temiz lint PASS / kabul edilen lint | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 4/6 |
| Elaboration PASS | 0/6 | 0/6 | 0/6 | 4/6 |
| EQY'ye ulaşma | 0/6 | 0/6 | 0/6 | 4/6 |
| EQY PASS · FAIL · UNKNOWN · TIMEOUT · ERROR | — | — | — | 4/4 · 0/4 · 0/4 · 0/4 · 0/4 |
| Sentez / mapped proof / artefakt bağı PASS | 0/6 | 0/6 | 0/6 | 4/6 |
| Verified improvement / verified no improvement | 0/6 / 0/6 | 0/6 / 0/6 | 0/6 / 0/6 | 1/6 / 3/6 |

Oranların paydası ABSTAIN ve reddedilen yanıtları da içeren altı denemedir. EQY verdict satırı yürütülen EQY sayısını kullanır. A–C için payda sıfırdır. Scope PASS özgün ifadeyi aynen döndüren ve kapsamı koruyan yanıtları da içerir. Yapılandırılmış yanıt, JSON sözleşmesini ölçer. A'nın eski teklifleri ölçümde PROPOSE sayılır. Metin değişikliği uygulanmış ifadeden ölçüldü. Uygulanmadan reddedilen üç teklifin metni sonuç kaydında tutulmadığından bunlara metinsel fark atfedilmedi. D'nin dört lint sonucu, sabit dosya ve tanıya bağlı mevcut UNUSEDPARAM sözleşmesiyle `PASS_WITH_WARNINGS` aldı. Aday eşdeğerlik ve ölçüm satırları referansın kendi kontrollerini dışarıda bırakır.

B'de bir PROPOSE izinli ifade kapsamını aştı. C'de iki PROPOSE rehber ailesi bulunmayan bölgeleri hedefledi. D aynı iki slotta `UNSUPPORTED_TRANSFORMATION` gerekçesiyle çekildi. ABSTAIN, B'de kopya sayısını düşürdü ve C'de bir güvenli çıkış sağladı. İki yaklaşım da bu koşuda yeni geçerli aday üretmedi.

| İş yükü | A | B | C | D |
|---|---:|---:|---:|---:|
| Giriş / çıkış token toplamı | 9.904 / 404 | 9.995 / 251 | 10.790 / 332 | — |
| Ölçülen model çağrıları | 6/6 | 6/6 | 6/6 | 0/0 |
| Model toplamı / ortalaması (s) | 70,949 / 11,825 | 77,244 / 12,874 | 78,231 / 13,038 | — |
| Sağlayıcı toplamı (s) | 70,949 | 77,244 | 78,231 | 0,008 |
| Referans EDA (s) | 4,283 | 2,060 | 4,735 | 4,540 |
| Aday EDA toplamı (s) | — | — | — | 22,919 (4/6) |
| Deney duvar saati (s) | 76,285 | 79,893 | 84,002 | 28,736 |

Sağlayıcı süresine model çağrısı veya deterministik teklif işlemi girer. Aday EDA süresi mevcut motorun değerlendirme adımlarının ölçümüdür. Ayrı referans ve aday süreleri kaydedilir. Hazırlık ve çalışma yüküne göre duvar saati bu kalemlerin toplamından farklı olabilir. Model süresi ve token değerleri sağlayıcı kaydından alınmıştır. D kolunda model çalıştırılmadı. RTX 3050 Ti için `nvidia-smi` sürücüyle iletişim kuramadı. Otomatik bulut fallback veya sistem ayarı değişikliği kullanılmadı.

## Gerçek teknoloji sonuçları

| D kolu | Standard-cell alanı (µm²) | Data arrival (ns) | Hücre | Karar |
|---|---:|---:|---:|---|
| Referans | 249,774 | 0,719303 | 248 | Başlangıç |
| candidate_0001 | 249,774 | 0,719303 | 248 | Aynı metrik |
| candidate_0002 | 257,222 | 0,657040 | 253 | Alan kısıtı aşıldı |
| candidate_0003 | 250,838 | 0,648357 | 249 | Seçildi |
| candidate_0004 | 253,498 | 0,750770 | 250 | Varış daha yavaş |

Seçilen aday tek bölgede 261. satırdaki `instr_i[11:7] == 5'b0` koşulunu `~|(instr_i[11:7])` olarak yazdı. Setup/hold slack +9,101644/+0,041069 ns. Alan +1,064 µm² (%0,43), data arrival −0,070946 ns (%9,86). Sonuç sabit decoder konfigürasyonunda post-synthesis STA kapsamındadır. Önceki hazır `boolean_control` adayının %6,95 sonucu bağımsız tarihsel karşılaştırmadır. Yerleşim/yönlendirme, güç ve tam çekirdek optimizasyonu bu pilotta ölçülmedi. [EQY logu](../artifacts/ec05/20261207-matched-browser/engine/state/jobs/29c99a740d474a6a8c29b13189c2e070/runs/20261207T081646Z_c72499dc996f4f32a811cbf80c7d1f77/trials/candidate_0003/equivalence.log) · [Mapped ispat ve girdi bağı](../artifacts/ec05/20261207-matched-browser/engine/state/jobs/29c99a740d474a6a8c29b13189c2e070/runs/20261207T081646Z_c72499dc996f4f32a811cbf80c7d1f77/trials/candidate_0003/technology/results.json) · [STA logu](../artifacts/ec05/20261207-matched-browser/engine/state/jobs/29c99a740d474a6a8c29b13189c2e070/runs/20261207T081646Z_c72499dc996f4f32a811cbf80c7d1f77/trials/candidate_0003/technology/sta.log).

Native kayıtlardaki sürümler Yosys 0.70+219, Verilator 5.053, EQY v0.70-1-gfb8b211, SBY v0.70-9-g79fc9ed, Bitwuzla 0.9.1 ve OpenSTA 3.1.0. Kullanılan komutlar, işlem dönüş kodları, süreler ve ilgili girdi SHA'ları deney JSON'larında kayıtlı.

## Ayrı popcount negatif kontrolü

EC-04'teki kaynak ve negatif aday snapshot'ları aynı SHA ile yeniden kullanıldı. Yeni EQY tarifi iç sinyal eşleştirmesini kapatıp yalnız arayüz denetiminden geçen `in_i` ve `result_o` portlarını eşleştirdi. Araç `matched.ids` kaydıyla eşleşmeleri doğruladı ve tam 32 bit `in_i=3263836320` tanığını üretti. Yeni EQY sonucu `FAIL`. Özgün RTL replay `PASS` ve referans/adaya ait `result_o` değerleri sırasıyla 10/62. Eksik bit doldurma, iç state zorlama veya eski kayıt değişikliği yapılmadı. EC-04 `UNKNOWN` sonucu kendi tarifi altında geçerli. Pilot kurtarma tarifi genel EQY varsayılanını değiştirmez. [Özet ve SHA kayıtları](../artifacts/ec05/20261207-popcount-primary-verified/summary.json) · [EQY](../artifacts/ec05/20261207-popcount-primary-verified/trials/candidate/top-ports.log) · [Tanık](../artifacts/ec05/20261207-popcount-primary-verified/trials/candidate/eqy/strategies/cv32e40p_popcnt.result_o/simple/trace.vcd) · [Referans replay](../artifacts/ec05/20261207-popcount-primary-verified/trials/candidate/replay_reference.log) · [Aday replay](../artifacts/ec05/20261207-popcount-primary-verified/trials/candidate/replay_candidate.log).

## Arayüz ve çalıştırma

Optimization Studio izinli profilleri kullanır. Candidate Explorer, AI Activity ve RTL Editor; kaynak kökeni, bölge, dönüşüm ailesi, ABSTAIN gerekçesi ve mevcut gerçek EDA aşamalarını gösterir. Dosya, serbest model, rehberli model, deterministik ve onarım kökenleri gösterilebilir. ABSTAIN satırı aday olarak listelenmez. Tarayıcı koşusunda dış istek ve tarayıcı hatası görülmedi. Bağımsız karşılaştırma denetimi 60 API kanıtı ile sekiz ekran görüntüsünü kontrol etti. [Tarayıcı özeti](../artifacts/ec05/20261207-matched-browser/browser-summary.json) · [Adaylar](../artifacts/ec05/20261207-matched-browser/candidates.png) · [Aktivite](../artifacts/ec05/20261207-matched-browser/activity-deterministic.png) · [RTL Editor](../artifacts/ec05/20261207-matched-browser/editor.png).

Tamamlanan işin SQLite kopyasında ek bir tarayıcı kontrolü yürütüldü. Deterministik çekilme deneme olarak etiketlendi, gerekçesi görüntülendi ve orijinal sonucun SHA-256 bağı korundu. [Son Candidate Explorer görüntüsü](../artifacts/ec05/20261207-ui-abstention-verified/abstention.png) · [Salt okunur sonuç kontrolü](../artifacts/ec05/20261207-ui-abstention-verified/summary.json).

```bash
source scripts/environment.sh
node frontend/tests/browser-region-study.mjs artifacts/ec05/browser-reproduction ec05
"$RTL_ENGINE_PYTHON" -m scripts.audit_transformation_study artifacts/ec05/browser-reproduction
"$RTL_ENGINE_PYTHON" -m scripts.run_popcount_primary_replay \
  artifacts/ec04/20261207-controls-verified/test_region_edits_go_through_r2/runs/20261207T064234Z_9ada727a3e084994920dc484a1bd4eea/results.json \
  artifacts/ec05/popcount-reproduction
node frontend/tests/workbench.test.js
bash scripts/run_checks.sh
```

Tarayıcı koşuları Playwright 1.57.0 ve Chromium ile çalıştırıldı. Gerekirse `RTL_PLAYWRIGHT_MODULE` ile Playwright, `PLAYWRIGHT_BROWSERS_PATH` ile Chromium konumu verilebilir. Deney kendi yerel servisini ve yeni SQLite iş/veri dizinini açar. Arayüzden elle çalışmak için mevcut model launcher'ı `"$RTL_ENGINE_PYTHON" -m scripts.run_workbench_models --ec05 --output artifacts/ec05/local-workbench` kullanılabilir.

## Tam regresyon

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. **778 Python testi** (762 önceki, 16 yeni), **15 JavaScript testi** ve **22 Chromium rotası** geçti. Pytest XML'de hata, başarısızlık ve atlama sıfır. Gerçek dosya tabanlı CV32E40P optimizasyonu, ALU işi, iptal ve artefakt görüntüleme tarayıcı regresyonunda korundu. Yeni pytest çalışma dizini ayrı bir koşu dizinine yazıldı ve yerinde saklandı. [Tam EDA özeti](../artifacts/validation/20261207T095050Z_2/summary.json) · [Python XML](../artifacts/validation/20261207T095050Z_2/pytest.xml) · [JavaScript logu](../artifacts/ec05/20261207-workbench-js.log) · [22 rota tarayıcı kanıtı](../artifacts/ec05/20261207-22-routes-verified/browser-summary.json).

Yedi teknoloji çiftinin metrikleri EC-04 ile birebir eşleşti. 14 mapped/binding PASS, yedi negatif kaynak replay'i ve 341 upstream dosya doğrulandı. Çekirdek generic hücre sayımları 24795/24938, lint tanı sayısı 236. Tarihsel 8.150 dosyadan 8.144'ü aynı. Bağımsız denetim yalnız bilinen altı tarihsel metadata uyuşmazlığı için kod 2 ve `ERROR` raporladı. CG-C `PARTIAL`. [Teknoloji ve tarihsel kayıt denetimi](../artifacts/validation/20261207T095050Z_2/ec05_regression_audit.json).

Canlı modelle eşzamanlı çalışan ilk odaklı testte eski popcount pozitifinin 40 s aday bütçesi doldu. Tam koşuda aynı bütçe ve proof sözleşmesiyle pozitif aday ölçüldü, negatif adayın eski `UNKNOWN` sonucu korundu. Slang test fikstüründe kaynak dosyasının AST konumuyla eşleşmesi için göreli girdi yolu kullanıldı.

## Sıradaki mühendislik işi

Modelin teklif ettiği ifadelerin neden kaynak kopyasına döndüğünü ölçmek için, aileye göre uygunluk durumunu görünür tutan ayrı ve sabit bütçeli bir çalışma yap. Rehberli kol için en az bir geçerli dönüşüm bulunan bölgeleri önceden tanımla ve aynı bölgeleri bütün model karşılaştırma kollarına ver. Opere edilecek ifade üstündeki biçimlendirme kararlarını kısıtlayan aday sözleşmesini, mevcut serbest ifade kontrollü karşılaştırmasında değerlendir. Deterministik dört adaydan birinin kazanması, olası başka bölgeler ve decoder konfigürasyonları için ölçüm gereğini kaldırmaz. CG-C PARTIAL ve SCI-E yöntemi açık.
