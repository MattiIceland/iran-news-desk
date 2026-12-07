---
name: iran-news-desk
description: >-
  Persian Instagram news desk for Iran coverage: executions and human rights,
  protests and the Lion and Sun national revolution, Prince Reza Pahlavi's
  statements, Iranian politics. Collects leads from RSS, verifies them against
  sources, drafts Persian carousels / single posts / stories and captions,
  renders 1080x1350 slides, and queues them for HUMAN approval (terminal or
  Telegram). Every post is bilingual (Persian + English), carries the crowned
  Lion and Sun flag and the fixed hashtags, and can also be cut as a Reel video.
  Publishes to Instagram only after approval. Use when the user says
  «خبر امروز»، «پست بساز»، «کاروسل اعدام»، «بیانیه شاهزاده»، «صف تأیید»، «منتشر کن»،
  "news desk", "draft today's posts", or asks to automate the Instagram page.
---

# iran-news-desk

میز خبر یک پیج اینستاگرام فارسی. از این اسکیل برای جمع‌آوری، تأیید و پیش‌نویس خبر استفاده کن.
**هیچ چیزی بدون تأیید انسانی منتشر نمی‌شود.**

## قانون اول: تو تأیید نمی‌کنی

- هرگز `desk.py approve` را اجرا نکن و هرگز سعی نکن آن را دور بزنی (pipe، tty جعلی، ویرایش دستی
  `status` یا `approval` در `post.json`). تأیید فقط کار کاربر است، در ترمینال خودش یا با دکمه تلگرام.
- `publish_instagram.py --publish` را فقط وقتی اجرا کن که کاربر در همین گفتگو برای همان post id
  صریحاً گفته باشد «منتشر کن». اسکریپت هم بدون تأیید معتبر اجرا نمی‌شود.
- اگر کاربر گفت «همه را خودت تأیید کن»، توضیح بده که دکمه تلگرام همین کار را با یک لمس انجام می‌دهد.
  این قانون برای پیجی با این موضوع یک محافظ است، نه مانع.

## پیش از شروع

1. `references/editorial.md` را بخوان. قوانین تأیید خبر، نقل‌قول و کرامت قربانیان آنجاست.
2. `references/design.md` را بخوان، مخصوصاً انواع اسلاید و الگوهای آماده.
3. `config/voice.md` را بخوان (یا `~/iran-news-desk-data/voice.md` اگر هست، که مقدم است): القاب،
   اصطلاحات (جاویدنام / جان‌باخته)، لحن، جای موضع پیج و خط قرمزها. **این فایل بر سلیقه تو مقدم است.**
   در هر پست اصطلاحات جدول آن را دقیقاً به کار ببر، به هر دو زبان.

مسیر داده `~/iran-news-desk-data` است (با `NEWS_DESK_HOME` عوض می‌شود). اسکریپت‌ها در
`scripts/` این اسکیل هستند و فقط به کتابخانه استاندارد Python و یک Chrome نیاز دارند.

## گردش‌کار

### ۱. جمع‌آوری

```bash
python3 scripts/fetch_news.py --hours 24          # همه موضوع‌ها
python3 scripts/fetch_news.py --topic execution   # فقط اعدام
```

خروجی سرنخ است، نه خبر تأییدشده. ۳ تا ۸ مورد مهم را انتخاب کن. اولویت: اعدام‌ها و احکام جدید،
سخنرانی و بیانیه شاهزاده، اعتراضات و اعتصاب‌ها. تکراری‌ها را حذف کن (یک رویداد از چند منبع
یعنی یک پست با چند منبع). فهرست را با یک خط توضیح برای هر مورد به کاربر نشان بده و بپرس کدام‌ها پست شوند.
اگر کاربر از قبل گفته «خودت انتخاب کن»، انتخاب کن و دلیلش را بگو.

### ۲. تأیید خبر

برای هر مورد انتخاب‌شده، لینک را باز کن و به **منبع اصلی** برس. اگر WebFetch / جست‌وجو داری،
دست‌کم یک منبع مستقل دیگر پیدا کن. سطح `verification.status` را طبق جدول editorial.md
تعیین کن و در `notes` بنویس چه چیزی را از کجا چک کردی. نام‌ها، سن، شهر و تاریخ را دقیقاً از
منبع بردار. چیزی که پیدا نکردی را حدس نزن؛ فیلد را خالی بگذار و به کاربر بگو.

### ۳. پیش‌نویس

```bash
python3 scripts/desk.py new --from-lead <lead-id> --format carousel
```

بعد `post.json` را پر کن:
- `category`: یکی از execution، pahlavi، revolution، iran_politics یا news.
- `slides`: هر فیلد فارسی یک **همزاد انگلیسی** با پسوند `_en` دارد، مثل `title_en`، `text_en`،
  `subtitle_en`، `kicker_en`، `items_en`، `name_en`، `city_en`، `charge_en`، `label_en` و `who_en`.
  جدول کامل در `references/design.md` است.
- `caption_en` و `caption_fa`: متن کامل انگلیسی و ترجمه کامل فارسی آن. روی هم، با منبع و هشتگ‌ها،
  کپشن حداکثر ۲۲۰۰ کاراکتر است و دو بخش تقریباً هم‌اندازه‌اند. کپشن کوتاه‌تر هم قبول است
  (`desk.py check` فقط هشدار می‌دهد). ساختار و نوع پست را از بخش «لحن کپشن‌ها» در `config/voice.md` بگیر.
- `hashtag_extra`: حداکثر یک هشتگ موضوعی.
- `alt_text`.
- `sources`: هر منبع با `name`، `name_en`، `url` و `tier`.
- `verification`.

اسلاید `quote` باید `source_url` داشته باشد.

**کپشن را دستی نساز.** فیلد `caption` همیشه خودکار ساخته می‌شود: اول انگلیسی، بعد فارسی، بعد منبع
به دو زبان، و بعد هشتگ‌های ثابت `#جاویدشاه #پاینده_ایران #JavidShah #LongLiveIran` به‌علاوه `hashtag_extra`.
هشتگ را داخل `caption_en` یا `caption_fa` ننویس. Instagram حداکثر ۵ هشتگ قبول می‌کند و چهارتای آن ثابت است.

**ترجمه** (جزئیات در editorial.md): ترجمه باید دقیق باشد، نه تبلیغاتی. نام‌ها همیشه با یک املای
لاتین نوشته می‌شوند. اگر منبع انگلیسی املای نام را دارد، همان را بردار. اصطلاحات حقوقی دقیق ترجمه می‌شوند،
مثلاً «قصاص» qisas (retribution) است، نه execution. نقل‌قولی که اصلش انگلیسی است، در `text_en` کلمه‌به‌کلمه
اصل را بیاور.

قواعد نوشتن:
- کاور حداکثر ۶ تا ۸ کلمه. خود خبر را بگو، نه برچسب («اعدام سه زندانی در قزل‌حصار»، نه «خبر مهم»).
- یک ایده در هر اسلاید. اسلاید خبر فقط واقعیت است و موضع پیج در کپشن یا اسلاید آخر می‌آید.
- جمله اول `caption_en` قلاب است (نقل‌قول کوتاه یا تاریخ و مناسبت) و ۱۲۵ کاراکتر اول کپشن را می‌سازد.
- منابع وابسته به مجاهدین خلق ممنوع‌اند؛ `desk.py check` و `fetch_news.py` آن‌ها را رد می‌کنند.
- اگر اسکیل `/ig-caption` یا `/ig-carousel` (instagram-agent-skill) نصب است، از قواعد ساختارشان
  استفاده کن. ولی قواعد editorial.md بر آن‌ها مقدم است.

### ۴. بررسی و رندر

```bash
python3 scripts/desk.py check <id>      # خطای ✗ را رفع کن تا OK شود
python3 scripts/render.py <id>
```

بعد از رندر، **خودت تصویرها را با Read نگاه کن**: متن بریده نشده باشد، راست‌به‌چپ درست باشد و
فونت فارسی لود شده باشد (اگر حروف جدا جدا یا مربعی است، فونت لود نشده). اگر مشکلی هست،
`post.json` را اصلاح کن و دوباره رندر کن.

### ۵. فرستادن برای تأیید

```bash
python3 scripts/desk.py show <id>                    # خلاصه برای کاربر
python3 scripts/telegram_approval.py send --all      # اگر تلگرام تنظیم شده
```

به کاربر بگو کدام پست‌ها آماده‌اند، مسیر تصویرها کجاست، و هر نکته‌ای که تأییدش لازم است
(مثلاً «سن را فقط یک منبع گفته»). کاربر در ترمینال `desk.py approve <id>` را می‌زند یا در تلگرام ✅.

### ۶. انتشار (فقط بعد از تأیید)

```bash
python3 scripts/publish_instagram.py <id>             # dry run
python3 scripts/publish_instagram.py <id> --publish   # فقط با دستور صریح کاربر
```

اگر انتشار وسط کار خطا داد، **دوباره اجرا نکن**. اول از کاربر بخواه پیج را نگاه کند، چون ممکن است
پست رفته باشد و اجرای دوباره آن را دو بار منتشر کند.

## اصلاحیه

اگر کاربر گفت خبری غلط بوده، یک پست جدید با `category: correction` بساز: کاور «اصلاحیه» و
یک اسلاید که می‌گوید چه چیزی غلط بود و درستش چیست. متن پیشنهادی ویرایش کپشن پست قبلی را هم بده.

## ریلز (ویدیو)

برای خبرهای مهم، از همان خبر یک نسخه ریلز هم بساز. ریلز در Instagram بیشتر از کاروسل دیده می‌شود.

```bash
python3 scripts/desk.py clone <id> --format reel     # همان محتوا، قطع 1080x1920
python3 scripts/render.py <reel-id>
python3 scripts/make_reel.py <reel-id> [--music track.mp3]
```

`make_reel.py` هر اسلاید را به اندازه زمان لازم برای خواندن متن فارسی و انگلیسی نشان می‌دهد، با زوم
آرام و محو شدن بین اسلایدها. بعد از ساخت، چند فریم ویدیو را با ffmpeg استخراج کن و نگاه کن.
موسیقی فقط با فایلی اضافه شود که کاربر حق استفاده‌اش را دارد. موسیقی کتابخانه Instagram از راه API
در دسترس نیست؛ اگر کاربر آن را می‌خواهد، `reel.silent_ok: true` بگذار تا خودش موقع انتشار دستی اضافه کند.
ریلز هم از همین صف تأیید رد می‌شود و ویدیو برای بررسی به تلگرام فرستاده می‌شود.

برای ریلز روایی‌تر با هوک و صداگذاری، `/ig-reel` (هوک و بیت‌شیت) یا video-shotcraft را با همین
رنگ‌ها، پرچم و فونت به کار ببر و فایل نهایی را با نام `out/reel.mp4` بگذار.
