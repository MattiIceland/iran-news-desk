# زیرنویس دوزبانهٔ ویدیو (سبک بنیاد مهر پهلوی)

مشخصات کامل در `references/subtitles.md`. مراحل:

1. `ffmpeg -i video.mp4 -ac 1 -ar 16000 audio.wav`
2. `python3 transcribe.py` (در پوشهٔ کار؛ faster-whisper large-v3، زمان‌بندی کلمه‌به‌کلمه → `words.json`)
3. متن را دستی درست کن و ترجمه کن: فایل `cues_src.txt`، هر خط `شروع|پایان|زبان گفتاری (کوچک)|ترجمه (بزرگ)`؛ هر خط یک‌سطری (چک خودکار پهنا در مرحلهٔ ۴).
4. `node subpng.js cues.json png <skill>/assets/fonts` → هر زیرنویس یک PNG شفاف؛ هر سطری که از ۹۲۰ پیکسل پهن‌تر باشد `OVERFLOW` چاپ می‌شود.
5. `python3 retime.py -50 audio.wav cues.json cues_t.json` → شروع/پایان روی صدای واقعی، بدون زیرنویس در سکوت‌های بلند.
6. `python3 compose.py cues_t.json png video.mp4 out.mp4 [logo.png]` → خروجی ۱۹۲۰×۱۰۸۰.
