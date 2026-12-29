# Telegram Signal Bot — LIQ Sweep Hunter v2 (Demo)

بوت إشارات ذهب XAUUSD M5 كيصيفط الصفقات لـTelegram بـEntry وTP1 وTP2 وSL،
وتحديث ملي تضرب TP ولا SL، مع رصيد وهمي $150 ومخاطرة 1%.

الاستراتيجية: سحب سيولة + بروفايل + دلتا تقديرية + رفض، جلسة 08:00–17:00
بتوقيت المغرب، فلتر اتجاه EMA20/50، ستوب أقصى $9.
Backtest 60 يوم: 14 صفقة، Winrate TP1 ‏71.4%، مجموع +8R قبل التكاليف.
هادا رقم تاريخي بعينة صغيرة، ماشي ضمان أن المستقبل يكون فوق 60%.

## الإعداد
1. في Telegram هضر مع @BotFather وصاوب بوت بـ /newbot وخود الـToken.
2. صيفط أي رسالة لبوتك الجديد.
3. جيب Chat ID ديالك من @userinfobot.
4. شغل `python3 setup.py` ودخل الـToken والـChat ID عندك في الجهاز.
   ما تصيفط الـToken لحتى واحد في الشات، حتى أنا.
5. شغل البوت: `python3 bot.py` وخليه خدام. وقفو بـ Ctrl+C.
   على الهاتف: Termux من F-Droid، `pkg install python unzip -y`.

تجربة بلا Telegram: `python3 bot.py --once`
النتائج كتسجل في trades.csv. Demo فقط، بلا فلوس حقيقية.

## تحسينات v3
- أوامر Telegram: /status للإحصائيات والـWinrate، /stop للإيقاف، /help للمساعدة.
- تسجيل كل الصفقات المغلقة في الحالة لحساب Winrate حقيقي بلا حذف.
- تنبيهات TP/SL مع الرصيد الوهمي بعد كل صفقة.

## نسخة متوازنة v4
إعدادات مضبوطة لهدف Winrate واقعي بين 50% و60% مع صفقات أكثر:
Trailing ATR×2، انتظار رفض 12 شمعة، خدمة كل الساعات، فلتر اتجاه EMA، ستوب أقصى $9.
Backtest 60 يوم: 36 صفقة، Winrate TP1 ‏58.3% في النصفين، مجموع +7.5R قبل التكاليف.

## التشغيل في Cloud مجاني (GitHub Actions)
بلا بطاقة وبلا سيرفر: GitHub كيشغل البوت كل 15 دقيقة مجاناً.
1. صاوب حساب GitHub إلا ما عندكش، وصاوب Repository جديد Private.
2. ارفع ملفات هاد المجلد كاملة، بما فيها مجلد .github.
3. في Repository: Settings ثم Secrets and variables ثم Actions، وزيد سرين:
   TELEGRAM_BOT_TOKEN و TELEGRAM_CHAT_ID (من BotFather وuserinfobot).
   ما تحطش الـToken في الكود ولا في الشات.
4. من تبويب Actions فعل الـWorkflows، وشغل "LIQ Signal Bot (Demo)" يدوياً أول مرة بـ Run workflow للتجربة.
5. من بعد غادي يخدم وحدو كل 15 دقيقة ويصيفط الإشارات لـTelegram، والحالة كتحفظ في Repository.

ملاحظة: GitHub Actions يقدر يتأخر بعض الدقائق على الجدولة، فالإشارة تقدر توصل متأخرة شوية على إغلاق الشمعة. Demo فقط.
