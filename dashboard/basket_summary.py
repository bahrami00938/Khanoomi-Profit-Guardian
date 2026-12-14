"""Conservative adapter for clear, full-scope basket margin comparisons."""
import re,time
from financial_request import FinancialRequest,normalized

def run_clear_basket(a,question):
    text=normalized(question)
    multi=bool(re.search(r'چند\s*کالا',text));single=bool(re.search(r'تک\s*کالا|یک\s*کالا',text))
    if not (multi and single and 'حاشیه' in text and 'سود' in text):return None
    if re.search(r'\d',text) or any(w in text for w in ('ماه','سال','فصل','روز','اخیر','قبلی','همان','همین','دسته','محصول','استان','شهر','مشتری','برند','تامین','تخفیف','اگر','چرا','علت','سود خالص')):return None
    from extended_analytics import run_extended
    from execution_contract import checked_tool_report,attach_authority,trace_step
    start,end=[str(a.finance.manifest[k])[:10] for k in ('date_min','date_max')]
    q=FinancialRequest(dimension='store',metric='margin_percent',start_date=start,end_date=end,comparison_calendar='gregorian' if 'میلادی' in text else 'jalali',display_calendar='gregorian' if 'میلادی' in text else 'jalali')
    started=time.perf_counter()
    r=run_extended(a,'basket_margin',q,dict(years=[],percent=None,target_margin=None),question)
    checked_tool_report(r)
    rows=r['evidence'][0]['result']['rows'];by={x['basket'].replace('\u200c',''):x for x in rows}
    if set(by)=={'تککالا','چندکالا'} and all(x['margin_percent'] is not None for x in rows):
        one,many=by['تککالا']['margin_percent'],by['چندکالا']['margin_percent']
        answer=('بله' if many>one else 'خیر')+'؛ حاشیهٔ سود مشارکتی سفارش‌های چندکالایی **'+f'{many:.2f}٪'+'** و تک‌کالایی **'+f'{one:.2f}٪'+'** است؛ اختلاف **'+f'{abs(many-one):.2f}'+' واحد درصد** '+('بیشتر' if many>one else 'کمتر' if many<one else 'و برابر')+'.'
        r['answer']=answer+'\n\n'+r['answer']+'\n\nتک‌کالایی یعنی یک کد کالای متمایز در سفارش، حتی اگر تعداد آن چند واحد باشد. حاشیه هر گروه = مجموع سود سفارش‌های گروه ÷ مجموع فروش خالص همان گروه؛ این تفاوت اثبات نمی‌کند چندکالایی‌شدن علت افزایش سود است.'
    r.update(agent_mode='bounded_basket_comparison',execution_trace=[trace_step(0,'basket_margin',r,started)],narrative_status='verified_tool_answer',notice='ابزار محدود مقایسهٔ سبد؛ محاسبهٔ تازه روی کل اقلام سفارش‌ها؛ بدون مصرف اعتبار مدل.')
    return attach_authority(r,'deterministic_basket_comparison')
