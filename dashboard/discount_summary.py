"""Discount association and distinct whole-order status, computed locally."""
import json
import re
from dataclasses import replace
import pandas as pd
from financial_request import normalized,parse_clear_request
from financial_query import aggregate

def discount_summary_kind(question):
    t=normalized(question)
    if 'تخفیف' not in t:return None
    if 'سفارش' in t and 'تعداد' in t and ('زیان' in t or 'سود منفی' in t):return 'discounted_loss_orders'
    if 'حاشیه' in t and any(x in t for x in ('همراه','همبستگی','ارتباط')) and any(x in t for x in ('افزایش','کاهش')):return 'discount_association'
    return None

def run_discount_summary(assistant,question):
    kind=discount_summary_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    plan=parse_clear_request(question)
    if plan is None or plan.operation=='clarify':
        return clarify(question,'برای این تحلیل، بازهٔ روزانهٔ دقیق و شناسه‌های کالا/دسته یا کل دوره را مشخص کنید؛ مبنای مقایسه را حدس نمی‌زنم.')
    if kind=='discounted_loss_orders' and (plan.discount_min is not None or plan.discount_max is not None or plan.discount_state=='none'):
        return clarify(question,'برای شمارش سفارش زیان‌ده، سفارش تخفیف‌دار را دارای حداقل یک ردیف با نرخ مثبت تعریف می‌کنم؛ شرط نرخ خاص نیاز به تعریف جداگانه دارد.')
    plan=replace(plan,operation='report',dimension='store',metric='net_revenue',conditions=[],discount_analysis=True,discount_state='all',discount_min=None,discount_max=None,secondary_dimension=None,rank_within_secondary=False)
    start,end,notice=assistant.engine.period(plan)
    filters={name:getattr(plan,name) for name in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids','discount_analysis','discount_state')}
    if kind=='discounted_loss_orders' and (plan.product_ids or plan.category_ids):
        return clarify(question,'فیلتر کالا یا دسته، سود بخشی از سبد را می‌دهد؛ برای درصد/تعداد سفارش زیان‌ده باید کل سبد سفارش بررسی شود. این گزارش را برای کل فروشگاه یا فیلتر محل/مشتری درخواست کنید.')
    dimension='order' if kind=='discounted_loss_orders' else 'jalali_month'
    rows,lines=aggregate(assistant.engine.signature(plan),start,end,dimension,tuple(plan.category_ids),tuple(plan.product_ids),json.dumps(filters,sort_keys=True))
    facts=[];derived={};partial=[]
    if kind=='discounted_loss_orders':
        discounted=[r for r in rows if r['discounted_lines']>0]
        loss=[r for r in discounted if r['profit']<0]
        n=len(loss);total=len(discounted)
        derived={'orders_checked':len(rows),'discounted_orders':total,'loss_discounted_orders':n,'loss_amount':-sum(r['profit'] for r in loss),'loss_percent':100*n/total if total else None}
        facts=[{'شاخص':'تعداد سفارش‌های تخفیف‌دار','مقدار':total},{'شاخص':'تعداد سفارش‌های تخفیف‌دار زیان‌ده','مقدار':n},{'شاخص':'مجموع زیان خالص این سفارش‌ها','مقدار':derived['loss_amount']}]
        answer='**'+f'{n:,}'+' سفارش تخفیف‌دار زیان‌ده** از '+f'{total:,}'+' سفارش تخفیف‌دار شناسایی شد.'
        if total:answer+=' یعنی **'+f"{derived['loss_percent']:.2f}٪"+'** از سفارش‌های تخفیف‌دار.'
        answer+='\n\nهر سفارش فقط یک بار شمارش شده است. تخفیف‌دار یعنی حداقل یک ردیف با نرخ تخفیف مثبت؛ زیان‌ده یعنی مجموع سود مشارکتی همهٔ اقلام همان سفارش منفی است. زیان برخی اقلام به‌تنهایی سفارش را زیان‌ده نمی‌کند.'
        if total==len(rows) and total:answer+=' در این دامنه همهٔ سفارش‌ها تخفیف‌دارند؛ گروه مقایسهٔ بدون تخفیف نداریم.'
        rows=[]
    else:
        from financial_summary import period_bounds,MONTHS
        complete=[]
        for r in rows:
            lo,hi=period_bounds(str(r['key']),'jalali',True)
            if lo>=start and hi<=end:complete.append(r)
            else:partial.append(str(r['key']))
        rows=sorted(complete,key=lambda r:r['key'])
        valid=[r for r in rows if r['weighted_discount_percent'] is not None and r['margin_percent'] is not None]
        increases=[];declines=[]
        for before,after in zip(valid,valid[1:]):
            y,m=map(int,before['key'].split('-'));next_key=f'{y+1}-01' if m==12 else f'{y}-{m+1:02}'
            if after['key']!=next_key:continue
            dd=after['weighted_discount_percent']-before['weighted_discount_percent'];dm=after['margin_percent']-before['margin_percent']
            if dd>0:
                increases.append(after['key'])
                if dm<0:declines.append(after['key'])
        frame=pd.DataFrame(valid)
        corr=float(frame.weighted_discount_percent.corr(frame.margin_percent)) if len(frame)>1 and frame.weighted_discount_percent.nunique()>1 and frame.margin_percent.nunique()>1 else None
        derived={'complete_months':len(valid),'discount_increase_months':increases,'discount_up_margin_down_months':declines,'pearson_correlation':corr}
        if len(valid)<2:return clarify(question,'برای سنجش همراهی زمانی، حداقل دو ماه کامل با حاشیهٔ سود قابل‌محاسبه لازم است.')
        answer='در **'+str(len(valid))+' ماه کامل شمسی**، نرخ وزنی تخفیف در **'+str(len(increases))+' مقایسهٔ ماه‌به‌ماه** افزایش یافته؛ در **'+str(len(declines))+' مورد** از آن‌ها حاشیهٔ سود کاهش داشته است.'
        if corr is not None:answer+=' همبستگی نرخ وزنی تخفیف و حاشیهٔ سود ماهانه **'+f'{corr:+.4f}'+'** است (گرد شده).'
        answer+='\n\nاین نتیجه همراهی مشاهده‌شده را توصیف می‌کند و ثابت نمی‌کند تخفیف علت کاهش سود است؛ بهای کالا، ترکیب فروش، هزینه‌ها و مرجوعی‌ها نیز مؤثرند. تحلیل اسمی است و فصل و تورم کنترل نشده‌اند.'
        for r in valid:
            key=r['key'];facts.append({'ماه شمسی':MONTHS[int(key[5:7])-1]+' '+key[:4],'نرخ وزنی تخفیف درصد':r['weighted_discount_percent'],'حاشیه سود درصد':r['margin_percent']})
        answer+=' نرخ وزنی تخفیف = مجموع مبلغ تخفیف پیش از مرجوعی ÷ مجموع ارزش لیست؛ حاشیهٔ سود = سود مشارکتی ÷ فروش خالص پس از بازپرداخت. هر دو به درصد بیان می‌شوند.'
    scope='کل فروشگاه'
    if plan.category_ids:scope+='؛ دسته '+str(plan.category_ids)
    if plan.product_ids:scope+='؛ کالا '+str(plan.product_ids)
    scope+=''.join('؛ '+k+'='+str(v) for k,v in filters.items() if k not in ('discount_analysis','discount_state') and v is not None and v!=[])
    answer+='\n\nدامنه: '+scope+'؛ '+start+' تا '+end+' میلادی. '+notice
    if partial:answer+=' ماه‌های ناقص کنار گذاشته شدند: '+ '، '.join(partial)+'.'
    result={'summary_kind':kind,'rows':rows,'facts':facts,'derived':derived,'lines_checked':lines,'effective_start':start,'effective_end':end,'excluded_partial_months':partial}
    ev=assistant.finance._advanced_envelope('discount_summary',{**plan.as_dict(),'kind':kind,'effective_start':start,'effective_end':end,'calculator_version':'discount_summary_v1'},result)
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':plan.as_dict(),'interpreter':'rules','evidence':[ev],'evidence_run_ids':[ev['run_id']],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قطعی و قابل‌ردیابی پایتون روی کل دامنه؛ بدون مصرف API مدل.'}
