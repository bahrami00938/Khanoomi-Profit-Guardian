"""Read-only dated analyses. All monetary calculations are deterministic Python."""
from functools import lru_cache
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
import math
import pandas as pd
import pyarrow.parquet as pq

COMPONENTS={'revenue':'line_revenue','cogs':'line_cogs','operating_cost':'line_operating_cost',
    'refund':'line_refund_amount','recovered_cost':'line_recovered_cost','shipping_charge':'line_shipping_charge','profit':'line_contribution_profit'}

def checked_dates(start,end,manifest):
    import re
    if any(not isinstance(x,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',x) for x in [start,end]):
        raise ValueError('تاریخ باید روز میلادی YYYY-MM-DD باشد.')
    a,b=pd.Timestamp(start),pd.Timestamp(end)
    if a>b:raise ValueError('شروع بازه بعد از پایان است.')
    if a.date()<pd.Timestamp(manifest['date_min']).date() or b.date()>pd.Timestamp(manifest['date_max']).date():
        raise ValueError('بازه خارج از پوشش داده است؛ روز ناقص یا خارج از پوشش مقایسه نمی‌شود.')
    return a,b+pd.Timedelta(days=1)

@lru_cache(maxsize=2)
def category_map(products,pstamp,tree,tstamp):
    p=pd.read_csv(products);t=pd.read_csv(tree)
    joined=p.merge(t,on='category_l3_id',validate='many_to_one')
    if len(joined)!=len(p) or joined.product_id.duplicated().any():raise ValueError('نگاشت کالا به دسته نامعتبر است.')
    return joined.set_index('product_id').category_l1_id

@lru_cache(maxsize=3)
def scan_scope(source,stamp,products,pstamp,tree,tstamp,start,end,category,mode):
    mapping=category_map(products,pstamp,tree,tstamp)
    a,b=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    totals={k:0 for k in COMPONENTS};totals.update(quantity=0,lines=0)
    chunks=[];top=[];matched=loss=loss_amount=0
    cols=['order_id','line_number','product_id','order_datetime','quantity','discount_rate',*COMPONENTS.values()]
    for batch in pq.ParquetFile(source).iter_batches(batch_size=150000,columns=cols):
        f=batch.to_pandas();dates=pd.to_datetime(f.order_datetime)
        select=dates.ge(a)&dates.lt(b)
        if category is not None: select &= f.product_id.map(mapping).eq(category)
        f=f.loc[select].rename(columns={v:k for k,v in COMPONENTS.items()}).copy()
        if f.empty:continue
        f['net_revenue']=f.revenue-f.refund
        for k in COMPONENTS:totals[k]+=int(f[k].sum())
        totals['quantity']+=int(f.quantity.sum());totals['lines']+=len(f)
        if mode=='cost':chunks.append(f.groupby('product_id',as_index=False)[['quantity','cogs']].sum())
        elif mode=='loss':chunks.append(f.groupby(['order_id','order_datetime'],as_index=False)[list(COMPONENTS)+['net_revenue','quantity']].sum())
        elif mode=='discount':
            mask=f.discount_rate.ge(.30)&(f.profit.lt(0)|(f.net_revenue.gt(0)&(f.profit/f.net_revenue.where(f.net_revenue.gt(0))*100).lt(15)))
            flagged=f.loc[mask];matched+=len(flagged);loss+=int(flagged.profit.lt(0).sum());loss_amount+=int(-flagged.profit.clip(upper=0).sum())
            top.append(flagged.nsmallest(50,['profit','order_id','line_number']))
    if not totals['lines']:raise ValueError('برای دسته و بازهٔ انتخابی داده موجود نیست.')
    totals['net_revenue']=totals['revenue']-totals['refund']
    totals['margin_percent']=totals['profit']/totals['net_revenue']*100 if totals['net_revenue']>0 else None
    result=dict(totals=totals,rows=[],matched=0,loss_amount=0)
    if mode=='cost':
        result['products']=pd.concat(chunks).groupby('product_id')[['quantity','cogs']].sum().reset_index().to_dict('records')
    elif mode=='loss':
        orders=pd.concat(chunks).groupby(['order_id','order_datetime'],as_index=False)[list(COMPONENTS)+['net_revenue','quantity']].sum()
        flagged=orders.loc[orders.profit.lt(0)]
        result.update(orders_checked=len(orders),matched=len(flagged),loss_amount=int(-flagged.profit.sum()))
        top=[flagged.nsmallest(50,['profit','order_id'])]
    elif mode=='discount': result.update(matched=matched,loss_lines=loss,loss_amount=loss_amount)
    if top:
        selected=pd.concat(top).sort_values(['profit','order_id']).head(50)
        for _,r in selected.iterrows():
            row={k:int(r[k]) for k in ['order_id',*COMPONENTS,'net_revenue','quantity']}
            for key in ['line_number','product_id']:
                if key in r:row[key]=int(r[key])
            if 'discount_rate' in r:row['discount_percent']=float(r.discount_rate)*100
            row.update(order_datetime=pd.Timestamp(r.order_datetime).isoformat(),formula_residual=int(r.profit-(r.revenue-r.cogs-r.operating_cost-r.refund+r.recovered_cost+r.shipping_charge)))
            result['rows'].append(row)
    return result

class AdvancedToolsMixin:
    def _scan_advanced(self,start,end,category_id,mode):
        checked_dates(start,end,self.manifest)
        if category_id is not None and (type(category_id) is not int or category_id not in range(1,8)):raise ValueError('دسته باید عدد صحیح بین ۱ و ۷ یا null باشد.')
        sources={x['file']:Path(x['path']) for x in self.manifest['sources']}
        s,p,t=[sources[x] for x in ['sales.parquet','products.csv','category_tree.csv']]
        return scan_scope(str(s),s.stat().st_mtime_ns,str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns,start,end,category_id,mode)

    def _advanced_envelope(self,name,filters,result):
        report=self._envelope(name,filters,result)
        source=next(x for x in self.manifest['sources'] if x['file']=='sales.parquet')
        paths={x['file']:Path(x['path']) for x in self.manifest['sources'] if x['file'] in ['sales.parquet','products.csv','category_tree.csv']}
        hashes={name:current_hash(str(path),path.stat().st_mtime_ns,path.stat().st_size) for name,path in paths.items()}
        report['provenance'].update(table='sales.parquet + products.csv + category_tree.csv',table_sha256=hashes['sales.parquet'],analysis_source_hashes=hashes,aggregation='selected lines / selected category contribution')
        report['calculation_id']=sha256(json.dumps(dict(tool=name,filters=filters,hashes=hashes,version='advanced_v1'),sort_keys=True).encode()).hexdigest()
        report['limitations']=report['limitations'][:-1]+['فیلتر دسته، سهم اقلام همان دسته در سفارش را نشان می‌دهد؛ کل سفارش نیست.','جمع‌ها روی کل بازه محاسبه شده‌اند؛ ردیف‌های نمایش محدودند.']
        return report

    def inspect_category_sales(self,category_id,start_date,end_date,mode,limit=10):
        if mode not in ['loss','discount']:raise ValueError('نوع بررسی باید loss یا discount باشد.')
        if type(limit) is not int or not 1<=limit<=50:raise ValueError('حد نمایش بین ۱ و ۵۰ است.')
        raw=self._scan_advanced(start_date,end_date,category_id,mode)
        result={**raw,'rows':raw['rows'][:limit], 'scope':'whole_order' if category_id is None and mode=='loss' else 'selected_category_contribution' if mode=='loss' else 'selected_sales_lines',
            'rule':'profit < 0' if mode=='loss' else 'discount >= 30% and (profit < 0 or positive net revenue margin < 15%)',
            'caution':'این غربالگری علت قطعی زیان، اثر مستقل تخفیف یا تقلب را اثبات نمی‌کند.'}
        return self._advanced_envelope('inspect_category_sales',dict(category_id=category_id,start_date=start_date,end_date=end_date,mode=mode,limit=limit),result)

    def compare_date_ranges(self,category_id,before_start,before_end,after_start,after_end):
        a,b=checked_dates(before_start,before_end,self.manifest);c,d=checked_dates(after_start,after_end,self.manifest)
        if (b-a).days!=(d-c).days:raise ValueError('بازه‌ها باید تعداد روز برابر داشته باشند.')
        if b>c:raise ValueError('دو دوره باید مرتب و بدون هم‌پوشانی باشند.')
        first=self._scan_advanced(before_start,before_end,category_id,'summary')['totals'];second=self._scan_advanced(after_start,after_end,category_id,'summary')['totals']
        signs={'revenue':1,'cogs':-1,'operating_cost':-1,'refund':-1,'recovered_cost':1,'shipping_charge':1}
        effects=[dict(factor=k,effect=(second[k]-first[k])*sign) for k,sign in signs.items()]
        delta=second['profit']-first['profit']
        result=dict(before=first,after=second,days_per_period=(b-a).days,profit_change=delta,net_revenue_change=second['net_revenue']-first['net_revenue'],effects=effects,residual=delta-sum(x['effect'] for x in effects),caution='روزهای دو بازه برابرند؛ تفاوت فصل، تورم و تأخیر مشاهده مرجوعی کنترل نشده‌اند.')
        return self._advanced_envelope('compare_date_ranges',dict(category_id=category_id,before_start=before_start,before_end=before_end,after_start=after_start,after_end=after_end),result)

    def explain_cogs_change(self,category_id,before_start,before_end,after_start,after_end):
        a,b=checked_dates(before_start,before_end,self.manifest);c,d=checked_dates(after_start,after_end,self.manifest)
        if b>c:raise ValueError('دوره‌ها باید به ترتیب و بدون هم‌پوشانی باشند.')
        before=self._scan_advanced(before_start,before_end,category_id,'cost');after=self._scan_advanced(after_start,after_end,category_id,'cost')
        old={int(x['product_id']):x for x in before['products']};new={int(x['product_id']):x for x in after['products']}
        common=old.keys()&new.keys();entered=new.keys()-old.keys();exited=old.keys()-new.keys()
        cb=sum(int(old[k]['cogs']) for k in common);qb=sum(int(old[k]['quantity']) for k in common);qa=sum(int(new[k]['quantity']) for k in common)
        constant=sum((Fraction(int(new[k]['quantity'])*int(old[k]['cogs']),int(old[k]['quantity'])) for k in common),Fraction())
        volume=Fraction((qa-qb)*cb,qb) if qb else Fraction()
        mix=constant-Fraction(qa*cb,qb) if qb else Fraction()
        price=Fraction(sum(int(new[k]['cogs']) for k in common))-constant
        entry=sum(int(new[k]['cogs']) for k in entered);exit=-sum(int(old[k]['cogs']) for k in exited)
        change=after['totals']['cogs']-before['totals']['cogs']
        factors=[dict(factor=k,effect=float(v)) for k,v in [('volume_common',volume),('mix_common',mix),('unit_cost_common',price),('entered_products',entry),('exited_products',exit)]]
        rows=[]
        for k in old.keys()|new.keys():
            prev=old.get(k,dict(quantity=0,cogs=0));curr=new.get(k,dict(quantity=0,cogs=0))
            rows.append(dict(product_id=int(k),quantity_before=int(prev['quantity']),quantity_after=int(curr['quantity']),cogs_before=int(prev['cogs']),cogs_after=int(curr['cogs']),unit_cost_before=float(Fraction(int(prev['cogs']),int(prev['quantity']))) if prev['quantity'] else None,unit_cost_after=float(Fraction(int(curr['cogs']),int(curr['quantity']))) if curr['quantity'] else None,cost_change=int(curr['cogs']-prev['cogs']),status='common' if k in common else 'entered' if k in entered else 'exited'))
        rows.sort(key=lambda x:(-abs(x['cost_change']),x['product_id']))
        result=dict(cogs_before=before['totals']['cogs'],cogs_after=after['totals']['cogs'],cost_change=change,factors=factors,residual=float(Fraction(change)-sum([volume,mix,price,Fraction(entry),Fraction(exit)])),products=rows,common_products=len(common),entered_products=len(entered),exited_products=len(exited),
            method='Common products: volume=(Qa-Qb)*Cb/Qb; mix=sum(qa*pb)-Qa*Cb/Qb; unit cost=Ca-sum(qa*pb). Entrants/exits separately.',
            caution='تجزیه حسابداری با بهای میانگین موزون هر کالا است؛ افزایش بهای واحد لزوماً تورم نیست. تعداد واحد کالاهای متفاوت یک شاخص تجمیعی است. مرجوعی از بهای فروش ناخالص کسر نشده است.')
        return self._advanced_envelope('explain_cogs_change',dict(category_id=category_id,before_start=before_start,before_end=before_end,after_start=after_start,after_end=after_end),result)

    def simulate_cost_scenario(self,category_id,start_date,end_date,cogs_reduction_percent,operating_reduction_percent):
        for value in [cogs_reduction_percent,operating_reduction_percent]:
            if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<=value<=100:raise ValueError('درصد کاهش هزینه باید بین صفر و صد باشد.')
        base=self._scan_advanced(start_date,end_date,category_id,'summary')['totals']
        cogs_saving=Fraction(base['cogs'])*Fraction(str(cogs_reduction_percent))/100;op_saving=Fraction(base['operating_cost'])*Fraction(str(operating_reduction_percent))/100
        saving=cogs_saving+op_saving;future=float(Fraction(base['profit'])+saving)
        result=dict(base=base,cogs_saving=float(cogs_saving),operating_saving=float(op_saving),profit_improvement=float(saving),scenario_profit=future,scenario_margin_percent=future/base['net_revenue']*100 if base['net_revenue']>0 else None,
            assumptions=['تعداد فروش، قیمت فروش و تقاضا ثابت می‌مانند.','بازپرداخت، بهای بازیافتی و ارسال دریافتی ثابت می‌مانند.','کاهش هزینه فرضی است؛ اجرا، پیش‌بینی یا توصیه قطعی نیست.'])
        return self._advanced_envelope('simulate_cost_scenario',dict(category_id=category_id,start_date=start_date,end_date=end_date,cogs_reduction_percent=cogs_reduction_percent,operating_reduction_percent=operating_reduction_percent),result)

@lru_cache(maxsize=6)
def current_hash(path,mtime,size):return sha256(Path(path).read_bytes()).hexdigest()
