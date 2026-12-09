# EC-08 — Kısıtlı EDA bütçesinde RTL aday sıralaması

8 Aralık 2026. Amaç, aynı kaynak bağlamından üretilen tip denetimli adaylar arasından az sayıda native EDA işiyle iyi değişikliği bulmaktır. Araştırma sorusu, LLM sıralamasının mevcut yapısal sıralamaya ve rastgele seçimlere katkısıdır.

**Sonuç · INCONCLUSIVE.** Model sekiz çağrıda sekiz kez çekildi. Bu protokolde pratik optimizasyon katkısı gözlenmedi ve sıralama kalitesi ölçülemedi. Yapısal yöntem decoder havuzunun optimumunu ilk denemede seçti. Popcount havuzunda tek kısıt-içi ölçüm değeri oluştu.

## Ölçümden önce sabitlenen tasarım

| Modül | Aday | Aileler | Alan üst sınırı |
|---|---:|---|---:|
| CV32E40P RV32IMFC compressed decoder | 15 | Boyutlu sıfır/tüm-bir karşılaştırmasını reduction'a indirme | 255 µm² |
| CV32E40P popcount | 5 | Bir bitlik yarım toplayıcı açılımı, sıfır genişletilmiş eşit genişlikli toplamada operand sırası | 160 µm² |

İki blok sabit CV32E40P v1.8.3 kaynaklarını kullanır. Decoder için FPU=1 ve ZFINX=0. Popcount parametresizdir. İki referans ayrı değerlendirilir. Mevcut Nangate45 typical, aynı 10 ns kombinasyonel SDC, min setup/hold slack ve en çok 5 ns varış kısıtları korunur. Decoder'ın mevcut 255 µm² alan limiti aynıdır. Popcount için 160 µm² üst sınırı EC-08 ölçümünden önce tanımlandı. Amaç kısıtları sağlayan en küçük post-synthesis data arrival değeridir.

Slang ve gerçek top portlarına bağlanan kaynak kataloğu, tek başına uygulanabilen her tip denetimli dönüşümü üretir. Üretilen kaynak hedefi SHA-256 ile tekilleştirilir. Aynı metni başka konumda değiştirmek farklı RTL baytı üretiyorsa ayrı adaydır. Aynı netlist veya aynı ölçümün birden çok kaynak düzenlemesinden çıkma olasılığı sonuçta ayrıca değerlendirilir. Popcount'un generate gövdesindeki tek bir kaynak düzenlemesi bütün ilgili elaborated örnekleri değiştirebilir. Bunlar ayrı adaylara çoğaltılmadı. Yarım toplayıcı açılımının doğrulama kapsamı iki değerli girişlerdir. Genel decoder ve `ff_one` ön lint taramasında kapsam dışında WIDTH ve diğer tanılar çıktı. Mevcut lint sözleşmesi gevşetilmedi. [Kilitli havuz ve bütçeler](../artifacts/ec08/20261208-ranking/pre-registration.json) · [Decoder kataloğu](../artifacts/ec08/20261208-ranking/compressed_decoder/candidate-catalog.json) · [Popcount kataloğu](../artifacts/ec08/20261208-ranking/popcount/candidate-catalog.json) · [Ana decoder lint](../artifacts/ec08/20261208-module-screening/decoder-lint.log) · [ff_one lint](../artifacts/ec08/20261208-module-screening/ff-one-lint.log).

- **A** beş sabit seed ile tam bir rastgele sıralama. **B** değişen operatörün tahmini mantık tasarrufu, elaborated örnek sayısı, çıkış ve guard etkisi, statik fanout ve kontrol derinliğine göre kaynak odaklı sıralama. Salt operand değişimi için kapı tasarrufu öngörülmez. Önceki PPA değerleri B'ye de verilmez.
- **C** her modülde Qwen2.5-Coder 1.5B Instruct Q4_K_M ile dört CPU çağrısı. İlk iki çağrı aynı seed, son ikisi farklı seed. Model bütün adaylara 1–5 önceliği verir veya `ABSTAIN` döndürür. Eşit önceliklerde sabit katalog sırası kullanılır. Model yalnız arayüz, alan üst sınırı ve kaynak/yapı özelliklerini görür. Referansın ölçülen alanı, eski rank'ler, EC-05/06/07 kanıtları ve bu deneyin ölçümleri isteme girmez. İstekler, yanıtlar, süreler ve tokenlar saklanır.
- **D** dondurulmuş katalogdaki bütün gerçek adayları ölçer. A/B/C aynı beş-aday tavanı ve aday başına 110 s kullanır. K=1 ve K=3, aynı gerçek sıralı işin ilk bir ve ilk üç adayının gözlemidir. Ayrı tekrar olarak sayılmaz. K=5 popcount'ta havuzun tamamına eşittir. `ABSTAIN` EDA ödeneğini tüketmez ve diğer kollardan gizli aday devralmaz. Sıralama kararları ölçüm öncesinde kilitlenir. [Sıralama kilidi](../artifacts/ec08/20261208-ranking/ranking-lock.json).

## Metrikler ve kabul

- Best-of-K, referans ve uygun kapsamda kanıtlanmış, alan ve zamanlama kısıtlarını geçen ilk K adayın en iyi data arrival değeridir. İyileşme bulunmazsa referans korunur. Optimality gap, bu sayı ile D'nin aynı katalog ve kısıtlar altındaki en iyi değeri arasındaki ns ve yüzde farkıdır.
- Top-K recall, seçilen ilk K kimliği ile exhaustive ilk K kümesinin kesişimidir. K'ncı değerde berabere kalan bütün adaylar exhaustive kümeye dahil edilir. Payda, bu genişletilmiş kümenin gerçek büyüklüğüdür. Ranking correlation, exhaustive ölçümü geçerli ve kısıt içinde olan adaylar üzerinden Kendall τ-b ile hesaplanır. Beraberlikler ve tanımsız oranlar saklanır.
- Formel başarı paydası gerçek EQY çalıştırmalarıdır. İyileşme paydası bütçe içindeki tüm aday denemeleridir. EDA değerlendirme sayısı, gerçek aday EDA'sına giren denemeleri gösterir. `PASS`, `FAIL`, `UNKNOWN`, `TIMEOUT`, `ERROR`, `ABSTAIN` ve ölçülmeyen aşamalar ayrı kaydedilir.
- Ranking süresi, model çağrısı, token, EDA süresi ve toplam koşu duvar saati ayrı ölçülür. Ortak katalog hazırlığı ve bir kez açılan yerel model servisinin açılış süresi kol sürelerine dağıtılmadı. Time-to-best sıralama süresine native koşu başlangıcından en iyi adayın tamamlanmasına kadar geçen süreyi ekler. Referansın korunduğu koşuda ilk deneme başı referans hazır oluşunun üst sınırı olarak kullanılır. Çekilmede doğrulanmış aday ve time-to-best yoktur. Modelin ilk çağrısı ile sonraki prefix-cache çağrılarının süreleri ayrı kaydedilir.
- Kayda değer ayırt edicilik için üç farklı kısıt-içi arrival değeri ve adayların yarısından azının optimuma bağlanması önceden şart koşuldu. Tam taramada çözülmemiş doğrulama veya ölçüm durumu kalırsa görülen en iyi sonuç kesin optimum olarak kullanılmaz. Bütün PPA sonuçları blok ve dondurulmuş aday havuzu kapsamındadır.

## Compressed decoder sonucu

Tam taramada 15/15 EQY ve mapped/binding PASS. Alan ve zamanlama kısıtlarını 12/15 aday karşıladı, 9/15 aday seçilebilir iyileşme üretti. Havuzun en iyi varış değeri **0,648357 ns**, başlangıç **0,719303 ns**. Altı aday optimumda berabere. Varış kazancı %9,86, en iyi adaylardan `c01` alanı 250,838 µm². Altı farklı kısıt-içi arrival değeri gözlendi.

| Kol | K=1 best / gap | K=3 best / gap | K=5 best / gap | Optimumu yakalayan tekrar K=1 / 3 / 5 |
|---|---|---|---|---|
| A · Rastgele, beş seed medyanı | 0,709816 ns / %9,48 | 0,648357 ns / %0 | 0,648357 ns / %0 | 2/5 · 5/5 · 5/5 |
| B · Yapısal | 0,648357 ns / %0 | 0,648357 ns / %0 | 0,648357 ns / %0 | 1/1 · 1/1 · 1/1 |
| C · Model, dört çağrı | 0,719303 ns / %10,94 | 0,719303 ns / %10,94 | 0,719303 ns / %10,94 | 0/4 · 0/4 · 0/4 |

C satırı çekilme sonrası korunan referansı gösterir. Bu satırda aday ölçümü sıfır. A'nın Top-K recall kesri payları K=1,3,5 için sırasıyla 0–1, 1–3 ve 1–5, payda her bütçe için 6. B için 1/6, 2/6 ve 2/6. C için pay 0, payda 6. A'nın Kendall τ-b değeri −0,174 ile +0,522 aralığında, medyan +0,104. B +0,453. C sıra üretmediği için korelasyon boş.

B optimuma ilk adayla yaklaşık **5,403 s** içinde ulaştı. A'nın K=3'te optimuma ulaşma süresi 5,322–11,357 s. D'nin 15 adaylık toplam koşusu 47,899 s. Tek-aday bütçesinde beş rastgele sıradan ikisi optimumu ilk sıraya yerleştirdi. Yapısal kol ilk adayında optimumu seçti. Bu fark, havuz tekrarı olmayan beş rastgele seed gözlemiyle sınırlıdır.

15 adayın altısı optimuma bağlı olduğundan, tam taramadan hesaplanan eşit olasılıklı rastgele sıralamanın optimumu ilk K adayda görme olasılıkları K=1,3,5 için sırasıyla %40,0, %81,5 ve %95,8. Bunlar sonlu havuz için kombinatoryal olasılıklar. Gözlenen beş seed'e ek deney veya model üstünlüğü kanıtı sayılmaz.

## Popcount sonucu

Tam taramanın 5/5 adayı EQY, mapped proof ve artefakt bağını geçti. Yarım toplayıcı açılımı 1,062130 ns ve **196,042 µm²** verdi. 160 µm² sınırı aşıldığı için seçim dışı kaldı. Dört operand düzenlemesi referansla aynı **1,071197 ns / 157,206 µm²** değerindeydi. Bu nedenle K=1,3,5'te bütün kollar için uygulanan seçim sonucu **referans**, gap %0. Sıralama başarısı bu eşit PPA değerlerinden ayırt edilemedi. Popcount `INCONCLUSIVE`; Kendall τ-b bütün kollarda tanımsız.

Top-K recall paydası bütün bütçelerde dört bağlı aday. A'da K=1,3,5 için pay aralıkları sırasıyla 0–1, 2–3 ve 4. B'de sırasıyla 0/4, 2/4 ve 4/4. C'de 0/4. K=5, bu modülde tam taramaya eşit maliyet taşır.

## EDA ve model maliyeti

| Modül | Kol | Gerçek aday EDA sayısı | EQY / mapped PASS | Doğrulanmış iyileşme | Model çağrısı | Toplam duvar saati |
|---|---|---:|---:|---:|---:|---:|
| Decoder | A · beş tekrar | 25 | 25 | 17/25 | 0 | Tekrar başına 17,354–17,476 s |
| Decoder | B | 5 | 5 | 3/5 | 0 | 17,626 s |
| Decoder | C · dört tekrar | 0 | 0 | — | 4 | 17,053 s toplam |
| Decoder | D | 15 | 15 | 9/15 | 0 | 47,899 s |
| Popcount | A · beş tekrar | 25 | 25 | 0/25 | 0 | Tekrar başına 126,943–127,558 s |
| Popcount | B | 5 | 5 | 0/5 | 0 | 127,892 s |
| Popcount | C · dört tekrar | 0 | 0 | — | 4 | 8,023 s toplam |
| Popcount | D | 5 | 5 | 0/5 | 0 | 127,640 s |

80 gerçek aday değerlendirmesinin tamamı EQY ve mapped/binding PASS aldı. Aday doğrulamasında FAIL, UNKNOWN, TIMEOUT ve ERROR sayıları sıfır. Sekiz model çağrısında doğrulanmış yapılandırılmış sonuç `ABSTAIN`. Toplam model süresi **25,076 s**, giriş/çıkış **13.308 / 128 token**. Aynı-seed çağrılar iki modülde de aynı çekilme kararı verdi. Bunlar sıralama tekrarlanabilirliği ölçümü değildir. Decoder ve popcount için ilk çağrı 15,444 s ve 6,581 s sürdü. Sonraki çağrılar prefix cache etkisiyle yaklaşık 0,48–0,54 s sürdü.

Tüm aday yolları, gerçek formal ve teknoloji kararları, K bazında gap/recall, sıralama korelasyonu ve time-to-best çıktı JSON'undadır. Bağımsız denetim sekiz gerçek istemi ölçümsüz kaynak kataloğuna, 14 EDA işini sıralama kilidinden sonraki zaman damgalarına, 80 adayın kanıtını da 1.040 native artefakt girişine bağladı. Tekrar ölçülen adayların sonuçları tam taramayla birebir aynıydı. [Tam karşılaştırma](../artifacts/ec08/20261208-ranking/comparison.json) · [Aday ve istem kanıt denetimi](../artifacts/ec08/20261208-ranking/independent-evidence-audit.json).

## Tekrarlama

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.run_ec08_ranking prepare artifacts/ec08/reproduction
"$RTL_ENGINE_PYTHON" -m scripts.run_ec08_ranking run artifacts/ec08/reproduction
bash scripts/run_checks.sh
node frontend/tests/workbench.test.js
```

Model koşusu kapalı yerel llama.cpp ve sabit model dosyasını kullanır. Çalıştırma mevcut deney dizinini tekrar yazmayı reddeder. Tam çekirdek geçişi ayrı teknik değerlendirmede ele alınır. [Çekirdek entegrasyon durumu](EC08_CORE_INTEGRATION_STATUS.md).

## Regresyon

`bash scripts/run_checks.sh` kod 0 ve `PASS_WITH_WARNINGS` ile tamamlandı. **794 Python testi** (788 önceki, 6 yeni), **15 JavaScript testi** ve **22 Chromium rotası** geçti. Pytest hata, başarısızlık ve atlama sayısı sıfır. Yedi teknoloji karşılaştırması EC-07 ile birebir eşleşti. 14 mapped/binding PASS, yedi özgün negatif replay ve 341 upstream dosyanın bütünlüğü doğrulandı. 8.144 tarihsel dosya aynı. Bağımsız denetimin kod 2 ve `ERROR` sebebi aynı altı tarihsel metadata uyuşmazlığıdır. CG-C `PARTIAL`. [Tam koşu](../artifacts/validation/20261208T125842Z_2/summary.json) · [Pytest XML](../artifacts/validation/20261208T125842Z_2/pytest.xml) · [Bağımsız regresyon denetimi](../artifacts/validation/20261208T125842Z_2/ec08_regression_audit.json) · [22 rota](../artifacts/ec08/20261208-22-routes/browser-summary.json) · [Kanıt SHA listesi](../artifacts/ec08/evidence.sha256).
