"""Deterministic, read-only comparisons; complete source coverage is required."""
from dataclasses import replace
from hashlib import sha256
import pandas as pd

def missing_coverage(finance,plan):
    low=str(pd.Timestamp(finance.manifest['date_min']).date());high=str(pd.Timestamp(finance.manifest['date_max']).date())
    windows=[(plan.before_start,plan.before_end),(plan.after_start,plan.after_end)] if plan.operation=='compare_windows' else [(plan.start_date,plan.end_date)]
    missing=[(start,end) for start,end in windows if start and (start<low or end>high)]
    if not missing:return None
    return 'درخواست شما معتبر است، اما برای بازهٔ '+ ' و '.join(start+' تا '+end for start,end in missing)+' دادهٔ کامل نداریم. پوشش فایل فروش '+low+' تا '+high+' میلادی است.'+(' تاریخ مرجع «امروز» در تهران '+plan.reference_date+' است؛ آخرین روز دیتاست جای امروز استفاده نشده است.' if plan.reference_date else '')

def compare_windows(engine,plan):
    plan.checked()
    if missing_coverage(engine.finance,plan):raise ValueError(missing_coverage(engine.finance,plan))
    periods=[(plan.before_start,plan.before_end),(plan.after_start,plan.after_end)]
    reports=[];totals=[];counts=[]
    for start,end in periods:
        scoped=replace(plan,operation='report',start_date=start,end_date=end,limit=1)
        ev=engine.run(scoped);reports.append(ev)
        row=ev['result']['rows'][0] if ev['result']['rows'] else {
            **{name:0 for name in ('revenue','cogs','operating_cost','refund','recovered_cost','shipping_charge','profit','net_revenue','quantity','net_quantity')},'margin_percent':None}
        totals.append(row);counts.append((pd.Timestamp(end)-pd.Timestamp(start)).days+1)
    before,after=totals
    changes=[]
    for field,label in [('net_revenue','فروش خالص'),('profit','سود مشارکتی'),('quantity','تعداد فروش'),('net_quantity','تعداد خالص فروش')]:
        delta=after[field]-before[field]
        changes.append({'metric':field,'label':label,'before':before[field],'after':after[field],
            'change':delta,'change_percent':delta/before[field]*100 if before[field]>0 else None,
            'percent_reason':None if before[field]>0 else 'مبنای صفر' if before[field]==0 else 'مبنای منفی'})
    effects=[{'component':field,'label_fa':label,'profit_effect':sign*(after[field]-before[field])}
        for field,label,sign in [('revenue','فروش قبل از بازپرداخت',1),('cogs','بهای کالا',-1),('operating_cost','هزینه عملیاتی',-1),
            ('refund','بازپرداخت',-1),('recovered_cost','بهای بازیافتی',1),('shipping_charge','ارسال دریافتی',1)]]
    residual=after['profit']-before['profit']-sum(row['profit_effect'] for row in effects)
    if residual:raise ValueError('جمع عوامل با تغییر سود دو بازه تطبیق ندارد.')
    from temporal_request import today_tehran
    result={'before':before,'after':after,'changes':changes,'factors':effects,'bridge_residual':residual,
        'days_before':counts[0],'days_after':counts[1],'unequal_days':counts[0]!=counts[1],
        'margin_change_pp':after['margin_percent']-before['margin_percent'] if before['margin_percent'] is not None and after['margin_percent'] is not None else None,
        'daily_before':{name:before[name]/counts[0] for name in ('net_revenue','profit')},
        'daily_after':{name:after[name]/counts[1] for name in ('net_revenue','profit')},
        'current_period_incomplete':pd.Timestamp(plan.after_end).date()>=today_tehran(),
        'source_report_ids':[ev['run_id'] for ev in reports],
        'source_reports':reports,'comparison_calendar':plan.comparison_calendar}
    report=engine.finance._advanced_envelope('compare_windows',plan.as_dict(),result)
    report['calculation_id']=sha256((report['calculation_id']+'compare_windows_v1'+''.join(ev['calculation_id'] for ev in reports)).encode()).hexdigest()
    report['provenance']['analysis_source_hashes']={name:value for ev in reports for name,value in ev['provenance']['analysis_source_hashes'].items()}
    report['provenance']['calculator_version']='compare_windows_v1'
    return report

def format_window_comparison(plan,evidence):
    result=evidence['result'];before,after=result['before'],result['after']
    from calendar_utils import to_jalali
    def day(value):return to_jalali(pd.Timestamp(value).date())+' شمسی ('+value+' میلادی)'
    def interval(first,last):return day(first) if first==last else day(first)+' تا '+day(last)
    def number(value):return f'{value:,.2f}' if isinstance(value,float) else f'{value:,}'
    def state(value):return 'سود' if value>0 else 'زیان' if value<0 else 'سربه‌سر'
    text='**دورهٔ مبنا:** '+interval(plan.before_start,plan.before_end)+'\n\n**دورهٔ مقایسه:** '+interval(plan.after_start,plan.after_end)
    scope=[]
    for name,label in [('category_ids','دسته'),('product_ids','کالا'),('province_ids','استان'),('city_ids','شهر'),('customer_ids','مشتری'),('brand_ids','برند'),('supplier_ids','تأمین‌کننده'),('campaign_ids','کمپین')]:
        if getattr(plan,name):scope.append(label+' '+ '، '.join(map(str,getattr(plan,name))))
    if plan.age_min is not None or plan.age_max is not None:scope.append('سن ثبت‌شده '+str(plan.age_min or 0)+' تا '+str(plan.age_max if plan.age_max is not None else 120))
    if plan.genders:scope.append('جنسیت '+ '، '.join(plan.genders))
    text+='\n\nدامنه: '+('؛ '.join(scope) or 'کل فروشگاه')+'.'
    sales_delta=after['net_revenue']-before['net_revenue'];profit_delta=after['profit']-before['profit']
    if sales_delta>0 and profit_delta<0:text+=' فروش افزایش یافته، اما سود کاهش یافته؛ وضعیت از نظر این دو شاخص یکدست بهتر نشده است.'
    elif sales_delta<0 and profit_delta>0:text+=' فروش کاهش یافته، اما سود افزایش یافته؛ دو شاخص جهت یکسان ندارند.'
    elif sales_delta>0 and profit_delta>0:text+=' فروش و سود هر دو افزایش یافته‌اند.'
    elif sales_delta<0 and profit_delta<0:text+=' فروش و سود هر دو کاهش یافته‌اند.'
    facts=[]
    for change in result['changes']:
        if change['metric'] not in ('net_revenue','profit'):continue
        delta=change['change'];description='افزایش' if delta>0 else 'کاهش' if delta<0 else 'بدون تغییر'
        percent=number(abs(change['change_percent']))+'٪' if change['change_percent'] is not None else 'درصد تغییر به دلیل '+change['percent_reason']+' اعلام نمی‌شود'
        text+='\n\n**'+change['label']+'**: '+number(change['before'])+' ← '+number(change['after'])+' واحد؛ '+description+' '+number(abs(delta))+' واحد ('+percent+').'
        facts.append({'شاخص':change['label'],'دوره مبنا':change['before'],'دوره مقایسه':change['after'],'تغییر مبلغ':delta,'درصد تغییر':change['change_percent']})
    margin=result['margin_change_pp']
    if margin is not None:text+='\n\nحاشیهٔ سود: '+number(before['margin_percent'])+'٪ ← '+number(after['margin_percent'])+'٪؛ تغییر '+f'{margin:+.2f}'+' واحد درصد.'
    else:text+='\n\nحاشیهٔ سود یکی از دوره‌ها به علت فروش خالص غیرمثبت تعریف نمی‌شود.'
    text+=' وضعیت دورهٔ مقایسه: **'+state(after['profit'])+'**.'
    if result['unequal_days']:
        text+='\n\nطول دو بازه برابر نیست ('+str(result['days_before'])+' و '+str(result['days_after'])+' روز). فروش روزانهٔ میانگین: '+number(result['daily_before']['net_revenue'])+' ← '+number(result['daily_after']['net_revenue'])+' واحد؛ سود روزانهٔ میانگین: '+number(result['daily_before']['profit'])+' ← '+number(result['daily_after']['profit'])+' واحد.'
    if result['current_period_incomplete']:text+='\n\nروز جاری هنوز کامل نیست؛ مقایسهٔ هم‌ساعت انجام نشده و نتیجه برای قضاوت قطعی عملکرد روزانه کافی نیست.'
    text+='\n\nمبلغ‌ها اسمی و بدون تعدیل تورم‌اند؛ مرجوعی‌ها به تاریخ سفارش منتسب‌اند. روز هفته، فصل و اثر مستقل تغییر قیمت کنترل نشده‌اند.'
    return text,facts
