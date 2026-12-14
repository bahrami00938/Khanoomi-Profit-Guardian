"""Conservative compilation of explicit discount/profit comparisons, never model math."""
import re,json
from financial_request import FinancialRequest,normalized
from financial_query import aggregate
from discount_investigation import profit_condition,matches_profit,run_investigation

def compile_comparison(question):
    t=normalized(question)
    if 'تخفیف' not in t or 'سود' not in t:return None
    if not any(w in t for w in ('بیشتر','افزایش','بالا رفته')):return None
    if not any(w in t for w in ('نیاف','نشد','نداشت','کمتر','کاهش','منفی','رشد نکرد')):return None
    # Do not silently drop entity, geographic, demographic or relative-date filters.
    if any(w in t for w in ('استان','شهر','مشتری','برند','تامین','تأمین','کمپین','کالای','محصول','اخیر','امسال','دیروز','امروز','سن ')):return None
    years=sorted(set(map(int,re.findall(r'\b(?:14\d{2}|20\d{2})\b',t))))
    if 'دسته' in t:
        if any(w in t for w in ('چرا','عوامل','ریشه','بازبینی','بازنگری','اصلاح')):return None
        if len(years)!=2 or years[0]//100!=years[1]//100:return None
        if re.search(r'دسته\s+(?:شماره\s+)?\d',t):return None
        return {'kind':'category_year','years':years,'calendar':'jalali' if years[0]<1700 else 'gregorian','condition':profit_condition(t),'metric':'margin_percent' if 'حاشیه' in t else 'profit'}
    if years or re.search(r'\d',t):return None
    if 'ماه' in t and any(w in t for w in ('کل دوره','کل بازه','تمام دوره')):
        return {'kind':'monthly','calendar':'gregorian' if 'میلادی' in t else 'jalali','condition':profit_condition(t),'metric':'margin_percent' if 'حاشیه' in t else 'profit'}
    return None

def run_clear_comparison(a,question):
    spec=compile_comparison(question)
    if spec is None:return None
    start,end=[str(a.finance.manifest[k])[:10] for k in ('date_min','date_max')]
    q=FinancialRequest(start_date=start,end_date=end,metric=spec['metric'],discount_analysis=True,comparison_calendar=spec['calendar'],display_calendar=spec['calendar'])
    if spec['kind']=='monthly':
        from compact_dialogue import STEP_DEFAULTS
        return run_investigation(a,q,STEP_DEFAULTS,question)
    calendar=spec['calendar'];dim='jalali_year' if calendar=='jalali' else 'year'
    from financial_summary import period_bounds
    # An annual comparison requires both complete years inside actual coverage.
    for year in spec['years']:
        lo,_=period_bounds(str(year)+'-01',calendar,True)
        _,hi=period_bounds(str(year)+'-12',calendar,True)
        if lo<start or hi>end:
            from financial_assistant import clarify
            return clarify(question,'برای هر دو سال درخواستی دادهٔ کامل نداریم؛ بازه یا سال دیگری مشخص کنید. سال ناقص با کامل جایگزین نشده است.')
    rows,checked=aggregate(a.engine.signature(q),start,end,dim,(),(),json.dumps({'discount_analysis':True}),secondary='category')
    before_year,after_year=map(str,spec['years']);groups={}
    for row in rows:
        groups.setdefault(row['group_values']['category'],{})[row['group_values'][dim]]=row
    comparisons=[];facts=[]
    for category,years in sorted(groups.items()):
        if before_year not in years or after_year not in years:continue
        before,after=years[before_year],years[after_year]
        v0,v1=before[spec['metric']],after[spec['metric']]
        matched=(v0 is not None and v1 is not None and after['weighted_discount_percent']>before['weighted_discount_percent'] and matches_profit(v0,v1,spec['condition']))
        comparisons.append({'category':category,'before':before,'after':after,'matched':matched})
        if matched:facts.append({'دسته':category,'تخفیف سال مبنا درصد':before['weighted_discount_percent'],'تخفیف سال مقایسه درصد':after['weighted_discount_percent'],'سود سال مبنا':before['profit'],'سود سال مقایسه':after['profit'],'حاشیه سال مبنا درصد':before['margin_percent'],'حاشیه سال مقایسه درصد':after['margin_percent']})
    label={'decreased':'کمتر شده','not_increased':'افزایش نیافته (کاهش یا بدون تغییر)','negative':'منفی بوده'}[spec['condition']]
    answer=f"در مقایسهٔ سال {after_year} با {before_year}، **{len(facts)} دسته از {len(comparisons)} دسته** تخفیف وزنی بیشتری داشته‌اند و {'حاشیه سود' if spec['metric']=='margin_percent' else 'مبلغ سود مشارکتی'} آن‌ها {label} است."
    if not facts:answer+=' هیچ دسته‌ای با هر دو شرط منطبق نیست؛ این به معنی نبود تخفیف نامناسب در اقلام یا ماه‌های آن دسته‌ها نیست.'
    for r in facts:answer+=f"\n\nدستهٔ **{r['دسته']}**: تخفیف وزنی از {r['تخفیف سال مبنا درصد']:.4f}٪ به {r['تخفیف سال مقایسه درصد']:.4f}٪؛ سود از {r['سود سال مبنا']:,} به {r['سود سال مقایسه']:,} واحد؛ حاشیه از {r['حاشیه سال مبنا درصد']:.4f}٪ به {r['حاشیه سال مقایسه درصد']:.4f}٪."
    answer+='\n\nتقویم: '+('شمسی' if calendar=='jalali' else 'میلادی')+'؛ هر دو سال کامل؛ همهٔ دسته‌های اصلی. تخفیف وزنی = مجموع تخفیف ÷ ارزش لیست. سود یعنی سود مشارکتی؛ مبلغ‌ها اسمی و به واحد هستند. این همراهی، اثر علّی تخفیف را اثبات نمی‌کند.'
    result={'facts':facts,'comparisons':comparisons,'matched_groups':len(facts),'groups_checked':len(comparisons),'lines_checked':checked,'years':spec['years'],'calendar':calendar,'profit_condition':spec['condition'],'metric':spec['metric'],'causal_effect_proven':False}
    ev=a.finance._advanced_envelope('category_discount_period_comparison',q.as_dict(),result)
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts or [{'شاخص':'تعداد دسته منطبق','مقدار':0}],'evidence':[ev],'evidence_run_ids':[ev['run_id']],'request_plan':q.as_dict(),'provider':'Python','model':None,'response_mode':'local_calculation','notice':'مقایسهٔ صریح با ابزار محدود پایتون؛ بدون اقدام مالی.'}
