# Durum — iş akışı: `docs/WORKFLOW.md`
## Şu an
- Mod: Claude-only; GPT review başlangıcı: db847e12048e64d90372c9290966a71ad3458430; sonradan incelendi: STATE-MIGRATE, WF-GH-ISSUE-LABEL
- Lead/reviewer/implementer tanımı GPT‑6.2 Sol (implementer pasif); Luna/Claude değişmedi. ARCH-A tamam: smoke/kapanış STATE'te; ARCH bayat durumları güncellenir, karar çatışmasında durulur.
- Uzlaştırma yedek dalı korunur; push yalnız açık kullanıcı talebi ve hedefle.
- DOCS-ARCH-SPLIT: §59 M0–M5 tarihçesi ayrıldı; kalan milestone ve kararlar için genişletme onayı yok.
- Subtract toplu görsel kontrolü UI yenilemesine ertelendi: masaüstü/dar ekran, sekme, sürüm göstergesi, API docs sürümü ve Plex uyarısı. Sonraki yayın ertelendi.
## Sıradaki iş
- **WF-GH-ISSUE — doğrulama:** Bash 3.2 ek turu ve review tamam; gerçek macOS Bash 3.2 çalıştırması #6'da. WF-STATE-WARN tamam (70 satırda uyar ve devam et). Sıradaki: `/normal-mod`; işaret sonrası bekleyen (incelenmemiş) commit kalmadıysa işaret review'suz kalkar.
- **Bağımlılık güvenliği — kapsam kapandı:** React Router, Vite ve Vitest yamaları doğrulandı; 2026-12-06 macOS temiz kurulum, 493 test ve build PASS; çalışma zamanı npm audit 0. **OPS-DEP-PERM** kapandı; npm güncelleme yolu canlı doğrulandı. Docker hedefli yerel Python kilit taraması 36+13 pakette 0 bilinen açık (imaj içi değil); adapter ayrı mypy’da 3 eski tanı. Kalan npm geliştirme bulguları OPS-MAINT-STRATEGY’ye ertelendi.
- v0.1 kapandı (`v0.1.0`): son gate 8/8, kullanıcı Docker Compose kabulü 5/5 PASS; plansız v0.1 zorunluluğu saptanmadı.
- **OPS-PY-LOCK kapandı:** 2026-12-05 macOS arm64 izole Compose ve kullanıcı gerçek YouTube indirme PASS. GitHub Actions henüz çalışmadı.
- **M7/S1:** PR #4 `main`'de; izole yükseltme ve geri alma doğrulandı. Canlı geçiş, canlı Plex ve Fedora/SELinux denenmedi; eski root sahipli Plex alt klasörleri yazma izni gerektirebilir. Diğer planlar: test kapsamı ve en yavaş testler, imaj boyutu, boşta RAM ve log büyümesi; Starlette httpx→httpx2 uyarısı bağımlılık bakımında.
- **OPS-RESTORE:** Gerçek Ubuntu homelab yedeğinden izole uygulama verisi geri yükleme PASS; kaynak sürüm eşleşmesi şema düzeyinde, Plex medyası ve kesilmiş işler denenmedi. Sonraki yedeklerde imaj kimliği ve tutarlı yedek yöntemi gerekli. **OPS-MAINT-STRATEGY — Bakım stratejisi (sonraya):** Ayrı prosedür oluştur; Undici, ESLint zinciri, Zod ve Source Map JS kaynaklı 13 npm geliştirme paketi bulgusunu yeniden değerlendir.
- **RETRO-V01 (planlandı, henüz başlanmadı):** v0.1 ajan sürecini değerlendir: review'da gerçek hatalar ve gürültü, en çok kota tüketen milestone'lar, Opus seçiminin nerede gerekli olduğu.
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
