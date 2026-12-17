# Uygulama ve rehberi indirin

**Güncel Ubuntu 24.04 önizlemesi ve sunum kılavuzu**

- [Ubuntu uygulaması · rc.6](rc.6/rtl-ai-engine-0.18.0-rc.6-ubuntu24.04-x86_64.tar.gz?raw=true)
- [Güncel Türkçe PDF](rc.6/RTL-AI-Engine-Proje-Rehberi.pdf?raw=true)
- [SHA256SUMS](rc.6/SHA256SUMS?raw=true) · [Paket manifesti](rc.6/DESKTOP_MANIFEST.json?raw=true)
- [Kurulum](../docs/sunum/KURULUM.md) · [Örnek deneyler](../docs/sunum/ORNEK_DENEYLER.md)

## Önceki rc.5 önizlemesi

DT-02 önizlemesi için [Ubuntu rc.5 paketini](rc.5/rtl-ai-engine-0.18.0-rc.5-ubuntu24.04-x86_64.tar.gz?raw=true), [sağlama listesini](rc.5/SHA256SUMS?raw=true) ve [Türkçe kullanım rehberini](../docs/DT02_KULLANIM.md) kullanın. İşlemci içe aktarma ve yerel AI kabulü kendi kapsamıyla kayıtlıdır. [DT-02 kabul kaydı](rc.5/acceptance.json)

## rc.4 akademik sunum paketi

| Dosya | Kullanım |
|---|---|
| [RTL AI Engine · Ubuntu 24.04 x86-64](rtl-ai-engine-0.18.0-rc.4-ubuntu24.04-x86_64.tar.gz?raw=true) | Masaüstü uygulaması, kaynak kod, örnekler ve deney kanıtları |
| [Proje rehberi · PDF](RTL-AI-Engine-Proje-Rehberi.pdf?raw=true) | Uygulamanın amacı, demo adımları ve sonuçların açıklaması |
| [SHA256SUMS](SHA256SUMS?raw=true) | İndirilen dosyaların sağlama değerleri |
| [Paket manifesti](DESKTOP_MANIFEST.json?raw=true) | Paket kaynak commit’i, dosya listesi ve dosya başına sağlama değeri |
| [Ubuntu kabul kaydı](UBUNTU_ACCEPTANCE.json?raw=true) | Açılan paketten yeniden ölçülen referans, ALU ve komut çözücü sonuçları |

GitHub indirmeleri için tablodaki bağlantıları kullanın. Uygulamayı açmadan önce [kurulum adımlarını](../docs/sunum/REHBER.md#6-ubuntu-paketini-kurma) uygulayın. Paket, daha önce kurulmuş EDA araçları ve kilitli işlemci kaynaklarıyla çalışır.

İndirdiğiniz dosyalarla aynı klasörde aşağıdaki komutu çalıştırabilirsiniz. Ubuntu’da `--ignore-missing` seçeneği, yalnızca indirdiğiniz dosyaları doğrulamanıza izin verir.

```bash
sha256sum --ignore-missing -c SHA256SUMS
```
