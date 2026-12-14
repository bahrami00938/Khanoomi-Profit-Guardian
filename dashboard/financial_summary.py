"""Bounded calendar summaries; all amounts are aggregated by the Python engine."""
import json
import re
from dataclasses import replace
import pandas as pd
import jdatetime
from financial_request import FinancialRequest, normalized, explicit_ids, expected_dimension
from financial_query import aggregate
from population_request import population_filters

MONTHS=['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند']

def summary_kind(question):
    t=normalized(question)
    if any(word in t for word in ('امروز','دیروز','پریروز','این ماه','این هفته','امسال','ماه قبل','هفته قبل')):return None
    if expected_dimension(t) not in (None,'month','order'):return None
    if 'تخفیف' in t or 'چرا' in t:return None
    if 'سفارش' in t and 'درصد' in t and ('سودده' in t or 'سود ده' in t or 'زیان' in t):return 'order_status'
    if 'فروش' in t and 'سود' in t and ('باعث' in t or 'همبستگی' in t or 'ارتباط' in t):return 'association'
    if 'ماه' in t and 'بیشترین' in t and 'فروش' in t and 'سود' in t:return 'monthly_peaks'
    if 'سال' in t and ('فروش' in t or 'سود' in t):
        if any(x in t for x in ('درصد','رشد','تغییر','نسبت به')):return 'annual_growth'
        if re.search(r'هر سال|سالانه|سال ها|سالهای|سال های|\b14\d{2}\b|\b20\d{2}\b',t):return 'annual'
    return None

def period_bounds(key,calendar,monthly=False):
    y=int(key[:4]);m=int(key[5:7]) if monthly else 1
    if calendar=='jalali':
        first=jdatetime.date(y,m,1)
        nxt=jdatetime.date(y+1,1,1) if m==12 or not monthly else jdatetime.date(y,m+1,1)
        return str(first.togregorian()),str(nxt.togregorian()-pd.Timedelta(days=1))
    p=pd.Period(key,'M' if monthly else 'Y')
    return str(p.start_time.date()),str(p.end_time.date())

def run_summary(assistant,question,history):
    kind=summary_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    t=normalized(question)
    # Calendar-year tokens must not accidentally capture years inside explicit dates.
    if re.search(r'\d{4}[-/]\d{1,2}',t):return None
    filters=population_filters(t)
    if filters is None:return clarify(question,'برای مکان یا مشتری، کد واقعی موجود در داده را مشخص کنید.')
    years=sorted(set(re.findall(r'(?<!\d)(14\d{2}|20\d{2})(?!\d)',t)))
    calendar='gregorian' if 'میلادی' in t or any(int(y)>1700 for y in years) else 'jalali'
    if years and any((int(y)>1700)!=(calendar=='gregorian') for y in years):return clarify(question,'سال‌های یک تقویم واحد را مشخص کنید.')
    plan=FinancialRequest(category_ids=explicit_ids(t,'دسته'),product_ids=explicit_ids(t,'(?:کالا|محصول)(?:ی)?'),**filters).checked()
    start,end,notice=assistant.engine.period(plan)
    # Only calendar context is inherited; no prior customer/category filters leak in.
    if not years and kind in ('annual','annual_growth'):
        for message in reversed(history or []):
            prior=message.get('report',{}).get('summary_context')
            if prior:
                years=prior.get('years',[]);calendar=prior.get('calendar','jalali');break
    if years:
        requested_start=period_bounds(years[0],calendar)[0];requested_end=period_bounds(years[-1],calendar)[1]
        if requested_start<start or requested_end>end:
            return clarify(question,'پوشش کامل سال‌های درخواستی در داده موجود نیست؛ بازهٔ داده '+start+' تا '+end+' است.')
        start,end=requested_start,requested_end
    plan=replace(plan,start_date=start,end_date=end)
    pop={name:getattr(plan,name) for name in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids')}
    dimension='order' if kind=='order_status' else ('jalali_' if calendar=='jalali' else '')+('month' if kind=='monthly_peaks' else 'year')
    rows,checked=aggregate(assistant.engine.signature(plan),start,end,dimension,tuple(plan.category_ids),tuple(plan.product_ids),json.dumps(pop,sort_keys=True))
    partial=[]
    if kind!='order_status':
        complete=[]
        for row in rows:
            lo,hi=period_bounds(str(row['key']),calendar,kind=='monthly_peaks')
            if lo>=start and hi<=end and (not years or str(row['key'])[:4] in years):complete.append(row)
            else:partial.append(str(row['key']))
        rows=sorted(complete,key=lambda r:str(r['key']))
    if not rows:return clarify(question,'دورهٔ کامل یا سفارش منطبق با این دامنه موجود نیست.')
    amount='revenue' if 'قبل از بازپرداخت' in t or 'قبل از مرجوعی' in t else 'net_revenue'
    sales_label='فروش قبل از بازپرداخت' if amount=='revenue' else 'فروش خالص پس از بازپرداخت'
    fmt=lambda n:f'{n:,}'
    facts=[];derived={}
    if kind=='order_status':
        total=len(rows)
        for name,predicate in [('سودده',lambda n:n>0),('زیان‌ده',lambda n:n<0),('سربه‌سر',lambda n:n==0)]:
            count=sum(predicate(r['profit']) for r in rows)
            facts.append({'وضعیت سفارش':name,'تعداد سفارش':count,'درصد سفارش‌ها':100*count/total})
        answer='از **'+fmt(total)+' سفارش**، '+ '؛ '.join('**'+f"{r['درصد سفارش‌ها']:.2f}٪"+' '+r['وضعیت سفارش']+'** ('+fmt(r['تعداد سفارش'])+' سفارش)' for r in facts)+'.\n\nوضعیت هر سفارش پس از جمع سود همهٔ اقلام همان سفارش تعیین شده است؛ درصدها بر مبنای تعداد سفارش‌اند، نه تعداد ردیف کالا.'
        rows=[] # Individual order records stay local; export only the aggregate distribution.
    elif kind=='monthly_peaks':
        def name(row):
            key=str(row['key'])
            return MONTHS[int(key[5:7])-1]+' '+key[:4] if calendar=='jalali' else key+' میلادی'
        winners=[]
        for metric,label in [(amount,sales_label),('profit','سود مشارکتی')]:
            maximum=max(r[metric] for r in rows)
            tied=[r for r in rows if r[metric]==maximum]
            winners.append('بیشترین '+label+': **'+ '، '.join(name(r) for r in tied)+'**، با **'+fmt(maximum)+' واحد**.')
            for r in tied:facts.append({'شاخص':label,'ماه':name(r),'مبلغ':r[metric]})
        answer='\n\n'.join(winners)
    else:
        facts=[{'سال':str(r['key']),sales_label:r[amount],'سود مشارکتی':r['profit']} for r in rows]
        answer='\n\n'.join('**سال '+r['سال']+'**: '+sales_label+' **'+fmt(r[sales_label])+' واحد**؛ سود مشارکتی **'+fmt(r['سود مشارکتی'])+' واحد**.' for r in facts)
        changes=[]
        for before,after in zip(rows,rows[1:]):
            if int(after['key'])-int(before['key'])!=1:continue
            rates={m:(after[m]-before[m])/before[m]*100 if before[m]>0 else None for m in (amount,'profit')}
            changes.append({'before':before['key'],'after':after['key'],'percent':rates})
            answer+='\n\nاز '+str(before['key'])+' تا '+str(after['key'])+': '+ '؛ '.join(label+' **'+(f'{rates[m]:+.2f}٪' if rates[m] is not None else 'درصد قابل‌تفسیر ندارد؛ مبنای صفر یا منفی')+'**' for m,label in [(amount,'تغییر فروش'),('profit','تغییر سود')])+'.'
        derived['annual_changes']=changes
        if kind=='annual_growth' and not changes:answer+='\n\nبرای رشد نسبت به سال قبل، دو سال کامل و متوالی لازم است.'
        if kind=='association':
            answer+='\n\n'+('در این مقایسه، افزایش فروش با افزایش سود همراه بوده است.' if changes and all(c['percent'][amount] is not None and c['percent'][amount]>0 and c['percent']['profit'] is not None and c['percent']['profit']>0 for c in changes) else 'روند فروش و سود باید برای هر جفت سال جداگانه بررسی شود.')
            answer+=' **این همراهی، رابطهٔ علت‌ومعلولی را اثبات نمی‌کند.** برای توضیح تغییر سود باید اثر بهای کالا، هزینه‌ها، مرجوعی و ترکیب فروش جداگانه بررسی شود.'
    scope=['کل فروشگاه' if not plan.category_ids and not plan.product_ids else 'دسته‌ها '+str(plan.category_ids)+'؛ کالاها '+str(plan.product_ids)]
    scope.extend(k+'='+str(v) for k,v in pop.items() if v is not None and v!=[])
    answer+='\n\nدامنه: '+'؛ '.join(scope)+'؛ '+start+' تا '+end+' میلادی. تقویم گروه‌بندی: '+('شمسی' if calendar=='jalali' else 'میلادی')+'. مبلغ‌ها اسمی و بدون تعدیل تورم‌اند.'
    if partial:answer+=' دوره‌های ناقص از مقایسه کنار گذاشته شدند: '+ '، '.join(partial)+'.'
    years=[str(r['key']) for r in rows] if kind in ('annual','annual_growth','association') else years
    result={'summary_kind':kind,'calendar':calendar,'rows':rows,'facts':facts,'derived':derived,'lines_checked':checked,'excluded_partial_periods':partial,'effective_start':start,'effective_end':end}
    ev=assistant.finance._advanced_envelope('financial_calendar_summary',{**plan.as_dict(),'summary_kind':kind,'calendar':calendar,'years':years,'calculator_version':'calendar_summary_v1'},result)
    ev['provenance']['aggregation']='sales.parquet: validated line components grouped by '+dimension
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':plan.as_dict(),'summary_context':{'years':years,'calendar':calendar},'interpreter':'rules','evidence':[ev],'evidence_run_ids':[ev['run_id']],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قابل‌ردیابی پایتون روی کل ردیف‌های دامنه؛ بدون مصرف API مدل.'}
