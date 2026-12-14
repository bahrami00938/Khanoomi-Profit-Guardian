"""Translate explicit discount questions to reusable aggregations, not free code."""
import re

def discount_request_options(text,dimension,metric,ranking):
    options={'discount_analysis':True,'discount_state':'all','discount_min':None,'discount_max':None,
             'discount_min_exclusive':False,'discount_max_exclusive':False}
    risk=any(word in text for word in ('نامناسب','پرریسک','نیازمند بررسی','نیازمند بازبینی','بازبینی'))
    comparison=any(word in text for word in ('مقایسه','درصدهای','بازه های تخفیف','سطوح تخفیف','اثر تخفیف'))
    if comparison:
        if dimension not in ('store','product'):return None
        # A question explicitly asking for products must keep its product dimension.
        if re.search(r'(?:چه|کدام)\s*(?:کالا|محصول)',text):return None
        dimension='discount_band'
    elif 'بدون تخفیف' in text:options['discount_state']='none'
    elif any(word in text for word in ('تخفیف دار','تخفیف خورده','با تخفیف','تخفیف های زیان','تخفیف های نامناسب')):options['discount_state']='discounted'
    interval=re.search(r'تخفیف\s*(?:بین|از)?\s*(\d+(?:\.\d+)?)\s*(?:تا|الی)\s*(\d+(?:\.\d+)?)\s*(?:درصد|٪)',text)
    if interval:options.update(discount_min=float(interval[1]),discount_max=float(interval[2]))
    exact=re.search(r'تخفیف\s*(\d+(?:\.\d+)?)\s*(?:درصد|٪)',text)
    if exact:options.update(discount_min=float(exact[1]),discount_max=float(exact[1]))
    lower_pattern=r'(حداقل|بیش از|بیشتر از|بالای)\s*(\d+(?:\.\d+)?)\s*(?:درصد|٪)'
    upper_pattern=r'(حداکثر|کمتر از|زیر)\s*(\d+(?:\.\d+)?)\s*(?:درصد|٪)'
    lower=re.search(r'تخفیف\s*'+lower_pattern,text)
    upper=re.search(r'تخفیف\s*'+upper_pattern,text)
    if 'حاشیه' not in text:
        lower=lower or re.search(lower_pattern,text);upper=upper or re.search(upper_pattern,text)
    if lower:options.update(discount_min=float(lower[2]),discount_min_exclusive=lower[1]!='حداقل')
    if upper:options.update(discount_max=float(upper[2]),discount_max_exclusive=upper[1]!='حداکثر')
    if risk:
        if options['discount_min'] is None:options['discount_min']=30
        options['risk']=True
        metric='loss_amount';ranking=True
        if dimension=='store':dimension='product'
    elif 'زیان' in text and 'سود منفی' not in text:
        metric='loss_amount'
        if options['discount_state']=='all':options['discount_state']='discounted'
    elif 'مرجوعی' in text:metric='refund_quantity_percent'
    elif not any(word in text for word in ('فروش','خرید','سود','حاشیه','تعداد')):
        metric='discount_amount' if any(word in text for word in ('مبلغ','مجموع')) else 'weighted_discount_percent' if any(word in text for word in ('نرخ','درصد','میانگین','متوسط','بیشترین','کمترین')) else 'discount_amount'
        if dimension=='store' and not any(word in text for word in ('مبلغ','مجموع','چقدر','نرخ','درصد','میانگین','متوسط')):
            dimension='discount_band';metric='profit'
    if comparison:options['discount_state']='all'
    return dimension,metric,ranking,options
