# Pompa Servis

Yerel pompa servis iş emri takip uygulaması. Python 3 yeterlidir.

## Başlatma

Bu klasörde PowerShell açıp `python server.py` çalıştırın. Tarayıcıdan
http://127.0.0.1:8766 adresini açın. Durdurmak için Ctrl+C kullanın.

## Kullanım

İş emri ekleyin, Service Order numarasını ve müşteriyi girin. Bir veya
birden fazla servis faaliyeti seçip her birinin durumunu ve notunu kaydedin.
İş listesindeki Aç düğmesi kaydı düzenler. Kartlar durum filtresi uygular.
İş programı başlangıç tarihine göre sıralanır.

Veriler aynı klasördeki `servis.db` dosyasında saklanır. Yedek almak için
uygulamayı durdurup bu dosyayı kopyalayın.

Müşteriler, seri numarası bulunan pompalar ve iş emri faaliyetleri SQLite
ilişkileriyle kaydedilir. İş listesindeki **Geçmiş** düğmesi aynı seri
numarasına bağlı iş emirlerini gösterir. Seri numarası boşsa iş emri bir
pompa geçmişine bağlanmaz. Seri numaralarında boşluk ve büyük/küçük harf
farkları eşleştirmede dikkate alınmaz. Mevcut kayıtlar ilk açılışta
ilişkilendirilir.

## Örnek veriler

`demo.db` 40 kurgusal iş emri içerir. Ayrı paneli açmak için
`python server.py --db demo.db --port 8767` çalıştırıp
http://127.0.0.1:8767 adresini açın. Gerçek kayıtlar ayrı kalır.

Yeni örnek dosya üretmek için `python mock_data.py --output demo-yeni.db --count 40`
çalıştırın. Var olan dosyanın üzerine yazılmaz.

Grundfos ürün numarası ve etiket fotoğrafı kaydedilebilir. Bu sürümde OCR
ve Grundfos API sorgusu bulunmaz. API entegrasyonu için uygun ürün verisi
erişimi ve kapsamı ayrıca doğrulanmalıdır.

Uygulama yalnızca bu bilgisayarda kullanım için hazırlanmıştır. Çok kullanıcılı
kurulum ve kullanıcı hesapları henüz eklenmemiştir.

## Test

`python -m unittest test_server` komutu geçici bir veritabanıyla kayıt,
düzenleme, tarih ve faaliyet doğrulaması, seri geçmişi ve eski kayıt
geçişini test eder.
