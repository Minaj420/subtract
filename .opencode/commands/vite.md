---
description: Canlı UI önizlemesi — Vite (5173) ve izole test backend'i (8000)
---

Türkçe cevap ver. Yalnız yerel önizlemeyi hazırla; başka iş başlatma.
Mevcut ajanın izinleriyle çalış; başka ajana geçme, işi devretme.

Repo kökünü araç `workdir` parametresiyle vererek yalnız şu komutu, argümansız ve tek
çağrıyla çalıştır:

```bash
bash scripts/vite-preview.sh
```

Betik çalışan izole önizlemeyi yeniden kullanır, yalnız eksik parçayı başlatır. Test verisi
`tmp/vite-preview/` altındadır; `data/`, `backend/data/` ve Plex kullanılmaz.

- `HAZIR` çıktısında http://localhost:5173/ linkini ver; parçaların yeni mi başlatıldığını
  yoksa zaten mi çalıştığını tek cümleyle belirt.
- `ENGEL` çıktısında, komut hatasında veya izin reddinde linki verme; engeli ve ilgili
  süreç/log satırını açıkça bildirip dur. Süreç kapatma, başka port deneme, yeniden deneme
  veya izin aşma yok.
- Build alma; kaynak, yapılandırma, STATE veya Git değişikliği yapma.
