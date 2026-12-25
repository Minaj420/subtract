# Accepted risks

Known limits accepted under the threat model in `AGENTS.md` → Proportionality and
`docs/WORKFLOW.md` → "Review sınıf sınırı (KARAR)". Not read on every task: lead and
reviewer read this file when a review finding appears, before classifying it.

Rules: one line per item, starting with the task code; only lead writes; replace or delete
an item when it no longer holds. Unaccepted verification gaps go to a `follow-up` issue, unfixed
exploitable security findings follow the private-finding rule (`docs/WORKFLOW.md`).

## Items

- UI-COLLECTION-PARITY — Tanınmayan, yalnız ses sunan bir liste (`other`) Video ile başlar; mod değiştirilmeden indirilirse öğeler görünür hatayla başarısız olur, Audio tek tık uzaktadır.
- M7-LibraryCopyUI — Plex yeniden seçilebilir olursa aynı taslaktaki eski ek kopya işareti kendiliğinden geri gelebilir; ayar yanıtı canlandırılarak gözlendi.
- M7-PlexDownload — Doğrulanamayan kopya diskte kalabilir; yayın ile katalog commit'i arasında kesinti olursa Retry dosyaları ezmeden fazladan fiziksel kopya bırakabilir.
- M6.5-T2 — Düşen/yinelenen TXXX değişmeden reddedilebilir (ID3v2.4 dahil).
- M6-PRIVATE — YouTube'da aynı gerçek başlık ve eksik availability yanlışlıkla elenebilir.
- M6.5-UI-Retry — Queue Retry hatası gösterildiği yüzey kaybolunca tekrar seslendirilebilir.
- M6-SMOKE — Test öncesi idle kontrolü atomik değil; test sırasında başka iş başlatılmaz.
- M6.5b-spec — Original remux EXIT_STATUS içindeki disk/izin hatası genel uyarıda kalabilir (PRODUCT_SPEC §14).
- M6.5c — Commit anında iptal canlı child uyarısını kaçırabilir; kayıt DB'de kalır, Activity sorgusu veya cursor ile replay'den erişilir.
- M6.5-T3 — Private staging'de lstat/FFmpeg açılışı, stat/unlink ve inode'a yerinde yazma mutlak yarış koruması sağlamaz.
- M6.5-T3 — Eski token'lı çıktılar cleanup'a kadar disk kullanır.
- M6.4f — Kill sonrası 5 sn reap ve en fazla 1 sn waiter drain; D-state garantisi yok, ek iptaller özgün kesintiyi değiştirmez, process-group kapsam dışı.
- M6.4f — Eski snapshot AAC etiketleri düzeltilmedi; MPEG 69/6b/40.34 layer bilgisi kesin değil.
- M6.4f-f3b — Eski snapshot profil bilgisi düzeltilmedi; eksik/bozuk/diğer H.264 profilleri veya interlaced copy her cihazda uyumlu olmayabilir, kaynak etiketi doğrulanmaz.
- M6.4c — Varsayılan dönüşüm zaman aşımı 3600 sn; yapılandırılabilir.
- M6.4b — Bozulmuş output profili DTO/SSE'yi bozabilir; sessiz Original fallback yok.
- STATE-MIGRATE — Eski kabul kaydı: Delete File stat/unlink penceresinde mutlak yarış koruması yok.
- STATE-MIGRATE — Eski kabul kaydı: Bazı terminal parent retryable alanları.
- STATE-MIGRATE — Eski kabul kaydı: Elisa M4A açma sorunu oynatıcıya özgü.
- M6-Q18 — HTTP kapanışında 5 sn sonunda istekler iptal edilebilir; Compose 30 sn aşımı ve migration sırasında stop için crash recovery sınırı sürer.
- M6-Q3-CommitBoundary — Sistemik SQLite COMMIT hatasında taze okuma yapılmaz, 500 dönülür ve sonraki işler korunur; kayıt kaldıysa Retry baştan başlayabilir, DB düzelince Clear yeni önizlemeyle denenir; kod işi yeniden açılmaz.
- M7-StartupProbe — Probe stat→unlink penceresinde yabancı dosya silinebilir; bu, klasöre önceden yazma yetkisi gerektirir. Probe rastgele adla oluşturulur ve hemen silinir.
- UI-VIDEO-SIZE — DNS'te takılan bir boyut okuması, 4 sn'lik toplam süre dolduktan sonra da ortak bir worker thread'i kısa süre tutabilir; etkisi yalnız geçici gecikmedir.
