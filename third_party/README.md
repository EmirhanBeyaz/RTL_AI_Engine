# Dış IP kaynakları

`cv32e40p/`, resmî [openhwfoundation/cv32e40p](https://github.com/openhwfoundation/cv32e40p) deposunun yerel, bağımsız Git klonudur. Etiket `cv32e40p_v1.8.3`, commit `360d272898d81806be3377193870dbf83a3ea79f`. Upstream dosyalar değiştirilmez; modeller ve kontrol varyantları `platforms/cv32e40p/` altında tutulur.

[Kaynak kilidi](../configs/cv32e40p_source.lock.json) commit, Git tree ve 341 takip edilen dosyanın SHA-256 değerini içerir. Pilot bunları koşudan önce/sonra denetler. `.git/` indirmeye ait metadata'dır; deney snapshot'larına alınmaz. Alt modül veya ek Bender bağımlılığı indirilmedi; ilk pilot FPU kapalıdır.

Yeni makinede proje kökünden:

```bash
git clone --depth 1 --branch cv32e40p_v1.8.3 --single-branch https://github.com/openhwfoundation/cv32e40p.git third_party/cv32e40p
bash scripts/run_cv32e40p_pilot.sh
```

Lisans metinleri ve kaynak başlıkları korunur. Depo kökünün [LICENSE](cv32e40p/LICENSE) dosyası SHL 0.51 metnidir; örneğin top dosyası ayrıca `Apache-2.0 WITH SHL-2.1` başlığı taşır. Vendored bileşenlerin kendi lisansları bulunur. Tek lisans etiketi bütün dosyalara uygulanmaz. Bu kayıt lisans kanıtlarını gösterir; kapsamlı lisans uygunluk analizi değildir.

[Pilot kapsamı, gerçek sonuçlar ve sınırlamalar](../docs/CV32E40P_PILOT.md).

Asenkron sıralı blok için `bash scripts/run_cv32e40p_sequential.sh`, aynı kaynak kilidini önce/sonra doğrular ve OBI blok ispatı/replay çalıştırır. [F4-B sonuçları ve açık zaman modeli](../docs/ASYNCHRONOUS_VALIDATION.md). Bu kontrol upstream'e patch uygulamaz veya tam çekirdek doğrulaması yapmaz.
