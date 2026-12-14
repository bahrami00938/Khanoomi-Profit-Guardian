"""Count a fully aggregated, filtered population before display truncation.

Reuses the audited query engine. No new monetary formula or generated code.
"""
import hashlib
from financial_request import FinancialRequest

DESCRIPTION=('تعداد گروه‌های منطبق پس از تجمیع و شرط‌ها: count_groups. dimension سطح جمعیت است '
    '(order/product/category/customer/province/...)، operation=report؛ خروجی یک عدد است نه فهرست. '
    'همه conditions روی همان گروه اعمال می‌شوند؛ شمارش از matched_groups قبل از limit است. '
    'برای تعداد سفارش دارای شرط مالی، dimension=order و metric=profit؛ نه store و نه order_status. '
    'بازه و فیلترهای عمومی query مجازند؛ در گروه سفارش فیلتر کالا/دسته/برند/تأمین‌کننده یا نرخ ردیفی '
    'مجاز نیست چون سود کل سفارش را ناقص می‌کند. secondary_dimension و سناریو یا وابستگی ندارد.')

def validate_request(q,step):
    q.checked()
    if q.operation!='report' or q.dimension=='store' or q.secondary_dimension:
        raise ValueError('شمارش جمعیت به سطح گروه واقعی، report و یک گروه‌بندی نیاز دارد.')
    if any((q.before_month,q.after_month,q.before_start,q.before_end,q.after_start,q.after_end)):
        raise ValueError('شمارش جمعیت پنجره مقایسه جداگانه نمی‌پذیرد.')
    if set(q.conditions)&{'profit_change_negative','sales_change_positive'}:
        raise ValueError('این ابزار شرط تغییر سالانه نمی‌پذیرد.')
    if step['years'] or step['percent'] is not None or step['target_margin'] is not None or step['bind_from'] is not None:
        raise ValueError('پارامتر اضافی سناریو یا وابستگی در شمارش مجاز نیست.')
    if q.dimension=='order' and (q.product_ids or q.category_ids or q.brand_ids or q.supplier_ids or
            q.discount_state!='all' or q.discount_min is not None or q.discount_max is not None):
        raise ValueError('سود کل سفارش نباید پس از حذف بعضی اقلام سفارش محاسبه شود.')

def run(a,q,step,question):
    validate_request(q,step)
    ev=a.engine.run(q)
    from financial_assistant import verify_result
    verify_result(q,ev)
    count=ev['result']['matched_groups']
    ev['tool']='count_financial_groups'
    ev['result']['selected_group_count']=count
    ev['provenance']['projection']='count matched groups before display limit'
    ev['calculation_id']=hashlib.sha256((ev['calculation_id']+':count_groups_v1').encode()).hexdigest()
    labels={'order':'سفارش','product':'کالا','customer':'مشتری','category':'دسته',
        'province':'استان','city':'شهر','month':'ماه','brand':'برند','supplier':'تأمین‌کننده'}
    label=labels.get(q.dimension,'گروه')
    answer=f'**{count:,} {label}** با تمام شرط‌های سؤال منطبق است.'
    answer+=' شمارش روی تمام گروه‌های بررسی‌شده و پیش از محدودیت نمایش انجام شده است.'
    if q.dimension=='order':answer+=' سود همهٔ اقلام هر سفارش ابتدا جمع شده و هر سفارش فقط یک بار شمارش شده است.'
    if 'sales_above_average' in q.conditions:
        answer+=f" فروش بالا یعنی بیشتر از میانگین همان جمعیت ({ev['result']['mean_net_revenue']:,.2f} واحد)."
    from calendar_utils import to_jalali
    import pandas as pd
    start,end=ev['result']['effective_start'],ev['result']['effective_end']
    show=lambda s:to_jalali(pd.Timestamp(s).date()) if q.display_calendar=='jalali' else s
    answer+='\n\nبازه: '+show(start)+' تا '+show(end)+(' شمسی.' if q.display_calendar=='jalali' else ' میلادی.')
    return {'status':'answered','question':question,'answer':answer,'request_plan':q.as_dict(),
        'evidence':[ev],'evidence_run_ids':[ev['run_id']],
        'verified_facts':[{'شاخص':'تعداد '+label+' منطبق','مقدار':count}]}
