"""Grounded scope removal, distinct from inheriting or replacing a filter."""
import re
from financial_request import normalized,explicit_ids

FIELDS={'product_ids':('کالا','محصول'),'category_ids':('دسته',),'province_ids':('استان',),
 'city_ids':('شهر',),'customer_ids':('مشتری',),'brand_ids':('برند',),
 'supplier_ids':('تامین کننده','تأمین کننده'),'campaign_ids':('کمپین',),
 'age_min':('سن','سنی'),'age_max':('سن','سنی'),'genders':('جنسیت','زن','مرد')}

def compile_clears(changes,question,history,relation):
    from conversation_state import latest_context
    from population_request import population_filters
    cleared=set(latest_context(history).get('cleared_scope_fields',[])) if relation!='new' else set()
    if not isinstance(changes,list) or len(changes)>len(FIELDS):raise ValueError('تغییر دامنه معتبر نیست.')
    for change in changes:
        if not isinstance(change,dict) or set(change)!={'field','quote'} or change['field'] not in FIELDS:
            raise ValueError('فیلد تغییر دامنه مجاز نیست.')
        quote=change['quote']
        if not isinstance(quote,str) or not quote or quote not in question:
            raise ValueError('حذف فیلتر باید شاهد صریح در پیام جاری داشته باشد.')
        text=normalized(quote)
        all_shop=bool(re.search(r'کل فروشگاه|تمام فروشگاه',text))
        if change['field']=='product_ids' and re.search(r'همه کالاها|تمام کالاها|همه محصولات|تمام محصولات',text):all_shop=True
        removal=bool(re.search(r'حذف|بردار|بدون|لغو|پاک کن',text))
        field_mentioned=any(alias in text for alias in FIELDS[change['field']])
        if not all_shop and not (removal and field_mentioned):
            raise ValueError('حذف فیلتر از شاهد پیام جاری قابل استنتاج نیست؛ حذف و مستثنا کردن یک گروه متفاوت‌اند.')
        cleared.add(change['field'])
    # A new explicit assignment supersedes a prior clearing of the same slot.
    current=population_filters(normalized(question)) or {}
    current['product_ids']=explicit_ids(normalized(question),'(?:کالا|محصول)(?:ی)?')
    current['category_ids']=explicit_ids(normalized(question),'دسته')
    for field in list(cleared):
        if current.get(field) not in (None,[]):cleared.remove(field)
    return sorted(cleared)
