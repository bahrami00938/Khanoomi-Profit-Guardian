"""Conversation-local scope only: never cache or reuse financial answers."""
import re
from financial_request import FinancialRequest,normalized

SCOPE=('start_date','end_date','comparison_calendar','category_ids','product_ids','province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids')

def is_followup(question):
    t=normalized(question)
    return any(w in t for w in ('همان','همین','همون','قبلی','اون','این کالا','این دسته','آن کالا','آن دسته'))

def read_memory(history):
    for msg in reversed(history or []):
        r=msg.get('report',{})
        if r.get('status')!='answered':continue
        if r.get('conversation_memory'):return r['conversation_memory']
        steps=r.get('execution_plan',{}).get('steps',[])
        if len(steps)>1:return None
        p=r.get('request_plan')
        if p:return {'scope':{k:p.get(k) for k in SCOPE},'dimension':p.get('dimension','store'),'metric':p.get('metric','net_revenue'),'source_question':r.get('question',''),'date_basis':'order_datetime'}
    return None

def remember(report):
    if report.get('status')!='answered':return report
    steps=report.get('execution_plan',{}).get('steps',[])
    if len(steps)>1:return report
    p=report.get('request_plan')
    if p:report['conversation_memory']={'scope':{k:p.get(k) for k in SCOPE},'dimension':p.get('dimension','store'),'metric':p.get('metric','net_revenue'),'source_question':report.get('question',''),'date_basis':'order_datetime'}
    return report

def scope_total_followup(question,history,assistant):
    t=normalized(question);memory=read_memory(history)
    if not is_followup(question) or not memory:return None
    if not any(w in t for w in ('چقدر','مجموع','جمع کل')):return None
    if any(w in t for w in ('چرا','رابطه','بیشترین','کمترین','کدام','درصد','مقایسه','تغییر','اگر','ماه','سال','امروز','دیروز','نسبت به')) or re.search(r'\d{4}[-/]',t):return None
    metrics=[]
    if 'سود' in t:metrics.append('profit')
    if 'فروش' in t:metrics.append('net_revenue')
    if 'بازپرداخت' in t:metrics.append('refund')
    if len(metrics)!=1:return None
    from financial_assistant import clarify
    if 'سود خالص' in t:return clarify(question,'داده سود مشارکتی دارد، نه سود خالص؛ سود مشارکتی همین بازه را محاسبه کنم؟')
    from population_request import population_filters
    from financial_request import explicit_ids
    filters=population_filters(t)
    if filters is None:return clarify(question,'برای مکان یا مشتری، کد واقعی داده را مشخص کنید.')
    scope=dict(memory['scope'])
    for k,v in filters.items():
        if v is not None and v!=[]:scope[k]=v
    for name,word in [('product_ids','(?:کالا|محصول)(?:ی)?'),('category_ids','دسته')]:
        ids=explicit_ids(t,word)
        if ids:scope[name]=ids
    p=FinancialRequest(dimension='store',metric=metrics[0],**scope).checked()
    result=assistant.execute_request(p,question,'conversation_memory',validate_alignment=False)
    result['memory_used']=True
    return remember(result)

def last_complete_months(question,history,assistant):
    import pandas as pd
    from financial_assistant import clarify
    t=normalized(question)
    # A duration is not a date anchor. Never let the planner invent one.
    duration=re.search(r'(?:\d{1,2}|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده)\s*ماه',t)
    anchored=any(w in t for w in ('دیتاست','داده','فایل','امروز','دیروز','همین بازه','همان بازه','سال')) or bool(re.search(r'\d{4}[-/]',t))
    if duration and any(w in t for w in ('کامل','اخیر','آخر')) and any(w in t for w in ('فروش','سود')) and not anchored:
        return clarify(question,'منظورتان آخرین سه ماه کامل موجود در دیتاست است یا سه ماه کامل منتهی به امروز؟ اگر بازهٔ دیگری مدنظر است، تاریخ آن را مشخص کنید.'.replace('سه ماه',duration.group(0)))
    if 'ماه' not in t or not any(w in t for w in ('آخر','اخیر')) or not any(w in t for w in ('دیتاست','داده','فایل')):return None
    if not any(w in t for w in ('فروش','سود')):return None
    if 'شمسی' in t:return clarify(question,'برای این مسیر، ماه کامل میلادی پشتیبانی می‌شود؛ بازهٔ شمسی را دقیق مشخص کنید.')
    if 'سود خالص' in t:return clarify(question,'این داده سود مشارکتی دارد، نه سود خالص پس از هزینه‌های ثابت و مالیات. سود مشارکتی را محاسبه کنم؟')
    if any(w in t for w in ('دسته','کالا','محصول','استان','شهر','مشتری')):return None
    n=None
    m=re.search(r'(\d{1,2})\s*ماه',t)
    if m:n=int(m[1])
    else:
        for word,value in [('یک',1),('دو',2),('سه',3),('چهار',4),('شش',6),('دوازده',12)]:
            if re.search(r'\b'+word+r'\s*ماه',t):n=value;break
    if n is None:return clarify(question,'تعداد ماه‌های کامل آخرِ داده را مشخص کنید؛ مثلاً سه ماه.')
    if not 1<=n<=12:return clarify(question,'برای این گزارش یک تا دوازده ماه کامل را انتخاب کنید.')
    last=pd.Timestamp(assistant.finance.manifest['date_max']).normalize();period=last.to_period('M')
    if period.end_time.normalize()>last:period-=1
    start=(period-(n-1)).start_time.date().isoformat();end=period.end_time.date().isoformat()
    if start<str(assistant.finance.manifest['date_min'])[:10]:return clarify(question,'برای این تعداد ماه، دورهٔ کامل کافی در فایل نداریم.')
    metric='profit' if 'سود' in t else 'net_revenue'
    p=FinancialRequest(dimension='month',metric=metric,start_date=start,end_date=end,limit=n)
    ev=assistant.engine.run(p);result=ev['result']
    if result['matched_groups']!=n:raise ValueError('تعداد ماه‌های محاسبه‌شده با تعداد درخواستی تطبیق ندارد.')
    from monthly_intent import month_name
    label='سود مشارکتی' if metric=='profit' else 'فروش خالص پس از بازپرداخت'
    total=sum(r[metric] for r in result['rows'])
    answer='مجموع '+label+' در **'+str(n)+' ماه کامل آخرِ موجود در دیتاست**، **'+f'{total:,}'+' واحد** است.\n\n'
    answer+='\n\n'.join('**'+month_name(r['key'])+'**: '+f"{r[metric]:,}"+' واحد' for r in result['rows'])
    answer+='\n\nبازهٔ دقیق: '+start+' تا '+end+' میلادی؛ مبنا آخرین تاریخ داده است، نه امروز. ماه ناقص پایانی کنار گذاشته شده؛ این انتخاب زمانی است، نه رتبه‌بندی ماه‌های پرفروش.'
    report={'status':'answered','question':question,'answer':answer,'request_plan':p.as_dict(),'verified_facts':[{'ماه':month_name(r['key']),label:r[metric]} for r in result['rows']]+[{'ماه':'جمع دوره',label:total}],'evidence':[ev],'evidence_run_ids':[ev['run_id']],'interpreter':'calendar_scope','provider':'Python','response_mode':'local_calculation','notice':'انتخاب ماه بر اساس ترتیب زمانی؛ محاسبهٔ تازه روی داده، بدون استفاده از پاسخ قبلی.'}
    return remember(report)


def scalar_total_full_period(question,assistant):
    from clarification_flow import total_metrics,full_period
    from financial_request import explicit_ids
    from population_request import population_filters
    metrics=total_metrics(question)
    if len(metrics)!=1 or not full_period(question):return None
    t=normalized(question)
    if 'سود خالص' in t:return None
    filters=population_filters(t)
    if filters is None:return None
    filters.update(brand_ids=explicit_ids(t,'برند'),supplier_ids=explicit_ids(t,'ت[اأ]مین کننده'))
    p=FinancialRequest(dimension='store',operation='report',metric=metrics[0],comparison_calendar='jalali' if 'شمسی' in t else 'gregorian',
        product_ids=explicit_ids(t,'(?:کالا|محصول)(?:ی)?'),category_ids=explicit_ids(t,'دسته'),
        **filters).checked()
    return remember(assistant.execute_request(p,question,'explicit_scalar_total',validate_alignment=False))
