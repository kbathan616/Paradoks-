# PARADOKS

**Bilim kurgu • Zaman döngüsü • Bulmaca**  
Godot 4 ile geliştirilen, Android hedefli atmosferik bir bilim kurgu bulmacası.

![PARADOKS logo](assets/paradoks_logo.svg)

## Oynanış
- Açılış ekranından oyuna başla; ilk ekranda döngü mekaniğini öğren.
- 60 saniyelik döngülerde hareket et; istersen Boşluk ile döngüyü erken bitir.
- Önceki döngülerdeki yankılar, her yeni döngüde baştan seninle birlikte hareket eder.
- Koyu mimari bariyerler fiziksel engeldir; koridorlardan dolaş.
- Döngü bitince önceki hareketlerin bir yankı olarak tekrar oynatılır.
- Sen ve yankıların iki enerji anahtarını aynı anda etkinleştirin.
- Çıkış kapısına ulaşarak bölümü tamamla.

## Kontroller
- Bilgisayar: WASD veya ok tuşları.
- Döngüyü erken bitir: Boşluk veya ekrandaki **DÖNGÜYÜ BİTİR** düğmesi.
- Duraklat / devam et: Escape veya P; mobilde sağ üstteki duraklatma simgesi.
- Dokunmatik ekran: Sol alttaki sabit sanal joystick'i sürükleyerek hareket et.

## Görsel kimlik
Özgün logo ve arena arka planı SVG olarak `assets/` klasöründedir. Oyun içi arena, neon enerji anahtarları ve zaman yankıları Godot çizim komutlarıyla üretilir.

## Çalıştırma
Godot 4.2 veya üzeri ile projeyi içe aktar ve F5 ile çalıştır.

## Durum
Prototip geliştirme aşamasında. Zaman döngüsü, zaman damgalı yankı kaydı/oynatımı, tekrar eden yankılar, bariyer çarpışmaları, iki anahtarlı hedef, sabit dokunmatik joystick ve ilk görsel varlıklar depoda. Godot headless kontrolü ve oyun mantığı regresyon testleri GitHub Actions üzerinde çalıştırılır. Android debug APK için GitHub Actions derleme hattı eklendi; export hattı doğrulama aşamasındadır. Gerçek cihaz testi henüz yapılmamıştır.
