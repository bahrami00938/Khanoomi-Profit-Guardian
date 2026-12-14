"""Pure financial operations shared by the dashboard and verification."""
import numpy as np
import pandas as pd

def margin(profit, revenue):
    return profit / revenue * 100 if revenue > 0 else None

def select_scope(orders, order_category, start, end, selected_categories, all_categories):
    start = pd.Timestamp(start)
    stop = pd.Timestamp(end) + pd.Timedelta(days=1)
    if set(selected_categories) == set(all_categories):
        result = orders.loc[orders.order_datetime.ge(start) & orders.order_datetime.lt(stop)].copy()
        partial = False
    else:
        chosen = order_category.loc[
            order_category.order_datetime.ge(start) & order_category.order_datetime.lt(stop)
            & order_category.category_l1_id.isin(selected_categories)]
        result = chosen.groupby('order_id', as_index=False).agg(
            order_datetime=('order_datetime', 'first'), net_revenue=('net_revenue', 'sum'),
            profit=('profit', 'sum'), quantity=('quantity', 'sum'))
        partial = True
    result['margin_percent'] = result.profit / result.net_revenue.where(result.net_revenue > 0) * 100
    result['status'] = np.select(
        [result.profit < 0, result.net_revenue <= 0, result.margin_percent < 15],
        ['زیان‌ده', 'نیازمند بررسی فروش خالص', 'زیر هدف ۱۵٪'], default='در محدودهٔ هدف')
    return result, partial

def monthly_scope(frame):
    result = frame.assign(month=frame.order_datetime.dt.to_period('M').astype(str)).groupby('month', as_index=False).agg(
        net_revenue=('net_revenue', 'sum'), profit=('profit', 'sum'), order_count=('order_id', 'nunique'))
    result['margin_percent'] = result.profit / result.net_revenue.where(result.net_revenue > 0) * 100
    return result

COMPONENTS = [
    ('فروش پس از تخفیف', 'revenue', 1), ('بهای کالا', 'cogs', -1),
    ('هزینه‌های عملیاتی', 'operating_cost', -1), ('بازپرداخت مرجوعی', 'refund', -1),
    ('بهای بازیافتی', 'recovered_cost', 1), ('ارسال دریافتی', 'shipping_charge', 1)]

def bridge(before, after):
    rows = []
    for title, column, sign in COMPONENTS:
        a, b = int(before[column]), int(after[column])
        rows.append({'عامل': title, 'دورهٔ قبل': a, 'دورهٔ بعد': b,
                     'تغییر مبلغ': b-a, 'اثر بر سود': sign*(b-a)})
    result = pd.DataFrame(rows)
    change = int(after['profit']) - int(before['profit'])
    if int(result['اثر بر سود'].sum()) != change:
        raise ValueError('جمع عوامل با تغییر سود تطابق ندارد.')
    return result, change
