# RTL AI Engine’e ilk bakış

Bir yapay zekâ modeli aynı görevi farklı biçimlerde çözebilir. Dijital devrelerde de aynı davranışı farklı devre tarifleriyle elde etmek mümkündür. Bir hesap aynı kalırken onu yapan devre daha küçük olabilir veya sonuç daha erken ulaşabilir. RTL AI Engine bu değişiklikleri ölçerek değerlendirir.

## Devre ve işlemci

Dijital devre, 0 ve 1 değerleriyle çalışan elektronik bir yapıdır. Basit bir seçici, kontrol girişine bakarak iki sayıdan birini çıkışa verir. İşlemci ise bellekteki program komutlarını yürütür. İçinde toplama yapan **ALU** ve komutun ne anlama geldiğini belirleyen **komut çözücü** gibi modüller bulunur.

**RTL**, bir dijital devrenin kaynak tarifidir. Örneğin “seçim 1 ise A’yı, 0 ise B’yi çıkışa bağla” bir satırla Verilog ya da SystemVerilog dilinde tarif edilebilir. Aynı modül, bir devrenin farklı yerlerinde ayrı örnekler halinde kullanılabilir. Gerçek devre ölçümlerinde araç, tarifi bir hücre kütüphanesi kullanarak birbirine bağlı mantık hücrelerine çevirir. Bu işleme **sentez** denir.

## İlk deneyde ne göreceksiniz?

1. **Referans** olarak hazır hesaplama bloğu seçilir. Referans, ilk gün gördüğünüz özgün devredir.
2. **Hedefi** seçersiniz. Bu örnekte hedef daha az hücre alanıdır. Bir **kısıt**, adayın uyması gereken sınırdır. Örneğin komut çözücü için “255 µm²’yi geçme.”
3. Motor bir **adayı**, yani değişiklik önerisini sınar. **Formel eşdeğerlik** kontrolü, belirtilen kurallar altında aynı girişlerin aynı sonuçları üretip üretmediğini inceler.
4. İspat geçerse iki devrenin ölçümleri aynı koşullarda karşılaştırılır. Hedef iyileşmezse referans korunur. Örneğin alan azalabilir ve veri bir miktar daha geç ulaşabilir. Hangi değişikliğin uygun olduğunu seçtiğiniz hedef belirler.

## Yapay zekâyı tanıyorsanız

Modelin **girdisi**, devreye ilişkin gözlenmiş bilgiler ve izin verilen seçeneklerdir. **Çıktısı**, bir ölçüm hedefi veya aday değişiklik önerisidir. Formel kontrol ve araç ölçümleri **geri bildirim** verir. Modelin kendinden emin görünmesi kanıt sağlamaz. Aynı deneyi yerel model kullanmadan, hazır RTL adaylarıyla da yapabilirsiniz.

[İlk deneyin adımları](ORNEK_DENEYLER.md#deney-a--ilk-optimizasyon) · [Sözlük](TERIMLER.md) · [Kurulum](KURULUM.md)
