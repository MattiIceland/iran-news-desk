# iran-news-desk: میز خبر اینستاگرام با تأیید انسانی

اسکیل Claude برای پیج خبری فارسی درباره ایران: اعدام و حقوق بشر، اعتراضات و انقلاب شیر و خورشید،
سخنان شاهزاده رضا پهلوی و سیاست ایران.

```
RSS (IHR، هرانا، بی‌بی‌سی فارسی، ایران‌وایر، ایران اینترنشنال، گوگل‌نیوز)
  → fetch_news.py          سرنخ‌ها، دسته‌بندی‌شده بر اساس موضوع
  → Claude                 تأیید با منبع اصلی، پیش‌نویس فارسی + ترجمه انگلیسی
  → desk.py check          قوانین تحریریه (منبع، ترجمه، نقل‌قول، هشتگ‌های ثابت، «تأییدنشده»)
  → render.py              اسلایدهای دوزبانه با پرچم شیر و خورشید تاج‌دار
  → make_reel.py           نسخه ویدیویی (ریلز 1080×1920)
  → تلگرام / ترمینال        ✅ شما تأیید می‌کنید
  → publish_instagram.py   فقط پست تأییدشده، و فقط اگر بعد از تأیید تغییری نکرده باشد
```

## هر پست همیشه

- **دوزبانه:** زیر هر متن فارسی، ترجمه انگلیسی می‌آید.
- **کپشن:** اول انگلیسی، بعد ترجمه کامل فارسی، بعد منبع و هشتگ‌ها؛ روی هم حداکثر ۲۲۰۰ کاراکتر (کوتاه‌تر هم قبول است).
- **منابع:** هر منبعی جز رسانه‌های وابسته به مجاهدین خلق (فهرست در `config/sources.json`).
- **هشتگ‌ها:** `#جاویدشاه #پاینده_ایران #JavidShah #LongLiveIran` زیر همه پست‌ها، به‌علاوه حداکثر یک
  هشتگ موضوعی، چون سقف Instagram پنج هشتگ است. برای تغییر، `config/brand.json` را ویرایش کنید.
- **پرچم:** پرچم شیر و خورشید تاج‌دار روی همه اسلایدها و ویدیوها.

## چه چیزی جلوی انتشار بدون تأیید را می‌گیرد

- `desk.py approve` از ترمینال واقعی (`/dev/tty`) می‌خواند، نه از ورودی برنامه. Claude یا یک اسکریپت
  نمی‌تواند به‌جای شما تأیید کند. راه دیگر تأیید، دکمه تلگرام است که فقط شناسه‌های کاربری مجاز
  می‌توانند بزنند.
- تأیید به هش متن و تصویرها گره خورده است. اگر بعد از تأیید یک کلمه یا یک پیکسل عوض شود،
  `publish_instagram.py` منتشر نمی‌کند و `desk.py list` وضعیت را `stale` نشان می‌دهد.
- انتشار به‌طور پیش‌فرض dry run است و فقط با `--publish` واقعاً منتشر می‌کند. هر پست فقط یک بار
  منتشر می‌شود.

## نصب

**Claude Code (پلاگین):**
```bash
cp -r skills/iran-news-desk ~/.claude/skills/
```

**claude.ai:** فایل `iran-news-desk-skill.zip` را در Settings → Capabilities → Skills آپلود کنید.
اسکریپت‌ها روی کامپیوتر خودتان یا یک سرور اجرا می‌شوند، نه داخل چت.

نیازمندی‌ها: Python 3.9 یا جدیدتر، Google Chrome یا Chromium، و برای ویدیو ffmpeg
(macOS: `brew install ffmpeg`). هیچ پکیج pip لازم نیست.

## راه‌اندازی (یک بار)

1. **هویت پیج:**
   ```bash
   mkdir -p ~/iran-news-desk-data
   cp skills/iran-news-desk/templates/voice.md ~/iran-news-desk-data/voice.md   # پرش کنید
   echo '{"handle": "@your_page"}' > ~/iran-news-desk-data/page.json
   ```
   نشان شیر و خورشید تاج‌دار همراه اسکیل هست. برای نسخه دیگری، PNG شفاف را در
   `~/iran-news-desk-data/emblem.png` بگذارید.

2. **ربات تأیید تلگرام** (اختیاری ولی توصیه می‌شود):
   - در @BotFather یک ربات بسازید و توکنش را بگیرید.
   - به ربات پیام بدهید، بعد شناسه چت و شناسه کاربری خودتان را از
     `https://api.telegram.org/bot<TOKEN>/getUpdates` بردارید.
   ```bash
   export TELEGRAM_BOT_TOKEN=...
   export TELEGRAM_CHAT_ID=...
   export TELEGRAM_ALLOWED_USER_IDS=123456789
   python3 skills/iran-news-desk/scripts/telegram_approval.py poll
   ```

3. **انتشار در اینستاگرام** (Instagram Graph API):
   - حساب باید Business یا Creator باشد.
   - در developers.facebook.com یک اپ بسازید، محصول Instagram را اضافه کنید و توکن طولانی‌مدت با
     دسترسی `instagram_business_content_publish` بگیرید.
   - Instagram عکس را از یک **آدرس عمومی** برمی‌دارد. پوشه `out/` هر پست را در یک هاست عمومی بگذارید
     (مثلاً Cloudflare R2، S3 یا GitHub Pages) به‌طوری که این آدرس‌ها باز شوند:
     `IMAGE_BASE_URL/<post-id>/slide-01.png` و برای ریلز `IMAGE_BASE_URL/<post-id>/reel.mp4`
   ```bash
   export IG_USER_ID=...
   export IG_ACCESS_TOKEN=...
   export IMAGE_BASE_URL=https://media.example.org/desk
   # اگر توکن از Facebook Login است:  export GRAPH_HOST=graph.facebook.com
   ```

## استفاده روزانه

به Claude بگویید: **«خبرهای امروز رو جمع کن و برای اعدام‌ها و بیانیه‌های شاهزاده پست آماده کن»**.
Claude سرنخ‌ها را جمع می‌کند، فهرست را نشان می‌دهد، بعد از انتخاب شما پیش‌نویس و رندر می‌کند و
پست‌ها را به تلگرام می‌فرستد. شما ✅ یا ❌ می‌زنید.

اگر poll را با `--publish-on-approve` اجرا کنید، ✅ همان لحظه منتشر می‌کند.
بدون آن، بعد از تأیید به Claude بگویید «پست <id> را منتشر کن».

### ویدیو (ریلز)

به Claude بگویید **«از این خبر ریلز هم بساز»**. یک نسخه 1080×1920 با زوم آرام و محو شدن بین اسلایدها
ساخته می‌شود، به تلگرام می‌آید و بعد از تأیید شما به عنوان Reel منتشر می‌شود.

موسیقی: فقط فایلی که حق استفاده‌اش را دارید (`--music track.mp3`). موسیقی کتابخانه Instagram از راه API
قابل انتخاب نیست. اگر آن را می‌خواهید، ویدیو را بی‌صدا بسازید و دستی در اپ منتشر کنید.

### زمان‌بندی خودکار

برای اینکه هر صبح پیش‌نویس‌ها خودکار در تلگرام منتظرتان باشند:

```bash
# crontab -e   (ساعت ۷ صبح)
0 7 * * * cd ~/iran-news-desk && claude -p "با اسکیل iran-news-desk خبرهای ۲۴ ساعت گذشته را جمع کن، حداکثر ۵ مورد مهم را پیش‌نویس و رندر کن و با telegram_approval.py send --all بفرست. چیزی را تأیید یا منتشر نکن." --allowedTools "Bash(python3 *) Read Write Edit WebFetch"
```

`telegram_approval.py poll --publish-on-approve` را هم به‌صورت سرویس دائمی (systemd، یا `tmux`) روی همان
سرور اجرا کنید. نتیجه: Claude پیش‌نویس می‌کند، شما روی گوشی تأیید می‌کنید و پست منتشر می‌شود.

## فایل‌ها

| مسیر | چیست |
| --- | --- |
| `skills/iran-news-desk/SKILL.md` | دستورالعمل Claude |
| `references/editorial.md` | قوانین تأیید خبر، نقل‌قول، کرامت قربانیان، اصلاحیه |
| `references/design.md` | رنگ، فونت، قطع‌ها، انواع اسلاید و الگوهای آماده |
| `config/sources.json` | فیدها، سطح اعتبار منبع‌ها و کلمات کلیدی هر موضوع |
| `templates/theme.css` | ظاهر اسلایدها. برای تغییر هویت بصری فقط این فایل را عوض کنید. |
| `config/brand.json` | هشتگ‌های ثابت، ترتیب کپشن، فایل نشان |
| `assets/lion-sun-crown.png` | نشان شیر و خورشید تاج‌دار (نشان خود مهر پهلوی، توضیح در ATTRIBUTION.md) |
| `scripts/` | `fetch_news`، `desk`، `render`، `make_reel`، `telegram_approval`، `publish_instagram` |

## اسکیل‌های همراه پیشنهادی

- [instagram-agent-skill](https://github.com/Jakeschincariol/instagram-agent-skill) (MIT): از `/ig-reel`
  برای هوک و بیت‌شیت ریلز، و از `/ig-carousel` و `/ig-caption` برای ساختار استفاده کنید.
  زبان آن انگلیسی است و قوانین editorial.md بر آن مقدم است.
- [video-shotcraft](https://github.com/vincentwei1021/video-shotcraft): ویدیوی موشن با Remotion برای
  ریلز توضیحی. رنگ‌ها و فونت design.md را به آن بدهید.
