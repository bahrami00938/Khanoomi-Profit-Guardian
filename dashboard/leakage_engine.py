"""Deterministic leakage report. Existing line contribution profit is authoritative.

No payment reconciliation or causal inference. Opportunity is one fixed-revenue
cost-reduction scenario and is never added to losses or other pressures.
"""
from functools import lru_cache
from pathlib import Path
import math
import pandas as pd
import pyarrow.parquet as pq
import jdatetime
from advanced_tools import COMPONENTS,category_map
from revenue_leakage import inspect_lines,RULE_NAMES

ORDER_COSTS=['order_shipping_cost','order_payment_fee','order_marketing_cost']
SUMS=[*COMPONENTS,'net_revenue','quantity','returned_quantity','restocked_quantity','returned_cogs','list_amount','discount_amount']

def jalali_month(values):
    days=pd.to_datetime(values).dt.strftime('%Y-%m-%d')
    mapping={d:jdatetime.date.fromgregorian(date=pd.Timestamp(d).date()).strftime('%Y/%m') for d in days.unique()}
    return days.map(mapping)

def comparison_bounds(start,end,mode):
    from datetime import timedelta
    def shift(value):
        d=jdatetime.date.fromgregorian(date=pd.Timestamp(value).date())
        n=d.year*12+d.month-1-(12 if mode=='year' else 1)
        y,m=n//12,n%12+1
        ny,nm=(y+1,1) if m==12 else (y,m+1)
        last=jdatetime.date.fromgregorian(date=jdatetime.date(ny,nm,1).togregorian()-timedelta(days=1)).day
        return jdatetime.date(y,m,min(d.day,last)).togregorian().isoformat()
    if mode not in ('month','year'):raise ValueError('دورهٔ مقایسه نامعتبر است.')
    return shift(start),shift(end)

def allocate_components(row):
    """Split selected line operating cost, preserving its exact integer total.

    Order component ratios define the split; largest remainders preserve the
    selected operating total. Partial-scope shipping is an attributed cost,
    never the whole order's cost. This does not change contribution profit.
    """
    total=int(row.operating_cost)
    costs=[int(getattr(row,c)) for c in ORDER_COSTS]
    denominator=sum(costs)
    if denominator==0:
        if total:raise ValueError('هزینهٔ تسهیم‌شده بدون هزینهٔ معتبر سفارش وجود دارد.')
        return [0,0,0]
    parts=[total*c//denominator for c in costs]
    ranked=sorted(range(3),key=lambda i:(-(total*costs[i]%denominator),i))
    for i in ranked[:total-sum(parts)]:parts[i]+=1
    return parts

def _sum_groups(chunks,keys):
    if not chunks:return pd.DataFrame(columns=[*keys,*SUMS])
    return pd.concat(chunks).groupby(keys,as_index=False,sort=True)[SUMS].sum()

@lru_cache(maxsize=3)
def scan_period(signature,start,end,categories=(),products=(),target=15):
    if target not in (10,15,20):raise ValueError('هدف حاشیهٔ سود باید ۱۰، ۱۵ یا ۲۰ درصد باشد.')
    first,stop=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    if first>=stop:raise ValueError('بازهٔ تاریخ نامعتبر است.')
    paths={name:Path(path) for name,path,stamp,size in signature}
    p,t=paths['products.csv'],paths['category_tree.csv']
    mapping=category_map(str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns)
    cols=['order_id','line_number','product_id','order_datetime','quantity','returned_quantity','restocked_quantity','unit_cost','unit_list_price','unit_sale_price','discount_rate',*COMPONENTS.values(),*ORDER_COSTS,'order_shipping_charge']
    order_chunks=[];product_chunks=[];monthly_chunks=[];metadata=[];key_chunks=[];examples=[]
    checks={k:0 for k in RULE_NAMES};line_count=0
    for batch in pq.ParquetFile(paths['sales.parquet']).iter_batches(batch_size=150000,columns=cols):
        raw=batch.to_pandas();dates=pd.to_datetime(raw.order_datetime)
        raw=raw.loc[dates.ge(first)&dates.lt(stop)].copy()
        if raw.empty:continue
        # Metadata is collected before product/category filtering; full order
        # amounts can then be checked once rather than summed on each line.
        metadata.append(raw[['order_id',*ORDER_COSTS,'order_shipping_charge']].drop_duplicates())
        raw['category']=raw.product_id.map(mapping)
        if raw.category.isna().any():raise ValueError('دستهٔ برخی کالاها قابل شناسایی نیست.')
        if categories:raw=raw.loc[raw.category.isin(categories)]
        if products:raw=raw.loc[raw.product_id.isin(products)]
        if raw.empty:continue
        f,masks=inspect_lines(raw);line_count+=len(f)
        f['returned_cogs']=f.returned_quantity*f.unit_cost
        key_chunks.append(f[['order_id','line_number','product_id']])
        for code,mask in masks.items():
            checks[code]+=int(mask.sum())
            if mask.any() and len(examples)<100:
                sample=f.loc[mask,['order_id','line_number','product_id']].head(5).copy()
                sample['reason']=RULE_NAMES[code];examples.extend(sample.to_dict('records'))
        f['month']=jalali_month(f.order_datetime)
        order_chunks.append(f.groupby('order_id',as_index=False)[SUMS].sum())
        product_chunks.append(f.groupby(['product_id','category'],as_index=False)[SUMS].sum())
        monthly_chunks.append(f.groupby('month',as_index=False)[SUMS].sum())
    orders=_sum_groups(order_chunks,['order_id'])
    product=_sum_groups(product_chunks,['product_id','category'])
    monthly=_sum_groups(monthly_chunks,['month'])
    totals={k:int(orders[k].sum()) for k in SUMS}
    if not line_count:
        return dict(empty=True,orders=orders,products=product,monthly=monthly,totals=totals,checks=checks,examples=[],line_count=0,partial=bool(categories or products))
    keys=pd.concat(key_chunks,ignore_index=True)
    duplicate=keys.duplicated(['order_id','line_number'])
    checks['duplicate_extra_lines']=int(duplicate.sum())
    if duplicate.any():
        extra=keys.loc[duplicate].head(10).copy();extra['reason']='کلید تکراری سفارش و ردیف'
        examples.extend(extra.to_dict('records'))
    meta=pd.concat(metadata).drop_duplicates()
    if meta.order_id.duplicated().any():raise ValueError('هزینه‌های سطح سفارش بین ردیف‌های آن سازگار نیستند.')
    if meta[ORDER_COSTS+['order_shipping_charge']].isna().any().any() or meta[ORDER_COSTS+['order_shipping_charge']].lt(0).any().any():
        raise ValueError('هزینه یا دریافتی ارسال سفارش نامعتبر است.')
    orders=orders.merge(meta,on='order_id',validate='one_to_one')
    partial=bool(categories or products)
    if partial:
        allocated=pd.DataFrame([allocate_components(row) for row in orders.itertuples()],columns=['shipping_cost','payment_fee','marketing_cost'],index=orders.index)
        orders=pd.concat([orders,allocated],axis=1)
    else:
        for raw,name in zip(ORDER_COSTS,['shipping_cost','payment_fee','marketing_cost']):orders[name]=orders[raw]
        if not orders.operating_cost.eq(orders[ORDER_COSTS].sum(axis=1)).all():raise ValueError('تسهیم هزینهٔ عملیاتی با جمع هزینهٔ سفارش تطبیق ندارد.')
        if not orders.shipping_charge.eq(orders.order_shipping_charge).all():raise ValueError('تسهیم ارسال دریافتی با مبلغ سفارش تطبیق ندارد.')
    orders['shipping_gap']=orders.shipping_cost-orders.shipping_charge
    orders['return_pressure']=orders.refund-orders.recovered_cost
    orders['loss_amount']=-orders.profit.clip(upper=0)
    for frame in (orders,product,monthly):
        frame['margin_percent']=frame.profit/frame.net_revenue.where(frame.net_revenue.gt(0))*100
    product['discount_percent']=product.discount_amount/product.list_amount.where(product.list_amount.gt(0))*100
    product['return_rate']=product.returned_quantity/product.quantity.where(product.quantity.gt(0))*100
    # Minimum integer profit needed for target at fixed net revenue, through
    # lower costs. No price elasticity or changed refund assumption is invented.
    product['target_gap']=((product.net_revenue*target+99)//100-product.profit).clip(lower=0).where(product.net_revenue.gt(0),0).astype('int64')
    product['high_discount_low_margin']=product.discount_percent.ge(30)&(product.margin_percent.lt(target)|product.profit.lt(0))
    product['below_target']=product.net_revenue.gt(0)&product.margin_percent.lt(target)
    cutoff=product.net_revenue.quantile(.75)
    product['high_sales_low_margin']=product.net_revenue.ge(cutoff)&product.net_revenue.gt(0)&product.below_target
    totals.update(orders=len(orders),loss_orders=int(orders.profit.lt(0).sum()),loss_amount=int(orders.loss_amount.sum()),
        shipping_cost=int(orders.shipping_cost.sum()),shipping_paid=int(orders.shipping_charge.sum()),
        shipping_gap=int(orders.shipping_gap.sum()),return_pressure=int(orders.return_pressure.sum()),
        target_opportunity=int(product.target_gap.sum()),margin_percent=totals['profit']/totals['net_revenue']*100 if totals['net_revenue']>0 else None)
    totals['average_loss']=totals['loss_amount']/totals['loss_orders'] if totals['loss_orders'] else 0
    totals['revenue_residual']=totals['list_amount']-totals['discount_amount']-totals['revenue']
    totals['profit_residual']=totals['revenue']-totals['cogs']-totals['operating_cost']-totals['refund']+totals['recovered_cost']+totals['shipping_charge']-totals['profit']
    return dict(empty=False,orders=orders,products=product,monthly=monthly,totals=totals,checks=checks,examples=examples[:100],line_count=line_count,partial=partial,
        filters=dict(start=start,end=end,categories=list(categories),products=list(products),target=target),calculator_version='leakage_workbench_v1')

def profit_bridge(current,previous=None):
    components=[('ارزش لیست','list_amount',1),('تخفیف','discount_amount',-1),('بهای کالا','cogs',-1),('هزینه‌های عملیاتی','operating_cost',-1),('بازپرداخت','refund',-1),('بهای بازیافتی مرجوعی','recovered_cost',1),('ارسال دریافتی','shipping_charge',1)]
    rows=[dict(factor=label,effect=sign*(int(current[k])-int(previous[k]) if previous is not None else int(current[k]))) for label,k,sign in components]
    actual=int(current['profit'])-(int(previous['profit']) if previous is not None else 0)
    if sum(r['effect'] for r in rows)!=actual:raise ValueError('جمع اثر عوامل با سود تطبیق ندارد.')
    return pd.DataFrame(rows)

def recommendations(report,previous=None):
    t=report['totals'];p=report['products'];o=report['orders'];items=[]
    if t['loss_orders']:
        worst=o.nsmallest(1,'profit').iloc[0]
        items.append(dict(title='بررسی سفارش‌های زیان‌ده',evidence=f"{t['loss_orders']} سفارش، {t['loss_amount']:,} واحد زیان؛ سفارش {int(worst.order_id)} با {int(-worst.profit):,} واحد زیان در اولویت است.",action='اجزای بهای کالا، تخفیف، هزینه و مرجوعی سفارش را کنترل کنید.',assumption='زیان ثبت‌شده است؛ مبلغ قابل‌بازیابی تضمینی نیست.'))
    flagged=p.loc[p.high_discount_low_margin].sort_values('target_gap',ascending=False)
    if not flagged.empty:
        ids='، '.join(str(int(x)) for x in flagged.product_id.head(5))
        items.append(dict(title='بازبینی سیاست تخفیف',evidence=f'{len(flagged)} کالا با تخفیف وزنی حداقل ۳۰٪ و حاشیهٔ زیر هدف؛ از جمله {ids}.',action='قیمت مؤثر، بهای تأمین و قواعد تخفیف این کالاها را بازبینی کنید.',assumption='هم‌زمانی تخفیف و کم‌سودی، رابطهٔ علّی را اثبات نمی‌کند.'))
    if t['shipping_gap']>0:
        items.append(dict(title='بررسی پوشش ارسال',evidence=f"کسری خالص ارسال {t['shipping_gap']:,} واحد است.",action='سفارش‌های با بیشترین کسری و سیاست ارسال رایگان را بررسی کنید.',assumption='قبلاً در سود منظور شده؛ حذف کامل آن یا ثابت‌ماندن تقاضا تضمین نمی‌شود.'))
    if t['returned_quantity']:
        items.append(dict(title='بررسی کالاهای پرمرجوعی',evidence=f"{t['returned_quantity']} واحد مرجوعی، با فشار خالص {t['return_pressure']:,} واحد.",action='نرخ مرجوعی همراه با تعداد فروش و بهای بازیافتی بررسی شود.',assumption='علت مرجوعی و هزینهٔ مستقل حمل برگشت در داده موجود نیست.'))
    low=p.loc[p.target_gap.gt(0)].sort_values('target_gap',ascending=False)
    if not low.empty:
        ids='، '.join(str(int(x)) for x in low.product_id.head(5))
        items.append(dict(title='سناریوی رسیدن به حاشیهٔ هدف',evidence=f"شکاف تا هدف {report['filters']['target']}٪، برابر {t['target_opportunity']:,} واحد است؛ کالاهای اولویت‌دار: {ids}.",action='امکان کاهش هزینهٔ تأمین یا بازبینی قیمت را بررسی کنید؛ برای تغییر قیمت تحلیل تقاضا لازم است.',assumption='عدد سناریو فقط با فروش خالص، تعداد و مرجوعی ثابت و کاهش هزینه محاسبه شده؛ با زیان، تخفیف و کسری ارسال جمع نمی‌شود.'))
    if previous is not None:
        bridge=profit_bridge(t,previous['totals']);negative=bridge.loc[bridge.effect.lt(0)].sort_values('effect')
        if not negative.empty:
            row=negative.iloc[0]
            items.insert(0,dict(title='عامل اصلی کاهنده در مقایسه',evidence=f"بیشترین اثر کاهنده از {row.factor} با {int(row.effect):,} واحد است.",action='اسناد و ترکیب کالاهای مرتبط با این عامل را بررسی کنید.',assumption='این تجزیهٔ حسابداری است؛ کنترل تورم، فصل و اثر مستقل تقاضا انجام نشده است.'))
    return items
