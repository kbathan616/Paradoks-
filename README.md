# PARADOKS AI

Türkçe, mobil uyumlu, kişisel ajan yönetim merkezi. Python 3.12 standart kütüphanesi ve SQLite kullanır; ek paket kurulumu gerekmez.

## Android / GitHub Codespaces

1. GitHub deposunda Code > Codespaces > Create codespace on main seç.
2. Terminalde `bash start.sh` çalıştır. Kullanıcı adı admin; parola yerel olarak ~/.config/paradoks/password dosyasında saklanır (terminalde `cat ~/.config/paradoks/password` ile görüntüle).
3. Ports sekmesinde 8000 numaralı **Private** portu aç. Oluşan HTTPS adresini telefon tarayıcında kullan. Parolayı paylaşma.
4. Aynı parolayı tekrar kullanmak istiyorsan GitHub Codespaces secret olarak PARADOKS_PASSWORD tanımla. Kendi güçlü parolanı seç.

Yerelde yalnızca 127.0.0.1 üzerinde çalışır. Codespaces özel HTTPS port yönlendirmesiyle erişilir. GitHub kotası ve Codespaces durdurulması çalışma süresini sınırlar. Veritabanı, Codespace içinde saklanır; ortam silinirse veri silinir.

## Ajanlar
- Araştırma: Türkçe Wikipedia araması.
- Tarayıcı: Türkçe/İngilizce Wikipedia makalesini okuma. Genel tarayıcı otomasyonu değildir.
- Yazılım: Ollama ile metin halinde kod taslağı; çalıştırmaz.
- Terminal: Sabit, salt okunur çalışma ortamı bilgileri; genel komut çalıştırmaz.
- Koordinasyon: Yerleşik görev plan şablonu veya Ollama metin yanıtı; otomatik alt ajan çalıştırmaz.
- Özel ajan: Bu yeteneklerden biriyle yeni isim ve açıklama oluştur, değiştir veya sil.
- Her görev durumu ve sonucu SQLite içinde tutulur. Aynı anda iki görev çalışabilir.

## Ücretsiz model
Ollama kendi kontrolündeki bir Linux ortamında kurulabilir. Modelin donanım ve lisans gereksinimlerini incele. Yerel Ollama 127.0.0.1:11434 üzerinde çalışıyorsa sunucuyu `OLLAMA_MODEL=<kurulu-model> python server.py` ile başlat. Model yokken araştırma, okuma, tanılama ve şablon koordinasyonu çalışır; model isteyen yazılım görevi açık hata gösterir. Model otomatik yüklenmez. Ollama kurulduktan sonra `bash start.sh --model` ile yerel qwen2.5:0.5b (yaklaşık 398 MB) indirilir, başlatılır ve bağlanır. Kod çalıştırma veya otomatik dış eylem yetkisi verilmez.

## Barındırma
Codespaces geliştirme/test için önerilir, 7/24 ücretsiz servis değildir. Render ücretsiz web hizmetleri uyuyabilir ve yerel dosya sistemi kalıcı değildir; bu SQLite sürümü için kalıcı disk/harici veri tabanı gerekir. Ücretsiz kullanım kotasını aşacak ödeme ayarı yapma. Genel internete doğrudan açmak yerine özel bağlantı kullan.

## Test
`python -m unittest -v`

## Güvenlik
Web paneli güvenli oturum çereziyle giriş yapar. API istemcileri için HTTP Basic kimlik doğrulaması yalnızca özel HTTPS bağlantısı üzerinden kullanılmalıdır. Uygulama anahtarları ve veriler depoya yazılmaz. Sadece tanımlı araçlar çalıştırılır; genel kabuk, dış hesaplara giriş, otonom eylem veya ağ taraması yoktur. Test edilmiş kapsam dışında üretim kullanımı önerilmez.

## Yönetici ajan (v2)

Mevcut beş ajana ek olarak altıncı Yönetici otomatik oluşturulur. Sohbet için yerel Ollama kullanır; önceki sohbetin kısa bir kısmı bağlama eklenir. Panelin yönetici bölümünden komutlar hazırlanabilir:
- `/otomatik hedef`: hedefin türüne göre uygun yeteneği seçer ve görevi devreder.
- `/gorev research | konu`: kayıtlı ajana işi devreder; eksikse ilgili izinli türde ajan oluşturur. Alt görevin sonucu ayrıca izlenir.
- `/ajan Ad | research | açıklama`: yeni ajan oluşturur.
- `/test`: mevcut güvenilir testleri ayrı geçici veri dizininde çalıştırır.
- `/gelistir hedef`: testleri çalıştırır ve modelden kod iyileştirme taslağı ister; rastgele üretilmiş kodu çalıştırmaz veya yayımlamaz.
- `/denetim`: görev durumlarını hafızaya kaydeder. İsteğe bağlı 30 dakikalık denetim varsayılan kapalıdır, sunucu açıkken işler.
- Yerel doğrulanmış metin ve JSON araçları panelden etkinleştirilebilir. Yönetici tarafından oluşturulan ajan veya etkinleştirilen araç geri alınabilir (sonradan düzenlenen ajan korunur).
- Hafıza ve değişiklikler SQLite'ta kalır. Gemini/GPT ve diğer sağlayıcılar için bağlantı planı gösterilir; henüz harici API sağlayıcısı bağlı değildir. ChatGPT Plus API kredisi sağlamaz.

OpenHands güçlü bir model ve ayrı çalışma ortamı gerektiren bir geliştirme altyapısıdır. LangGraph durum/iş akışı yönetimi sunar. Bu sürüm mevcut küçük model ve Codespaces kotasına uygun olarak Python/SQLite ile sınırlı durum makinesi kullanır; iki paket de kurulmamıştır. Model tarafından önerilen dış araçlar ve kodlar gözden geçirilmeden yüklenmez. Denetim bir model eğitimi veya sınırsız kendini güncelleme mekanizması değildir.

## Çoklu AI sağlayıcıları (v3)

Panelde **AI bağlantıları** bölümünden 16 bağlantı seçeneği bulunur: OpenAI, Gemini, Claude, DeepSeek, Grok, Qwen (uluslararası), Mistral, Kimi, GLM, Perplexity, OpenRouter, Groq, Hugging Face, Together, NVIDIA ve özel OpenAI uyumlu HTTPS API. Kayıt, model listesi ve metin adaptörleri eklendi. Bazı sağlayıcılarda /models uç noktası yoktur veya erişim hesabın kapsamına bağlıdır; bu durumda sağlayıcı hata verir. Anahtarlar GitHub'a, SQLite'a, görev kayıtlarına veya API yanıtlarına yazılmaz; ~/.config/paradoks/providers.json dosyasında 0600 izinlerle (disk üzerinde şifrelenmemiş) tutulur. Sunucu hesabına erişen kişi anahtarları okuyabilir. Yalnızca kendi özel HTTPS portundan anahtar gir; depoya veya sohbete yazma.

OpenRouter için yalnızca katalogda tüm fiyat alanları sıfır olan :free kimlikler etkinleştirilebilir; ücretli sağlayıcıya geri dönüş kapalıdır. Gemini, Groq, Mistral, Hugging Face, NVIDIA ve özel API için kullanıcı sağlayıcı hesabında ücretli kullanımın kapalı olduğunu ve modelin ücretsiz olduğunu doğrulamalıdır; uygulama sağlayıcı hesap faturasını doğrulayamaz. Bu sağlayıcılarda ücretsiz hesap/model koşullarından emin değilsen etkinleştirme. Diğer doğrudan sağlayıcıların ücretli çıkarımı kilitlidir. Metin üreten Yönetici, Yazılım ve Koordinasyon ajanlarına onaylanmış model ata; diğer araçlar kendi işlevlerini korur. Harici model görevin ve yönetici sohbet bağlamının sağlayıcıya gönderilmesine neden olur. HTTP 402/429/503 durumlarında yerel Ollama varsa ona döner; ücretli modele geçmez. Harici çağrılar 512 çıktı token ile sınırlıdır.

Özel API için sunucu sahibi PARADOKS_CUSTOM_API_HOSTS ortam değişkenine izinli tam alan adlarını virgülle ayırarak ekler. Yalnızca HTTPS, genel internet adresi ve yönlendirmesiz istekler kabul edilir; güvenilmeyen alan adına izin verme. İsteğe bağlı PARADOKS_PROVIDER_VAULT ayrı güvenli dosya yolu belirtir.

Testler sahte anahtarlar ve taklit API yanıtlarıyla çalışır; gerçek ücretli/ücretsiz harici çıkarım yapılmaz. Kullanılabilir gerçek modeller ve kota sağlayıcı hesabına göre değişir.
