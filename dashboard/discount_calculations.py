"""Discount accounting: gross price gap, weighted rate and observed line losses."""
import pandas as pd

DISCOUNT_COLUMNS=['unit_list_price','unit_sale_price','discount_rate']
DISCOUNT_SUMS=['list_amount','discount_amount','discounted_lines','all_line_count','loss_amount','loss_lines','risky_line_count','returned_quantity']
BAND_ORDER=['0','0-10','10-20','20-30','30-50','50-100']
BAND_LABELS={'0':'بدون تخفیف','0-10':'بیش از صفر تا کمتر از ۱۰٪','10-20':'۱۰ تا کمتر از ۲۰٪',
    '20-30':'۲۰ تا کمتر از ۳۰٪','30-50':'۳۰ تا کمتر از ۵۰٪','50-100':'۵۰ تا ۱۰۰٪'}

def discount_mask(frame,filters):
    rate=frame.discount_rate
    if rate.isna().any() or not rate.between(0,1).all():raise ValueError('نرخ تخفیف منبع باید بین صفر و یک و بدون مقدار خالی باشد.')
    mask=pd.Series(True,index=frame.index)
    if filters.get('discount_state')=='discounted':mask &= rate.gt(0)
    elif filters.get('discount_state')=='none':mask &= rate.eq(0)
    if filters.get('discount_min') is not None:
        value=filters['discount_min']/100
        mask &= rate.gt(value) if filters.get('discount_min_exclusive') else rate.ge(value)
    if filters.get('discount_max') is not None:
        value=filters['discount_max']/100
        mask &= rate.lt(value) if filters.get('discount_max_exclusive') else rate.le(value)
    return mask

def add_discount_components(frame):
    for column in ('unit_list_price','unit_sale_price'):
        if frame[column].isna().any() or not pd.api.types.is_integer_dtype(frame[column]):raise ValueError('قیمت‌های منبع باید صحیح و بدون مقدار خالی باشند.')
    frame['list_amount']=frame.unit_list_price*frame.quantity
    frame['discount_amount']=(frame.unit_list_price-frame.unit_sale_price)*frame.quantity
    if frame.discount_amount.lt(0).any() or not (frame.list_amount-frame.discount_amount).eq(frame.revenue).all():
        raise ValueError('مبلغ تخفیف و قیمت‌های ثبت‌شده با فروش ردیف تطبیق ندارند؛ تحلیل متوقف شد.')
    frame['discounted_lines']=frame.discount_rate.gt(0).astype('int64')
    frame['all_line_count']=1
    frame['loss_amount']=-frame.profit.clip(upper=0)
    frame['loss_lines']=frame.profit.lt(0).astype('int64')
    margin=frame.profit/frame.net_revenue.where(frame.net_revenue.gt(0))*100
    frame['risky_line_count']=(frame.discount_rate.ge(.30)&(frame.profit.lt(0)|margin.lt(15))).astype('int64')
    frame['discount_band']=pd.cut(frame.discount_rate,[0,.1,.2,.3,.5,1.00000001],right=False,
        labels=['0-10','10-20','20-30','30-50','50-100']).astype('string')
    frame.loc[frame.discount_rate.eq(0),'discount_band']='0'

def add_discount_ratios(item):
    item['weighted_discount_percent']=item['discount_amount']/item['list_amount']*100 if item['list_amount']>0 else None
    item['refund_quantity_percent']=item['returned_quantity']/item['quantity']*100 if item['quantity']>0 else None
