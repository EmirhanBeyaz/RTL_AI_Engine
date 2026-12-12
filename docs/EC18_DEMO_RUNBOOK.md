# 27 Aralık akademik demo akışı

Önce `bash scripts/release.sh doctor` çalıştır. Dosya tabanlı ALU ve CV32E40P decoder senaryoları sabit HDL, parametre, SDC ve Nangate45 typical ile ölçülür. Girdiler ve her iş için azami süre [demo manifestinde](../configs/academic_demo_ec18.json) kayıtlıdır.

```bash
source scripts/environment.sh
"$RTL_ENGINE_PYTHON" -m scripts.demo_ec18 artifacts/ec18/new-demo --instances
```

Her çağrıda yeni çıktı dizini kullan. Yerel smoke akışı işlerini kimlik doğrulamalı HTTP’ye gönderir, native durumları kaydeder ve kapanışta servisi durdurur.

1. **A — ALU Area.** Referans ile ölçülen adayın alanını karşılaştır. Yalnız EQY, mapped proof ve artefakt bağı PASS alan aday export edilir. ZIP, HTTP’de seçilmiş adayın SHA bağlı snapshot’ından operatör tarafında oluşturulur.
2. **B — CV32E40P decoder Performance.** Varış değerini, 255 µm² sert alan sınırını ve ayrı proof kayıtlarını göster. Ölçüm mapped modül seviyesindedir.
3. **C — Parametreli RTL.** `--instances` hazırlığı sabit fikstürün Slang kataloğundan mevcut typed mux işlemlerini bağlar. Shared, Instance-specific ve Hybrid için doğrudan/korunan kapsamı ve seçimi göster. Referansın korunması geçerli bir deney sonucudur.
4. **D — Dual-core.** `--dual-receipts artifacts/ec17/20261211-backend/final/preparation` ile SHA’ya bağlı eski EC-11 kataloğunda canlı HTTP impact preview çalıştır. Kaynak proof tarihsel reset kapsamındadır. Tam çekirdek RTL→mapped **NOT_RUN**.
5. **E — Modeller.** `--models cpu` veya `--models gpu` ile onaylı iki Qwen modelinin sıralı çağrılarını ve açık fallback rotasını göster. Model makbuzlarındaki ABSTAIN, hata, offload ve kaynak salımını ayır. Model önerisi formel kapının yerini alamaz.
6. **F — Hatalı ALU.** Native EQY FAIL, özgün RTL replay PASS, mapped ölçüm devreye girmeden referans seçilir.
7. **G — Bağımsız reimport.** ALU ZIP’ini ve C etkinse Instance-specific ZIP’ini ayrı dizinlerde aç, SHA, elaboration ve sentezi denetle.

GPU veya model yoksa modeli `off` seçerek A/B/C/F/G canlı sürdürülebilir. İstenen model senaryosu eksik kalırsa diğer vakalar çalışır ve komut `PARTIAL` ile kod 2 verir. Tarihsel D kaydı yoksa o vaka `NOT_RUN` kalır. Süre veya disk bütçesi engelinde sonuç durumunu olduğu gibi göster. EDA kullanılamıyorsa eski ALU ve decoder kanıtlarını içeren yerel `artifacts/published/` arşivini önceden hazırla. Eski ispat çıktıları güncel canlı koşuya ait olarak sunulmaz.

[Kurulum ve hata tanısı](EC18_INSTALL_AND_USE.md) · [Backend API sözleşmesi](EC17_BACKEND_API_CONTRACT.md) · [EC-17 proof kapsamı](EC17_FINAL_BACKEND_ACCEPTANCE.md)
