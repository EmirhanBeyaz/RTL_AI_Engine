# CV32E40P sıkıştırılmış komut çözücüsü ve entegrasyon fizibilitesi

Bu belge 196 testlik decoder/v5 tesliminin tarihsel raporudur. Sonraki zorunlu post-map/v6 geliştirmesi ve güncel 209 testin kanıtları [POSTMAP_VALIDATION](POSTMAP_VALIDATION.md) içindedir. Eski koşuların ham sonuçları değiştirilmedi.

27 Ekim 2026. Gerçek paketli blok üç parametre ayarında formal ve Nangate45 alan/STA akışından geçirildi. FPU kapalı çekirdek snapshot’ında tek dosyalık kontrol değişimi lint/elaborasyon/generic sentez ve isimlendirilmiş bağlantı denetiminden geçti. **Optimizasyon iyileşmesi bulunmadı; referans korundu.** Tam çekirdek eşdeğerliği, ISA doğrulaması ve çekirdek teknoloji PPA’sı `NOT_RUN`.

Son tam kontrol: **196 test geçti; 0 hata, 0 atlama**. Pytest çıktısı: `196 passed in 89.01s (0:01:29)`. Önceki 171 test ve 25 yeni kontrol aynı akışta çalıştırıldı. Toplu sonuç, çekirdeğin mevcut 236 lint tanısı ve bloktaki açık paket tanıları nedeniyle `PASS_WITH_WARNINGS`; temiz lint değildir.

[Pytest logu](../artifacts/validation/20261027T154055Z_3/pytest.log), [JUnit](../artifacts/validation/20261027T154055Z_3/pytest.xml), [tam kontrol özeti](../artifacts/validation/20261027T154055Z_3/summary.json), [pilot sonuç JSON’u](../artifacts/platforms/cv32e40p_decoder/20261027T154258Z_8c8cd32a/results.json), [otomatik pilot özeti](../artifacts/platforms/cv32e40p_decoder/20261027T154258Z_8c8cd32a/REPORT.md).

## 1. Seçilen gerçek IP ve koşullar

Referans `third_party/cv32e40p/rtl/cv32e40p_compressed_decoder.sv`; resmî v1.8.3 commit `360d272898d81806be3377193870dbf83a3ea79f`. Bağımlılık `rtl/include/cv32e40p_pkg.sv` önce derlenir. Upstream kaynaklar değiştirilmedi; 341 dosyanın Git/SHA kilidi pilot öncesi/sonrası ve iki çekirdek koşusunda doğrulandı. Yerel varyantlar dosyanın lisans bildirimlerini korur.

32 bit `instr_i` girdisi ve `instr_o[31:0]`, `is_compressed_o`, `illegal_instr_o` olmak üzere 34 çıkış biti karşılaştırıldı. Proof belirlenen parametrelerde tanımlı bütün ikili girdiler içindir; illegal komutlarda da referansın çıkışları korunur. Bu, ISA/specification doğrulaması değildir.

Pozitif kontrol `(instr_i[1:0] != 2'b11)` ifadesini `~(instr_i[0] & instr_i[1])` olarak yazar. Negatif kontrol aynı bayrağı tersler. Bunlar hazır doğrulama kontrolleridir; seçilmiş özgün optimizasyon algoritması değildir.

Araçlar: OSS CAD Suite 2026-10-25, Yosys 0.70+219/5053d0e26, Slang plugin, EQY v0.70-1-gfb8b211, ABC 1.01, Verilator 5.053 devel ve OpenSTA 3.1.0/4af3c13079. Python 3.12.3/pytest 8.4.2; yeni araç veya sistem paketi kurulmadı. Her blok koşusunun `tool_versions.json` dosyası tam sürümleri ve komutları içerir.

Nangate45 typical 1.1 V/25 °C, aynı sabit Liberty SHA ve [ölçüm sözleşmesi](PPA_MEASUREMENT_CONTRACT.md) kullanıldı. Sanal saat 10 ns, giriş/çıkış max delay 0.2 ns, min 0 ns; giriş slew 0.05 ns, çıkış yükü 5 fF, setup uncertainty 0.05 ns/hold uncertainty 0 ns. Alan amacı arrival ≤5 ns ve setup/hold slack ≥0 ns ile sınırlıdır. Bu, başlangıç deney profilidir; üretim çipi şartnamesi değildir.

## 2. Blok formal ve gerçek ölçümler

| FPU / ZFINX | Formal pozitif / negatif | Generic hücre ref / aday | Teknoloji hücresi ref / aday | Alan µm² ref / aday | Arrival ns ref / aday | Seçilen |
|---|---|---:|---:|---:|---:|---|
| 0 / 0 | PASS / FAIL | 375 / 373 | 259 / 259 | 258.020 / 258.020 | 0.636938 / 0.669009 | reference |
| 1 / 0 | PASS / FAIL | 373 / 381 | 248 / 249 | 249.774 / 253.232 | 0.719303 / 0.669309 | reference |
| 1 / 1 | PASS / FAIL | 375 / 373 | 259 / 259 | 258.020 / 258.020 | 0.636938 / 0.669009 | reference |

Üç pozitif ve üç negatif kontrol gerçek EQY sonucudur. Negatiflerin özgün RTL replay’i PASS, sentez/teknoloji ölçümü SKIPPED kaldı. Altı ölçümde mapping ve STA tamamlandı; her tasarımda 34 setup, 34 hold yolu ve 34 farklı setup endpoint raporlandı. Yol adedi her endpoint için en kötü bir yoldur; tüm olası mantık yollarının sayısı değildir.

| FPU / ZFINX | Setup worst slack ns ref / aday | Hold worst slack ns ref / aday | Setup WNS ns ref / aday |
|---|---:|---:|---:|
| 0 / 0 | 9.113062 / 9.080992 | 0.040637 / 0.040498 | 0 / 0 |
| 1 / 0 | 9.030697 / 9.080691 | 0.041259 / 0.039577 | 0 / 0 |
| 1 / 1 | 9.113062 / 9.080992 | 0.040637 / 0.040498 | 0 / 0 |

Alan standart hücre toplamıdır; fiziksel çip alanı değildir. Arrival SDC giriş gecikmesini içerir; saf hücre/yol gecikmesiyle karıştırılmaz. Kritik span ve tam hücre yolu STA logundadır. FPU=0/ZFINX=0 referans kritik yol `instr_i[7] → instr_o[28]`, data span 0.436938 ns; aday `instr_i[7] → instr_o[18]`, span 0.469009 ns. Parazitik, post-route, sign-off veya güç sonucu yoktur.

FPU=0/ZFINX=0 ve FPU=1/ZFINX=1’de generic sayım azalsa da teknoloji alanı eşit, arrival daha yüksektir. FPU=1/ZFINX=0’da aday alanı artarken arrival azalır. Alan hedefinde üçünde de `optimization_success=false` ve referans korunur. Parametre ayarları farklı ölçüm koşullarıdır; aynı bağlam gibi `compare` ile karşılaştırılmaları reddedildi.

## 3. PASS/FAIL ve ham kanıtlar

| FPU / ZFINX | Deney ve bütün sonuçlar | EQY PASS | EQY FAIL | Referans mapping / STA | Aday mapping / STA |
|---|---|---|---|---|---|
| 0 / 0 | [20261027T154259Z_a510590f](../artifacts/experiments/runs/20261027T154259Z_a510590f/REPORT.md) | [log](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/boolean_control/equivalence.log) | [log](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/incorrect_flag/equivalence.log) | [Yosys](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/reference/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/reference/technology/sta.log) | [Yosys](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/boolean_control/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/boolean_control/technology/sta.log) |
| 1 / 0 | [20261027T154304Z_5ccd2b74](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/REPORT.md) | [log](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/boolean_control/equivalence.log) | [log](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/incorrect_flag/equivalence.log) | [Yosys](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/reference/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/reference/technology/sta.log) | [Yosys](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/boolean_control/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154304Z_5ccd2b74/trials/boolean_control/technology/sta.log) |
| 1 / 1 | [20261027T154309Z_53948f33](../artifacts/experiments/runs/20261027T154309Z_53948f33/REPORT.md) | [log](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/boolean_control/equivalence.log) | [log](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/incorrect_flag/equivalence.log) | [Yosys](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/reference/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/reference/technology/sta.log) | [Yosys](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/boolean_control/technology/mapping.log) / [STA](../artifacts/experiments/runs/20261027T154309Z_53948f33/trials/boolean_control/technology/sta.log) |

Gerçek EQY sonları `DONE (PASS, rc=0)` ve `DONE (FAIL, rc=2)`. [Özgün RTL karşı örneği](../artifacts/experiments/runs/20261027T154259Z_a510590f/trials/incorrect_flag/counterexample.json): `instr_i=0`; iki tasarımda `instr_o=66579`, `illegal_instr_o=1`, fakat `is_compressed_o=1/0`. Bu, illegal komut kodunda da çıkışların korunmasını isteyen referans eşdeğerlik sözleşmesinin gerçek ihlalidir. ISA doğruluğu iddiası değildir.

EQY bu negatif partition’da yalnız `__pi_instr_i__1_0` adlı iki bitlik birincil giriş gösterir. İlk motor koşusu tam vektör kurulamadığı için doğru biçimde UNKNOWN kaldı. Aynı gerçek VCD’de `gold.instr_i` ve `gate.instr_i` tam 32 bit, bilinen ve eşit vektörlerdir. Bunlar yalnız aday giriş olarak alınır; özgün iki RTL snapshot’ında bütün çıkışlar yeniden hesaplanıp gerçek fark doğrulanmadan FAIL kabul edilmez. `input_vector_sources` bu kaynağı kaydeder. Eksik bitler sıfırla doldurulmadı; eksik, farklı genişlikli, çelişen veya bilinmeyen vektörler UNKNOWN kalır. Sonraki X atamasının eski bilinen değerle örtülmemesi de test edildi.

## 4. Kontrollü çekirdek kaynak değişimi

FPU=0/ZFINX=0 blok kontrolü geçtikten sonra aynı F3 çekirdek profiliyle iki ayrı snapshot çalıştırıldı. Değişen tek mantıksal dosya `third_party/cv32e40p/rtl/cv32e40p_compressed_decoder.sv`; diğer **28 dosya** aynı kaldı. İki target SHA-256 hem entegrasyon öncesi hem gerçek core snapshot sonrasında blokta kanıtlanan referans/aday snapshot karmalarıyla eşleşmelidir. Tek dosya değişmiş olması tek başına yeterli kabul edilmez. Gerçek negatif kontrol karmasının bu bağa sokulması iki ayrı regresyonda reddedilir.

Hedef tek instance `cv32e40p_top/core_i/if_stage_i/compressed_decoder_i`. Portlar ve her bitin üst modüldeki isimlendirilmiş bağlantıları iki elaborasyonda aynı bulundu; sayısal Yosys net ID’lerinin aynı olması varsayılmadı. Üst FPU/ZFINX parametreleri aynı; kilitli üst RTL bunları aktarır. Slang child parameter metadata’sını dışa vermediği için ayrıca ölçülmüş child değerleri uydurulmadı.

| Çekirdek koşusu | Lint | Elaborasyon | Generic sentez hücresi | Sonuç JSON |
|---|---|---|---:|---|
| reference | 236 tanı, temiz değil | PASS | 24795 | [kanıt](../artifacts/platforms/cv32e40p_decoder/20261027T154258Z_8c8cd32a/core_reference/20261027T154315Z_33cb7204/results.json) |
| candidate | 236 tanı, temiz değil | PASS | 24938 | [kanıt](../artifacts/platforms/cv32e40p_decoder/20261027T154258Z_8c8cd32a/core_candidate/20261027T154327Z_46ee9501/results.json) |

Hücre sayısı 24795 → 24938 (+143) oldu. Bu kontrol adayı çekirdek generic sayımında kötüleşti; yerel generic düşüşü veya eşit blok alanı sistem kazancı sayılmadı. Çekirdek Nangate alanı/STA’sı ölçülmedi; generic clock-gate modeli teknoloji ICG hücresi değildir. FPU etkin iki blok ayarı çekirdeğe entegre edilmiş sayılmaz. Kaynak/bağlantı/lint/elaborasyon/sentez fizibilitesi PASS, **tam çekirdek eşdeğerliği ve ISA/protokol/sistem doğrulaması NOT_RUN**. Fiziksel yerleşim yapılmadı.

## 5. Lint kabulü ve karşılaşılan sorunlar

İzole decoder ortak paketten 145 UNUSEDPARAM tanısı alır. Varsayılan lint bunları reddetti. Yeni isteğe bağlı `lint_policy` sürüm 1 yalnız UNUSEDPARAM kodunu, açık paket yolunu, o dosyanın SHA-256’sını, en çok 145 tanıyı ve gerekçeyi kabul eder. Ham uyarılar bastırılmaz; sonuç `PASS_WITH_WARNINGS`, `lint_clean=false`. Diğer dosya/tür, fazla tanı, değişmiş kaynak ve araç hatası durdurur. Politika config ve karşılaştırma bağlamındadır; varsayılan katılık korunur. [Verilator tanı biçimi ve resmi uyarı belgeleri](https://verilator.org/guide/latest/warnings.html).

İlk yeni parser prototipi dosya/line/column alanlarını yanlış böldü; kaynak/line eşleşmesi gerçek lint ve regresyonla düzeltildi. [İlk ERROR kaydı](../artifacts/experiments/runs/20261027T152225Z_67401f07/results.json) korundu. [İlk UNKNOWN kaydı](../artifacts/experiments/runs/20261027T152250Z_1ed1987b/results.json) eksik partition vektörü durumunu gösterir; tarihsel sonuçlar değiştirilmedi.

İlk geniş regresyondaki tek hata test girdisindeydi: `unused_debug` adıyla gerçek UNUSEDSIGNAL oluşmadığı halde reddedilmesi beklenmişti. İsim `diagnostic_probe` olarak düzeltilince gerçek tanı üretildi ve aynı kabul politikasının bunu reddettiği doğrulandı. [İlk başarısız kontrol](../artifacts/validation/20261027T153207Z_3/pytest.log) ve [hedefli düzeltme kontrolü](../artifacts/platforms/cv32e40p_decoder/development/logic_warning_regression.log) korundu. Sonradan proof/core SHA bağını sınayan iki regresyon da eklendi; son tam kontrol 196/196’dır.

## 6. Dosyalar, komutlar ve kalan kapılar

- `rtl_engine/lint_policy.py`, configuration/EDA runner/experiment manager: sürümlü ve kaynak bağlı lint kabulü; genel varsayılan değiştirilmedi. Kombinasyonel manifestler destekler; sıralı manifestlere bu alan eklenmedi.
- `rtl_engine/eda_runner.py`: genişlik/bilinmeyen bit denetimli kombinasyonel witness seçimi ve özgün RTL replay; sıralı model değiştirilmedi.
- `rtl_engine/technology_measurement.py`: lint politikasını ölçüm/karşılaştırma bağlamına ekleme.
- `scripts/run_cv32e40p_pilot.py`: mevcut SourceSet override yardımcısıyla ayrı core snapshot’ına dosya değiştirme; upstream’e yazma yok.
- `scripts/run_cv32e40p_decoder.py/.sh`: mevcut evaluate/F3 adaptörünü kullanan üç blok + iki core koşusu; source/proof SHA bağı ve adlandırılmış bağlantı denetimi. Yeni deney deposu veya ikinci EDA backend’i kurulmadı.
- `configs/cv32e40p_compressed_decoder_*.json`, `cv32e40p_decoder_pilot.json`, `platforms/cv32e40p/variants/compressed_decoder_*.sv`: parametre matrisleri ve açık kontrol varyantları.
- `tests/test_lint_policy.py`, `tests/test_cv32e40p_decoder.py`: 25 yeni test; gerçek tanı/mapping/formal/replay/integration, eksik/yanlış witness, uyumsuz koşul, ispatlanmamış SHA ve başarısız pozitifin core’a ulaşamaması.
- `scripts/run_checks.sh` ve kapsam/mimari/kullanım/araştırma belgeleri: pilotun tek komutlu tam akışa eklenmesi. Önceki kayıtlar korunur; sonuç v5 ve iç politika/adapter sürümleri açıkça kayıtlıdır.

```bash
bash scripts/run_engine.sh evaluate configs/cv32e40p_compressed_decoder_rv32imc.json
bash scripts/run_cv32e40p_decoder.sh
bash scripts/run_checks.sh
```

Pilot ve tam akıştaki gerçek Yosys/EQY/Verilator/OpenSTA komutları, sürümler, stdout/stderr, timeout, süre ve blok ölçümündeki CPU/RAM kayıtları artefaktlardadır. Core adaptöründe eski wall-time kayıtları korunur; ölçülmemiş core CPU/RAM veya güç değeri üretilmedi.

Sonraki doğrulama kapıları: bağımsız post-map netlist eşdeğerliği ve çekirdek clock-gating/reset/çevre koşullarını kapsayan uygun entegrasyon proof sözleşmesi. Genel instance patch, tam çekirdek teknoloji PPA’sı, çok köşe, fiziksel tasarım ve workload/multicore işler açıktır. LLM, UI, HKL/RAG veya özgün optimizasyon algoritması uygulanmadı. SCI-E hedefi korunur; bu mühendislik sonucu özgün yöntem veya istatistiksel üstünlük değildir.

31 Ekim devamında [CG-C fizibilitesi](CORE_INTEGRATION_FEASIBILITY.md) üç gerçek core elaborasyonundan decoder modülünü çıkarıp bütün 32 giriş/34 çıkışta native PASS/karşı örnekli FAIL ve özgün RTL replay aldı. O aşamadaki tam kontrol 288 test geçti; bu rapordaki tarihsel deneyler değiştirilmedi. CG-C PARTIAL ve core_equivalence NOT_RUN kalır; çekirdek olay ispatı veya yeni optimizasyon başarısı iddia edilmez.
