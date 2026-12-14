"""Read-only sales growth investigation, with explicit calendar defaults and exact bridges."""
import json
from fractions import Fraction
from financial_summary import period_bounds
from financial_query import aggregate

TOOL='sales_growth_investigation'
DESCRIPTION='رشد فروش خالص دسته‌ها و عوامل همان رشد؛ report, dimension=category, metric=net_revenue. همه دسته‌های رشدکرده و سهم تغییر تعداد/ترکیب کالا، قیمت فروش پس از تخفیف و بازپرداخت را با تطبیق دقیق می‌دهد. years دو سال صریح، یا [] برای مقایسه سال‌های کامل داخل کل دامنه؛ پیش‌فرض شمسی. فیلترهای کد و جمعیت و بازه حفظ می‌شوند؛ نه تحلیل سود و نه علت قطعی تجاری.'

def validate_request(q,step):
    q.checked()
    if q.operation!='report' or q.dimension!='category' or q.metric!='net_revenue':raise ValueError('علت‌یابی رشد فروش دسته‌ها report/category/net_revenue است؛ سود جای فروش نیست.')
    if q.conditions or q.secondary_dimension or q.discount_analysis or q.discount_state!='all' or q.discount_min is not None or q.discount_max is not None:raise ValueError('علت‌یابی فروش باید همه اقلام دامنه را حفظ کند؛ شرط یا فیلتر تخفیف اضافی مجاز نیست.')
    if any((q.before_month,q.after_month,q.before_start,q.before_end,q.after_start,q.after_end)) or step['percent'] is not None or step['target_margin'] is not None or step['bind_from'] is not None:raise ValueError('پارامتر سناریو یا مقایسه ماهانه در ابزار رشد سالانه مجاز نیست.')
    years=step['years']
    if years and (len(years)!=2 or years!=sorted(set(years))):raise ValueError('مقایسه رشد به دو سال متمایز و مرتب نیاز دارد.')

def year_pairs(start,end,calendar,years):
    if not years:
        import jdatetime,datetime
        convert=lambda d:jdatetime.date.fromgregorian(date=datetime.date.fromisoformat(d)).year if calendar=='jalali' else int(d[:4])
        years=[y for y in range(convert(start),convert(end)+1) if period_bounds(str(y),calendar)[0]>=start and period_bounds(str(y),calendar)[1]<=end]
    else:
        for year in years:
            low,high=period_bounds(str(year),calendar)
            if low<start or high>end:raise ValueError('سال درخواستی پوشش کامل ندارد؛ با سال دیگری جایگزین نشده است.')
    return list(zip(years,years[1:]))

def product_bridge(before,after):
    quantity=Fraction(0);price=Fraction(0);refund=0;products=[]
    for key in sorted(set(before)|set(after),key=str):
        b=before.get(key,{});a=after.get(key,{})
        qb,qa=b.get('quantity',0),a.get('quantity',0)
        rb,ra=b.get('revenue',0),a.get('revenue',0)
        if (qb<=0 and rb) or (qa<=0 and ra):raise ValueError('تعداد و فروش برای تجزیه قیمت واحد سازگار نیست.')
        pb=Fraction(rb,qb) if qb else Fraction(ra,qa) if qa else Fraction(0)
        pa=Fraction(ra,qa) if qa else pb
        quantity+=(qa-qb)*(pa+pb)/2
        price+=(pa-pb)*(qa+qb)/2
        refund-=a.get('refund',0)-b.get('refund',0)
        delta=ra-rb-a.get('refund',0)+b.get('refund',0)
        products.append({'product_id':key,'net_sales_change':delta,'quantity_before':qb,'quantity_after':qa})
    delta=sum(r.get('net_revenue',r.get('revenue',0)-r.get('refund',0)) for r in after.values())-sum(r.get('net_revenue',r.get('revenue',0)-r.get('refund',0)) for r in before.values())
    residual=Fraction(delta)-quantity-price-refund
    if residual:raise ValueError('اثر عوامل با رشد فروش تطبیق ندارد.')
    return {'quantity_and_product_mix_effect':float(quantity),'unit_sale_price_after_discount_effect':float(price),'refund_effect':refund,'net_sales_change':delta,'exact_reconciliation_residual':0,'products':sorted(products,key=lambda x:x['net_sales_change'],reverse=True)}

def run_growth(a,q,step,question):
    validate_request(q,step)
    start,end,notice=a.engine.period(q);calendar=q.comparison_calendar
    pairs=year_pairs(start,end,calendar,step['years'])
    if not pairs:
        from financial_assistant import clarify
        return clarify(question,'در دامنهٔ داده دو سال کامل برای مقایسه وجود ندارد؛ دو بازهٔ هم‌طول مشخص کنید. دورهٔ ناقص جای سال کامل استفاده نشده است.')
    pop=json.dumps({k:getattr(q,k) for k in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids')},sort_keys=True)
    signature=a.engine.signature(q);cache={};checked=0
    for year in sorted({y for pair in pairs for y in pair}):
        lo,hi=period_bounds(str(year),calendar)
        rows,n=aggregate(signature,lo,hi,'category',tuple(q.category_ids),tuple(q.product_ids),pop,secondary='product')
        checked+=n;groups={}
        for r in rows:groups.setdefault(r['group_values']['category'],{})[r['group_values']['product']]=r
        cache[year]=groups
    facts=[];comparisons=[];answer='**رشد فروش خالص دسته‌ها و عوامل آن**\n\n'
    answer+='مبنای مقایسه: '+('سال‌های کامل شمسی' if calendar=='jalali' else 'سال‌های کامل میلادی')+' در دامنهٔ داده؛ '+('، '.join(f'{after} نسبت به {before}' for before,after in pairs))+'. این مبنا پیش‌فرض مقایسه است و از آخرین سؤال نامرتبط گرفته نشده است.'
    for before,after in pairs:
        count=0
        for category in sorted(set(cache[before])|set(cache[after])):
            b=cache[before].get(category,{});c=cache[after].get(category,{})
            bridge=product_bridge(b,c);sb=sum(r['net_revenue'] for r in b.values());sa=sum(r['net_revenue'] for r in c.values())
            change=sa-sb;growth=100*change/sb if sb>0 else None
            comparisons.append({'category':category,'before_year':before,'after_year':after,'sales_before':sb,'sales_after':sa,'growth_percent':growth,**bridge})
            if change<=0:continue
            count+=1
            facts.append({'دسته':category,'سال مبنا':before,'سال مقایسه':after,'فروش مبنا':sb,'فروش دوره':sa,'رشد فروش':change,'رشد درصد':growth,'اثر تعداد و ترکیب':bridge['quantity_and_product_mix_effect'],'اثر قیمت پس از تخفیف':bridge['unit_sale_price_after_discount_effect'],'اثر بازپرداخت':bridge['refund_effect']})
            answer+=f"\n\n**دستهٔ {category} — {after} نسبت به {before}:** فروش از {sb:,} به {sa:,} واحد رسیده؛ رشد **{change:,} واحد**"+(f' ({growth:.2f}٪).' if growth is not None else '؛ درصد رشد به دلیل نبود مبنای مثبت تعریف نمی‌شود.')
            labels=[('تغییر تعداد و ترکیب کالاهای فروش‌رفته',bridge['quantity_and_product_mix_effect']),('تغییر قیمت فروش واحد پس از تخفیف',bridge['unit_sale_price_after_discount_effect']),('تغییر بازپرداخت مرجوعی',bridge['refund_effect'])]
            answer+=' سهم عوامل: '+'؛ '.join(f'{label}: {effect:+,.2f} واحد' for label,effect in labels)+'.'
            top=[r for r in bridge['products'] if r['net_sales_change']>0][:3]
            if top:answer+=' کالاهای دارای بیشترین سهم مثبت: '+'؛ '.join(f"کالای {r['product_id']} ({r['net_sales_change']:+,} واحد)" for r in top)+'.'
        if not count:answer+=f'\n\nدر {after} نسبت به {before} هیچ دسته‌ای رشد فروش خالص نداشته است.'
    answer+='\n\nاین تجزیه عوامل عددی رشد را نشان می‌دهد؛ اثر تعداد شامل تغییر ترکیب محصولات هم هست. قیمت فروش پس از تخفیف است و تخفیف دوباره از فروش کم نشده. تبلیغات، تورم و انگیزهٔ خرید علت قطعی اعلام نمی‌شوند. پیشنهاد: کالاهای دارای بیشترین سهم رشد را همراه با سودآوری و سیاست تخفیف آن‌ها بررسی کنید. مبلغ‌ها اسمی و به واحد هستند؛ رشد فروش تضمین رشد سود نیست. '+notice
    result={'facts':facts,'comparisons':comparisons,'calendar':calendar,'year_pairs':pairs,'lines_checked':checked,'source_start':start,'source_end':end,'metric':'net_revenue','causal_effect_proven':False,'decomposition':'symmetric product quantity/mix + unit sale price + refund; exact rational reconciliation'}
    ev=a.finance._advanced_envelope(TOOL,q.as_dict(),result)
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts or [{'شاخص':'تعداد دسته دارای رشد','مقدار':0}],'evidence':[ev],'evidence_run_ids':[ev['run_id']],'request_plan':q.as_dict(),'provider':'Python','model':None,'response_mode':'local_calculation'}
