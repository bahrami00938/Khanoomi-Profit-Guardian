"""Line-level discount diagnostics; descriptive association, never causal proof."""
from functools import lru_cache
from pathlib import Path
from hashlib import sha256
import re
import pandas as pd
import pyarrow.parquet as pq

COLUMNS=['order_id','line_number','product_id','order_datetime','discount_rate','unit_list_price','unit_sale_price','quantity','line_revenue','line_cogs','line_operating_cost','line_refund_amount','line_recovered_cost','line_shipping_charge','line_contribution_profit']

@lru_cache(maxsize=3)
def scan_discount(path,mtime,size,month):
    digest=sha256(Path(path).read_bytes()).hexdigest()
    checked=matched=loss_count=loss_amount=profit=net=0
    candidates=[]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=150000,columns=COLUMNS):
        f=batch.to_pandas()
        if month is not None:
            f=f.loc[pd.to_datetime(f.order_datetime).dt.strftime('%Y-%m').eq(month)].copy()
        checked+=len(f)
        f['net_revenue']=f.line_revenue-f.line_refund_amount
        f['margin_percent']=(f.line_contribution_profit/f.net_revenue.where(f.net_revenue.gt(0)))*100
        bad=f.discount_rate.ge(.30)&(f.line_contribution_profit.lt(0)|(f.net_revenue.gt(0)&f.margin_percent.lt(15)))
        selected=f.loc[bad].copy()
        matched+=len(selected)
        loss_count+=int(selected.line_contribution_profit.lt(0).sum())
        loss_amount+=int(-selected.line_contribution_profit.clip(upper=0).sum())
        profit+=int(selected.line_contribution_profit.sum())
        net+=int(selected.net_revenue.sum())
        candidates.append(selected.nsmallest(50,['line_contribution_profit','order_id','line_number']))
    if not checked:
        raise ValueError('برای این بازه داده فروش موجود نیست.')
    top=pd.concat(candidates).sort_values(['line_contribution_profit','order_id','line_number']).head(50)
    rows=[]
    for _,r in top.iterrows():
        item={c:int(r[c]) for c in COLUMNS if c not in ['order_datetime','discount_rate']}
        expected=item['line_revenue']-item['line_cogs']-item['line_operating_cost']-item['line_refund_amount']+item['line_recovered_cost']+item['line_shipping_charge']
        item.update(order_datetime=pd.Timestamp(r.order_datetime).isoformat(),discount_percent=float(r.discount_rate)*100,
            net_revenue=int(r.net_revenue),margin_percent=float(r.margin_percent) if pd.notna(r.margin_percent) else None,
            loss_amount=max(-item['line_contribution_profit'],0),formula_residual=item['line_contribution_profit']-expected)
        rows.append(item)
    return dict(lines_checked=checked,matched_lines=matched,loss_lines=loss_count,loss_amount=loss_amount,
        profit=profit,net_revenue=net,rows=rows),digest

class DiscountToolsMixin:
    def analyze_discount_risk(self,month=None,limit=10):
        if type(limit) is not int or not 1<=limit<=50:
            raise ValueError('حد نمونه عدد صحیح بین ۱ و ۵۰ است.')
        if month is not None and (not isinstance(month,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month)):
            raise ValueError('ماه باید YYYY-MM میلادی یا null باشد.')
        source=next(x for x in self.manifest['sources'] if x['file']=='sales.parquet')
        path=Path(source['path']);stat=path.stat()
        result,digest=scan_discount(str(path),stat.st_mtime_ns,stat.st_size,month)
        result={**result,'rows':result['rows'][:limit]}
        result.update(sample_count=len(result['rows']),scope='sales_lines_all_categories',
            rule='discount_rate >= 0.30 AND (profit < 0 OR (net_revenue > 0 AND margin_percent < 15))',
            caution='هم‌زمانی تخفیف بالا و سود ضعیف، اثر علّی تخفیف را اثبات نمی‌کند. آستانه‌ها قواعد غربالگری‌اند، نه تخفیف بهینه.',
            recommended_checks=['بهای خرید، ترکیب کالا، هزینه تسهیم‌شده و مرجوعی همین ردیف کنترل شود.',
                'پیش از تغییر تخفیف، قرارداد کمپین و اثر احتمالی تغییر قیمت بر تقاضا بررسی شود؛ داده فعلی اثر تقاضا را برآورد نمی‌کند.'])
        report=self._envelope('analyze_discount_risk',dict(month=month,limit=limit),result)
        report['provenance'].update(table='sales.parquet',table_sha256=digest,aggregation='order_id × line_number',
            profit_formula='line_revenue - line_cogs - line_operating_cost - line_refund_amount + line_recovered_cost + line_shipping_charge')
        report['calculation_id']=sha256((report['calculation_id']+digest+result['rule']).encode()).hexdigest()
        report['limitations']=report['limitations'][:-1]+[result['caution'],'فیلتر دسته اعمال نمی‌شود؛ جمع‌ها روی کل ردیف‌های منطبق بازه و جدول نمایش محدود است.']
        return report
