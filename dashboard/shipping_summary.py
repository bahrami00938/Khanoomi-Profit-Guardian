"""Read-only shipping accounting: one validated row per complete order."""
import re
import json
from hashlib import sha256
import pandas as pd
from financial_request import FinancialRequest,normalized

def shipping_kind(question):
    t=normalized(question)
    if 'ارسال' not in t:return None
    if any(w in t for w in ('چرا','بهینه','اگر','رایگان')):return None
    if 'هزینه' in t and 'مشتری' in t and any(w in t for w in ('دریافت','پرداخت','گرفته')) and any(w in t for w in ('اختلاف','تفاوت','کسری')):return 'overview'
    if 'سفارش' in t and any(w in t for w in ('بیشترین','بالاترین')) and any(w in t for w in ('کسری','پوشش')):return 'shortfall_orders'
    if any(w in t for w in ('تاثیر','تأثیر','اثر')) and 'سود' in t:return 'profit_impact'
    if any(w in t for w in ('پوشش داده نشده','کسری','پوشش نیافته')):return 'shortfall'
    if 'مشتری' in t and any(w in t for w in ('پرداخت','دریافت','پوشش')):return 'customer_paid'
    if 'هزینه' in t and any(w in t for w in ('مجموع','جمع','چقدر','کل')):return 'cost'
    return None

def shipping_metrics(frame):
    f=frame.copy()
    expected=f.revenue-f.cogs-f.operating_cost-f.refund+f.recovered_cost+f.allocated_shipping_charge
    if not expected.eq(f.profit).all():raise ValueError('فرمول سود سفارش با اجزای ثبت‌شده تطبیق ندارد.')
    if not f.allocated_shipping_charge.eq(f.shipping_charge).all():raise ValueError('ارسال دریافتی با جمع سهم ردیف‌ها تطبیق ندارد.')
    if f[['shipping_cost','shipping_charge']].lt(0).any().any():raise ValueError('مبلغ منفی ارسال نیازمند بررسی است.')
    f['shipping_gap']=f.shipping_cost-f.shipping_charge
    f['profit_before_net_shipping']=f.profit+f.shipping_gap
    cost=int(f.shipping_cost.sum());paid=int(f.shipping_charge.sum());gap=cost-paid
    values={'orders_checked':len(f),'shipping_cost':cost,'customer_paid':paid,'net_shortfall':gap,
        'uncovered_cost':int(f.shipping_gap.clip(lower=0).sum()),'surplus_receipts':int((-f.shipping_gap.clip(upper=0)).sum()),
        'undercovered_orders':int(f.shipping_gap.gt(0).sum()),'coverage_percent':100*paid/cost if cost>0 else None,
        'profit':int(f.profit.sum()),'profit_before_net_shipping':int(f.profit_before_net_shipping.sum()),
        'net_shipping_profit_effect':-gap,'crossed_to_loss_orders':int((f.profit_before_net_shipping.ge(0)&f.profit.lt(0)).sum())}
    if values['uncovered_cost']-values['surplus_receipts']!=gap:raise ValueError('تطبیق کسری ارسال ناموفق است.')
    return f,values

def run_shipping_summary(assistant,question):
    kind=shipping_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    t=normalized(question)
    # This tool covers full orders, not partial category baskets or invented locations.
    if any(w in t for w in ('دسته','کالا','محصول','استان','شهر','سن','جنسیت')) or re.search(r'(?:سفارش|مشتری)\s*\d+',t):
        return clarify(question,'گزارش ارسال فعلاً کل سفارش‌ها را در بازهٔ زمانی بررسی می‌کند؛ فیلتر کالا، دسته یا مکان در این ابزار فعال نیست.')
    start=str(pd.Timestamp(assistant.finance.manifest['date_min']).date());end=str(pd.Timestamp(assistant.finance.manifest['date_max']).date())
    dates=re.findall(r'(?<!\d)(\d{4}[-/]\d{2}[-/]\d{2})(?!\d)',t)
    stripped=t
    for day in dates:stripped=stripped.replace(day,'')
    if re.search(r'(?<!\d)(?:14|20)\d{2}(?!\d)|\b(?:ماه|سال|امروز|دیروز|هفته|فصل)\b',stripped):
        return clarify(question,'برای گزارش ارسال، دو تاریخ دقیق شروع و پایان را مشخص کنید؛ مانند 2025-11-01 تا 2025-11-30. بدون بازه، کل دوره محاسبه می‌شود.')
    if dates:
        if len(dates)!=2 or any(int(d[:4])<1700 for d in dates):return clarify(question,'دو مرز روز میلادی لازم است؛ تاریخ شمسی در این ابزار هنوز فعال نیست.')
        a,b=[str(pd.Timestamp(d.replace('/','-')).date()) for d in dates]
        if a>b or a<start or b>end:return clarify(question,'بازه باید مرتب و کاملاً داخل پوشش داده، از '+start+' تا '+end+' باشد.')
        start,end=a,b
    limit=5
    match=re.search(r'(\d{1,2})\s*سفارش',t)
    if match:limit=max(1,min(50,int(match[1])))
    if re.search(r'ده\s*سفارش',t):limit=10
    frame,digest=assistant.finance._orders(None,limit)
    frame=frame.loc[frame.order_datetime.ge(pd.Timestamp(start))&frame.order_datetime.lt(pd.Timestamp(end)+pd.Timedelta(days=1))]
    if frame.empty:return clarify(question,'برای این بازه سفارش موجود نیست.')
    f,v=shipping_metrics(frame)
    fmt=lambda n:f'{n:,}'
    facts=[];sample=[]
    if kind=='overview':
        answer='در کل دورهٔ مورد بررسی:\n\n- هزینهٔ واقعی ارسال: **'+fmt(v['shipping_cost'])+' واحد**\n- ارسال دریافتی از مشتری: **'+fmt(v['customer_paid'])+' واحد**\n- اختلاف خالص (هزینه منهای دریافتی): **'+fmt(v['net_shortfall'])+' واحد**'
        if v['coverage_percent'] is not None:answer+='\n\nدریافتی مشتریان **'+f"{v['coverage_percent']:.2f}٪"+'** از هزینهٔ ارسال را پوشش داده است.'
        answer+=' این اختلاف قبلاً در سود مشارکتی لحاظ شده و نباید دوباره از سود کم شود.'
        facts=[{'شاخص':label,'مقدار':v[key]} for key,label in [('shipping_cost','هزینهٔ واقعی ارسال'),('customer_paid','ارسال دریافتی از مشتری'),('net_shortfall','اختلاف خالص هزینه و دریافتی')]]
    elif kind=='cost':
        answer='مجموع هزینهٔ واقعی ارسال **'+fmt(v['shipping_cost'])+' واحد** برای **'+fmt(v['orders_checked'])+' سفارش** بوده است.'
        facts=[{'شاخص':'هزینهٔ واقعی ارسال','مقدار':v['shipping_cost']}]
    elif kind=='customer_paid':
        answer='مجموع مبلغ دریافتی بابت ارسال از مشتریان **'+fmt(v['customer_paid'])+' واحد** است.'
        if v['coverage_percent'] is not None:answer+=' این مبلغ **'+f"{v['coverage_percent']:.2f}٪"+'** از مجموع هزینهٔ ارسال را پوشش می‌دهد.'
        facts=[{'شاخص':'ارسال دریافتی از مشتری','مقدار':v['customer_paid']},{'شاخص':'هزینهٔ واقعی ارسال','مقدار':v['shipping_cost']}]
    elif kind=='shortfall':
        answer='جمع کسری سفارش‌هایی که دریافتی ارسالشان کمتر از هزینه بوده **'+fmt(v['uncovered_cost'])+' واحد** است؛ **'+fmt(v['undercovered_orders'])+' سفارش** کسری دارند.'
        answer+='\n\nکسری خالص کل فروشگاه = هزینهٔ واقعی ارسال − ارسال دریافتی مشتری = **'+fmt(v['net_shortfall'])+' واحد**. مازاد دریافتی در سفارش‌های دیگر **'+fmt(v['surplus_receipts'])+' واحد** است؛ '+('در این دامنه جمع کسری سفارش‌ها و کسری خالص برابرند.' if v['surplus_receipts']==0 else 'با کسر این مازاد از جمع کسری مثبت سفارش‌ها، کسری خالص به دست می‌آید.')
        facts=[{'شاخص':label,'مقدار':v[key]} for key,label in [('shipping_cost','هزینهٔ واقعی ارسال'),('customer_paid','ارسال دریافتی'),('uncovered_cost','جمع کسری مثبت سفارش‌ها'),('surplus_receipts','جمع مازاد دریافتی سفارش‌ها'),('net_shortfall','کسری خالص ارسال')]]
    elif kind=='shortfall_orders':
        selected=f[f.shipping_gap.gt(0)].sort_values(['shipping_gap','order_id'],ascending=[False,True]).head(limit)
        sample=[{'شماره سفارش':int(r.order_id),'هزینه ارسال':int(r.shipping_cost),'ارسال دریافتی':int(r.shipping_charge),'کسری ارسال':int(r.shipping_gap),'سود مشارکتی':int(r.profit)} for r in selected.itertuples()]
        facts=sample
        answer=('هیچ سفارش با کسری ارسال در این دامنه یافت نشد.' if not sample else 'بیشترین کسری ارسال در سفارش‌های زیر بوده است:\n\n'+'\n\n'.join(str(i)+'. **سفارش '+str(r['شماره سفارش'])+'**: هزینه '+fmt(r['هزینه ارسال'])+'؛ دریافتی '+fmt(r['ارسال دریافتی'])+'؛ **کسری '+fmt(r['کسری ارسال'])+' واحد**؛ سود مشارکتی '+fmt(r['سود مشارکتی'])+' واحد.' for i,r in enumerate(sample,1)))
        answer+=' نمایش '+str(len(sample))+' مورد از '+fmt(v['undercovered_orders'])+' سفارش دارای کسری؛ کسری ارسال الزاماً به معنی زیان کل سفارش نیست.'
    else:
        answer='اثر خالص حسابداری ارسال بر سود مشارکتی **'+f"{v['net_shipping_profit_effect']:+,}"+' واحد** بوده است؛ این اثر برابر ارسال دریافتی مشتری منهای هزینهٔ واقعی ارسال است.'
        answer+='\n\nسود مشارکتی پیش از منظور کردن خالص ارسال **'+fmt(v['profit_before_net_shipping'])+' واحد** و پس از آن **'+fmt(v['profit'])+' واحد** است. در **'+fmt(v['crossed_to_loss_orders'])+' سفارش**، خالص ارسال وضعیت را از سودده یا سربه‌سر به زیان‌ده تبدیل کرده است.'
        answer+='\n\nاین تجزیهٔ حسابداری با ثابت نگه‌داشتن بقیهٔ اجزاست؛ پیش‌بینی سود در صورت حذف ارسال یا اثبات اثر سیاست ارسال بر تقاضا نیست. هزینهٔ ارسال قبلاً در هزینه‌های عملیاتی منظور شده و دوباره از سود کم نشده است.'
        facts=[{'شاخص':label,'مقدار':v[key]} for key,label in [('shipping_cost','هزینه ارسال'),('customer_paid','ارسال دریافتی'),('net_shipping_profit_effect','اثر خالص ارسال بر سود'),('profit_before_net_shipping','سود پیش از خالص ارسال'),('profit','سود مشارکتی ثبت‌شده'),('crossed_to_loss_orders','تعداد سفارش‌های عبورکرده به زیان')]]
    from calendar_utils import to_jalali
    display_start,display_end=(start,end) if 'میلادی' in t else tuple(to_jalali(pd.Timestamp(d).date()) for d in (start,end))
    calendar='میلادی' if 'میلادی' in t else 'شمسی'
    answer+='\n\nدامنه: کل فروشگاه؛ '+display_start+' تا '+display_end+' '+calendar+'؛ مبلغ‌ها به «واحد». هزینه و دریافتی ارسال برای هر سفارش فقط یک بار محاسبه شده‌اند.'
    plan=FinancialRequest(start_date=start,end_date=end)
    filters={'kind':kind,'start_date':start,'end_date':end,'limit':limit,'calculator_version':'shipping_summary_v1'}
    ev=assistant.finance._envelope('shipping_summary',filters,{'derived':v,'facts':facts,'orders':sample,'orders_checked':len(f),'effective_start':start,'effective_end':end})
    ev['provenance'].update(table='orders.csv',table_sha256=digest,aggregation='one complete order; validated unique order_id',calculator_version='shipping_summary_v1')
    ev['calculation_id']=sha256((ev['calculation_id']+digest+json.dumps(filters,sort_keys=True)).encode()).hexdigest()
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':plan.as_dict(),'interpreter':'rules','evidence':[ev],'evidence_run_ids':[ev['run_id']],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قطعی پایتون؛ منبع orders.csv، یک ردیف برای هر سفارش؛ بدون مصرف API مدل.'}


def run_clear_shipping(assistant,question):
    """Only fresh whole-dataset shipping totals bypass semantic planning."""
    from clarification_flow import full_period
    t=normalized(question)
    if not full_period(question) or shipping_kind(question) not in ('overview','cost','customer_paid','shortfall','shortfall_orders','profit_impact'):return None
    if any(w in t for w in ('استان','شهر','مشتریان خاص','مشتری خاص','دسته','کالا','محصول','کمپین','تامین','تأمین','برند','همان','قبلی','نسبت به','ماه','فصل','امروز','دیروز','اخیر','آخر')):return None
    if re.search(r'\d|\bسال\b',t):return None
    report=run_shipping_summary(assistant,question)
    if report is None or report.get('status')!='answered':return None
    from conversation_memory import remember
    return remember(report)
