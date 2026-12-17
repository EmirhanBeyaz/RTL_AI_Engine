# Teknik terimler sözlüğü

| Terim | Basit anlamı |
|---|---|
| Dijital devre | Sinyalleri 0 ve 1 olarak işleyen elektronik yapı. Bir seçici, kontrol değerine göre iki girişten birini çıkışa verir. |
| İşlemci | Bellekteki program komutlarını yürüten devre. |
| RTL | Verinin devrede nereden nereye gittiğini ve nasıl değiştiğini anlatan kaynak tarif. |
| HDL, Verilog, SystemVerilog | Devreyi tarif etmek için kullanılan donanım tanım dilleri. Verilog ve SystemVerilog iki HDL örneği. |
| Modül ve örnek (instance) | Modül bir devre parçasının tarifi. Örnek, o parçanın tasarımda kullanıldığı belirli yer. |
| Üst modül (top) | İncelemenin başladığı dış devre tarifi. Alt parçalar onun altında açılır. |
| ALU | Toplama, bit düzeyinde işlem gibi hesaplar yapan işlemci parçası. |
| Komut çözücü | Komutun kodundan hangi işin yapılacağını çıkarır. |
| Tek ve çok çekirdek | Bir veya birden fazla işlemci çekirdeği. Birden fazla model kullanmak, devreyi çok çekirdekli yapmaz. |
| EDA | Dijital devreyi derleyen, ölçen ve kontrol eden tasarım araçlarının genel adı. |
| Sentez | RTL tarifini, bir kütüphanenin bağlanmış mantık hücrelerine çevirme. |
| Mantık hücresi | Devreyi kurmakta kullanılan küçük işlev birimi. Örneğin iki sinyalin mantıksal AND işlemini yapan hücre. |
| Alan | Deneyde kullanılan standart hücrelerin toplam alanı. Birim µm². |
| Veri varışı | Ölçüm koşullarında sinyalin hedefe ulaştığı süre. Birim ns. Daha küçük değer daha erken varış demek. |
| Kritik yol | Zamanlamayı sınırlayan yol. Bazen en uzun mantık yolu ile raporlanan en dar zaman payı aynı kapsamda ele alınmaz. |
| Saat periyodu | Saatin iki ardışık aynı kenarı arasındaki süre. Örnek 10 ns, 100 MHz’e karşılık gelir. |
| Setup ve hold | Bir yazmaç veriyi yakalarken sinyalin saat kenarından ne kadar önce ve ne kadar sonra kararlı kalması gerektiği. |
| Zamanlama payı (slack) | Ölçülen zaman ile ilgili sınır arasındaki pay. Eksi değer ihlal bildirir. |
| Güç | Devrenin kullandığı enerji hızı. Gerçekçi bir değerlendirme için sinyallerin ne sıklıkla değiştiği gerekir. |
| Formel eşdeğerlik | Tanımlı kapsamda referans ve adayın aynı davranışa sahip olduğunu matematiksel olarak sınama. |
| Referans ve aday | Referans özgün devredir. Aday değişiklik önerisidir. |
| Karşı örnek | Aynı giriş verildiğinde iki devrenin farklı çıkış ürettiğini gösteren örnek. |
| PPA | Güç, performans ve alan. Hangi bileşenin ölçüldüğü deney koşuluyla birlikte okunur. |
| CPU ve GPU | CPU, genel amaçlı işlemci. GPU, paralel işlemlerde kullanılan aygıt. Bu uygulamada ikisi yerel yapay zekâ modelini çalıştırabilir. |
| Inference (çıkarım) | Eğitilmiş modelin verilen girdiye yanıt üretmesi. |
| Hedef ve kısıt | Hedef iyileştirilecek değerdir. Kısıt, adayın geçmesi gereken sınırdır. |
| Geri bildirim | Modelin veya motorun sonraki adım için yararlanabileceği ispat, ölçüm veya hata bilgisi. |
