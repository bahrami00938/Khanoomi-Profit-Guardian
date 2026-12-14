"""Deterministic order evidence. No network, mutations or fraud verdicts."""
from functools import lru_cache
from hashlib import sha256
import re
from pathlib import Path
from io import BytesIO
import pandas as pd

AMOUNTS = ['revenue','cogs','operating_cost','refund','recovered_cost','allocated_shipping_charge','profit','net_revenue','shipping_cost','shipping_charge']
RULES = {
    'loss': ('سفارش زیان‌ده', 'سود مشارکتی سفارش منفی است؛ ترکیب بها، تخفیف و هزینه‌ها بررسی شود.'),
    'shipping_pressure': ('فشار ارسال بر سود کالا', 'کسری ارسال از سود کالا پس از مرجوعی بیشتر است؛ این علامت سیاست قیمت‌گذاری است، نه اثبات خطا.'),
    'refund_exceeds_revenue': ('بازپرداخت بیشتر از فروش', 'بازپرداخت از فروش پس از تخفیف بیشتر است؛ اسناد و قواعد بازپرداخت بررسی شوند.'),
    'recovery_exceeds_cogs': ('بازیافت بها بیشتر از بهای فروش', 'بهای بازیافتی از بهای کالای سفارش بیشتر است؛ مبنای ثبت مرجوعی بررسی شود.'),
    'formula_mismatch': ('مغایرت فرمول سود', 'سود ثبت‌شده با اجزای فرمول تطبیق ندارد؛ محاسبه و تسهیم کنترل شود.'),
}

@lru_cache(maxsize=2)
def load_orders(path, mtime, size):
    raw = Path(path).read_bytes()
    frame = pd.read_csv(BytesIO(raw), usecols=['order_id','order_datetime',*AMOUNTS])
    if frame.order_id.duplicated().any() or frame.isna().any().any():
        raise ValueError('کلید سفارش تکراری یا مقدار ضروری خالی است.')
    if any(not pd.api.types.is_integer_dtype(frame[c]) for c in ['order_id',*AMOUNTS]):
        raise ValueError('شناسه و مبلغ سفارش باید صحیح باشند.')
    frame['order_datetime'] = pd.to_datetime(frame.order_datetime, errors='raise')
    return frame, sha256(raw).hexdigest()

class OrderToolsMixin:
    def _orders(self, month, limit):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError('تعداد نمونه باید عدد صحیح بین ۱ و ۵۰ باشد.')
        if month is not None and (not isinstance(month,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month)):
            raise ValueError('ماه باید YYYY-MM میلادی یا null برای کل دوره باشد.')
        path = self.data_dir/'orders.csv'
        stat = path.stat()
        frame, digest = load_orders(str(path),stat.st_mtime_ns,stat.st_size)
        selected = frame if month is None else frame.loc[frame.order_datetime.dt.strftime('%Y-%m').eq(month)]
        if selected.empty:
            raise ValueError('برای این بازه سفارش موجود نیست.')
        return selected, digest

    @staticmethod
    def _order_records(frame):
        rows = []
        for _, row in frame.iterrows():
            item = {c:int(row[c]) for c in ['order_id',*AMOUNTS]}
            calculated = item['revenue']-item['cogs']-item['operating_cost']-item['refund']+item['recovered_cost']+item['allocated_shipping_charge']
            item.update(order_datetime=row.order_datetime.isoformat(),loss_amount=max(-item['profit'],0),
                calculated_profit=calculated,formula_residual=item['profit']-calculated,
                margin_percent=item['profit']/item['net_revenue']*100 if item['net_revenue']>0 else None)
            rows.append(item)
        return rows

    def _order_envelope(self, name, month, limit, result, digest):
        report = self._envelope(name,dict(month=month,limit=limit),result)
        report['provenance'].update(table='orders.csv',table_sha256=digest,aggregation='one complete order',
            profit_formula='revenue - cogs - operating_cost - refund + recovered_cost + allocated_shipping_charge')
        report['calculation_id'] = sha256((report['calculation_id']+digest).encode()).hexdigest()
        report['limitations'] = report['limitations'][:-1]+[
            'دامنه کل سفارش است؛ فیلتر دسته اعمال نمی‌شود و اجزای سود متعلق به تمام اقلام سفارش‌اند.',
            'نمونه‌های نمایش محدودند؛ تعداد و جمع‌ها روی تمام سفارش‌های بازه محاسبه شده‌اند.',
            'قواعد، علامت نیازمند بررسی‌اند؛ اثبات تقلب، تخلف تأمین‌کننده یا علت قطعی نیستند.']
        return report

    def get_loss_orders(self, month=None, limit=10):
        frame,digest = self._orders(month,limit)
        loss = frame.loc[frame.profit.lt(0)].sort_values(['profit','order_id'],kind='stable')
        result = dict(scope='whole_orders_all_categories',orders_checked=len(frame),matched_orders=len(loss),
            loss_amount=int(-loss.profit.sum()),loss_order_percent=len(loss)/len(frame)*100,
            sample_count=min(len(loss),limit),orders=self._order_records(loss.head(limit)),
            sort='profit ascending, order_id ascending',
            recommendation='ابتدا سفارش‌های دارای بیشترین زیان بررسی شوند؛ اجزای سود شاهد حسابداری هستند و علت تجاری باید جدا بررسی شود.')
        return self._order_envelope('get_loss_orders',month,limit,result,digest)

    def find_suspicious_orders(self, month=None, limit=10):
        frame,digest = self._orders(month,limit)
        expected = frame.revenue-frame.cogs-frame.operating_cost-frame.refund+frame.recovered_cost+frame.allocated_shipping_charge
        gross = frame.revenue-frame.refund-frame.cogs+frame.recovered_cost
        masks = dict(loss=frame.profit.lt(0), shipping_pressure=(frame.shipping_cost-frame.shipping_charge).gt(gross.clip(lower=0)),
            refund_exceeds_revenue=frame.refund.gt(frame.revenue),recovery_exceeds_cogs=frame.recovered_cost.gt(frame.cogs),
            formula_mismatch=frame.profit.ne(expected))
        union = pd.DataFrame(masks).any(axis=1)
        selected = frame.loc[union].sort_values(['profit','order_id'],kind='stable')
        records = self._order_records(selected.head(limit))
        for item,index in zip(records,selected.head(limit).index):
            item['rules'] = [key for key,mask in masks.items() if bool(mask.loc[index])]
            item['reasons_fa'] = [RULES[key][1] for key in item['rules']]
        result = dict(scope='whole_orders_all_categories',orders_checked=len(frame),matched_orders=len(selected),
            sample_count=len(records),orders=records,loss_amount=int(-selected.profit.clip(upper=0).sum()),
            rule_summary=[dict(rule_id=key,title_fa=RULES[key][0],reason_fa=RULES[key][1],count=int(mask.sum())) for key,mask in masks.items()],
            overlap_notice='یک سفارش ممکن است چند علامت داشته باشد؛ تعداد قواعد با هم جمع نمی‌شود.',
            disclaimer='موارد مشکوک فقط برای بررسی انسانی هستند؛ هیچ اثبات تقلب و هیچ اقدام مالی خودکار انجام نمی‌شود.')
        return self._order_envelope('find_suspicious_orders',month,limit,result,digest)
