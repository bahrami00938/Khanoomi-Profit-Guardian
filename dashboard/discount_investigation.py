"""Multi-stage discount/profit diagnostics on validated monthly Python aggregates."""
import json,math
from dataclasses import replace
from financial_request import normalized
from financial_query import aggregate
from financial_summary import period_bounds

TOOL='discount_profit_investigation'
DESCRIPTION='تحقیق چندمرحله‌ای تخفیف و سود: تمام ماه‌های کامل در تقویم و دامنهٔ درخواست را با ماه قبل مقایسه می‌کند؛ دوره‌های افزایش تخفیف وزنی و کاهش حاشیه/مبلغ سود را می‌یابد، سهم عوامل حسابداری همان جفت ماه‌ها و کالاهای تخفیف‌دار کم‌حاشیهٔ همان دوره‌ها را بررسی می‌کند. dimension=store و metric=margin_percent برای حاشیه یا profit برای مبلغ؛ conditions=[]، discount_state=all؛ نه فیلتر نرخ حدسی، نه علت قطعی. بازه و فیلترهای query مجازند.'

def validate_request(q,step):
    q.checked()
    if q.operation!='report' or q.dimension not in ('store','month') or q.metric not in ('profit','margin_percent'):raise ValueError('تحقیق تخفیف، گزارش ماهانهٔ حاشیه یا مبلغ سود است؛ dimension=store و operation=report بده.')
    if q.conditions or q.secondary_dimension or q.discount_state!='all' or q.discount_min is not None or q.discount_max is not None:raise ValueError('تحقیق تخفیف باید تمام ردیف‌های دامنه را پیش از محاسبهٔ نرخ وزنی نگه دارد؛ شرط نرخ یا زیانِ ردیفی اضافه نکن.')
    if q.before_month or q.after_month or q.before_start or q.after_start:raise ValueError('دوره‌های پیگیری از نتایج محاسبه می‌شوند؛ دو ماه حدسی اضافه نکن.')
    if step['percent'] is not None or step['target_margin'] is not None or step['years'] or step['bind_from'] is not None:raise ValueError('پارامتر سناریو یا وابستگی اضافی در این ابزار مجاز نیست.')

def profit_condition(question):
    t=normalized(question)
    if any(w in t for w in ('سود منفی','زیان ده','زیان داشته')):return 'negative'
    if any(w in t for w in ('افزایش نیاف','افزایش نیافته','افزایش نداشت','بیشتر نشد','رشد نکرد','افزایش سود نشد')):return 'not_increased'
    return 'decreased'

def matches_profit(before,after,condition):
    if condition=='negative':return after<0
    if condition=='not_increased':return after<=before
    if condition=='decreased':return after<before
    raise ValueError('شرط مقایسه سود معتبر نیست.')

def calculate_periods(rows,start,end,calendar,metric,condition='decreased'):
    valid=[];excluded=[]
    for r in rows:
        low,high=period_bounds(str(r['key']),calendar,True)
        (valid if low>=start and high<=end else excluded).append(r)
    valid=sorted(valid,key=lambda r:r['key']);pairs=[];comparisons=[]
    components=[('revenue','فروش پیش از بازپرداخت',1),('cogs','بهای کالا',-1),('operating_cost','هزینه‌های عملیاتی',-1),('refund','بازپرداخت',-1),('recovered_cost','بهای بازیافتی مرجوعی',1),('shipping_charge','ارسال دریافتی',1)]
    for before,after in zip(valid,valid[1:]):
        y,m=map(int,str(before['key']).split('-'));next_key=f'{y+1}-01' if m==12 else f'{y}-{m+1:02}'
        if str(after['key'])!=next_key:continue
        rate0,rate1=before['weighted_discount_percent'],after['weighted_discount_percent'];v0,v1=before[metric],after[metric]
        if rate0 is None or rate1 is None or v0 is None or v1 is None:continue
        match=rate1>rate0 and matches_profit(v0,v1,condition)
        comparisons.append({'before':before['key'],'after':after['key'],'discount_change_pp':rate1-rate0,'metric_change':v1-v0,'matched':match})
        if not match:continue
        factors=[{'component':field,'label':label,'profit_effect':sign*(after[field]-before[field])} for field,label,sign in components]
        profit_change=after['profit']-before['profit'];residual=profit_change-sum(x['profit_effect'] for x in factors)
        if residual:raise ValueError('جمع اثر عوامل با تغییر سود تطبیق ندارد.')
        # Margin = 1 - COGS/net - operating/net + recovered/net + paid shipping/net.
        margin_factors=[]
        if before['net_revenue']>0 and after['net_revenue']>0:
            for field,label,sign in components[1:]:
                if field=='refund':continue
                margin_factors.append({'component':field,'label':'نسبت '+label+' به فروش خالص','margin_effect_pp':sign*100*(after[field]/after['net_revenue']-before[field]/before['net_revenue'])})
            margin_delta=after['margin_percent']-before['margin_percent'];margin_residual=margin_delta-sum(x['margin_effect_pp'] for x in margin_factors)
            if not math.isclose(margin_residual,0,abs_tol=1e-8):raise ValueError('تطبیق اثرهای حاشیه سود ناموفق است.')
        else:margin_delta=margin_residual=None
        pairs.append({'before':before,'after':after,'discount_change_pp':rate1-rate0,'profit_change':profit_change,'margin_change_pp':margin_delta,'factors':factors,'profit_bridge_residual':residual,'margin_factors':margin_factors,'margin_bridge_residual':margin_residual})
    return valid,pairs,comparisons,[r['key'] for r in excluded]

def run_investigation(a,q,step,question):
    validate_request(q,step);q=replace(q,discount_analysis=True)
    start,end,notice=a.engine.period(q);signature=a.engine.signature(q);calendar=q.comparison_calendar
    dimension='jalali_month' if calendar=='jalali' else 'month'
    filters={name:getattr(q,name) for name in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids')}
    filters['discount_analysis']=True
    population=json.dumps(filters,sort_keys=True)
    rows,checked=aggregate(signature,start,end,dimension,tuple(q.category_ids),tuple(q.product_ids),population)
    condition=profit_condition(question)
    valid,pairs,comparisons,excluded=calculate_periods(rows,start,end,calendar,q.metric,condition)
    if len(valid)<2:
        from financial_assistant import clarify
        return clarify(question,'برای مقایسهٔ تخفیف و سود، حداقل دو ماه کامل با شاخص‌های قابل‌محاسبه لازم است؛ دامنه تغییر نکرده است.')
    review_count=0;facts=[]
    from monthly_intent import month_name
    label=lambda key:month_name(str(key),calendar)
    money=lambda x:f'{x:+,}'
    metric_label='حاشیهٔ سود' if q.metric=='margin_percent' else 'مبلغ سود مشارکتی'
    condition_label={'decreased':'کاهش '+metric_label,'not_increased':'افزایش نیافتن '+metric_label+' (کاهش یا بدون تغییر)','negative':'منفی بودن '+metric_label}[condition]
    answer='در **'+str(len(valid))+' ماه کامل** و **'+str(len(comparisons))+' مقایسهٔ ماه‌به‌ماه**، **'+str(len(pairs))+' دوره** با افزایش نرخ وزنی تخفیف و '+condition_label+' یافت شد.'
    if not pairs:answer+=' هیچ دوره‌ای با هر دو شرط منطبق نبود؛ بنابراین پیگیری علت و فهرست تخفیف‌ها برای دورهٔ منطبق موضوعیت ندارد.'
    for index,pair in enumerate(pairs,1):
        before,after=pair['before'],pair['after'];lo,hi=period_bounds(str(after['key']),calendar,True)
        product_rows,product_checked=aggregate(signature,lo,hi,'product',tuple(q.category_ids),tuple(q.product_ids),population)
        risky=[r for r in product_rows if r['discount_amount']>0 and (r['profit']<0 or r['margin_percent'] is not None and r['margin_percent']<15)]
        risky.sort(key=lambda r:(r['profit'],str(r['key'])))
        pair.update(reviewed_product_count=len(product_rows),risky_product_count=len(risky),risky_products=risky[:5],review_lines_checked=product_checked)
        review_count+=len(risky)
        answer+='\n\n**'+str(index)+'. '+label(after['key'])+' نسبت به '+label(before['key'])+'**\n'
        answer+='تخفیف وزنی: '+f"از {before['weighted_discount_percent']:.2f}٪ به {after['weighted_discount_percent']:.2f}٪"+'؛ '+metric_label+': '+(f"از {before['margin_percent']:.4f}٪ به {after['margin_percent']:.4f}٪" if q.metric=='margin_percent' else f"از {before['profit']:,} به {after['profit']:,} واحد")+'.'
        answer+=' تغییر مبلغ سود: **'+money(pair['profit_change'])+' واحد**.'
        impacts=pair['margin_factors'] if q.metric=='margin_percent' else pair['factors'];field='margin_effect_pp' if q.metric=='margin_percent' else 'profit_effect'
        negatives=sorted((f for f in impacts if f[field]<0),key=lambda f:f[field])
        if negatives:
            main=negatives[0];answer+=' بیشترین فشار حسابداری: **'+main['label']+'** با اثر **'+(f"{main[field]:+.4f} واحد درصد" if q.metric=='margin_percent' else money(main[field])+' واحد')+'**.'
        answer+=' **'+str(len(risky))+' کالا** با تخفیف مثبت و سود منفی یا حاشیهٔ زیر ۱۵٪ نیازمند بازبینی‌اند.'
        if risky:answer+=' نمونه‌ها: '+ '؛ '.join('کالای '+str(r['key'])+' (سود '+f"{r['profit']:,}"+' واحد؛ حاشیه '+(f"{r['margin_percent']:.2f}٪" if r['margin_percent'] is not None else 'تعریف‌نشده')+')' for r in risky[:3])+'.'
        facts.append({'ماه':label(after['key']),'ماه مبنا':label(before['key']),'تخفیف مبنا درصد':before['weighted_discount_percent'],'تخفیف دوره درصد':after['weighted_discount_percent'],'حاشیه مبنا درصد':before['margin_percent'],'حاشیه دوره درصد':after['margin_percent'],'تغییر سود':pair['profit_change'],'کالای نیازمند بازبینی':len(risky)})
    if not pairs:facts=[{'شاخص':'تعداد دوره منطبق','مقدار':0},{'شاخص':'مقایسه‌های بررسی‌شده','مقدار':len(comparisons)}]
    coverage={key:'completed' if pairs or key=='discount_relation' else 'not_applicable_no_matching_periods' for key in ('discount_relation','diagnosis','discount_review')}
    result={'profit_condition':condition,'calendar':calendar,'metric':q.metric,'complete_months':len(valid),'lines_checked':checked,'comparisons':comparisons,'matched_periods':pairs,'excluded_partial_months':excluded,'coverage':coverage,'facts':facts,'review_target_margin':15,'review_examples_per_period':5,'effective_start':start,'effective_end':end,'causal_effect_proven':False}
    answer+='\n\n**پیشنهاد بررسی:** اسناد بهای خرید، قیمت و تخفیف کالاهای معرفی‌شده، ترکیب فروش، هزینه‌های تسهیم‌شده و مرجوعی همان ماه‌ها را کنترل کنید. حاشیهٔ زیر ۱۵٪ الزاماً زیان نیست. نمونهٔ کالاها محدود است؛ جزئیات و سهم همهٔ عوامل در شواهد محاسبات ثبت شده‌اند.'
    answer+='\n\nاین تحلیل، همراهی مشاهده‌شده و سهم عوامل حسابداری را نشان می‌دهد؛ ثابت نمی‌کند تخفیف علت کاهش سود است. تخفیف در فروش منظور شده و دوباره از سود کم نشده؛ فصل، تورم و واکنش تقاضا کنترل نشده‌اند.'
    from calendar_utils import to_jalali
    import pandas as pd
    date_label=lambda d:d if q.display_calendar=='gregorian' else to_jalali(pd.Timestamp(d).date())
    answer+='\n\nدامنه: '+date_label(start)+' تا '+date_label(end)+(' میلادی' if q.display_calendar=='gregorian' else ' شمسی')+'؛ '+('ماه‌های شمسی' if calendar=='jalali' else 'ماه‌های میلادی')+'؛ فیلترها مطابق درخواست؛ مبالغ اسمی به واحد. '+notice
    ev=a.finance._advanced_envelope(TOOL,{**q.as_dict(),'calculator_version':'discount_investigation_v1'},result)
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'evidence':[ev],'evidence_run_ids':[ev['run_id']],'request_plan':q.as_dict(),'provider':'Python','model':None,'response_mode':'local_calculation','notice':'سه مرحلهٔ وابسته با محاسبات قطعی پایتون؛ بدون اقدام مالی.'}
