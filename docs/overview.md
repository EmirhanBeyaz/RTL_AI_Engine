# Proje özeti

RTL AI Engine; RTL/IP projelerini analiz eden, optimizasyon bölgelerini hedefleyen, adayları formel doğrulama ve tekrarlanabilir ölçümden geçiren genel bir EDA araştırma platformudur. Mimari RISC-V'ye bağımlı olmayacak; CV32E40P ilk gerçek işlemci test platformudur.

## Kalıcı kararların kaynağı

- [PROJECT_SCOPE](PROJECT_SCOPE.md): çalışan yetenekler, sekiz haftalık kabul kapsamı, RTL/single-core/multicore ve bahar hedefleri.
- [RESEARCH_CONTRACT](RESEARCH_CONTRACT.md): özgünlük, matematiksel model, baseline, ablation, istatistik ve SCI-E araştırma koşulları.
- [MULTICORE_FEASIBILITY](MULTICORE_FEASIBILITY.md): mevcut kodun sınırları ve gerçek IP/2–4 çekirdek hedeflerine geçiş kapıları.
- [AGENTS](../AGENTS.md): sonraki geliştirmelerde bu kararların korunması.

## Üç değerlendirme seviyesi

| Seviye | Hedef | Bugünkü durum |
|---|---|---|
| RTL modülü | Blok analizi, aday üretimi, proof, sentez ve uygun alan/gecikme ölçümü | Kombinasyonel/senkron proof ve Nangate45 alan/STA; ayrı koşullu asenkron proof/replay var; otomatik üretici yok |
| Single-core | Önce CV32E40P'de seçilmiş modül, ardından ilgili entegrasyon ve ölçüm | Popcount/OBI/decoder blok kanıtları; decoder için tek dosya değişimli çekirdek derleme/sentez ve bağlantı fizibilitesi var; tam çekirdek proof/PPA yok |
| Multicore | Önce 2/4 çekirdek pilotu; sonra PULP/Snitch değerlendirmesi; çekirdek içi ve paylaşımlı blok deneyleri | Fizibilite aşaması; uygulanmadı |

Son genişletilmiş kontrolün sayıları ve gerçek kapsamı [doğrulama raporunda](validation_results.md) ve [son deney indeksinde](../artifacts/validation/latest.json) bulunur. Blok PASS tam çekirdek/cluster PASS değildir. Generic hücre sayısı fiziksel PPA veya uygulama hızlanması değildir.

1 Kasım durum-sınırı aşaması: 341 test, yedi aynı metrikli PPA çifti/14 mapped PASS korundu. [Durum sınırı paketi](STATE_BOUNDARY_VALIDATION.md) ortak-Q yerel geçiş lemaları ve sonlu reset prefix'i için PASS verdi; taze doğrudan core proof TIMEOUT, CG-C PARTIAL kaldı. Açık sonraki doğrulama işi saat-geçmişi/latch bileşimini sınırsız bir ispatta kapatmaktır. Algoritma/LLM/UI/RAG veya multicore uygulamasına geçilmedi.

## Yapay zekânın rolü

`Referans proje + hedefler → aday üretimi → lint/formal → sentez/ölçüm → strateji kararı → rapor`

Sunucu/kurum içi LLM, bulut API anahtarı ve yerel LLM ortak aday üretici arayüzünü kullanacak. Üç adaptör henüz uygulanmadı. Model kod önerir; kabul gerçek proof ve ölçümle yapılır. Yerel/kurum içi kipte otomatik bulut fallback olmayacak.

## Akademik hedef ve sonraki adım

SCI-E başvurusunu destekleyebilecek özgün algoritma ve deneysel araştırma uzun vadeli temel hedeftir. Yayın, yenilik ve üstünlük garanti değildir. LLM/EDA entegrasyonu ve multicore desteği tek başına bilimsel katkı sayılmaz; algoritma seçilmedi.

Çok dosyalı/hiyerarşik örnekler, [sabit CV32E40P EDA pilotu](CV32E40P_PILOT.md), [senkron proof/replay](SEQUENTIAL_VALIDATION.md), [koşullu asenkron gerçek OBI blok kontrolü](ASYNCHRONOUS_VALIDATION.md) ve [dört Nangate45 alan/STA deneyi](PPA_VALIDATION.md) çalıştırıldı. Ölçüm tabanı küçük kombinasyonel/senkron bloklarda var. Aday/strateji ve sistem entegrasyonu işleri açıktır; tam multicore uygulaması başlatılmadı.

Ardından [gerçek sıkıştırılmış komut çözücüsü](CV32E40P_DECODER_PILOT.md) üç parametrede ölçüldü ve kontrol adayı FPU kapalı çekirdek snapshot'ında derleme/sentezden geçirildi. Diğer kaynaklar ve hedef bağlantılar korundu; alan hedefinde uygun iyileşme bulunmadı. O teslimin sonraki kapıları aşağıdaki post-map adımı ve ayrı core/gated-clock sözleşmesiydi. Blok PASS veya generic hücre farkı sistem iyileşmesi sayılmaz.

Sonraki [post-map adımında](POSTMAP_VALIDATION.md) yedi konfigürasyonda 14 RTL→netlist PASS, gerçek bozulmuş mux/FF FAIL/replay ve ilk hash bağı doğrulandı; 209 test geçti. Ölçüm v6 bu kapıyı zorunlu tutar. 31 Ekim [CG-A model kapısı](CLOCK_GATE_VALIDATION.md) ve ardından [CG-B izole sleep/gate](SLEEP_UNIT_VALIDATION.md) tamamlandı. CG-B tam kontrolü 264 test ve aynı yedi ayarda 14 mapped PASS verdi; karşılaştırılabilir referans/aday teknoloji metrikleri korundu. Ardından [CG-C envanter/decoder fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) uygulandı; o aşamadaki tam kontrol 288 test ve 14 mapped PASS verdi. CG-C PARTIAL kalır; ardından [bütün-top olay deneyi](CORE_EVENT_VALIDATION.md) cover/özgün kaynak replay ve gerçek negatif FAIL verdi, sınırsız proof TIMEOUT kaldı. Sonraki iş tümevarım/backend fizibilitesidir. Tam çekirdek/teknoloji ICG/clock duruşu ve sistem kabulü açık kalır.

Çalışan bileşenler [mimaride](architecture.md), komutlar [geliştirme belgesinde](development.md), değişken kaynak/hipotezler [araştırma notlarında](research_notes.md) açıklanır.

1 Kasım sonraki ana motor devamı: [native JSON/global-FF backend'i](NATIVE_MODEL_VALIDATION.md), init ve ilk-input SHA bağlarını koruyarak EDARunner içinde çalışır. O aşamadaki temel kontrol 366 test ve yedi aynı PPA çifti/14 mapped PASS verdi. Genel RTL giriş veya source/core kabul sınırı genişletilmedi; kaynak normalizasyonu ve sınırsız saat-geçmişi/latch bileşimi açıktır.

8 Kasım: [kaynak/native origin ve davranışsal köprü](NATIVE_ORIGIN_VALIDATION.md), ilk kaynak/araç/tarif bağı ile davranışsal kontrolü ayrı ana motor fazları olarak uygular. Yeni tam kontrol 392 test, yedi aynı metrikli PPA çifti/14 mapped PASS verdi. Sayaç ve izole sleep bridge PASS; gerçek core origin PASS/bridge TIMEOUT. Sınırsız core qualification ve event-history/latch bileşimi açıktır; CG-C PARTIAL, algoritma seçilmedi.

8 Kasım EC-01 devamı: [native proof tanısı ve çıkış yükümlülükleri](EC01_CORE_FORMAL_DIAGNOSTICS.md) aynı varsayımlarla ayrı SBY görevleri çalıştırır; kabulü otomatik değiştirmez. Yeni tam kontrol 428 test, yedi aynı PPA çifti/14 mapped PASS; geniş feedback konilerinde core TIMEOUT, CG-C PARTIAL kalır.
