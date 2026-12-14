"""Read-only full-table product rankings. No sampling or order identifiers."""
from functools import lru_cache
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from advanced_tools import checked_dates, category_map

@lru_cache(maxsize=3)
def scan_products(sources,start,end,category):
    paths={name:Path(path) for name,path,mtime,size in sources}
    mapping=None
    if category is not None:
        p,t=paths['products.csv'],paths['category_tree.csv']
        mapping=category_map(str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns)
    a,b=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    parts=[]
    lines=0
    cols=['product_id','order_datetime','quantity','returned_quantity',
          'line_revenue','line_refund_amount','line_contribution_profit']
    for batch in pq.ParquetFile(paths['sales.parquet']).iter_batches(batch_size=150000,columns=cols):
        frame=batch.to_pandas()
        dates=pd.to_datetime(frame.order_datetime)
        mask=dates.ge(a)&dates.lt(b)
        if mapping is not None:mask &= frame.product_id.map(mapping).eq(category)
        frame=frame.loc[mask]
        if frame.empty:continue
        lines+=len(frame)
        frame=frame.assign(net_revenue=frame.line_revenue-frame.line_refund_amount,
            net_quantity=frame.quantity-frame.returned_quantity,profit=frame.line_contribution_profit)
        parts.append(frame.groupby('product_id')[['net_revenue','quantity','net_quantity','profit']].sum())
    if not parts:return [],0
    total=pd.concat(parts).groupby(level=0).sum().reset_index()
    return [{key:int(value) for key,value in row.items()} for row in total.to_dict('records')],lines

class ProductToolsMixin:
    def rank_products(self,category_id=None,start_date=None,end_date=None,metric='net_revenue',limit=5):
        if metric not in ('net_revenue','quantity','net_quantity','profit'):
            raise ValueError('معیار رتبه‌بندی کالا معتبر نیست.')
        if type(limit) is not int or not 1<=limit<=50:raise ValueError('تعداد کالا باید بین ۱ و ۵۰ باشد.')
        if category_id is not None and (type(category_id) is not int or category_id not in range(1,8)):
            raise ValueError('دسته باید عدد صحیح بین ۱ و ۷ یا null باشد.')
        start=start_date or str(pd.Timestamp(self.manifest['date_min']).date())
        end=end_date or str(pd.Timestamp(self.manifest['date_max']).date())
        checked_dates(start,end,self.manifest)
        paths={x['file']:Path(x['path']) for x in self.manifest['sources']}
        if any(not paths[name].is_file() for name in ['sales.parquet','products.csv','category_tree.csv']):
            raise ValueError('فایل‌های اصلی فروش و کالا در مسیر ثبت‌شده پیدا نشدند؛ مسیر داده را بررسی یا نوت‌بوک آماده‌سازی را دوباره اجرا کنید.')
        signature=tuple((name,str(paths[name]),paths[name].stat().st_mtime_ns,paths[name].stat().st_size)
            for name in ['sales.parquet','products.csv','category_tree.csv'])
        rows,lines=scan_products(signature,start,end,category_id)
        selected=sorted(rows,key=lambda row:(-row[metric],row['product_id']))[:limit]
        result={'rows':selected,'metric':metric,'products_checked':len(rows),'lines_checked':lines,
            'totals':{key:sum(row[key] for row in rows) for key in ['net_revenue','quantity','net_quantity','profit']},
            'caution':'فروش بالا الزاماً سود بالا نیست. فایل معرفی کالا نام خوانای کالا ندارد؛ شناسهٔ واقعی نمایش داده می‌شود. کل جدول در دامنه بررسی شده؛ رتبه‌ها نمونه‌گیری نیستند.'}
        report=self._advanced_envelope('rank_products',dict(category_id=category_id,start_date=start,end_date=end,metric=metric,limit=limit),result)
        report['provenance']['aggregation']='product_id over every selected sales line'
        report['limitations']=[result['caution'],'مبلغ‌ها اسمی‌اند؛ مرجوعی به تاریخ سفارش نسبت داده شده است.']
        return report

def product_answer(evidence,question):
    r=evidence['result'];rows=r['rows'];metric=r['metric']
    labels={'net_revenue':'فروش خالص پس از بازپرداخت','quantity':'تعداد فروش قبل از مرجوعی',
            'net_quantity':'تعداد خالص فروش پس از مرجوعی','profit':'سود مشارکتی'}
    label=labels[metric];unit='عدد' if metric in ('quantity','net_quantity') else 'واحد'
    if not rows:return 'در دامنهٔ این سؤال، کالایی برای رتبه‌بندی یافت نشد.',[]
    scope='کل فروشگاه' if evidence['filters']['category_id'] is None else 'دستهٔ '+str(evidence['filters']['category_id'])
    text='کالاهای اول '+scope+' بر اساس **'+label+'**:\n\n'
    text+='\n\n'.join(f'{index}. **کالای {row["product_id"]}** — {row[metric]:,} {unit}' for index,row in enumerate(rows,1))
    text+='\n\nبازه: '+evidence['filters']['start_date']+' تا '+evidence['filters']['end_date']+' (میلادی). نام کالا در دادهٔ معرفی موجود نیست؛ کد واقعی کالا نمایش داده شده است. رتبه‌بندی مبلغی با رتبه‌بندی تعدادی متفاوت است.'
    facts=[{'رتبه':i,'کد کالا':row['product_id'],label:row[metric],'سود مشارکتی':row['profit']} for i,row in enumerate(rows,1)]
    return text,facts

def try_local_product_query(question,finance=None):
    from monthly_intent import monthly_intent,normalize
    text=normalize(question)
    if monthly_intent(text)!='product_ranking':return None
    # Complex or filtered requests go through the validated model/tool path.
    blocked=('دسته','سال','ماه','فصل','شمسی','میلادی','ژانویه','فوریه','مارس','ژوئن','ژوئیه','دسامبر','نوامبر','اکتبر',
        'استان','شهر','کمپین','مشتری','این','همین','انتخاب','زیان','منفی','تخفیف','نسبت به')
    import re
    if any(word in text for word in blocked) or re.search(r'[0-9۰-۹٠-٩]{4}|[/\\]',text):return None
    if finance is None:
        from tools import FinancialTools
        finance=FinancialTools()
    metric='net_quantity' if any(word in text for word in ('تعداد','تعدادی')) else 'net_revenue'
    if metric=='net_quantity' and 'قبل از مرجوعی' in text:metric='quantity'
    limit=5
    numbered=text.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'))
    found=re.search(r'(?<!\d)(\d{1,2})\s*(?:کالا|محصول|تا)',numbered)
    if found:limit=max(1,min(50,int(found[1])))
    evidence=finance.rank_products(metric=metric,limit=limit)
    answer,facts=product_answer(evidence,question)
    return {'status':'answered','question':question,'answer':answer,'evidence':[evidence],
        'evidence_run_ids':[evidence['run_id']],'verified_facts':facts,'model':None,'provider':'Python',
        'response_mode':'local_calculation','usage':[],'tool_calls':1,
        'notice':'رتبه‌بندی کالاها از کل ردیف‌های فروش در دامنهٔ گزارش؛ بدون مصرف API مدل.'}
