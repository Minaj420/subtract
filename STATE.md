# Durum — iş akışı: `docs/WORKFLOW.md`
## Şu an
- Mod: Claude-only; GPT review başlangıcı: 95028858062ddecdc73b552693b559f7d273c8a0
- Lead/reviewer/implementer tanımı GPT‑6.2 Sol (implementer pasif); Luna/Claude değişmedi. ARCH-A tamam: smoke/kapanış STATE'te; ARCH bayat durumları güncellenir, karar çatışmasında durulur.
- Uzlaştırma yedek dalı korunur; push yalnız açık kullanıcı talebi ve hedefle.
- DOCS-ARCH-SPLIT: §59 M0–M5 tarihçesi ayrıldı; kalan milestone ve kararlar için genişletme onayı yok.
- **UI-NEW-DOWNLOAD-LAYOUT** (`ui-new-download`): GPT review düzeltmeleri doğrulandı (227 hedefli test, build, kontrast 20/20); 2026-12-14 kullanıcı Docker Compose smoke'ları 4/4 ve 3/3 PASS (indirme/etkileşim; sekmeler, UI/API sürümleri, izole Plex uyarısı). OFL/CHANGELOG takibi kapandı: yeni Fedora Compose imajında sağlık ve Roboto lisansı birebir PASS. Library kaynak boyutu doğrulanmadı; yayın ertelendi.
- **UI-COVER-BADGES** (`ui-new-download`): kaynak, Playlist ve süre rozetleri kapakta; Single item kaldırıldı. Toplu Compose smoke listesinde bekliyor: geniş ve dar ekranda tekil video, playlist ve kapaksız kaynak.
- **UI-MIX-COVER** (`ui-new-download`): kendi kapağı olmayan listelerde (YouTube Mix) ilk seçilebilir parçanın görseli kapak olur; ayrı "Mix" ibaresi yok. Toplu Compose smoke listesinde bekliyor: bir Mix linki.
- **UI-COLLECTION-PARITY** (`ui-new-download`): playlistlerde mod seçili gelir (YT Music/SoundCloud/Bandcamp Audio, diğerleri Video), kalite etiketleri `Up to` içermez. Toplu Compose smoke listesinde bekliyor: YouTube ve SoundCloud listesi, 1080p seçimiyle indirme.
- **UI-HEADING-TOGGLE** (`ui-new-download`): `Lower [n]` ve `Change [n]` tuşları başlık satırında; bir kalite satırı daha görünür. Toplu Compose smoke listesinde bekliyor: ikisini geniş ekranda ve telefonda açıp kapama.
- **UI-ROW-CLICK** (`ui-new-download`): kalite, ses kaynağı ve playlist satırının her yeri seçer. Toplu Compose smoke listesinde bekliyor: satırın sağ boşluğuna tıklama ve dokunma.
- **UI-COLUMN-ALIGN** (`ui-new-download`): #37 görsel doğrulaması PASS (kullanıcı): geniş ekran hizası, Vite/Firefox'ta 2,39:1 test kapağı rozeti, yatay tablet ses satırları, telefon listeleri ve Firefox'ta fare hareketiyle seçim. Toplu Compose kontrolleri ve `v0.2.1` birlikte hazırlanacak.
- **UI-OUTPUT-NOTE** (`ui-new-download`): Output format notu yalnız dönüştürme seçilince çıkar; `MP4 (compatible)` adı `MP4` oldu. Toplu Compose smoke listesinde bekliyor: `Original`, `MP4` ve `FLAC` seçimi.
- **UI-REFERENCE-III** (`ui-new-download`; kullanıcı kararı 2026-12-25): New Download, üst menü ve Queue Reference III diline geçti, kullanıcı onayladı. Kalan: Library, Settings panelleri ve açık temanın renkleri. Toplu Compose smoke listesinde bekliyor: playlist ekranı, indirme paneli, telefon; Queue'da süren, biten ve hatalı iş, Details, Clear History.
- **UI-KEEP-NEW-DOWNLOAD** (`ui-new-download`; kullanıcı kararı 2026-12-25): başka sayfaya geçip dönünce New Download korunur; F5 için K2 v0.2'de. Toplu Compose smoke listesinde bekliyor: analiz ve indirme sürerken Queue'ya geçip dönme, Queue'dan iptal edip dönme.
- **UI-VIDEO-SIZE** (`ui-new-download`): tekil kalite satırlarının sağında yaklaşık toplam boyut durur (görüntü + eklenen ses; `~` kullanıcı kararıyla kaldırıldı); 7 gerçek akışta görüntü tahmini dosyadan en çok %1 saptı. Premium ve eşi bulunmayan YouTube akışında boyut akışın kendi listesinden okunur (2 gerçek dosyada sapma %0,02 altı), okunamazsa boş. Toplu Compose smoke listesinde bekliyor: YouTube videosunda boyutlar (telefonda da), 720p indirip Library'deki boyutla karşılaştırma, Premium satırının container içinde dolması. **UI-SIZE-UNITS** (kullanıcı kararı 2026-12-25): boyut ve hızlar her yerde kB/MB/GB (1000'lik).
- **UI-BOX-CONSISTENCY** (`ui-new-download`; kullanıcı kararı 2026-12-25): kalite, ses ve playlist listeleri aynı çizgili, köşesi yuvarlak tablo; tik kutuları, ikincil düğme yazısı ve yükseklikler ortak. Yeni ekranlar bu kutuları kullanır. Toplu Compose smoke listesinde bekliyor: playlist'te seçme/bırakma, Clear History kutusu, telefonda Analyze'a dokununca turuncu kalması.
- **UI-HEADER-POLISH** (`ui-new-download`): Toplu Compose smoke listesinde bekliyor: masaüstü/telefonda üst menü, adım rozetleri ve Video Formats boyut kutuları; indirme sürerken logo boş form açmalı, New Download sekmesi formu korumalı ve iş Queue'da kalmalı.
## Sıradaki iş
- **UI-REFERENCE-III 3. adım (ilk iş):** Library, sonra Settings ve açık tema renkleri. Queue bitti; aynı numarasız çerçeveli panel deseni kullanılır, davranış değişmez. Library henüz başlamadı, kullanıcının "başla" onayı bekleniyor.
  - Library: UI-BOX-CONSISTENCY'nin ortak kutuları kullanılır. Silme penceresindeki yeni tik kutusu ve düğme yazısı ekranda denenmedi (yerel test verisi boş); örnek veriyle bakılacak.
  - Settings: kutular hâlâ eski, 6px köşeli ve çerçevesiz; aynı panel desenine geçecek.
  - Library'den hemen sonra önerilen: #34 (başarısız silmeden sonra eski liste uyarısı).
  - `v0.2.1`: UI/API sürümü ve changelog kaynakta eşitlendi. Kullanıcının gönderdiği etiket ve GitHub taslağı eski `0.2.0` numaralı commit'i gösteriyor; yayın hedefi netleştirilecek ve toplu Docker Compose smoke yapılacak. Yayın yapılmadı.
- **Bağımlılık güvenliği — kapsam kapandı:** React Router, Vite ve Vitest yamaları doğrulandı; 2026-12-06 macOS temiz kurulum, 493 test ve build PASS; çalışma zamanı npm audit 0. **OPS-DEP-PERM** kapandı; npm güncelleme yolu canlı doğrulandı. Docker hedefli yerel Python kilit taraması 36+13 pakette 0 bilinen açık (imaj içi değil); adapter ayrı mypy’da 3 eski tanı. Kalan npm geliştirme bulguları OPS-MAINT-STRATEGY’ye ertelendi.
- **Vite güvenlik güncellemesi (sonraya, kullanıcı kararı 2026-12-25; sıradaki iş değil):** npm audit, kurulu 8.3.3 dahil 8.3.0–8.3.6 için ağa açık geliştirme sunucusunda kritik uzaktan kod çalıştırma açığı bildiriyor. Önizleme yalnız `localhost`'ta dinler; çalışma zamanı npm audit 0.
- v0.1 kapandı (`v0.1.0`): son gate 8/8, kullanıcı Docker Compose kabulü 5/5 PASS; plansız v0.1 zorunluluğu saptanmadı.
- **OPS-PY-LOCK kapandı:** 2026-12-05 macOS arm64 izole Compose ve kullanıcı gerçek YouTube indirme PASS. GitHub Actions henüz çalışmadı.
- **M7/S1:** PR #4 `main`'de; izole yükseltme ve geri alma doğrulandı. Canlı geçiş, canlı Plex ve Fedora/SELinux denenmedi; eski root sahipli Plex alt klasörleri yazma izni gerektirebilir. Diğer planlar: test kapsamı ve en yavaş testler, imaj boyutu, boşta RAM ve log büyümesi; Starlette httpx→httpx2 uyarısı bağımlılık bakımında.
- **OPS-RESTORE:** Gerçek Ubuntu homelab yedeğinden izole uygulama verisi geri yükleme PASS; kaynak sürüm eşleşmesi şema düzeyinde, Plex medyası ve kesilmiş işler denenmedi. Sonraki yedeklerde imaj kimliği ve tutarlı yedek yöntemi gerekli. **OPS-MAINT-STRATEGY — Bakım stratejisi (sonraya):** Ayrı prosedür oluştur; Undici, ESLint zinciri, Zod ve Source Map JS kaynaklı 13 npm geliştirme paketi bulgusunu yeniden değerlendir.
- **Library → Dosyayı indir (v0.2, onaysız; M8'den ayrı):** App Library/Plex'ten tarayıcıya tek parça; dönüşüm, sunucuda ek kopya ve albüm ZIP'i ilk kapsama dahil değil. v0.2 kapsamı için kullanımda takılınan yerler not edilir.
## Açık kararlar
- **Dış Claude devri (sonraya, tasarım):** Lead, elle prompt taşıma yerine yalnız işe özel açık kullanıcı onayı ve dar `ask` izniyle Claude'u başlatabilsin. Aday kapsam: sınırlı komutlar veya OpenCode ayar bakımı. İzin reddini dolanma ya da genel yetki yok; henüz etkin değil.
- M6.6 güvenilir albüm grubu/ön hazırlık ve çoklu album_artists klasör değeri; M6.7 cover.jpg seçimi açık.
- M6.9 yalnız seçim ekranından kullanıcı isterse; MB/CAA aday, hak/API/embed koşulları o işte netleşecek.
- Mutagen lisansı kişisel kullanıma engel değil; dağıtım uyumu notu sürer. M9 kalite/boyut bekler.
- S2 v0.1 sonrası. Q3b-2/3c `Already exists` de v0.1 sonrası; güvenli numara ve çözünürlük eki kalır. Aday ve açık review bulguları `wip/already-exists` dalında; katalog eşleşmesi (SPEC §16) gerekirse önce koleksiyonlarda.
- M6.5 platform ikonları: YouTube Music/Shorts görsel PASS, Other yalnız otomatik test.
- New Download adı v0.1'de kalır; K2 v0.2. Analiz +25/hepsi v0.2.
## Açık bulgular
- Açık bulgular: GitHub issue (`should-fix`, `follow-up`).
## Son gate
- **v0.2.0 — etiket kullanıcı tarafından bildirildi; bu klonda doğrulanmadı.** Sürüm gösterimi düzeltmesinden önce 2026-12-06 macOS otomatik 8/8 PASS: backend 4164 geçti/45 atlandı/5 uyarı; frontend 493 test, kontrast 20/20. İzole homelab Compose 4/4 PASS: kullanıcı imaj girdilerinin adayla eşdeğer olduğunu bildirdi; geri alma yükseltme öncesi yedeğin ayrı kopyasında, yeni indirme/restart aynı test imajıyla boş veride denendi.
## Bilinen riskler
- Kabul edilmiş riskler: `docs/ACCEPTED_RISKS.md`.
- Sonraki FFmpeg smoke raporunda atlanan test varsa bildir; host sonucu container binary doğrulaması değildir.
- M6.2 containment planlama anında; nested yazmadan önce writer kök/parent doğrulamalı;
  root içi symlink davranışı TOCTOU koruması değil; hard link gerekli.
- Claude izinleri OS sandbox değil; built-in plugin'ler kalır, log kaynak metni içerebilir;
  izleyiciyi kapatmak işi durdurmaz, ana çağrı açık kalmalı.
