"""Check requested analytical jobs, independently of model arithmetic."""
from financial_request import normalized

def requested_jobs(question):
    t=normalized(question)
    discount='تخفیف' in t
    relation=discount and ('سود' in t or 'حاشیه' in t) and any(w in t for w in ('همراه','همبستگی','ارتباط','رابطه','هم زمان','باعث'))
    temporal_comparison=any(w in t for w in ('ماه','دوره','زمان')) and any(w in t for w in ('افزایش','بیشتر','زیاد','بالا')) and any(w in t for w in ('کاهش','کمتر','کم شد','پایین','افت'))
    relation=relation or discount and ('سود' in t or 'حاشیه' in t) and temporal_comparison
    # A prohibition on claiming causality is not a request for diagnosis.
    diagnostic_text=t
    import re
    diagnostic_text=re.sub(r'علت\s+قطعی[^؛؟.!]*?(?:ندان|نیست|نگیر|تلقی نکن)', '',diagnostic_text)
    diagnosis=any(w in diagnostic_text for w in ('چرا','علت','دلیل','عوامل','ریشه','علل'))
    review=discount and any(w in t for w in ('بازبینی','بازنگری','نامناسب','مناسب نبود','اصلاح','پرریسک','پر ریسک'))
    sequence=any(w in t for w in ('سپس','بعدش','در ادامه','همچنین','بعد از آن'))
    return {'discount_relation':relation,'diagnosis':diagnosis,'discount_review':review,'multi_step':(relation and (diagnosis or review)) or (sequence and diagnosis)}

def needs_orchestration(question):
    return requested_jobs(question)['multi_step']

def validate_plan_coverage(question,plan):
    jobs=requested_jobs(question)
    if plan.get('status')!='ready' or not jobs['multi_step']:return
    tools={s['tool'] for s in plan['steps']}
    if jobs['discount_relation'] and (jobs['diagnosis'] or jobs['discount_review']):
        from financial_request import expected_dimension,explicit_ids
        t=normalized(question)
        if expected_dimension(t)=='category' and not explicit_ids(t,'دسته'):
            raise ValueError('تحقیق وابستهٔ فعلی دوره‌های ماهانه را بررسی می‌کند؛ برای تفکیک دسته‌ها یک کد دسته لازم است و نباید همهٔ دسته‌ها را با کل فروشگاه جایگزین کرد.')
        if 'فصل' in t and 'ماه' not in t:
            raise ValueError('تحقیق وابستهٔ فعلی ماهانه است؛ گزارش فصلی نباید با ماهانه جایگزین شود.')
        for step in plan['steps']:
            if step['tool']=='discount_profit_investigation':
                metric=step['request']['metric']
                if 'حاشیه' in t and metric!='margin_percent':raise ValueError('شاخص خواسته‌شده حاشیهٔ سود است؛ metric=margin_percent لازم است، نه مبلغ سود.')
                if 'حاشیه' not in t and any(w in t for w in ('کاهش سود','سود کمتر','مبلغ سود')) and metric!='profit':raise ValueError('شاخص خواسته‌شده مبلغ سود است؛ افت حاشیه نباید جای کاهش مبلغ سود قرار گیرد.')
        if 'discount_profit_investigation' not in tools:
            raise ValueError('درخواست شامل مقایسهٔ تخفیف و سود و پیگیری همان دوره‌هاست؛ رتبه‌بندی یا گزارش مستقل کافی نیست. ابزار discount_profit_investigation را با دامنه و تقویم درخواست اجرا کن؛ این ابزار دوره‌یابی، تجزیهٔ عوامل و بازبینی کالاهای همان دوره‌ها را با کنترل پوشش انجام می‌دهد.')

def validate_answer_coverage(question,report):
    jobs=requested_jobs(question)
    if not jobs['multi_step']:return
    if jobs['discount_relation']:
        evidence=[e for e in report.get('evidence',[]) if e.get('tool')=='discount_profit_investigation']
        if not evidence:raise ValueError('پاسخ چندمرحله‌ای شواهد پیگیری دوره‌های شناسایی‌شده را ندارد.')
        coverage=evidence[0]['result'].get('coverage',{})
        required=['discount_relation']+(['diagnosis'] if jobs['diagnosis'] else [])+(['discount_review'] if jobs['discount_review'] else [])
        if any(coverage.get(k) not in ('completed','not_applicable_no_matching_periods') for k in required):raise ValueError('همهٔ بخش‌های درخواست محاسبه و مستند نشده‌اند.')
