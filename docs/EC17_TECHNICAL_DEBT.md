# EC-17 teknik borç kaydı

Tahmini kapanış maliyetleri mevcut kanıt ve gereken ayrı deneylere göre nitel olarak verildi. P1/P2 sınıfı kendi kapsamındaki native kabul şartlarını değiştirmez.

| Yükümlülük | Öncelik ve durum | Kök neden, etki ve kapanış maliyeti |
|---|---|---|
| HTTP instance işi | P0, kombinasyonel profil için kapandı | Statik impact planı kuyruğa bağlı değildi. Bağlı plan, iş kuyruğu, native proof ve ZIP reimport eklendi. Shared, Instance-specific ve Hybrid gerçek HTTP ile geçti. |
| Altı tarihsel metadata | P2, aynı ERROR | İlk SHA’ya bağlanan altı komut meta dosyası eski kayıt yarışında yeniden yazılmıştı. Exact yedek bulunmadan geçmiş düzeltilemez. Bilinen altı fark açık tutulur, yeni kayıtlarda exclusive claim geçerlidir. Maliyet düşük görünse de birebir kurtarma eksik yedeğe bağlı. |
| Chromium BODY/focus | P1, hedefli düzeltme kabul edildi | Render odaktaki DOM elemanını kaldırabiliyor ve sabit ID bulunmadığında odak BODY’ye düşüyordu. Yeni render uygun eş ID’yi veya workspace odağını geri verir. İki bağımsız Chromium kabulü geçti. |
| EQY çıkış biti alias’ı | P1, UNKNOWN güvenli davranış | Dört lane ortak girişlerle kurulduğunda EQY partition’ı başka çıkış bitini yapay girişte kesti. Özgün RTL replay’inde fark görülmedi ve iş aday seçmedi. Bağımsız girişli yeni fikstür geçti. Genel alias partition kapsamı için ayrı proof bölme çalışması gerekir. Orta. |
| Kritik yol RTL ifadesi | P1, UNRESOLVED | ABC mapping, optimizasyon ve flatten sonrası yapısal kaynak eşlemesi kayıplı. EC-10 ölçüm/pin grafiği ve instance bağı geçerli. İfade düzeyi kesinlik için ek correspondence kanıtı gerekir. Orta/yüksek. |
| Tam çekirdek RTL→mapped | P1, PARTIAL | Yerel source→generic yükümlülüklerin bazıları TIMEOUT, multiplier kesiti PARTIAL. Uçtan uca core bağının kabulü için bu zincir kapanmalı. Yüksek. |
| 82-bit feedback | P1, PARTIAL | Reset/sampling lemaları ve sınırlı base case sürekli feedback tümevarımını kurmadı. Assert tabanlı sound decomposition ve yerel closure gerekir. Yüksek. |
| CG-C | P1, PARTIAL | Gated-clock ve latch’e bağlı kaynak/native event ilişkisi için tam bileşimsel tümevarım yok. CG-A/B ve izole CG-D/E kapsamları geçerlidir. Yüksek. |
| PicoRV32 lint ve mapped | P1, ERROR / UNKNOWN | Strict lint ve sıralı kabul sözleşmesi açık. Mapped üst portlarda X. Upstream smoke ve native EQY’nin kapsamı ayrı. Orta/yüksek. |
| Aktivite tabanlı güç | P1, eksik | Gerçekçilik için temsilî giriş/clock yükü, bağlı SAIF/VCD ve ortak teknoloji/ölçüm koşulu gerek. Vectorless sonuç tanısaldır. Orta. |
| DRC, short ve capacitance | P1, FAIL | Sınırlı native DRT sonrası bağlantılı routed sonuçlar var. EC-12 ihlalleri sign-off’u engelliyor. Floorplan/placement/routing bütçesi ve yeni paired closure deneyi gerekir. Yüksek. |
| Antenna ve fiziksel sign-off | P1, eksik | Kapsamlı antenna/DRC, çoklu corner, RC ve fiziksel kabul kısıtları kapanmadı. Sentez sonrası STA ve tek tipik köşe bunun yerine geçmez. Yüksek. |
| Remote/cloud canlı inference | P2, NOT_RUN | Protokol, onay ve SSRF testleri var. Canlı kabul için izinli endpoint ve ücret/veri izni gerekir. Operatör girdilerine bağlı, ardından düşük/orta. |

Tam çekirdek, güç ve fiziksel kapanış koşulları 27 Aralık modül demosundaki ölçüm kapsamını genişletmez. Fiziksel tasarım veya tam çekirdek yayına alınacaksa ilgili P1 maddeleri teslim kapısı olur. [EC-09 R2](EC09_R2_BOUND_FULL_CORE_PROOF.md) · [EC-10 kaynak izi](EC10_CRITICAL_PATH_MULTIMODULE.md) · [EC-12 fiziksel sonuçlar](EC12_POST_ROUTE_PHYSICAL_PPA.md) · [EC-13 IP kapsamı](EC13_GENERAL_PURPOSE_IP_VALIDATION.md)
