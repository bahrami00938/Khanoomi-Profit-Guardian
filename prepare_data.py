from pathlib import Path
import argparse,hashlib,json,datetime
import pandas as pd
import numpy as np
def display(*objects):
    for obj in objects: print(obj)
parser=argparse.ArgumentParser(description="Prepare real financial datasets (read-only inputs).")
parser.add_argument('--data-dir',type=Path,default=Path(__file__).resolve().parent/'khanoomi-dataset')
args=parser.parse_args()
PROJECT=Path(__file__).resolve().parent
DATA=args.data_dir.resolve()
required=['sales.parquet','customers.csv','products.csv','category_tree.csv']
missing=[n for n in required if not (DATA/n).is_file()]
if missing:raise SystemExit('Missing dataset files: '+', '.join(missing))
OUT=PROJECT/'dashboard'/'data'
OUT.mkdir(parents=True,exist_ok=True)

sales = pd.read_parquet(DATA / 'sales.parquet')
products = pd.read_csv(DATA / 'products.csv')
categories = pd.read_csv(DATA / 'category_tree.csv')
customers = pd.read_csv(DATA / 'customers.csv', usecols=['customer_id'])
display(pd.DataFrame([
    {'source': name, 'rows': len(df), 'columns_loaded': len(df.columns)}
    for name, df in [('sales.parquet', sales), ('products.csv', products),
                     ('category_tree.csv', categories), ('customers.csv', customers)]
]))
display(sales[['order_id', 'line_number', 'product_id', 'quantity',
               'unit_cost', 'unit_sale_price', 'line_cogs', 'line_revenue']].head())



checks = []
def verify(name, ok):
    checks.append({'check': name, 'passed': bool(ok)})
    if not ok:
        raise AssertionError(name)

verify('unique_sales_line_key', not sales.duplicated(['order_id', 'line_number']).any())
verify('unique_product_key', products.product_id.is_unique)
verify('unique_category_key', categories.category_l3_id.is_unique)
verify('unique_customer_key', customers.customer_id.is_unique)
verify('product_references', sales.product_id.isin(products.product_id).all())
verify('customer_references', sales.customer_id.isin(customers.customer_id).all())
verify('category_references', products.category_l3_id.isin(categories.category_l3_id).all())
verify('positive_quantity', sales.quantity.gt(0).all())
verify('discount_in_range', sales.discount_rate.between(0, 1).all())
verify('returned_quantity_bounds', sales.returned_quantity.between(0, sales.quantity).all())
verify('restocked_quantity_bounds', sales.restocked_quantity.between(0, sales.returned_quantity).all())
verify('revenue_formula', sales.line_revenue.eq(sales.unit_sale_price * sales.quantity).all())
verify('cogs_formula', sales.line_cogs.eq(sales.unit_cost * sales.quantity).all())
calculated_profit = (sales.line_revenue - sales.line_cogs - sales.line_operating_cost
                     - sales.line_refund_amount + sales.line_recovered_cost
                     + sales.line_shipping_charge)
verify('profit_formula', calculated_profit.eq(sales.line_contribution_profit).all())
display(pd.DataFrame(checks))
del calculated_profit, customers



fixed = ['order_datetime', 'order_shipping_cost', 'order_shipping_charge',
         'order_payment_fee', 'order_marketing_cost']
g = sales.groupby('order_id', sort=False)
for column in fixed:
    verify('consistent_' + column, g[column].nunique(dropna=False).eq(1).all())

orders = g.agg(
    order_datetime=('order_datetime', 'first'),
    line_count=('line_number', 'size'), quantity=('quantity', 'sum'),
    revenue=('line_revenue', 'sum'), cogs=('line_cogs', 'sum'),
    refund=('line_refund_amount', 'sum'), recovered_cost=('line_recovered_cost', 'sum'),
    returned_quantity=('returned_quantity', 'sum'), restocked_quantity=('restocked_quantity', 'sum'),
    profit=('line_contribution_profit', 'sum'),
    operating_cost=('line_operating_cost', 'sum'),
    allocated_shipping_charge=('line_shipping_charge', 'sum'),
    shipping_cost=('order_shipping_cost', 'first'),
    shipping_charge=('order_shipping_charge', 'first'),
    payment_fee=('order_payment_fee', 'first'), marketing_cost=('order_marketing_cost', 'first')
).reset_index()
verify('operating_allocation_exact', orders.operating_cost.eq(
    orders.shipping_cost + orders.payment_fee + orders.marketing_cost).all())
verify('shipping_allocation_exact', orders.allocated_shipping_charge.eq(orders.shipping_charge).all())
orders['net_revenue'] = orders.revenue - orders.refund
orders['margin_percent'] = orders.profit / orders.net_revenue.where(orders.net_revenue > 0) * 100
orders['shipping_gap'] = orders.shipping_cost - orders.shipping_charge
orders['status'] = np.select(
    [orders.profit < 0, orders.net_revenue <= 0, orders.margin_percent < 15],
    ['زیان‌ده', 'نیازمند بررسی فروش خالص', 'زیر هدف ۱۵٪'], default='در محدودهٔ هدف')
verify('order_profit_total', int(orders.profit.sum()) == int(sales.line_contribution_profit.sum()))
display(orders.head())



net_total = int(orders.net_revenue.sum())
profit_total = int(orders.profit.sum())
metrics = {
    'sales_lines': len(sales), 'orders': len(orders), 'currency_unit': 'واحد',
    'net_revenue': net_total, 'contribution_profit': profit_total,
    'margin_percent': profit_total / net_total * 100 if net_total > 0 else None,
    'negative_orders': int(orders.profit.lt(0).sum()),
    'negative_lines': int(sales.line_contribution_profit.lt(0).sum()),
    'loss_order_amount': int(-orders.loc[orders.profit < 0, 'profit'].sum()),
    'margin_threshold_percent': 15,
}
display(pd.DataFrame([metrics]).T.rename(columns={0: 'value'}))
status_summary = orders.groupby('status').agg(
    order_count=('order_id', 'size'), net_revenue=('net_revenue', 'sum'), profit=('profit', 'sum')
).reset_index()
status_summary['order_share_percent'] = status_summary.order_count / len(orders) * 100
review_orders = orders.loc[orders.status != 'در محدودهٔ هدف'].sort_values('profit').copy()
display(status_summary)
display(review_orders[['order_id', 'net_revenue', 'profit', 'margin_percent', 'status']].head(10))



orders['shipping_type'] = np.where(orders.shipping_charge.eq(0), 'رایگان برای مشتری', 'دارای مبلغ ارسال')
shipping_summary = orders.groupby('shipping_type').agg(
    order_count=('order_id', 'size'), shipping_cost=('shipping_cost', 'sum'),
    shipping_charge=('shipping_charge', 'sum'), shipping_gap=('shipping_gap', 'sum'),
    net_revenue=('net_revenue', 'sum'), profit=('profit', 'sum')
).reset_index()
shipping_summary['margin_percent'] = shipping_summary.profit / shipping_summary.net_revenue.where(shipping_summary.net_revenue > 0) * 100
display(shipping_summary)
print('هزینهٔ ارسال کل:', f'{orders.shipping_cost.sum():,}')
print('ارسال دریافتی کل:', f'{orders.shipping_charge.sum():,}')
print('اختلاف هزینه و دریافتی:', f'{orders.shipping_gap.sum():,}')



returns_summary = pd.DataFrame([{
    'returned_units': int(sales.returned_quantity.sum()),
    'restocked_units': int(sales.restocked_quantity.sum()),
    'refund': int(sales.line_refund_amount.sum()),
    'recovered_cost': int(sales.line_recovered_cost.sum()),
    'direct_profit_reduction': int(sales.line_refund_amount.sum() - sales.line_recovered_cost.sum())
}])
display(returns_summary)



discount_data = sales[['discount_rate', 'line_revenue', 'line_refund_amount', 'line_contribution_profit']].copy()
discount_data['net_revenue'] = discount_data.line_revenue - discount_data.line_refund_amount
discount_data['discount_group'] = pd.cut(discount_data.discount_rate,
    bins=[0, .1, .2, .3, .5, 1], include_lowest=True,
    labels=['۰ تا ۱۰٪', 'بیش از ۱۰ تا ۲۰٪', 'بیش از ۲۰ تا ۳۰٪', 'بیش از ۳۰ تا ۵۰٪', 'بیش از ۵۰ تا ۱۰۰٪'])
discount_summary = discount_data.groupby('discount_group', observed=True).agg(
    line_count=('discount_rate', 'size'), net_revenue=('net_revenue', 'sum'),
    profit=('line_contribution_profit', 'sum')).reset_index()
discount_summary['margin_percent'] = discount_summary.profit / discount_summary.net_revenue.where(discount_summary.net_revenue > 0) * 100
verify('discount_lines_reconcile', int(discount_summary.line_count.sum()) == len(sales))
display(discount_summary)
del discount_data



product_categories = products.merge(categories, on='category_l3_id', how='left', validate='many_to_one')
category_map = product_categories.set_index('product_id').category_l1_id
cols = ['order_id', 'product_id', 'order_datetime', 'quantity', 'line_revenue', 'line_cogs',
        'line_refund_amount', 'line_recovered_cost', 'line_operating_cost',
        'line_shipping_charge', 'line_contribution_profit']
detail = sales[cols].copy()
detail['category_l1_id'] = detail.product_id.map(category_map)
verify('all_sales_categorized', detail.category_l1_id.notna().all())
detail['month'] = pd.to_datetime(detail.order_datetime).dt.to_period('M')
detail['net_revenue'] = detail.line_revenue - detail.line_refund_amount

aggregations = dict(revenue=('line_revenue', 'sum'), cogs=('line_cogs', 'sum'),
    refund=('line_refund_amount', 'sum'), recovered_cost=('line_recovered_cost', 'sum'),
    operating_cost=('line_operating_cost', 'sum'), shipping_charge=('line_shipping_charge', 'sum'),
    profit=('line_contribution_profit', 'sum'), net_revenue=('net_revenue', 'sum'),
    quantity=('quantity', 'sum'))
category_monthly = detail.groupby(['category_l1_id', 'month']).agg(**aggregations).reset_index()
category_monthly['margin_percent'] = category_monthly.profit / category_monthly.net_revenue.where(category_monthly.net_revenue > 0) * 100
monthly = detail.groupby('month').agg(**aggregations).reset_index()
monthly['margin_percent'] = monthly.profit / monthly.net_revenue.where(monthly.net_revenue > 0) * 100
first_date = pd.Timestamp(sales.order_datetime.min())
last_date = pd.Timestamp(sales.order_datetime.max())
first_month, last_month = first_date.to_period('M'), last_date.to_period('M')
for frame in [monthly, category_monthly]:
    frame['edge_month'] = frame.month.isin([first_month, last_month])

order_category = detail.groupby(['order_id', 'category_l1_id']).agg(
    order_datetime=('order_datetime', 'first'),
    net_revenue=('net_revenue', 'sum'), profit=('line_contribution_profit', 'sum'),
    quantity=('quantity', 'sum')).reset_index()
verify('category_profit_total', int(category_monthly.profit.sum()) == profit_total)
verify('category_net_revenue_total', int(category_monthly.net_revenue.sum()) == net_total)
verify('order_category_profit_total', int(order_category.profit.sum()) == profit_total)
display(monthly)
display(category_monthly.head(10))
del detail



comparison = category_monthly.sort_values(['category_l1_id', 'month']).copy()
cg = comparison.groupby('category_l1_id')
comparison['previous_month'] = cg.month.shift()
comparison['revenue_change'] = cg.net_revenue.diff()
comparison['profit_change'] = cg.profit.diff()
comparison['consecutive'] = [
    pd.notna(p) and m == p + 1
    for m, p in zip(comparison.month, comparison.previous_month)
]
comparison['eligible'] = (comparison.consecutive & ~comparison.edge_month
    & ~comparison.previous_month.isin([first_month, last_month]))
cases = comparison.loc[comparison.eligible & comparison.revenue_change.gt(0)
    & comparison.profit_change.lt(0)].sort_values('profit_change').copy()
print('موارد افزایش فروش خالص و کاهش سود:', len(cases))
display(cases[['category_l1_id', 'previous_month', 'month', 'net_revenue', 'profit', 'revenue_change', 'profit_change']])



components = [
    ('فروش پس از تخفیف، قبل از مرجوعی', 'revenue', 1),
    ('بهای کالاهای فروخته‌شده', 'cogs', -1),
    ('هزینه‌های عملیاتی', 'operating_cost', -1),
    ('بازپرداخت مرجوعی', 'refund', -1),
    ('بهای بازیافتی', 'recovered_cost', 1),
    ('ارسال دریافتی', 'shipping_charge', 1),
]
lookup = category_monthly.set_index(['category_l1_id', 'month'])
bridge_rows = []
for case in cases.itertuples():
    previous = lookup.loc[(case.category_l1_id, case.previous_month)]
    current = lookup.loc[(case.category_l1_id, case.month)]
    effects = 0
    for label, column, sign in components:
        before, after = int(previous[column]), int(current[column])
        effect = sign * (after - before)
        effects += effect
        bridge_rows.append(dict(category_l1_id=case.category_l1_id,
            previous_month=str(case.previous_month), month=str(case.month),
            factor=label, before=before, after=after, change=after-before, profit_effect=effect))
    verify(f'bridge_{case.category_l1_id}_{case.month}', effects == int(current.profit)-int(previous.profit))
profit_bridges = pd.DataFrame(bridge_rows, columns=[
    'category_l1_id', 'previous_month', 'month', 'factor', 'before', 'after', 'change', 'profit_effect'])
if not cases.empty:
    selected = cases.iloc[0]
    print('نمونه: دسته', selected.category_l1_id, selected.previous_month, '→', selected.month)
    display(profit_bridges.loc[(profit_bridges.category_l1_id == selected.category_l1_id)
        & (profit_bridges.month == str(selected.month))])
else:
    print('در ماه‌های کامل و متوالی، مورد مطابق شرط یافت نشد.')



verify('status_order_count', int(status_summary.order_count.sum()) == len(orders))
verify('orders_net_total', int(orders.net_revenue.sum()) == net_total)
tables = {
    'orders': orders, 'order_status_summary': status_summary, 'review_orders': review_orders,
    'category_monthly': category_monthly, 'monthly_summary': monthly,
    'order_category': order_category, 'discount_summary': discount_summary,
    'shipping_summary': shipping_summary, 'returns_summary': returns_summary,
    'sales_up_profit_down': cases, 'profit_bridges': profit_bridges,
    'validation_checks': pd.DataFrame(checks),
}
inventory = []
for name, table in tables.items():
    path = OUT / (name + '.csv')
    table.to_csv(path, index=False, encoding='utf-8-sig')
    inventory.append({'file': path.name, 'rows': len(table), 'bytes': path.stat().st_size})
(OUT / 'metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding='utf-8')

def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

manifest = {
    'executed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'formula_version': 'contribution_profit_v1', 'unit': 'واحد',
    'profit_formula': 'revenue - cogs - operating_cost - refund + recovered_cost + shipping_charge',
    'margin_denominator': 'revenue - refund', 'calendar': 'Gregorian months',
    'inflation_adjusted': False, 'return_attribution': 'order date',
    'date_min': str(first_date), 'date_max': str(last_date),
    'sources': [{'file': name, 'path': str(DATA / name), 'sha256': file_hash(DATA / name)}
        for name in ['sales.parquet', 'products.csv', 'category_tree.csv', 'customers.csv']],
    'checks': checks, 'outputs': inventory,
}
(OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
display(pd.DataFrame(inventory))
print('کنترل‌های موفق:', len(checks))
print('مسیر خروجی‌ها:', OUT)
