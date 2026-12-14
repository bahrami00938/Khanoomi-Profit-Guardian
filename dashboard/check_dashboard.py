"""Verify real totals and critical filter paths, then smoke-test the UI."""
from pathlib import Path
import sys
import pandas as pd
from finance import select_scope, bridge

sys.stdout.reconfigure(encoding='utf-8')
root=Path(__file__).resolve().parent
orders=pd.read_csv(root/'data/orders.csv',parse_dates=['order_datetime'])
detail=pd.read_csv(root/'data/order_category.csv',parse_dates=['order_datetime'])
categories=sorted(detail.category_l1_id.unique())
start,end=orders.order_datetime.min().date(),orders.order_datetime.max().date()
scope,partial=select_scope(orders,detail,start,end,categories,categories)
assert not partial
assert int(scope.profit.sum())==637005171695
assert int(scope.net_revenue.sum())==2916558545920
assert int(scope.profit.lt(0).sum())==32020
chosen,partial=select_scope(orders,detail,'2025-11-01','2025-11-30',[7],categories)
expected=detail.loc[detail.category_l1_id.eq(7)&detail.order_datetime.ge('2025-11-01')&detail.order_datetime.lt('2025-12-01')]
assert partial and int(chosen.profit.sum())==int(expected.profit.sum())
assert chosen.order_id.is_unique
empty,_=select_scope(orders,detail,start,end,[],categories)
assert empty.empty
cm=pd.read_csv(root/'data/category_monthly.csv')
before=cm.loc[cm.category_l1_id.eq(7)&cm.month.eq('2025-10')].iloc[0]
after=cm.loc[cm.category_l1_id.eq(7)&cm.month.eq('2025-11')].iloc[0]
_,change=bridge(before,after)
assert change==-35625334
print('Financial totals, category/date filter, empty scope and known bridge: PASS')

from streamlit.testing.v1 import AppTest
at=AppTest.from_file(str(root/'app.py'),default_timeout=90).run()
assert not at.exception, [x.message for x in at.exception]
assert len(at.metric)>=4
at.sidebar.multiselect[0].set_value([7]).run()
assert not at.exception,[x.message for x in at.exception]
assert any('سهم دسته' in x.value for x in at.info)
at.sidebar.multiselect[0].set_value([]).run()
assert not at.exception
assert any('حداقل یک دسته' in x.value for x in at.info)
at.sidebar.multiselect[0].set_value(categories).run()
at.sidebar.date_input[0].set_value((pd.Timestamp('2025-11-01').date(),pd.Timestamp('2025-11-30').date())).run()
assert not at.exception,[x.message for x in at.exception]
assert any('حداقل دو ماه' in x.value for x in at.info)
print('AppTest default, single category, empty category and one-month range: PASS')
