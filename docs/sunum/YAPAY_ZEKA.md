# Yapay zekâ nasıl kullanılıyor?

Model, izin verilen proje bağlamını alır. Örneğin devredeki bir seçimin hangi bölgeye ait olduğunu, ölçülen alanı ve kabul edilen kısıtları görebilir. Motor modelin yanıtını biçim ve kapsam açısından kontrol eder. Kabul kararı matematiksel doğrulama ile gerçek araç ölçümlerine dayanır.

```mermaid
flowchart TD
  A["Projeyi yükle"] --> B["Kaynağı incele"]
  B --> C["Referansı ölç"]
  C --> D["AI önerisi veya hazır aday"]
  D --> E["Adayı oluştur"]
  E --> F{"Matematiksel doğrulama geçti mi?"}
  F -->|Evet| G["Gerçek alan ve zamanlama ölçümü"]
  F -->|Fark veya tamamlanmamış ispat| H["Adayı reddet ve durumu kaydet"]
  G --> I{"Hedef iyileşti ve kısıtlar sağlandı mı?"}
  I -->|Evet| J["Adayı kabul et"]
  I -->|Hayır| K["Referansı koru"]
```

## Roller

| Rol | Somut görev |
|---|---|
| Analyzer — Analizci | Kaynak ve ölçüm bağlamını özetler. Hedef seçiminde kullanılabilecek bilgileri yorumlar. |
| Generator — Üretici | İzin verilen bir devre değişikliğini önerir. Yüklenen kullanıcı projesinde mevcut tip denetimli bölge ve dönüşüm kataloğundan seçim yapar. |
| Reviewer — İnceleyen | Olası sorunları işaretler. Görüşü ispat kararını değiştirmez. |
| Repairer — Onarıcı | Uygun iş akışında yeniden üretilmiş karşı örneğe bakarak düzeltme önerir. |
| Ranker — Sıralayıcı | Adaylar için sıra önerir. Seçim, doğrulama ve ölçüm politikasına bağlıdır. |
| Reporter — Raporlayıcı | Kayıtlı sonuçları özetler. Ölçüm ve ispat kayıtlarının dayanağı araç çıktılarıdır. |

Modeller tek başına veya rol dağılımına göre sırayla çalışabilir. Bu, AI’daki birden çok göreve rol atamaya benzer. Yerel model seçenekleri arasında CPU veya NVIDIA CUDA çalışması vardır. GPU, modelin daha hızlı çalışmasına yardımcı olabilen donanımdır. Devrenin ölçülen veri varış süresi, modelin yanıt süresinden bağımsızdır.

## Dört farklı sonuç

1. **Çıkarım gerçekleşti.** Model test isteğini işledi ve bir yanıt döndürdü.
2. **Geçerli öneri oluştu.** Yanıt, izin verilen biçim ve değer aralığına uydu. `ABSTAIN` modelin öneri sunmamasıdır.
3. **Aday doğrulandı.** Özgün devre ile değiştirilmiş devrenin davranışı ilgili kapsamda eşdeğer bulundu.
4. **Ölçülmüş iyileşme oluştu.** Aynı koşullardaki gerçek ölçümler, adayın seçilen hedefte daha iyi olduğunu gösterdi.

Bir seçici devre deneyinde model çağrısı ve ispat başarılı oldu. Ölçümler eşit kaldığı için özgün tasarım seçildi. Kurulu Qwen 0.5B CPU ve 0.5B/1.5B CUDA ile sentetik çıkarım da doğrulandı. [Sonuçlar ve gerçek kanıtlar](SONUCLAR.md)

Yerel model rotası kaynak dosyayı uzak bir servise göndermez. Yeni sağlayıcı ve bulut arayüzlerinin kapsamı teknik kayıtta belirtilir. [Modeli açma adımları](UYGULAMA_KULLANIMI.md#yerel-modeli-ve-iş-akışını-ayarlama) · [Model deneyini yapın](ORNEK_DENEYLER.md#deney-b--yerel-yapay-zekâyı-kullanma)
