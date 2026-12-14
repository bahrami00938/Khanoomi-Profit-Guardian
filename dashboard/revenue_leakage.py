"""Scoped, auditable revenue reductions and profit pressures; never additive leakage."""
from functools import lru_cache
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from advanced_tools import COMPONENTS,category_map

RULE_NAMES={'profit_formula':'مغایرت فرمول سود','revenue_price':'مغایرت فروش با تعداد × قیمت فروش','cogs_price':'مغایرت بهای کالا با تعداد × بهای واحد','discount_price':'قیمت یا نرخ تخفیف نامعتبر','return_quantity':'تعداد مرجوعی یا بازگشت به انبار نامعتبر','quantity':'تعداد فروش نامعتبر','negative_amount':'مبلغ منفی در اجزای غیرمنفی مالی','invalid_key':'شناسه یا شماره ردیف غیرمثبت','discount_rate_price':'مغایرت نرخ تخفیف با قیمت فروش (تحمل یک واحد گردکردن)'}

def records(frame):return frame.astype(object).where(pd.notna(frame),None).to_dict('records')

def inspect_lines(frame):
    f=frame.rename(columns={v:k for k,v in COMPONENTS.items()}).copy()
    integer=['order_id','line_number','product_id','quantity','returned_quantity','restocked_quantity','unit_cost','unit_list_price','unit_sale_price',*COMPONENTS]
    if f[integer+['discount_rate']].isna().any().any():raise ValueError('مقدار ضروری مالی، تعداد یا نرخ تخفیف خالی است؛ گزارش مالی متوقف شد.')
    if any(not pd.api.types.is_integer_dtype(f[c]) for c in integer):raise ValueError('مبلغ، شناسه و تعداد باید صحیح باشند.')
    f['list_amount']=f.unit_list_price*f.quantity
    f['discount_amount']=(f.unit_list_price-f.unit_sale_price)*f.quantity
    f['net_revenue']=f.revenue-f.refund
    expected=f.revenue-f.cogs-f.operating_cost-f.refund+f.recovered_cost+f.shipping_charge
    masks={
      'profit_formula':f.profit.ne(expected),
      'revenue_price':f.revenue.ne(f.quantity*f.unit_sale_price),
      'cogs_price':f.cogs.ne(f.quantity*f.unit_cost),
      'discount_price':~f.discount_rate.between(0,1)|f.unit_sale_price.lt(0)|f.unit_list_price.lt(0)|f.unit_sale_price.gt(f.unit_list_price)|f.unit_cost.lt(0),
      'return_quantity':f.returned_quantity.lt(0)|f.restocked_quantity.lt(0)|f.returned_quantity.gt(f.quantity)|f.restocked_quantity.gt(f.returned_quantity),
      'quantity':f.quantity.le(0),
      'negative_amount':f[['revenue','cogs','operating_cost','refund','recovered_cost','shipping_charge']].lt(0).any(axis=1),
      'invalid_key':f[['order_id','line_number','product_id']].le(0).any(axis=1),
      'discount_rate_price':(f.unit_list_price*(1-f.discount_rate)-f.unit_sale_price).abs().gt(1.00000001),
    }
    f['negative_line_loss']=-f.profit.clip(upper=0)
    margin=f.profit/f.net_revenue.where(f.net_revenue.gt(0))*100
    discounted=f.discount_rate.gt(0)
    risk=discounted&(f.profit.lt(0)|(f.net_revenue.gt(0)&margin.lt(15)))
    f['discounted_lines']=discounted.astype('int64')
    f['risky_discount_lines']=risk.astype('int64')
    f['risky_discount_net_revenue']=f.net_revenue.where(risk,0)
    f['discounted_negative_line_loss']=f.negative_line_loss.where(discounted,0)
    f['all_line_count']=1
    return f,masks

@lru_cache(maxsize=2)
def scan_revenue_leakage(signature,start,end,categories,batch_size=150000):
    paths={name:Path(path) for name,path,stamp,size in signature}
    p,t=paths['products.csv'],paths['category_tree.csv']
    mapping=category_map(str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns)
    columns=['order_id','line_number','product_id','order_datetime','quantity','returned_quantity','restocked_quantity','unit_cost','unit_list_price','unit_sale_price','discount_rate',*COMPONENTS.values()]
    sums=[*COMPONENTS,'quantity','returned_quantity','restocked_quantity','list_amount','discount_amount','net_revenue','negative_line_loss','discounted_lines','risky_discount_lines','risky_discount_net_revenue','discounted_negative_line_loss','all_line_count']
    totals={c:0 for c in sums};checks={k:0 for k in RULE_NAMES};chunks=[];samples=[];keys=[];seen_orders=set()
    first,last=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    for batch in pq.ParquetFile(paths['sales.parquet']).iter_batches(batch_size=batch_size,columns=columns):
        raw=batch.to_pandas();dates=pd.to_datetime(raw.order_datetime);mask=dates.ge(first)&dates.lt(last)
        raw=raw.loc[mask].copy()
        if raw.empty:continue
        raw['category']=raw.product_id.map(mapping)
        if raw.category.isna().any():raise ValueError('نگاشت دسته برای برخی کالاها موجود نیست.')
        if categories:raw=raw.loc[raw.category.isin(categories)]
        if raw.empty:continue
        f,masks=inspect_lines(raw)
        keys.append(f[['order_id','line_number']]);seen_orders.update(f.order_id.unique().tolist())
        for c in sums:totals[c]+=int(f[c].sum())
        for code,condition in masks.items():
            checks[code]+=int(condition.sum())
            if condition.any():
                example=f.loc[condition,['order_id','line_number','product_id']].head(10).copy();example['reason']=RULE_NAMES[code];samples.extend(records(example))
        chunks.append(f.groupby(['category','product_id'])[sums].sum())
    keyframe=pd.concat(keys,ignore_index=True) if keys else pd.DataFrame(columns=['order_id','line_number'])
    checks['duplicate_extra_lines']=int(keyframe.duplicated(['order_id','line_number']).sum())
    grouped=pd.concat(chunks).groupby(level=[0,1]).sum() if chunks else pd.DataFrame(columns=sums,index=pd.MultiIndex.from_tuples([],names=['category','product_id']))
    category=grouped.groupby(level='category').sum().reset_index()
    for table in (category,):
        table['margin_percent']=table.profit/table.net_revenue.where(table.net_revenue.gt(0))*100
        table['weighted_discount_percent']=table.discount_amount/table.list_amount.where(table.list_amount.gt(0))*100
    products=grouped.reset_index();products['margin_percent']=products.profit/products.net_revenue.where(products.net_revenue.gt(0))*100
    risky=products.loc[products.risky_discount_lines.gt(0)].sort_values(['discounted_negative_line_loss','risky_discount_lines','product_id'],ascending=[False,False,True])
    totals['orders_checked']=len(seen_orders)
    totals['weighted_discount_percent']=100*totals['discount_amount']/totals['list_amount'] if totals['list_amount']>0 else None
    totals['refund_percent_revenue']=100*totals['refund']/totals['revenue'] if totals['revenue']>0 else None
    totals['return_net_pressure']=totals['refund']-totals['recovered_cost']
    totals['revenue_bridge_residual']=totals['list_amount']-totals['discount_amount']-totals['refund']-totals['net_revenue']
    totals['profit_bridge_residual']=totals['net_revenue']-totals['cogs']-totals['operating_cost']+totals['recovered_cost']+totals['shipping_charge']-totals['profit']
    return {'totals':totals,'checks':checks,'anomaly_examples':samples[:100],'categories':records(category),'risky_products':records(risky),'filters':{'start_date':start,'end_date':end,'category_ids':list(categories)},'source_signature':list(signature),'calculator_version':'revenue_profit_leakage_v1','definitive_leakage_amount':None,'overlap_warning':True}
