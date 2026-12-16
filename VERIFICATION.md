# کنترل تحویل

- جدول‌ها در مسیر جدید از چهار فایل خام بازسازی شدند؛ ۳۲ کنترل آماده‌سازی موفق بود.
- صفحه اصلی و هر چهار گزینه ناوبری با Streamlit AppTest بدون خطا اجرا شدند.
- در این آزمون کلید AvalAI وجود نداشت و هیچ درخواست مدل ارسال نشد؛ صحت اتصال زنده مدل در محیط TA هنوز آزموده نشده است.
- وابستگی‌ها با نسخه‌های محیط اجرایی موجود ثبت شده‌اند؛ نصب مجدد در محیط مجازی خالی در این تحویل آزموده نشده است.
- داده‌ها، خروجی‌های مالی، کلیدها و پایگاه‌های رسیدگی/لاگ وارد گیت نشده‌اند.

## Docker — تأییدشده در ۲۰۲۶/۱۲/۱۵

- ایمیج Python 3.13 Linux با نصب کامل requirements از صفر ساخته شد.
- prepare_data.py داخل کانتینر روی دیتاست واقعی اجرا شد؛ ۳۲ کنترل موفق بود.
- docker compose up -d اجرا شد و healthcheck وضعیت healthy داد.
- API /health و /api/summary و سلامت Streamlit پاسخ موفق دادند.
- صفحه اصلی و هر چهار بخش با Streamlit AppTest داخل Linux container بدون خطا باز شدند.
- تست محلی چهار صفحه بدون فراخوانی مدل بود. سپس یک درخواست کوتاه واقعی از داخل کانتینر به AvalAI / gpt-5.4 موفق شد: HTTP 200، وضعیت completed، پاسخ OK، زمان ۲٫۲۲ ثانیه و ۱۶ توکن (۱۱ ورودی، ۵ خروجی). کلید موقتاً از stdin داده شد و ذخیره نشد. این آزمون اتصال و تولید مدل را تأیید می‌کند؛ ارزیابی کامل گفتگوی مالی نیست.
- کلید و دیتاست داخل ایمیج قرار نگرفتند. داده‌ها از bind mount و سوابق از volume استفاده می‌کنند.


## Local repository acceptance — 2026-12-16

Tested the repository source against the full prepared dataset using Python 3.13, Streamlit AppTest and FastAPI TestClient. External model calls were blocked during these checks.

- Five financial checks passed: total contribution profit, highest and lowest province sales, months with sales increasing and profit decreasing, and contextual explanation of the previous comparison.
- Total contribution profit was checked against the sum of prepared order profits; evidence contracts were validated.
- Streaming API passed monthly comparison, its contextual explanation and a combined comparison-with-causes request. Warm combined request: 0.073 seconds in this test; this is not an end-user latency guarantee.
- All four UI pages loaded without exceptions. Assistant is the initial workspace; management dashboard is last. Model selection survived navigation.
- Default presentation example: product 1, Tir 1403, 8 alerts. Leakage example: Ordibehesht 1403, 626 loss-making orders, loss 148,250,791 units; financial reconciliation residual zero.
- Invalid model field produces HTTP 422 with the field name only. Empty model strings are normalized by the client to use the backend default.
- Stream transport now reads HTTP chunks instead of individual bytes.

These checks do not establish accuracy on unseen questions, commercial validity of alerts or live model availability. Docker was not rebuilt in this acceptance run. Financial formulas were unchanged.


## Docker verification of bbf04b6 — 2026-12-16

- Rebuilt repository image successfully with Docker Engine 28.0.1. Dependencies used cached layers; application source was rebuilt.
- Container healthy; API `/health` returned ok; Streamlit health HTTP 200.
- Ran on temporary host ports 8502 (UI) and 8001 (API) to avoid the native installation. Repository compose defaults remain 8501/8000.
- Streamed province ranking passed inside Linux container (0.97 seconds warm); combined monthly comparison and explanation passed (2.14 seconds warm), without model calls.
- Streamlit AppTest inside the container passed assistant startup and both presentation examples: 8 suspicion alerts and 626 loss-making orders.
- Live GPT-5.4 planning through AvalAI succeeded inside the container: a category discount/margin correlation analysis returned computed evidence. In the recorded second attempt there was one successful model call, 7,677 tokens, no failed HTTP model call, total 18.67 seconds.
- Optional second model call for final narrative was not admitted within the queue budget. Output correctly used verified Python calculation fallback. Complete model-written narration is therefore NOT confirmed by this Docker run. This remains a model-capacity limitation, not a Docker build failure.
- API key was passed via stdin and request header for testing, never committed or baked into the image. TA must configure their own key in local `.env`.
