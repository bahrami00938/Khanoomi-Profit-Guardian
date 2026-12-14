"""Bounded read-only customer, basket, seasonal, scenario and audit tools.
No generated code, inferred demand elasticity, or invented causal effects.
"""
from functools import lru_cache
from pathlib import Path
import itertools
import math
import pandas as pd
import numpy as np
import pyarrow.parquet as pq
import jdatetime
from advanced_tools import COMPONENTS,category_map

CATALOG={
 'customer_retention':'درصد مشتریان با بیش از یک سفارش یکتا؛ مشتری فعال در بازه مبناست.',
 'customer_order_stage':'مقایسه سود اولین سفارش مشاهده‌شده هر مشتری با سفارش‌های بعدی؛ سابقه قبل فایل نامعلوم، نه جذب واقعی مشتری.',
 'customer_intervals':'میانگین فاصله خریدهای متوالی در روز؛ فقط مشتریان دارای حداقل دو سفارش؛ میانگین فاصله‌ها و میانگین مشتریان جدا.',
 'average_order':'میانگین ارزش سفارش = فروش خالص / تعداد سفارش یکتا.',
 'loss_order_rank':'تعداد سفارش واقعاً زیان‌ده به تفکیک customer یا province یا month؛ سود تمام اقلام سفارش ابتدا جمع می‌شود.',
 'supplier_low_margin':'تعداد کالاهای هر تأمین‌کننده با حاشیه تجمیعی زیر۱۵٪؛ نه شمارش ردیف کم‌سود.',
 'profit_share':'سهم سود هر product یا supplier از سود خالص مشارکتی کل؛ سهم می‌تواند منفی یا بیش از۱۰۰٪ باشد.',
 'profit_pareto':'تعداد و درصد کالاهای لازم برای۸۰٪ مجموع سود مثبت کالاها؛ کالاهای زیان‌ده جدا، مبنا سود مثبت است.',
 'sales_profit_relation':'همراهی رتبه فروش و مبلغ سود کالاها و مقایسه ده کالای اول؛ نه علیت.',
 'profit_loss_offset':'جمع سود سفارش‌های مثبت، قدرمطلق زیان سفارش‌های منفی، سود خالص و نسبت زیان به سود مثبت.',
 'basket_pairs':'هم‌خریدی جفت کالاها؛ سفارش دارای حداقل یک واحد نگه‌داشته‌شده از هر کالا؛ تعداد، support و lift.',
 'basket_cross_sell':'نامزد هم‌خرید کالای پرسود با کالای پرفروش؛ فروش بالاتر میانگین، حاشیه نامزد>=۱۵٪، حداقل۳۰سفارش مشترک و lift>1؛ تضمین افزایش سود نیست.',
 'basket_pair_profit':'رتبه جفت کالا بر اساس مجموع سود کل سفارش‌های حاوی جفت؛ سود جفت مستقل نیست و جفت‌ها همپوشانی دارند.',
 'basket_size':'میانگین تعداد واحد فروخته‌شده و تعداد کد کالای متمایز در سفارش؛ قبل مرجوعی.',
 'basket_margin':'مقایسه حاشیه وزنی سفارش تک‌کالا/چندکالا بر اساس تعداد کد متمایز؛ توصیفی، نه علیت.',
 'recent_complete_months':'جمع و جدول فروش و سود آخرین ماه‌های کامل داده در تقویم request.comparison_calendar؛ limit تعداد ماه بین۱تا۱۲؛ بازه دقیق توسط هماهنگ‌کننده تعیین می‌شود.',
 'seasonal':'فروش، سود و حاشیه به تفکیک فصل و سال؛ request.dimension=store و secondary_dimension=null؛ ابزار خودش فصل را گروه‌بندی می‌کند. operation=rank فقط فصل‌های کامل را بر اساس metric و direction مرتب می‌کند؛ operation=report همه فصل‌ها با علامت کامل/ناقص. تقویم comparison_calendar.',
 'seasonal_products':'پنج کالای اول فروش خالص در هر فصل؛ تقویم request.comparison_calendar.',
 'weekday_sales':'فروش خالص و سود و تعداد سفارش در روزهای هفته؛ تاریخ سفارش.',
 'campaign_comparison':'مقایسه توصیفی سفارش‌های campaign_id مثبت با غیرکمپین؛ درآمد، حاشیه و تعداد سفارش، نه اثر علّی کمپین.',
 'province_shipping':'میانگین و مجموع هزینه واقعی و کسری ارسال هر استان؛ هر سفارش یک بار.',
 'brand_yearly':'فروش، سود و حاشیه هر برند در years شمسی یا میلادی و تغییر حاشیه؛ سال‌های صریح لازم.',
 'margin_decline':'افت حاشیه دسته‌ها بین before_month و after_month کامل میلادی؛ دو ماه لازم.',
 'unit_profit_bridge':'تجزیه دقیق تغییر سود به تعداد، سود هر واحد و ورود/خروج کالا؛ before_month و after_month کامل میلادی.',
 'scenario_shipping':'صرفه‌جویی کاهش percent درصد هزینه واقعی ارسال با ثابت‌ماندن بقیه عوامل؛ بدون فیلتر کالا.',
 'scenario_cost':'کاهش percent درصد بهای تأمین یک product_id؛ بهای بازیافتی هم متناسب تغییر می‌کند؛ فروش و بقیه ثابت.',
 'scenario_discount_relative':'کاهش نسبی percent درصد نرخ تخفیف یک product_id، با تعداد و سایر هزینه‌ها ثابت؛ مثلاً۲۰٪ با کاهش نسبی۵٪ به۱۹٪ می‌رسد.',
 'scenario_discount':'کاهش نرخ تخفیف یک product_id به میزان percent واحد درصد؛ کف صفر، تعداد و مرجوعی و سایر هزینه‌ها ثابت؛ در ابهام درصد نسبی/واحد درصد سؤال بپرس.',
 'scenario_volume':'افزایش percent درصد تعداد کالاهای با حاشیه>=۱۵٪؛ سود ردیفی متناسب فرض می‌شود؛ پیش‌بینی نیست.',
 'price_review':'اولویت بازبینی قیمت کالاهای با فروش خالص مثبت و حاشیه زیر۱۵٪؛ شکاف مبلغ تا۱۵٪، نه پیشنهاد قیمت قطعی.',
 'target_price_cost':'یک product_id و target_margin؛ سناریو کاهش هزینه با فروش ثابت یا افزایش فروش خالص با هزینه ثابت؛ کشش تقاضا نامعلوم.',
 'data_audit':'کنترل کلید مرکب سفارش/ردیف، مقادیر نامعتبر، مفقودی، اتصالات و برابری سود سطر و سفارش؛ کل دوره بدون فیلتر.',
 'filter_consistency':'تطبیق مستقل جمع سود/فروش ردیف‌ها با سفارش و کالا در بازه و فیلتر؛ ثبات عدد بین بازه‌های متفاوت ادعا نمی‌شود.'}

@lru_cache(maxsize=1)
def load_lines(signature):
    paths={name:Path(path) for name,path,stamp,size in signature}
    cols=['order_id','line_number','order_datetime','customer_id','province_id','city_id','product_id','supplier_id','campaign_id','quantity','returned_quantity','restocked_quantity','discount_rate','unit_cost','unit_list_price','unit_sale_price','order_shipping_cost','order_shipping_charge',*COMPONENTS.values()]
    f=pq.read_table(paths['sales.parquet'],columns=list(dict.fromkeys(cols))).to_pandas().rename(columns={v:k for k,v in COMPONENTS.items()})
    p=pd.read_csv(paths['products.csv']);t=pd.read_csv(paths['category_tree.csv'])
    if p.product_id.duplicated().any() or t.category_l3_id.duplicated().any():raise ValueError('کلید نگاشت کالا یا دسته تکراری است.')
    m=p.merge(t,on='category_l3_id',how='left',validate='many_to_one').set_index('product_id')
    f['brand_id']=f.product_id.map(m.brand_id);f['category_id']=f.product_id.map(m.category_l1_id)
    f['net_revenue']=f.revenue-f.refund
    return f

def signature(finance):
    result=[]
    for item in finance.manifest['sources']:
        if item['file'] in ('sales.parquet','products.csv','category_tree.csv','customers.csv'):
            p=Path(item['path']);s=p.stat();result.append((item['file'],str(p),s.st_mtime_ns,s.st_size))
    return tuple(result)

def scope_frame(base,q,manifest):
    a=q.start_date or str(manifest['date_min'])[:10];b=q.end_date or str(manifest['date_max'])[:10]
    if a<str(manifest['date_min'])[:10] or b>str(manifest['date_max'])[:10]:raise ValueError('بازه خارج از پوشش فایل است؛ بازه را داخل پوشش انتخاب کنید.')
    mask=base.order_datetime.ge(pd.Timestamp(a)) & base.order_datetime.lt(pd.Timestamp(b)+pd.Timedelta(days=1))
    for dim in ('product','category','brand','supplier','province','city','customer','campaign'):
        ids=getattr(q,dim+'_ids')
        if ids:mask &= base[dim+'_id'].isin(ids)
    return (base if bool(mask.all()) else base.loc[mask]),a,b

def orders(f):
    for col in ('customer_id','province_id','city_id','campaign_id','order_shipping_cost','order_shipping_charge','order_datetime'):
        if f.groupby('order_id')[col].nunique(dropna=False).gt(1).any():raise ValueError('اطلاعات سطح سفارش در سطرها یکسان نیست: '+col)
    return f.groupby('order_id',sort=False).agg(customer_id=('customer_id','first'),province_id=('province_id','first'),campaign_id=('campaign_id','first'),order_datetime=('order_datetime','first'),net_revenue=('net_revenue','sum'),profit=('profit','sum'),quantity=('quantity','sum'),distinct_products=('product_id','nunique'),shipping_cost=('order_shipping_cost','first'),shipping_paid=('order_shipping_charge','first'))

def grouped(f,key):
    x=f.groupby(key,dropna=False).agg(net_revenue=('net_revenue','sum'),profit=('profit','sum'),quantity=('quantity','sum'))
    x['margin_percent']=x.profit/x.net_revenue.where(x.net_revenue>0)*100
    return x

def ratio(a,b):return float(a/b*100) if b else None

def clean(rows):
    return [{str(k):(v.item() if hasattr(v,'item') else v) if pd.notna(v) else None for k,v in r.items()} for r in rows]

def season_key(d,calendar):
    if calendar=='jalali':
        x=jdatetime.date.fromgregorian(date=d.date());return f'{x.year}-Q{(x.month-1)//3+1}'
    return f'{d.year}-Q{(d.month-1)//3+1}'

def season_bounds(key,calendar):
    y,k=key.split('-Q');y=int(y);k=int(k);m=(k-1)*3+1
    if calendar=='jalali':
        a=jdatetime.date(y,m,1).togregorian();b=jdatetime.date(y+1,1,1).togregorian() if k==4 else jdatetime.date(y,m+3,1).togregorian()
        return pd.Timestamp(a),pd.Timestamp(b)-pd.Timedelta(days=1)
    a=pd.Timestamp(y,m,1);return a,a+pd.DateOffset(months=3)-pd.Timedelta(days=1)

def validate_extended(tool,q,step):
    # Filters must never silently change the population or turn order counts into line counts.
    if q.age_min is not None or q.age_max is not None or q.genders or q.secondary_dimension or q.conditions or q.discount_analysis or q.discount_state!='all' or q.discount_min is not None or q.discount_max is not None:
        raise ValueError('این ابزار این فیلتر ترکیبی را پشتیبانی نمی‌کند؛ فیلتر را حذف نکنید.')
    if q.operation not in ('report','rank'):raise ValueError('این ابزار عملیات مقایسه پنجره یا علت‌یابی عمومی را اجرا نمی‌کند.')
    if step['years'] and tool!='brand_yearly':raise ValueError('فیلتر سال در این ابزار باید به بازهٔ روزانه تبدیل شود؛ سال را نادیده نگیرید.')
    if (q.before_month or q.after_month) and tool not in ('margin_decline','unit_profit_bridge'):raise ValueError('این ابزار دو ماه مقایسه ندارد؛ ابزار درست انتخاب کنید.')
    if any((q.before_start,q.before_end,q.after_start,q.after_end,q.reference_date)):raise ValueError('این ابزار پنجره‌های مقایسه را پشتیبانی نمی‌کند.')
    if step['percent'] is not None and not tool.startswith('scenario_'):raise ValueError('درصد اضافی در این ابزار کاربرد ندارد.')
    if step['target_margin'] is not None and tool!='target_price_cost':raise ValueError('حاشیه هدف فقط برای target_price_cost مجاز است.')
    order_tools={'customer_retention','customer_order_stage','customer_intervals','average_order','loss_order_rank','profit_loss_offset','basket_pairs','basket_pair_profit','basket_cross_sell','basket_size','basket_margin','campaign_comparison','province_shipping','scenario_shipping'}
    if tool in order_tools and (q.product_ids or q.category_ids or q.brand_ids or q.supplier_ids):raise ValueError('این ابزار به کل اقلام سفارش نیاز دارد؛ فیلتر کالا/برند/دسته پشتیبانی نمی‌شود.')
    if tool=='data_audit' and (q.start_date or any(getattr(q,x+'_ids') for x in ('product','category','brand','supplier','customer','province','city','campaign'))):raise ValueError('ممیزی کیفیت روی کل فایل اجرا می‌شود؛ فیلتر نگذارید.')
    if tool in ('scenario_cost','scenario_discount','scenario_discount_relative','target_price_cost') and len(q.product_ids)!=1:raise ValueError('کد دقیق یک کالا لازم است.')
    if tool.startswith('scenario_') and (step['percent'] is None or not 0<step['percent']<=100):raise ValueError('درصد سناریو لازم است.')
    if tool=='target_price_cost' and (step['target_margin'] is None or not 0<step['target_margin']<100):raise ValueError('حاشیه هدف بین صفر و صد لازم است.')
    if tool in ('margin_decline','unit_profit_bridge'):
        if not q.before_month or not q.after_month:raise ValueError('دو ماه کامل مقایسه را مشخص کنید.')
        if q.start_date:raise ValueError('برای این مقایسه فقط before_month و after_month بدهید.')
    if tool=='recent_complete_months' and q.metric not in ('net_revenue','profit','margin_percent','quantity'):raise ValueError('این ابزار ماهانه فروش خالص، سود مشارکتی، حاشیه و تعداد را پشتیبانی می‌کند.')
    if tool=='brand_yearly' and len(step['years'])!=2:raise ValueError('دو سال برای مقایسه برندها لازم است.')
    if tool=='loss_order_rank' and q.dimension not in ('customer','province','month'):raise ValueError('بعد شمارش سفارش زیان‌ده باید مشتری، استان یا ماه باشد.')
    if tool=='profit_share' and q.dimension not in ('product','supplier'):raise ValueError('سهم سود به تفکیک کالا یا تأمین‌کننده است.')

def calculate(tool,base,f,q,step,a,b):
    note='مبلغ‌ها به واحد؛ سود یعنی سود مشارکتی؛ گزارش توصیفی و بدون اقدام مالی.'
    rows=[];summary={}
    if f.empty:raise ValueError('در این دامنه داده‌ای وجود ندارد.')
    if tool!='data_audit':
        required=['quantity','returned_quantity',*COMPONENTS]
        if f[required].isna().any().any():raise ValueError('مقدار مالی یا تعداد مفقود است؛ تحلیل متوقف شد.')
        expected=f.revenue-f.cogs-f.operating_cost-f.refund+f.recovered_cost+f.shipping_charge
        if not expected.eq(f.profit).all():raise ValueError('فرمول سود ردیف‌ها تطبیق ندارد.')
        if f.quantity.le(0).any():raise ValueError('تعداد غیرمثبت نیازمند بررسی کیفیت داده است.')
    if tool in ('customer_retention','customer_order_stage','customer_intervals','average_order','loss_order_rank','profit_loss_offset','basket_size','basket_margin','campaign_comparison','province_shipping','scenario_shipping'):
        o=orders(f)
    if tool=='customer_retention':
        n=o.groupby('customer_id').size();summary={'active_customers':len(n),'repeat_customers':int(n.gt(1).sum()),'repeat_percent':ratio(n.gt(1).sum(),len(n))}
        note+=' تکرار خرید فقط در بازهٔ انتخابی و بر مبنای سفارش یکتاست.'
    elif tool=='average_order':summary={'orders':len(o),'net_revenue':int(o.net_revenue.sum()),'average_order_value':float(o.net_revenue.sum()/len(o))}
    elif tool=='customer_order_stage':
        first=base[['customer_id','order_datetime','order_id']].drop_duplicates().sort_values(['order_datetime','order_id']).drop_duplicates('customer_id').set_index('customer_id').order_id;x=o.copy();x['stage']=np.where(x.index.to_series().eq(x.customer_id.map(first)),'اولین خرید مشاهده‌شده','خرید بعدی')
        g=x.groupby('stage').agg(orders=('profit','size'),customers=('customer_id','nunique'),net_revenue=('net_revenue','sum'),profit=('profit','sum'));g['margin_percent']=g.profit/g.net_revenue.where(g.net_revenue>0)*100;g['profit_per_order']=g.profit/g.orders;rows=g.reset_index().to_dict('records')
        note+=' تقسیم‌بندی در سطح سفارش است؛ مشتری ممکن است در هر دو گروه باشد. خریدهای پیش از شروع فایل نامعلوم‌اند؛ این مقایسه مشتری واقعاً جدید/قدیمی نیست.'
    elif tool=='customer_intervals':
        x=o.sort_values(['customer_id','order_datetime']);x['days']=x.groupby('customer_id').order_datetime.diff().dt.total_seconds()/86400;g=x.dropna(subset=['days'])
        summary={'interval_count':len(g),'repeat_customers':int(g.customer_id.nunique()),'mean_interval_days':float(g.days.mean()) if len(g) else None,'mean_customer_interval_days':float(g.groupby('customer_id').days.mean().mean()) if len(g) else None}
        note+=' فقط فاصله سفارش‌های متوالی داخل بازه؛ مشتری تک‌خریدی در میانگین نیست.'
    elif tool=='loss_order_rank':
        x=o.loc[o.profit.lt(0)].copy();dim=q.dimension
        x['key']=x.order_datetime.dt.to_period('M').astype(str) if dim=='month' else x[dim+'_id']
        g=x.groupby('key').agg(loss_orders=('profit','size'),total_loss=('profit',lambda s:int(-s.sum())))
        rows=g.sort_values(['loss_orders','total_loss'],ascending=False).head(q.limit).reset_index().to_dict('records')
        note+=' شمارش پس از جمع سود تمام اقلام هر سفارش؛ ماه‌ها میلادی‌اند.'
    elif tool=='supplier_low_margin':
        g=grouped(f,['supplier_id','product_id']);g['low']=g.margin_percent.lt(15)&g.net_revenue.gt(0)
        z=g.groupby('supplier_id').agg(products=('low','size'),low_margin_products=('low','sum'));z['low_margin_percent']=z.low_margin_products/z.products*100
        rows=z.sort_values('low_margin_products',ascending=False).head(q.limit).reset_index().to_dict('records')
        note+=' کالا با فروش خالص غیرمثبت حاشیه تعریف‌شده ندارد و در شمار کم‌حاشیه نیست.'
    elif tool=='profit_share':
        g=grouped(f,q.dimension+'_id');total=int(g.profit.sum());g['share_percent']=g.profit/total*100 if total else np.nan
        rows=g.sort_values('profit',ascending=False).head(q.limit).reset_index().to_dict('records');summary={'total_profit':total}
        note+=' مخرج سهم، سود خالص مشارکتی همین دامنه است، شامل زیان کالاها.'
    elif tool=='profit_pareto':
        g=grouped(f,'product_id');pos=g.loc[g.profit.gt(0)].sort_values('profit',ascending=False);total=int(pos.profit.sum());n=int((pos.profit.cumsum()<total*.8).sum()+1) if total else 0
        summary={'all_products':len(g),'positive_profit_products':len(pos),'positive_profit_sum':total,'loss_products_sum':int(g.loc[g.profit.lt(0)].profit.sum()),'products_for_80_percent':n,'percent_of_all_products':ratio(n,len(g))}
        note+=' آستانه۸۰٪ بر مجموع سود مثبت کالاها اعمال شده؛ سود خالصِ پس از زیان مخرج این پارتو نیست.'
    elif tool=='sales_profit_relation':
        g=grouped(f,'product_id');sales=g.nlargest(10,'net_revenue');profit=g.nlargest(10,'profit');corr=g.net_revenue.rank().corr(g.profit.rank())
        summary={'spearman_sales_profit':float(corr) if pd.notna(corr) else None,'overlap_top10':len(set(sales.index)&set(profit.index))};rows=sales.reset_index().to_dict('records');note+=' همبستگی رتبه‌ای توصیفی است؛ پرفروشی تضمین پرسودی نیست.'
    elif tool=='profit_loss_offset':
        positive=int(o.loc[o.profit.gt(0)].profit.sum());loss=int(-o.loc[o.profit.lt(0)].profit.sum());summary={'positive_order_profit':positive,'negative_order_loss':loss,'net_profit':positive-loss,'loss_to_positive_profit_percent':ratio(loss,positive)}
    elif tool=='basket_size':summary={'orders':len(o),'average_sold_units':float(o.quantity.mean()),'average_distinct_products':float(o.distinct_products.mean())}
    elif tool=='basket_margin':
        x=o.assign(basket=np.where(o.distinct_products.gt(1),'چندکالا','تک‌کالا'));g=x.groupby('basket').agg(orders=('profit','size'),net_revenue=('net_revenue','sum'),profit=('profit','sum'));g['margin_percent']=g.profit/g.net_revenue.where(g.net_revenue>0)*100;rows=g.reset_index().to_dict('records');note+=' حاشیه وزنی است؛ تفاوت ترکیب مشتری و کالا کنترل نشده است.'
    elif tool in ('basket_pairs','basket_pair_profit','basket_cross_sell'):
        net=f.assign(net_units=f.quantity-f.returned_quantity).groupby(['order_id','product_id']).net_units.sum();kept=net.loc[net.gt(0)].reset_index();baskets=kept.groupby('order_id').product_id.agg(list)
        profits=f.groupby('order_id').profit.sum().to_dict();counts={};pairprofits={};freq=kept.groupby('product_id').size();n=f.order_id.nunique()
        for oid,ids in baskets.items():
            if len(ids)>100:raise ValueError('سبد بیش از۱۰۰ کالای متمایز؛ برای کنترل حجم، بررسی جدا لازم است.')
            for pair in itertools.combinations(sorted(ids),2):counts[pair]=counts.get(pair,0)+1;pairprofits[pair]=pairprofits.get(pair,0)+int(profits[oid])
        for pair,count in counts.items():rows.append({'product_a':int(pair[0]),'product_b':int(pair[1]),'orders':count,'support_percent':count/n*100,'lift':count*n/(int(freq.loc[pair[0]])*int(freq.loc[pair[1]])),'containing_orders_profit':pairprofits[pair]})
        if tool=='basket_cross_sell':
            g=grouped(f,'product_id');anchors=set(g.index[g.net_revenue.gt(g.net_revenue.mean())]);eligible=set(g.index[g.profit.gt(0)&g.margin_percent.ge(15)])
            rows=[r for r in rows if r['orders']>=30 and r['lift']>1 and ((r['product_a'] in anchors and r['product_b'] in eligible) or (r['product_b'] in anchors and r['product_a'] in eligible))]
            for r in rows:
                for field in ('product_a','product_b'):
                    r[field+'_profit']=int(g.loc[r[field],'profit']);r[field+'_margin_percent']=float(g.loc[r[field],'margin_percent'])
            note+=' نامزد: حداقل۳۰سفارش مشترک و لیفت بالاتر از۱؛ حداقل یک کالا فروش بالاتر میانگین و کالای دیگر سود مثبت و حاشیه حداقل۱۵٪ دارد.'
        rows=sorted(rows,key=lambda x:x['containing_orders_profit' if tool=='basket_pair_profit' else 'orders'],reverse=True)[:q.limit]
        note+=' سفارش‌های حاوی جفت همپوشان‌اند؛ سود کل سفارش به جفت اختصاص‌پذیر نیست. هم‌خریدی، مکمل‌بودن یا افزایش سود آینده را اثبات نمی‌کند.'
    elif tool=='recent_complete_months':
        dates=f.order_datetime.dt.normalize()
        mapping={d:(jdatetime.date.fromgregorian(date=d.date()).strftime('%Y/%m') if q.comparison_calendar=='jalali' else d.strftime('%Y-%m')) for d in dates.unique()}
        x=f.assign(month=dates.map(mapping));g=grouped(x,'month').sort_index()
        if len(g)!=q.limit:raise ValueError('تعداد ماه‌های محاسبه‌شده با تعداد درخواستی برابر نیست.')
        rows=g.reset_index().to_dict('records');summary={'net_revenue':int(g.net_revenue.sum()),'profit':int(g.profit.sum()),'quantity':int(g.quantity.sum())}
        summary['margin_percent']=ratio(summary['profit'],summary['net_revenue'])
        note+=' حاشیه دوره از مجموع سود تقسیم بر مجموع فروش خالص محاسبه شده، نه میانگین حاشیه ماه‌ها. ماه‌ها بر اساس ترتیب زمانی‌اند، نه رتبه فروش؛ مبنا آخرین تاریخ فایل، نه امروز. تقویم: '+('شمسی' if q.comparison_calendar=='jalali' else 'میلادی')
    elif tool in ('seasonal','seasonal_products'):
        dates=f.order_datetime.dt.normalize();mapping={d:season_key(d,q.comparison_calendar) for d in dates.unique()};x=f.assign(season=dates.map(mapping));key=['season','product_id'] if tool=='seasonal_products' else 'season';g=grouped(x,key).reset_index()
        if tool=='seasonal_products':g=g.sort_values(['season','net_revenue'],ascending=[True,False]).groupby('season').head(min(q.limit,5))
        g['complete_season']=[season_bounds(k,q.comparison_calendar)[0]>=pd.Timestamp(a) and season_bounds(k,q.comparison_calendar)[1]<=pd.Timestamp(b) for k in g.season];rows=g.to_dict('records')
        if tool=='seasonal' and q.operation=='rank':
            g=g.loc[g.complete_season].sort_values(q.metric,ascending=q.direction=='asc').head(q.limit);rows=g.to_dict('records')
        for row in rows:
            year,quarter=row['season'].split('-Q');idx=int(quarter)-1
            row['season']=(['بهار','تابستان','پاییز','زمستان'][idx]+' '+year+' شمسی') if q.comparison_calendar=='jalali' else ('سه‌ماههٔ '+['اول','دوم','سوم','چهارم'][idx]+' '+year+' میلادی')
        note+=' فصل ناقص علامت خورده و با فصل کامل هم‌ارز نیست؛ تقویم: '+('شمسی' if q.comparison_calendar=='jalali' else 'میلادی')
    elif tool=='weekday_sales':
        x=f.assign(weekday=f.order_datetime.dt.dayofweek);g=grouped(x,'weekday');g['orders']=x.groupby('weekday').order_id.nunique();g['observed_days']=x.groupby('weekday').order_datetime.agg(lambda s:s.dt.normalize().nunique());g['sales_per_observed_day']=g.net_revenue/g.observed_days;g['day']=[['دوشنبه','سه‌شنبه','چهارشنبه','پنجشنبه','جمعه','شنبه','یکشنبه'][int(i)] for i in g.index];rows=g.sort_values('net_revenue',ascending=False).reset_index().to_dict('records');note+=' میانگین فقط بر روزهای دارای سفارش است.'
    elif tool=='campaign_comparison':
        x=o.assign(group=np.where(o.campaign_id.fillna(0).gt(0),'دارای کد کمپین','بدون کد کمپین'));g=x.groupby('group').agg(orders=('profit','size'),net_revenue=('net_revenue','sum'),profit=('profit','sum'));g['margin_percent']=g.profit/g.net_revenue.where(g.net_revenue>0)*100;g['average_order_value']=g.net_revenue/g.orders;rows=g.reset_index().to_dict('records');note+=' تعریف کمپین: کد مثبت؛ بدون تقویم شروع/پایان و گروه کنترل، افزایش درآمد ناشی از کمپین قابل اثبات نیست.'
    elif tool=='province_shipping':
        x=o.assign(gap=o.shipping_cost-o.shipping_paid);g=x.groupby('province_id').agg(orders=('profit','size'),shipping_cost=('shipping_cost','sum'),shipping_paid=('shipping_paid','sum'),mean_shipping_cost=('shipping_cost','mean'),net_shipping_gap=('gap','sum'));rows=g.sort_values('mean_shipping_cost',ascending=False).head(q.limit).reset_index().to_dict('records')
    elif tool=='brand_yearly':
        dates=f.order_datetime.dt.normalize();mapping={d:(jdatetime.date.fromgregorian(date=d.date()).year if q.comparison_calendar=='jalali' else d.year) for d in dates.unique()};x=f.assign(year=dates.map(mapping));x=x.loc[x.year.isin(step['years'])];g=grouped(x,['brand_id','year']).reset_index();pivot=g.pivot(index='brand_id',columns='year',values='margin_percent');years=step['years']
        if all(y in pivot.columns for y in years):
            changes=(pivot[years[1]]-pivot[years[0]]).to_dict();g['margin_change_pp']=g.brand_id.map(changes)
            for field in ('profit','net_revenue'):
                z=g.pivot(index='brand_id',columns='year',values=field);g[field+'_change']=g.brand_id.map((z[years[1]]-z[years[0]]).to_dict())
        rows=g.to_dict('records')
        if set(x.year)!=set(step['years']):raise ValueError('برای هر دو سال داده موجود نیست.')
        note+=' سال‌های گزارش: '+str(step['years'])+'؛ تغییر حاشیه بر حسب واحد درصد است.'
    elif tool in ('margin_decline','unit_profit_bridge'):
        fs=[]
        for month in (q.before_month,q.after_month):
            p=pd.Period(month,freq='M');aa=str(p.start_time.date());bb=str(p.end_time.date())
            if aa<str(base.order_datetime.min().date()) or bb>str(base.order_datetime.max().date()):raise ValueError('هر دو ماه باید کامل در فایل باشند.')
            fs.append(f.loc[f.order_datetime.ge(p.start_time)&f.order_datetime.lt((p+1).start_time)])
        if tool=='margin_decline':
            g1=grouped(fs[0],'category_id');g2=grouped(fs[1],'category_id');g=g1[['margin_percent']].join(g2[['margin_percent']],lsuffix='_before',rsuffix='_after',how='outer');g['change_pp']=g.margin_percent_after-g.margin_percent_before;rows=g.sort_values('change_pp').reset_index().to_dict('records')
        else:
            x,y=[grouped(z,'product_id') for z in fs];common=x.index.intersection(y.index);valid=common[(x.loc[common].quantity>0)&(y.loc[common].quantity>0)];volume=unit=0.
            for k in valid:
                qa,qb=float(x.loc[k,'quantity']),float(y.loc[k,'quantity']);pa,pb=float(x.loc[k,'profit']),float(y.loc[k,'profit']);volume+=(qb-qa)*(pa/qa);unit+=qb*(pb/qb-pa/qa)
            other=float(y.loc[~y.index.isin(valid)].profit.sum()-x.loc[~x.index.isin(valid)].profit.sum());change=int(y.profit.sum()-x.profit.sum())
            if not math.isclose(volume+unit+other,change,abs_tol=.01):raise ValueError('پل سود تطبیق ندارد.')
            summary={'profit_change':change,'quantity_effect':volume,'unit_profit_effect':unit,'entry_exit_or_zero_quantity_effect':other,'reconciliation_residual':change-volume-unit-other}
            note+=' روش ترتیبی: Δتعداد×سود واحد قبل + تعداد بعد×Δسود واحد؛ سود واحد شامل ترکیب و هزینه تسهیم‌شده است، علت تجاری مستقل نیست.'
    elif tool.startswith('scenario_') or tool=='target_price_cost':
        p=float(step['percent'] or 0)/100;current=int(f.profit.sum());net=int(f.net_revenue.sum());delta=0.
        if tool=='scenario_shipping':delta=float(o.shipping_cost.sum())*p
        elif tool=='scenario_cost':delta=float((f.cogs-f.recovered_cost).sum())*p;note+=' بهای کالای فروخته‌شده و بهای بازیافتی هر دو متناسب کاهش می‌یابند؛ تغییر تاریخی قیمت خرید اثبات نشده.'
        elif tool in ('scenario_discount','scenario_discount_relative'):
            increase=(f.unit_list_price-f.unit_sale_price)*p if tool=='scenario_discount_relative' else f.unit_list_price*p
            newprice=np.minimum(f.unit_list_price,f.unit_sale_price+increase);delta=float(((newprice-f.unit_sale_price)*(f.quantity-f.returned_quantity)).sum());note+=(' کاهش نسبی نرخ تخفیف؛ ' if tool=='scenario_discount_relative' else ' کاهش تخفیف به میزان واحد درصد؛ ')+'سقف قیمت لیست، نرخ مرجوعی و هزینه‌ها ثابت.'
        elif tool=='scenario_volume':
            g=grouped(f,'product_id');ids=g.index[g.margin_percent.ge(15)&g.profit.gt(0)];delta=float(f.loc[f.product_id.isin(ids)].profit.sum())*p;note+=' تمام اجزای سود اقلام منتخب به همان نسبت مقیاس می‌شوند؛ هزینه‌های ثابت/ظرفیت/تقاضا مدل نشده‌اند.'
        else:
            if net<=0:raise ValueError('فروش خالص مثبت لازم است.')
            t=float(step['target_margin'])/100;costgap=max(0.,net*t-current);newnet=(net-current)/(1-t);summary={'net_revenue':net,'current_profit':current,'target_margin_percent':t*100,'required_cost_reduction_at_fixed_sales':costgap,'required_net_sales_at_fixed_net_cost':max(float(net),newnet),'required_sales_increase_percent':max(0.,(newnet/net-1)*100)};note+=' سناریوها جایگزین یکدیگرند، جمع نمی‌شوند. تبدیل به قیمت واحد به فرض مرجوعی و کشش تقاضا نیاز دارد.'
        if tool!='target_price_cost':summary={'current_profit':current,'profit_change':delta,'scenario_profit':current+delta};note+=' سناریوی مکانیکی با فرض ثابت‌ماندن سایر عوامل؛ پیش‌بینی یا تضمین نتیجه نیست.'
    elif tool=='price_review':
        g=grouped(f,'product_id');g=g.loc[g.net_revenue.gt(0)&g.margin_percent.lt(15)].copy();g['gap_to_15_percent']=g.net_revenue*.15-g.profit;rows=g.sort_values('gap_to_15_percent',ascending=False).head(q.limit).reset_index().to_dict('records');note+=' اولویت بررسی بر پایه شکاف تا هدف فرضی۱۵٪؛ کشش تقاضا یا قیمت بهینه در داده نیست.'
    elif tool in ('data_audit','filter_consistency'):
        expected=f.revenue-f.cogs-f.operating_cost-f.refund+f.recovered_cost+f.shipping_charge
        summary={'line_count':len(f),'line_profit_sum':int(f.profit.sum()),'order_profit_sum':int(f.groupby('order_id').profit.sum().sum()),'product_profit_sum':int(f.groupby('product_id').profit.sum().sum()),'line_net_revenue_sum':int(f.net_revenue.sum()),'order_net_revenue_sum':int(f.groupby('order_id').net_revenue.sum().sum()),'profit_formula_mismatches':int(expected.ne(f.profit).sum())}
        if tool=='data_audit':
            summary.update(duplicate_composite_keys=int(f.duplicated(['order_id','line_number']).sum()),invalid_quantity_rows=int((f.quantity.le(0)|f.returned_quantity.lt(0)|f.returned_quantity.gt(f.quantity)).sum()),invalid_price_cost_rows=int((f.unit_cost.lt(0)|f.unit_list_price.lt(0)|f.unit_sale_price.lt(0)|f.unit_sale_price.gt(f.unit_list_price)).sum()),missing_required_rows=int(f[['order_id','line_number','order_datetime','quantity',*COMPONENTS]].isna().any(axis=1).sum()),unmatched_product_rows=int(f.brand_id.isna().sum()),unmatched_category_rows=int(f.category_id.isna().sum()))
            if 'restocked_quantity' in f:
                summary['invalid_restock_rows']=int((f.restocked_quantity.lt(0)|f.restocked_quantity.gt(f.returned_quantity)).sum())
            if 'discount_rate' in f:summary['invalid_discount_rows']=int((f.discount_rate.lt(0)|f.discount_rate.gt(1)).sum())
            summary['revenue_quantity_mismatches']=int(f.revenue.ne(f.unit_sale_price*f.quantity).sum())
            summary['cogs_quantity_mismatches']=int(f.cogs.ne(f.unit_cost*f.quantity).sum())
            note+=' تکرار order_id طبیعی است؛ کلید ردیف (order_id,line_number) است. مفقودی return_datetime برای قلم بدون مرجوعی خطا نیست. این ممیزی جای تأیید مالی روش تسهیم، بهای بازیافتی، تاریخ مرجوعی، تورم و مالیات را نمی‌گیرد.'
        note+=' برابری جمع‌ها در همین دامنه بررسی می‌شود؛ اعداد بازه‌های متفاوت الزاماً برابر نیستند.'
    else:raise ValueError('ابزار توسعه‌یافته شناخته‌شده نیست.')
    return clean(rows),clean([summary])[0],note

LABELS={'net_revenue':'فروش خالص','profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','product_id':'کد کالا','supplier_id':'کد تأمین‌کننده','brand_id':'کد برند','province_id':'کد استان','customer_id':'کد مشتری','orders':'تعداد سفارش','repeat_percent':'درصد مشتری تکراری','active_customers':'مشتری فعال','repeat_customers':'مشتری با خرید مجدد','average_order_value':'میانگین ارزش سفارش','quantity':'تعداد واحد','loss_orders':'تعداد سفارش زیان‌ده','key':'کد یا ماه','total_loss':'مجموع مبلغ زیان','profit_change':'تغییر سود','scenario_profit':'سود سناریو','current_profit':'سود فعلی','season':'فصل','complete_season':'فصل کامل','stage':'مرحله خرید','basket':'نوع سبد','mean_interval_days':'میانگین فاصله خرید به روز','mean_customer_interval_days':'میانگین فاصله در سطح مشتری به روز'}

LABELS.update({'product_a_profit':'سود کالای اول','product_b_profit':'سود کالای دوم','product_a_margin_percent':'حاشیه کالای اول درصد','product_b_margin_percent':'حاشیه کالای دوم درصد','net_revenue_change':'تغییر فروش خالص','invalid_restock_rows':'تعداد سطر بازگشت به انبار نامعتبر','invalid_discount_rows':'تعداد سطر نرخ تخفیف نامعتبر','revenue_quantity_mismatches':'مغایرت فروش با تعداد×قیمت فروش','cogs_quantity_mismatches':'مغایرت بها با تعداد×بهای واحد','duplicate_customer_keys':'تعداد کلید مشتری تکراری','unmatched_customer_rows':'تعداد سطر بدون نگاشت مشتری','column':'ستون','missing_rows':'تعداد مقدار مفقود'})
LABELS.update(dict(zip(
 'customers profit_per_order interval_count low_margin_products products low_margin_percent share_percent all_products positive_profit_products positive_profit_sum loss_products_sum products_for_80_percent percent_of_all_products spearman_sales_profit overlap_top10 positive_order_profit negative_order_loss net_profit loss_to_positive_profit_percent average_sold_units average_distinct_products product_a product_b support_percent lift containing_orders_profit observed_days sales_per_observed_day weekday day group shipping_cost shipping_paid mean_shipping_cost net_shipping_gap year margin_change_pp category_id margin_percent_before margin_percent_after change_pp quantity_effect unit_profit_effect entry_exit_or_zero_quantity_effect reconciliation_residual target_margin_percent required_cost_reduction_at_fixed_sales required_net_sales_at_fixed_net_cost required_sales_increase_percent gap_to_15_percent line_count line_profit_sum order_profit_sum product_profit_sum line_net_revenue_sum order_net_revenue_sum profit_formula_mismatches duplicate_composite_keys invalid_quantity_rows invalid_price_cost_rows missing_required_rows unmatched_product_rows unmatched_category_rows'.split(),
 ['تعداد مشتری','سود هر سفارش','تعداد فاصله خرید','تعداد کالای کم‌حاشیه','تعداد کالا','درصد کالای کم‌حاشیه','سهم از سود درصد','کل کالاها','کالاهای دارای سود مثبت','مجموع سود مثبت کالاها','جمع سود منفی کالاها','تعداد کالا برای۸۰٪ سود مثبت','درصد از کل کالاها','همبستگی رتبه فروش و سود','تعداد مشترک دو فهرست ده‌تایی','جمع سود سفارش‌های مثبت','مبلغ زیان سفارش‌های منفی','سود مشارکتی خالص','نسبت زیان به سود مثبت درصد','میانگین تعداد واحد سفارش','میانگین کد کالای متمایز سفارش','کالای اول','کالای دوم','پشتیبانی درصد','لیفت هم‌خریدی','سود کل سفارش‌های حاوی جفت','روزهای دارای سفارش','فروش به ازای روز دارای سفارش','کد روز هفته','روز هفته','گروه','هزینه ارسال','ارسال دریافتی','میانگین هزینه ارسال','کسری خالص ارسال','سال','تغییر حاشیه واحد درصد','کد دسته','حاشیه قبل درصد','حاشیه بعد درصد','تغییر واحد درصد','اثر تعداد','اثر سود واحد','اثر ورود و خروج یا تعداد صفر','باقیمانده تطبیق','حاشیه هدف درصد','کاهش هزینه لازم با فروش ثابت','فروش خالص لازم با هزینه ثابت','درصد افزایش فروش لازم','شکاف تا حاشیه۱۵٪','تعداد سطر','جمع سود سطر','جمع سود سفارش','جمع سود کالا','جمع فروش خالص سطر','جمع فروش خالص سفارش','تعداد مغایرت فرمول سود','تعداد کلید مرکب تکراری','تعداد سطر با تعداد نامعتبر','تعداد سطر قیمت یا بها نامعتبر','تعداد سطر با مقدار ضروری مفقود','تعداد سطر بدون نگاشت کالا','تعداد سطر بدون نگاشت دسته'])))

def run_extended(assistant,tool,q,step,question):
    validate_extended(tool,q,step)
    if tool=='scenario_discount' and 'واحد درصد' not in question.replace('\u200c',' '):
        from financial_assistant import clarify
        return clarify(question,'منظور کاهش نسبی نرخ تخفیف است یا کاهش به میزان واحد درصد؟ این ابزار کاهش به میزان واحد درصد را محاسبه می‌کند؛ کد کالا و تعبیر موردنظر را مشخص کنید.')
    base=load_lines(signature(assistant.finance));f,a,b=scope_frame(base,q,assistant.finance.manifest)
    if tool=='data_audit':f=base
    rows,summary,note=calculate(tool,base,f,q,step,a,b)
    if tool=='data_audit':
        customer_path=next(Path(x['path']) for x in assistant.finance.manifest['sources'] if x['file']=='customers.csv')
        customers=pd.read_csv(customer_path,usecols=['customer_id'])
        summary['duplicate_customer_keys']=int(customers.customer_id.duplicated().sum())
        summary['unmatched_customer_rows']=int((~base.customer_id.isin(customers.customer_id)).sum())
        rows=[{'column':col,'missing_rows':int(base[col].isna().sum())} for col in base.columns if base[col].isna().any()]
        if not rows:rows=[{'column':'تمام ستون‌های بررسی‌شده','missing_rows':0}]
    def display(v):
        if v is None:return 'تعریف‌نشده'
        if isinstance(v,bool):return 'بله' if v else 'خیر'
        if isinstance(v,(int,float)):return f'{v:,.2f}' if isinstance(v,float) else f'{v:,}'
        return str(v)
    facts=[{LABELS.get(k,k):v for k,v in r.items()} for r in rows]
    if summary:facts=[{'شاخص':LABELS.get(k,k),'مقدار':v} for k,v in summary.items()]+facts
    answer='\n\n'.join('**'+str(LABELS.get(k,k))+'**: '+display(v) for k,v in summary.items())
    if rows:
        headers=list(rows[0]);table=' | '.join(LABELS.get(k,k) for k in headers);table='| '+table+' |\n| '+' | '.join('---' for _ in headers)+' |\n'
        table+='\n'.join('| '+' | '.join(display(r.get(k)) for k in headers)+' |' for r in rows)
        answer+=('\n\n' if answer else '')+table
    if tool=='seasonal' and q.operation=='rank' and rows:
        first=rows[0];answer='در میان فصل‌های کامل این بازه، **'+first['season']+'** در رتبهٔ اول '+LABELS.get(q.metric,q.metric)+' است: **'+display(first[q.metric])+'**'+(' واحد' if q.metric in ('profit','net_revenue') else '')+'.\n\n'+answer
    if not rows and not summary:answer='هیچ موردی با شروط این ابزار در دامنهٔ انتخابی یافت نشد.'
    if q.comparison_calendar=='jalali':
        from calendar_utils import to_jalali
        display_a,display_b=[to_jalali(pd.Timestamp(d).date()) for d in (a,b)]
    else:display_a,display_b=a,b
    answer+='\n\n'+note+'\n\nدامنهٔ تاریخ سفارش: '+display_a+' تا '+display_b+(' شمسی.' if q.comparison_calendar=='jalali' else ' میلادی.')
    ev=assistant.finance._advanced_envelope(tool,{'request':q.as_dict(),'percent':step['percent'],'target_margin':step['target_margin'],'years':step['years']},{'rows':rows,'summary':summary,'method_note':note})
    ev['provenance']['aggregation']='extended_analytics_v1: '+tool
    if tool=='data_audit':
        from advanced_tools import current_hash
        p=customer_path;ev['provenance']['analysis_source_hashes']['customers.csv']=current_hash(str(p),p.stat().st_mtime_ns,p.stat().st_size)
    return {'status':'answered','question':question,'answer':answer,'request_plan':q.as_dict(),'verified_facts':facts,'evidence':[ev],'evidence_run_ids':[ev['run_id']],'interpreter':'extended_tools','provider':'Python','response_mode':'local_calculation'}
