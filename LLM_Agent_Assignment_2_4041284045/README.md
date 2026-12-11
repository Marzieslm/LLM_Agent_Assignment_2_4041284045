# سامانه چندعاملی تولید داستان اختصاصی کودک (AutoGen)

تمرین دوم درس Agents LLM. سه عامل مستقل با **AutoGen AgentChat** و مدل زبانی از طریق **AvalAI** (API سازگار با OpenAI):

| عامل | وظیفه | فایل |
|---|---|---|
| Author (نویسنده) | نوشتن پیش‌نویس و بازنویسی بر اساس بازخورد | `agents/author.py` |
| Editor (ویراستار) | بررسی با چک‌لیست و بازخورد JSON | `agents/editor.py` |
| Storyteller (داستان‌گو) | تبدیل نسخه تأییدشده به روایت بلندخوانی | `agents/storyteller.py` |

دستورالعمل سیستمی هر عامل در پوشه `prompts/` است.

## نصب (Windows / PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

(Linux/macOS: `source .venv/bin/activate`). نسخه Python ۳.۱۰ یا بالاتر لازم است.

## تنظیم AvalAI (متغیرهای محیطی)

| متغیر | توضیح |
|---|---|
| `AVALAI_API_KEY` | **الزامی.** کلید API (هرگز در کد یا گیت قرار نگیرد) |
| `AVALAI_BASE_URL` | اختیاری. پیش‌فرض: `https://api.avalai.ir/v1` |
| `AVALAI_MODEL` | اختیاری. پیش‌فرض: `gpt-4o-mini` (باید در لیست مدل‌های مجاز حساب باشد) |
| `CALL_DELAY` | اختیاری. فاصله (ثانیه) بین درخواست‌ها؛ پیش‌فرض ۳. اگر خطای ۴۲۹ دیدید `16` بگذارید |

Windows (PowerShell):
```powershell
$env:AVALAI_API_KEY="your_api_key_here"
```
Linux/macOS:
```bash
export AVALAI_API_KEY="your_api_key_here"
```
فایل `.env.example` فهرست متغیرها را بدون کلید واقعی نشان می‌دهد.

## اجرا

```
python main.py --input input.json --output output.json
```

- ورودی و خروجی مطابق قرارداد تمرین هستند (`story_id`, `title`, `story`, `moral`, `age_range`).
- هر اجرا یک لاگ خوانا در `logs/` می‌سازد (پیش‌نویس، بازخورد ویراستار، بازنویسی، نسخه داستان‌گو، بازبینی نهایی).
- نمونه‌ها: پوشه `examples/`، مثلاً:
  ```
  python main.py --input examples/public_02_input.json --output examples/public_02_output.json
  ```

## نکات
- حداکثر ۲ دور بازنویسی؛ بعد از آن بهترین نسخه انتخاب می‌شود.
- AvalAI ممکن است تعداد درخواست در دقیقه را محدود کند (خطای ۴۲۹). برنامه خودکار صبر و تلاش مجدد می‌کند.
- جزئیات معماری، نمودار و تحلیل شکست: `report.md`
