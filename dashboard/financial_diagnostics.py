"""Typed financial diagnostics; no generated code and no model arithmetic."""
import json,re
from functools import lru_cache
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from financial_request import FinancialRequest,normalized
from financial_query import aggregate

CATALOG={
 'order_loss_summary':'تعداد یکتای کل سفارش‌ها و سفارش‌های با سود مشارکتی منفی، مجموع مبلغ زیان سفارش‌های منفی و درصدشان؛ بدون conditions؛ کل دوره.',
 'discounted_order_loss_summary':'تعداد یکتای سفارش تخفیف‌دار زیان‌ده و مجموع زیان آنها؛ ابتدا کل سود سفارش، سپس شرط حداقل یک ردیف تخفیف مثبت؛ بدون conditions و discount_analysis؛ کل دوره.',
 'category_discount_relation':'رابطه نرخ وزنی تخفیف و حاشیه سود در هر دسته اصلی: همبستگی بین ماه‌های کامل شمسی به تفکیک دسته؛ نه فقط همبستگی کل فروشگاه و نه علت؛ کل دوره.'}

@lru_cache(maxsize=2)
def discounted_ids(path,stamp,size):
    ids=set()
    for batch in pq.ParquetFile(path).iter_batches(batch_size=150000,columns=['order_id','discount_rate']):
        f=batch.to_pandas()
        if f.discount_rate.isna().any() or not f.discount_rate.between(0,1).all():raise ValueError('نرخ تخفیف نامعتبر است.')
        ids.update(f.loc[f.discount_rate.gt(0),'order_id'].unique().tolist())
    return frozenset(ids)

def run_diagnostic(assistant,tool,question):
    start,end=[str(assistant.finance.manifest[k])[:10] for k in ('date_min','date_max')]
    plan=FinancialRequest(start_date=start,end_date=end,comparison_calendar='jalali',display_calendar='jalali')
    fmt=lambda n:f'{n:,}'
    if tool in ('order_loss_summary','discounted_order_loss_summary'):
        f,digest=assistant.finance._orders(None,5)
        # Validate the same complete-order accounting contract used by shipping.
        from shipping_summary import shipping_metrics
        shipping_metrics(f)
        eligible=f
        if tool=='discounted_order_loss_summary':
            path=next(Path(x['path']) for x in assistant.finance.manifest['sources'] if x['file']=='sales.parquet')
            eligible=f.loc[f.order_id.isin(discounted_ids(str(path),path.stat().st_mtime_ns,path.stat().st_size))]
        loss=eligible.loc[eligible.profit.lt(0)]
        values={'orders_checked':len(f),'eligible_orders':len(eligible),'negative_orders':len(loss),'loss_amount':int(-loss.profit.sum()),'loss_percent':100*len(loss)/len(eligible) if len(eligible) else None}
        qualifier='تخفیف‌دار ' if tool=='discounted_order_loss_summary' else ''
        answer='**'+fmt(len(loss))+' سفارش '+qualifier+'زیان‌ده** از **'+fmt(len(eligible))+' سفارش '+qualifier+'** شناسایی شد؛ مجموع مبلغ زیان آن‌ها **'+fmt(values['loss_amount'])+' واحد** است.'
        if values['loss_percent'] is not None:answer+=' سهم سفارش‌های زیان‌ده **'+f"{values['loss_percent']:.2f}٪"+'** است.'
        answer+='\n\nسود همهٔ اقلام هر سفارش ابتدا جمع شده و هر سفارش فقط یک بار شمارش شده است؛ زیان چند قلم الزاماً به معنی زیان کل سفارش نیست.'
        if tool=='discounted_order_loss_summary':answer+=' تخفیف‌دار یعنی حداقل یک ردیف با نرخ تخفیف مثبت؛ این شرط، علت زیان را اثبات نمی‌کند.'
        facts=[{'شاخص':label,'مقدار':values[key]} for key,label in [('eligible_orders','تعداد سفارش مبنا'),('negative_orders','تعداد سفارش زیان‌ده'),('loss_amount','مجموع زیان سفارش‌های منفی'),('loss_percent','درصد سفارش‌های زیان‌ده')]]
        ev=assistant.finance._order_envelope(tool,None,5,{'derived':values,'facts':facts},digest)
    elif tool=='category_discount_relation':
        raw,checked=aggregate(assistant.engine.signature(plan),start,end,'jalali_month',(),(),json.dumps({'discount_analysis':True}),secondary='category')
        from financial_summary import period_bounds
        valid=[r for r in raw if period_bounds(r['group_values']['jalali_month'],'jalali',True)[0]>=start and period_bounds(r['group_values']['jalali_month'],'jalali',True)[1]<=end]
        facts=[]
        for category in sorted({r['group_values']['category'] for r in valid}):
            subset=[r for r in valid if r['group_values']['category']==category];f=pd.DataFrame(subset)
            paired=f[['weighted_discount_percent','margin_percent']].dropna()
            corr=float(paired.corr().iloc[0,1]) if len(paired)>=3 and paired.nunique().min()>1 else None
            sales=sum(r['net_revenue'] for r in subset);profit=sum(r['profit'] for r in subset);listed=sum(r['list_amount'] for r in subset);discount=sum(r['discount_amount'] for r in subset)
            facts.append({'دسته':category,'ماه‌های قابل مقایسه':len(paired),'تخفیف وزنی درصد':discount/listed*100 if listed>0 else None,'حاشیه سود درصد':profit/sales*100 if sales>0 else None,'همبستگی ماهانه':corr})
        answer='رابطهٔ تخفیف و حاشیهٔ سود برای **هر دسته به‌صورت جداگانه** و بر مبنای ماه‌های کامل شمسی محاسبه شد:\n\n'
        answer+='\n\n'.join('دستهٔ **'+str(r['دسته'])+'**: '+str(r['ماه‌های قابل مقایسه'])+' ماه؛ همبستگی **'+(f"{r['همبستگی ماهانه']:+.4f}" if r['همبستگی ماهانه'] is not None else 'تعریف‌نشده')+'**؛ تخفیف وزنی '+f"{r['تخفیف وزنی درصد']:.2f}٪"+' و حاشیهٔ سود '+f"{r['حاشیه سود درصد']:.2f}٪"+'.' for r in facts)
        answer+='\n\nهمبستگی پیرسونِ نرخ وزنی تخفیف و حاشیهٔ سود ماهانه، رابطهٔ توصیفی است؛ فصل، تورم و ترکیب کالا کنترل نشده‌اند و علت کاهش سود را اثبات نمی‌کند. نرخ وزنی تخفیف = مجموع تخفیف ÷ ارزش لیست؛ حاشیه سود = سود مشارکتی ÷ فروش خالص. در کمتر از سه ماه یا بدون تغییر شاخص‌ها، همبستگی گزارش نمی‌شود.'
        ev=assistant.finance._advanced_envelope(tool,plan.as_dict(),{'facts':facts,'rows':facts,'lines_checked':checked,'months':valid})
    elif tool=='province_shipping':
        from extended_analytics import run_extended
        from compact_dialogue import STEP_DEFAULTS
        from dataclasses import replace
        report=run_extended(assistant,tool,replace(plan,dimension='province',limit=50),STEP_DEFAULTS,question)
        rows=report['evidence'][0]['result']['rows']
        if rows:
            highest=max(rows,key=lambda x:x['mean_shipping_cost']);lowest=min(rows,key=lambda x:x['mean_shipping_cost'])
            report['answer']='بله؛ میانگین هزینهٔ واقعی ارسال هر سفارش در استان‌ها متفاوت است. بیشترین میانگین در **استان '+str(highest['province_id'])+'** با **'+f"{highest['mean_shipping_cost']:,.2f}"+' واحد** و کمترین در **استان '+str(lowest['province_id'])+'** با **'+f"{lowest['mean_shipping_cost']:,.2f}"+' واحد** است. هر سفارش فقط یک بار محاسبه شده است.\n\n'+report['answer']
        return report
    elif tool=='leakage_actions':
        from recommendation_summary import run_recommendation_summary
        return run_recommendation_summary(assistant,question)
    else:raise ValueError('ابزار تشخیصی مجاز نیست.')
    from calendar_utils import to_jalali
    answer+='\n\nدامنه: کل فروشگاه؛ '+to_jalali(pd.Timestamp(start).date())+' تا '+to_jalali(pd.Timestamp(end).date())+' شمسی؛ مبلغ‌ها به «واحد».'
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':plan.as_dict(),'interpreter':'rules','evidence':[ev],'evidence_run_ids':[ev['run_id']],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قطعی پایتون؛ بدون اقدام مالی.'}

def clear_diagnostic_tool(question):
    from clarification_flow import full_period
    t=normalized(question)
    if full_period(question) and 'ارسال' in t and 'استان' in t and any(w in t for w in ('میانگین','متوسط')) and not re.search(r'\d|\bسال\b',t) and not any(w in t for w in ('دسته','محصول','کالا','اگر','مشتری خاص','اخیر','همان','قبلی')):return 'province_shipping'
    if not full_period(question) or any(w in t for w in ('همان','قبلی','اگر','استان','شهر','کمپین','برند','مشتری','تامین','تأمین','امروز','دیروز','اخیر','چرا')) or re.search(r'\bسال\b|\d',t):return None
    if 'تخفیف' in t and 'حاشیه' in t and 'دسته' in t and any(w in t for w in ('رابطه','همبستگی','ارتباط')):return 'category_discount_relation'
    if any(w in t for w in ('دسته','محصول','کالا','ماه','فصل')):return None
    if 'نشت' in t and any(w in t for w in ('پیشنهاد','راهکار','اقدام')):return 'leakage_actions'
    counted='سفارش' in t and any(w in t for w in ('چند','تعداد','چن تا'))
    negative=any(w in t for w in ('زیان','سود منفی','سود مشارکتی منفی'))
    if counted and negative:return 'discounted_order_loss_summary' if 'تخفیف' in t else 'order_loss_summary'
    return None


def run_explicit_month_cause(assistant,question):
    from financial_request import compile_named_gregorian_months,parse_clear_request
    from dataclasses import replace
    t=compile_named_gregorian_months(question)
    if not any(w in t for w in ('چرا','علت','دلیل')):return None
    if len(re.findall(r'20\d{2}-\d{2}(?![-\d])',t))!=2:return None
    if any(w in t for w in ('استان','شهر','کمپین','برند','مشتری','سن','جنسیت','تامین','تأمین','اخیر','همان','قبلی')):return None
    from financial_request import explicit_ids
    matches=re.findall(r'20\d{2}-\d{2}(?![-\d])',t)
    if 'نسبت به' not in t:return None
    if matches[0]<=matches[1]:return None
    if 'سود' not in t:return None
    products=explicit_ids(t,'(?:کالا|محصول)(?:ی)?');categories=explicit_ids(t,'دسته')
    if len(products)>1 or len(categories)>1:return None
    plan=FinancialRequest(operation='explain_change',dimension='product' if products else 'category' if categories else 'store',metric='profit',product_ids=products,category_ids=categories,before_month=matches[1],after_month=matches[0],comparison_calendar='gregorian',display_calendar='jalali').checked()
    return assistant.execute_request(plan,question,'rules',validate_alignment=False)
