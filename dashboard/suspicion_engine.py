"""Explainable alerts. Abnormality is a screening rule, never proof of fraud.

Invalid financial rows are flagged and their affected entity aggregates are not
used for definitive economic alerts. Missing evidence is reported separately.
"""
import hashlib,json,math
from functools import lru_cache
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from advanced_tools import COMPONENTS,category_map
from leakage_engine import ORDER_COSTS,allocate_components

GROUPS=['تخفیف غیرعادی','حاشیه سود پایین یا منفی','هزینه ارسال غیرعادی','مرجوعی بالا','افزایش غیرعادی بهای کالا','مغایرت اطلاعات مالی','تغییر غیرعادی قیمت فروش']
DEFAULTS=dict(discount=20.,margin=15.,shipping=20.,returns=10.,cost_change=20.,price_change=20.,min_units=20,high_loss=1000000.)
NUMBERS=['quantity','returned_quantity','restocked_quantity','unit_cost','unit_list_price','unit_sale_price','discount_rate',*COMPONENTS.values(),*ORDER_COSTS,'order_shipping_charge']
SUMS=[*COMPONENTS,'quantity','returned_quantity','restocked_quantity','net_revenue','list_amount','discount_amount','high_discount_lines']
ALERT_COLUMNS=['alert_id','evidence_hash','entity_type','entity_id','product_id','order_id','line_number','product_name','rule','group','metric','value','threshold','priority','reason','suggestion','evidence']

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()

def finite(x):
    if x is None or pd.isna(x):return None
    if isinstance(x,(int,float,np.number)) and not math.isfinite(x):return None
    return x.item() if hasattr(x,'item') else x

def financial_snapshot(row):
    return {k:finite(row[k]) for k in [*COMPONENTS,'quantity','returned_quantity','net_revenue','list_amount','discount_amount','shipping_cost','shipping_ratio','margin','unit_cost_mean','unit_sale_mean'] if k in row}

def validate_config(config):
    c={**DEFAULTS,**config}
    if set(c)!=set(DEFAULTS):raise ValueError('قاعدهٔ ناشناخته در تنظیمات هشدار.')
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in c.values()):raise ValueError('آستانه‌ها باید عدد متناهی باشند.')
    if any(not 0<=c[k]<=100 for k in ['discount','margin','returns']):raise ValueError('درصد تخفیف، سود و مرجوعی باید بین صفر و صد باشد.')
    if any(c[k]<0 for k in ['shipping','cost_change','price_change','high_loss']) or c['min_units']<1 or int(c['min_units'])!=c['min_units']:raise ValueError('آستانه یا حداقل نمونه نامعتبر است.')
    return c

def _group(chunks,keys):
    if not chunks:return pd.DataFrame(columns=[*keys,*SUMS,'max_discount'])
    f=pd.concat(chunks)
    return f.groupby(keys,as_index=False).agg({**{k:'sum' for k in SUMS},'max_discount':'max'})

def _read_period(signature,start,end,categories,products,order_id,config):
    paths={n:Path(p) for n,p,stamp,size in signature};p,t=paths['products.csv'],paths['category_tree.csv']
    mapping=category_map(str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns)
    columns=['order_id','line_number','product_id','order_datetime',*NUMBERS]
    orders=[];products_chunks=[];metadata=[];keys=[];problems=[];bad_orders=set();bad_products=set();discount_samples={};offset=0;selected_count=0
    first,stop=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    for batch in pq.ParquetFile(paths['sales.parquet']).iter_batches(batch_size=150000,columns=columns):
        raw=batch.to_pandas();raw['_source_row']=np.arange(offset,offset+len(raw));offset+=len(raw)
        dates=pd.to_datetime(raw.order_datetime,errors='coerce')
        raw=raw.loc[dates.ge(first)&dates.lt(stop)].copy()
        if order_id is not None:raw=raw.loc[raw.order_id.eq(order_id)]
        if raw.empty:continue
        raw['category']=raw.product_id.map(mapping)
        meta=raw[['order_id',*ORDER_COSTS,'order_shipping_charge']].drop_duplicates()
        if categories:raw=raw.loc[raw.category.isin(categories)]
        if products:raw=raw.loc[raw.product_id.isin(products)]
        if raw.empty:continue
        metadata.append(meta.loc[meta.order_id.isin(raw.order_id)])
        selected_count+=len(raw);keys.append(raw[['order_id','line_number','product_id']])
        nums=raw[NUMBERS].apply(pd.to_numeric,errors='coerce')
        known=pd.Series(np.isfinite(nums.to_numpy(dtype=float)).all(axis=1),index=raw.index)
        integer_columns=[x for x in NUMBERS if x!='discount_rate']
        integer=(nums[integer_columns].mod(1).eq(0)).all(axis=1)
        nonnegative=[x for x in NUMBERS if x not in ('line_contribution_profit',)]
        masks={
            'missing_or_invalid':~known|~integer|nums[nonnegative].lt(0).any(axis=1),
            'invalid_key':raw[['order_id','line_number','product_id']].isna().any(axis=1)|raw[['order_id','line_number','product_id']].le(0).any(axis=1)|raw[['order_id','line_number','product_id']].mod(1).ne(0).any(axis=1),
            'unmapped_category':raw.category.isna(),
            'quantity_invalid':known&(nums.quantity.le(0)|nums.returned_quantity.gt(nums.quantity)|nums.restocked_quantity.gt(nums.returned_quantity)),
            'discount_inconsistent':known&(~nums.discount_rate.between(0,1)|nums.unit_sale_price.gt(nums.unit_list_price)|(nums.unit_list_price*(1-nums.discount_rate)-nums.unit_sale_price).abs().gt(1.00000001)),
            'revenue_inconsistent':known&nums.line_revenue.ne(nums.quantity*nums.unit_sale_price),
            'cogs_inconsistent':known&nums.line_cogs.ne(nums.quantity*nums.unit_cost),
            'refund_above_revenue':known&nums.line_refund_amount.gt(nums.line_revenue),
            'recovered_cost_inconsistent':known&nums.line_recovered_cost.ne(nums.restocked_quantity*nums.unit_cost),
            'profit_inconsistent':known&nums.line_contribution_profit.ne(nums.line_revenue-nums.line_cogs-nums.line_operating_cost-nums.line_refund_amount+nums.line_recovered_cost+nums.line_shipping_charge),
        }
        labels={'missing_or_invalid':'مقدار مالی خالی، غیرمتناهی، منفی نامجاز یا غیرصحیح','invalid_key':'شناسهٔ نامعتبر','unmapped_category':'دستهٔ کالا نامشخص','quantity_invalid':'تعداد فروش یا مرجوعی نامعتبر','discount_inconsistent':'نرخ تخفیف با قیمت سازگار نیست','revenue_inconsistent':'فروش با تعداد × قیمت فروش برابر نیست','cogs_inconsistent':'بهای کالا با تعداد × بهای واحد برابر نیست','profit_inconsistent':'سود ثبت‌شده با فرمول اجزا برابر نیست','refund_above_revenue':'بازپرداخت بیش از فروش ثبت‌شده است؛ سند بازپرداخت بررسی شود','recovered_cost_inconsistent':'بهای بازیافتی با تعداد بازگشت به انبار × بهای واحد سازگار نیست'}
        bad=pd.Series(False,index=raw.index)
        for rule,mask in masks.items():
            bad|=mask
            for row in raw.loc[mask].to_dict('records'):
                oid,pid=finite(row['order_id']),finite(row['product_id'])
                if oid is not None:bad_orders.add(int(oid))
                if pid is not None:bad_products.add(int(pid))
                problems.append(dict(rule=rule,reason=labels[rule],order_id=oid,product_id=pid,line_number=finite(row['line_number']),source_row=int(row['_source_row']),values={k:finite(row[k]) for k in NUMBERS}))
        f=raw.loc[~bad].rename(columns={v:k for k,v in COMPONENTS.items()}).copy()
        if f.empty:continue
        f['net_revenue']=f.revenue-f.refund;f['list_amount']=f.unit_list_price*f.quantity;f['discount_amount']=f.list_amount-f.revenue
        f['high_discount_lines']=f.discount_rate.gt(config['discount']/100).astype('int64');f['max_discount']=f.discount_rate*100
        sample_rows=f.loc[f.high_discount_lines.gt(0),['product_id','order_id','line_number','discount_rate']]
        for pid,sample in sample_rows.groupby('product_id',sort=False):
            saved=discount_samples.setdefault(int(pid),[])
            if len(saved)<3:saved.extend(sample.head(3-len(saved)).to_dict('records'))
        agg={**{k:'sum' for k in SUMS},'max_discount':'max'}
        orders.append(f.groupby('order_id',as_index=False).agg(agg));products_chunks.append(f.groupby('product_id',as_index=False).agg(agg))
    keyframe=pd.concat(keys,ignore_index=True) if keys else pd.DataFrame(columns=['order_id','line_number','product_id'])
    duplicate=keyframe.duplicated(['order_id','line_number'],keep=False)
    bad_products.update(int(x) for x in keyframe.loc[duplicate,'product_id'].dropna().unique())
    for row in keyframe.loc[duplicate].drop_duplicates(['order_id','line_number']).itertuples():
        if pd.notna(row.order_id):bad_orders.add(int(row.order_id))
        if pd.notna(row.product_id):bad_products.add(int(row.product_id))
        problems.append(dict(rule='duplicate_line',reason='ترکیب سفارش و شماره ردیف تکراری است',order_id=finite(row.order_id),product_id=finite(row.product_id),line_number=finite(row.line_number),source_row=None,values={}))
    of,pf=_group(orders,['order_id']),_group(products_chunks,['product_id'])
    meta=pd.concat(metadata).drop_duplicates() if metadata else pd.DataFrame(columns=['order_id',*ORDER_COSTS,'order_shipping_charge'])
    inconsistent=meta.loc[meta.order_id.duplicated(keep=False),'order_id'].dropna().unique()
    for oid in inconsistent:
        bad_orders.add(int(oid))
        problems.append(dict(rule='order_metadata',reason='هزینه یا ارسال دریافتی سفارش بین ردیف‌ها ناسازگار است',order_id=int(oid),product_id=None,line_number=None,source_row=None,values={}))
    # Never present an aggregate contaminated by missing/invalid/duplicate rows
    # as a confirmed economic alert. Data-quality alerts remain available.
    excluded_orders=of.loc[of.order_id.isin(bad_orders),'order_id'].tolist()
    excluded_products=pf.loc[pf.product_id.isin(bad_products),'product_id'].tolist()
    of=of.loc[~of.order_id.isin(bad_orders)].merge(meta.drop_duplicates('order_id'),on='order_id',validate='one_to_one')
    pf=pf.loc[~pf.product_id.isin(bad_products)].copy()
    for df in (of,pf):
        df['margin']=df.profit/df.net_revenue.where(df.net_revenue.gt(0))*100
        df['unit_cost_mean']=df.cogs/df.quantity.where(df.quantity.gt(0))
        df['unit_sale_mean']=df.revenue/df.quantity.where(df.quantity.gt(0))
        df['return_rate']=df.returned_quantity/df.quantity.where(df.quantity.gt(0))*100
    partial=bool(categories or products)
    if not of.empty:
        if partial:
            allocated=[allocate_components(row) for row in of.itertuples()]
            of['shipping_cost']=[r[0] for r in allocated]
        else:of['shipping_cost']=of.order_shipping_cost
        of['shipping_ratio']=of.shipping_cost/of.net_revenue.where(of.net_revenue.gt(0))*100
        if not partial:
            mismatched=of.loc[of.operating_cost.ne(of[ORDER_COSTS].sum(axis=1))|of.shipping_charge.ne(of.order_shipping_charge)]
            for row in mismatched.itertuples():
                bad_orders.add(int(row.order_id));excluded_orders.append(int(row.order_id))
                problems.append(dict(rule='order_reconciliation',reason='جمع هزینه یا ارسال دریافتی ردیف‌ها با هزینهٔ سطح سفارش برابر نیست',order_id=int(row.order_id),product_id=None,line_number=None,source_row=None,values=financial_snapshot(of.loc[of.order_id.eq(row.order_id)].iloc[0])))
        # Independent prepared order totals are compared only for whole baskets.
        if not partial and 'orders.csv' in paths:
            prepared=pd.read_csv(paths['orders.csv'],usecols=['order_id','profit'])
            if prepared.order_id.duplicated().any():raise ValueError('کلید سفارش در جدول تجمیعی تکراری است.')
            joined=of[['order_id','profit']].merge(prepared,on='order_id',how='left',suffixes=('_lines','_order'),validate='one_to_one')
            for row in joined.loc[joined.profit_order.isna()|joined.profit_order.ne(joined.profit_lines)].itertuples():
                bad_orders.add(int(row.order_id));excluded_orders.append(int(row.order_id))
                problems.append(dict(rule='order_profit_reconciliation',reason='سود جدول سفارش با مجموع سود ردیف‌ها برابر نیست یا سفارش در جدول تجمیعی موجود نیست',order_id=int(row.order_id),product_id=None,line_number=None,source_row=None,values={'line_profit_sum':finite(row.profit_lines),'prepared_order_profit':finite(row.profit_order)}))
    else:of['shipping_cost']=pd.Series(dtype=float);of['shipping_ratio']=pd.Series(dtype=float)
    of=of.loc[~of.order_id.isin(bad_orders)].copy()
    return dict(orders=of,products=pf,problems=problems,selected_lines=selected_count,partial=partial,excluded_orders=excluded_orders,excluded_products=excluded_products,discount_samples=discount_samples)

@lru_cache(maxsize=2)
def detect(signature,start,end,categories=(),products=(),order_id=None,config_json='{}',coverage_start=None,coverage_end=None):
    from leakage_engine import comparison_bounds
    cfg=validate_config(json.loads(config_json));scope=dict(start=start,end=end,categories=list(categories),products=list(products),order_id=order_id)
    if pd.Timestamp(start)>pd.Timestamp(end):raise ValueError('بازهٔ تاریخ نامعتبر است.')
    if order_id is not None and (type(order_id) is not int or order_id<=0):raise ValueError('کد سفارش نامعتبر است.')
    current=_read_period(signature,start,end,categories,products,order_id,cfg)
    bs,be=comparison_bounds(start,end,'month')
    available=not (coverage_start and bs<coverage_start or coverage_end and be>coverage_end)
    # An order ID is not a longitudinal product identity. Prior products use the
    # same product/category filters, not an impossible repeat of the order ID.
    prior=_read_period(signature,bs,be,categories,products,None,cfg) if available else None
    previous=prior['products'].set_index('product_id') if prior is not None else pd.DataFrame()
    alerts=[];insufficient=[];base=digest([signature,scope])
    def add(entity,eid,rule,group,metric,value,threshold,priority,reason,suggestion,evidence,product_id=None,order=None,line=None):
        identity=digest([base,entity,str(eid),rule]);rev=digest([value,threshold,priority,evidence])
        alerts.append(dict(alert_id=identity,evidence_hash=rev,entity_type=entity,entity_id=str(eid),product_id=product_id,order_id=order,line_number=line,product_name=None,rule=rule,group=group,metric=metric,value=value,threshold=threshold,priority=priority,reason=reason,suggestion=suggestion,evidence=evidence))
    for problem in current['problems']:
        order,line,pid=problem['order_id'],problem['line_number'],problem['product_id']
        kind='سفارش' if problem['source_row'] is None and line is None and order is not None else 'ردیف فروش'
        eid=str(order) if kind=='سفارش' else f'{order}:{line}' if order is not None and line is not None else 'source:'+str(problem['source_row'])
        add(kind,eid,problem['rule'],GROUPS[5],'مغایرت اطلاعات',None,None,'بالا',problem['reason'],'سند و ردیف منبع را کنترل کنید؛ تا رفع مغایرت از تفسیر قطعی سود این مورد خودداری کنید.',problem['values'],pid,order,line)
    for _,row in current['products'].iterrows():
        pid=int(row.product_id);snap=financial_snapshot(row)
        if row.high_discount_lines>0:
            priority='بالا' if row.max_discount>=cfg['discount']+20 or row.profit<0 else 'متوسط'
            add('محصول',pid,'high_discount',GROUPS[0],'بیشترین تخفیف درصد',float(row.max_discount),cfg['discount'],priority,f"{int(row.high_discount_lines)} ردیف با تخفیف بالاتر از آستانه؛ حداکثر {row.max_discount:.2f}٪.",'مجوز تخفیف، بهای خرید و سود ردیف‌های همین کالا را کنترل کنید؛ تخفیف بالا لزوماً نامجاز نیست.',{**snap,'high_discount_lines':int(row.high_discount_lines),'sample_lines':current['discount_samples'].get(pid,[])},pid)
        if row.profit<0 or pd.notna(row.margin) and row.margin<cfg['margin']:
            priority='بالا' if row.profit<0 and -row.profit>=cfg['high_loss'] else 'متوسط' if row.profit<0 or row.margin<cfg['margin']/2 else 'پایین'
            add('محصول',pid,'low_margin',GROUPS[1],'سود مشارکتی' if row.profit<0 else 'حاشیه سود درصد',int(row.profit) if row.profit<0 else finite(row.margin),0 if row.profit<0 else cfg['margin'],priority,'سود کل کالا منفی است.' if row.profit<0 else f'حاشیهٔ سود {row.margin:.2f}٪ زیر هدف است.','قیمت مؤثر، بهای تأمین، هزینه و مرجوعی را کنترل کنید؛ زیر هدف بودن الزاماً زیان نیست.',snap,pid)
        if pd.notna(row.return_rate) and row.return_rate>cfg['returns']:
            if row.quantity<cfg['min_units']:
                insufficient.append(dict(entity_id=pid,group=GROUPS[3],reason='فروش کمتر از حداقل نمونه؛ نرخ مرجوعی بالا، هشدار قطعی نیست.'))
            else:add('محصول',pid,'high_return',GROUPS[3],'نرخ مرجوعی درصد',float(row.return_rate),cfg['returns'],'متوسط','تعداد مرجوعی نسبت به تعداد فروش بالاتر از آستانه است.','تعداد فروش و مرجوعی و بهای بازیافتی را بررسی کنید؛ علت مرجوعی در داده نیست.',snap,pid)
        for rule,group,column,threshold in [('cost_increase',GROUPS[4],'unit_cost_mean',cfg['cost_change']),('price_change',GROUPS[6],'unit_sale_mean',cfg['price_change'])]:
            if not available or pid not in previous.index:
                insufficient.append(dict(entity_id=pid,group=group,reason='دورهٔ قبل یا سابقهٔ همین کالا در دسترس نیست.'));continue
            before=previous.loc[pid]
            if row.quantity<cfg['min_units'] or before.quantity<cfg['min_units'] or not pd.notna(before[column]) or before[column]<=0:
                insufficient.append(dict(entity_id=pid,group=group,reason='تعداد نمونه یا بهای/قیمت مبنا برای مقایسه کافی نیست.'));continue
            change=(row[column]/before[column]-1)*100
            if (change>threshold if rule=='cost_increase' else abs(change)>threshold):
                add('محصول',pid,rule,group,'تغییر میانگین واحد درصد',float(change),threshold,'متوسط',f'تغییر میانگین ثبت‌شده نسبت به همان کالا در دورهٔ قبل: {change:.2f}٪.','اسناد بهای خرید یا تغییر قیمت و تخفیف را کنترل کنید؛ این مقایسه اسمی و بدون کنترل تورم و تقاضاست.',{**snap,'previous':financial_snapshot(before),'comparison_start':bs,'comparison_end':be},pid)
    order_frame=current['orders']
    insufficient.extend(dict(entity_id=int(oid),group=GROUPS[2],reason='فروش خالص مثبت نیست؛ نسبت ارسال تعریف نمی‌شود و صفر فرض نشده است.') for oid in order_frame.loc[order_frame.net_revenue.le(0),'order_id'])
    # Most orders have no economic alert. Build evidence dictionaries only for
    # candidates rather than iterating the entire store in Python.
    candidates=order_frame.loc[order_frame.profit.lt(0)|order_frame.shipping_ratio.gt(cfg['shipping'])]
    for _,row in candidates.iterrows():
        oid=int(row.order_id);snap=financial_snapshot(row)
        if row.profit<0:
            add('سفارش',oid,'negative_order',GROUPS[1],'سود مشارکتی',int(row.profit),0,'بالا' if -row.profit>=cfg['high_loss'] else 'متوسط','سود مشارکتی سفارش یا سهم منتخب آن منفی است.','بهای کالا، تخفیف، ارسال و مرجوعی همین سفارش را کنترل کنید.',snap,order=oid)
        if pd.notna(row.shipping_ratio) and row.shipping_ratio>cfg['shipping']:
            add('سفارش',oid,'shipping_ratio',GROUPS[2],'ارسال به فروش خالص درصد',float(row.shipping_ratio),cfg['shipping'],'بالا' if row.shipping_ratio>=2*cfg['shipping'] and row.profit<0 else 'متوسط','هزینهٔ ارسال نسبت به فروش خالص از آستانه بالاتر است.','کسری ارسال، اندازهٔ سبد و سیاست ارسال رایگان را بررسی کنید.',snap,order=oid)
    for oid in current['excluded_orders']:insufficient.append(dict(entity_id=int(oid),group=GROUPS[5],reason='جمع سفارش به علت دادهٔ نامعتبر از هشدارهای اقتصادی کنار گذاشته شد.'))
    for pid in current['excluded_products']:insufficient.append(dict(entity_id=int(pid),group=GROUPS[5],reason='جمع کالا به علت دادهٔ نامعتبر از هشدارهای اقتصادی کنار گذاشته شد.'))
    frame=pd.DataFrame(alerts,columns=ALERT_COLUMNS).drop_duplicates('alert_id').reset_index(drop=True)
    return dict(alerts=frame,insufficient=pd.DataFrame(insufficient,columns=['entity_id','group','reason']).drop_duplicates(),orders=current['orders'],products=current['products'],selected_lines=current['selected_lines'],partial=current['partial'],scope=scope,config=cfg,comparison=dict(start=bs,end=be,available=available),version='suspicion_rules_v1')
