"""Explicit population filters; no guessed geographic lookup or inferred birth date."""
import re

def population_filters(text):
    result={name:[] for name in ('province_ids','city_ids','customer_ids','genders','brand_ids','supplier_ids','campaign_ids')}
    result.update(age_min=None,age_max=None,secondary_dimension=None)
    for word,key in [('استان','province_ids'),('شهر','city_ids'),('مشتری','customer_ids')]:
        result[key]=[int(x) for x in re.findall(word+r'(?:\s*با)?\s*(?:کد|شماره)?\s*(\d+)\b',text)]
        # A named location cannot be mapped to an anonymized ID using this dataset.
        tails=list(re.finditer(word+r'\s+([^\s؟،.]+)',text))
        allowed=('ها','هایی','های','کد','شماره','با','چه','کدام','بیشترین','کمترین','و','به','در','مشخص','یکتا','دارند','داشته','دارد','است','بوده','خرید','ثبت')
        if key=='customer_ids':allowed+=('پرداخت','پرداخته','دریافت','پوشش','پوشانده')
        for tail in tails:
            # Ranking positions describe groups, not named geographic filters.
            # Parse the phrase structure rather than treating every unknown next
            # word as a city/province name. Explicit unknown names still fail.
            ranking_position=re.match(r'(?:ابتدای|انتهای|صدر|ته|بالای|پایین)\s+(?:رتبه\s*بندی|فهرست|جدول|لیست)\b',text[tail.start(1):])
            if tail[1] not in allowed and not tail[1].isdigit() and not ranking_position:return None
    match=re.search(r'(?:بین\s*)?(\d{1,3})\s*(?:تا|الی|و|-)\s*(\d{1,3})\s*سال',text)
    if not match:match=re.search(r'(?:سنی|سنین|سن)\s*(\d{1,3})\s*(?:تا|الی|و|-)\s*(\d{1,3})\b',text)
    if match:result.update(age_min=int(match[1]),age_max=int(match[2]))
    else:
        exact=re.search(r'(?:سن\s*)?(\d{1,3})\s*ساله',text)
        if not exact:exact=re.search(r'سن\s*(\d{1,3})\s*سال\b',text)
        if not exact:exact=re.search(r'(?:افراد|مشتریان|زنان|مردان)\s*(\d{1,3})\s*سال\b',text)
        if exact:result.update(age_min=int(exact[1]),age_max=int(exact[1]))
        match=re.search(r'(?:بالای|بیشتر از)\s*(\d{1,3})\s*سال',text)
        if match:result['age_min']=int(match[1])+1
        match=re.search(r'(?:زیر|کمتر از)\s*(\d{1,3})\s*سال',text)
        if match:result['age_max']=int(match[1])-1
    if re.search(r'\b(?:زنان|خانم|خانمها|زن|خانم ها)\b',text):result['genders']=['F']
    if re.search(r'\b(?:مردان|آقایان|مرد)\b',text):result['genders'].append('M')
    for word,key in [('برند','brand_ids'),('ت[اأ]مین کننده','supplier_ids'),('کمپین','campaign_ids')]:
        result[key]=[int(x) for x in re.findall(word+r'\s*(?:کد|شماره)?\s*(\d+)\b',text)]
    return result
