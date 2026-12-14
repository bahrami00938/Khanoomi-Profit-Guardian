"""Bounded capability selection and cross-stage semantic checks.

Select by typed analysis family, never by an exact Persian question string.
Existing tool-specific validators remain the final authority on supported filters.
"""

FAMILY_TOOLS={
 'shipping':{'query','shipping_cost','shipping_paid','shipping_gap','shipping_rank',
             'shipping_impact','province_shipping','scenario_shipping'},
 'returns':{'query','return_orders','return_refund','return_rank','return_impact',
            'return_restock','data_audit'},
 'discount':{'query','discount_association','discount_policy','category_discount_relation',
             'discounted_order_loss_summary','discount_profit_investigation',
             'campaign_comparison','scenario_discount','scenario_discount_relative'},
 'customers':{'query','customer_retention','customer_order_stage','customer_intervals',
              'average_order','loss_order_rank'},
 'basket':{'query','cross_sell','basket_pairs','basket_cross_sell','basket_pair_profit',
           'basket_size','basket_margin'},
 'scenario':{'query','margin_scenario','batch_margin_scenario','scenario_shipping',
             'scenario_cost','scenario_discount','scenario_discount_relative',
             'scenario_volume','target_price_cost','action_sensitivity'},
 'data_quality':{'query','data_audit','filter_consistency','urgent_review'},
}

def shortlist(intent,catalog):
    family=intent['family']
    selected=FAMILY_TOOLS.get(family)
    if selected is None:
        if family=='mixed':return dict(catalog)
        # General financial analysis still includes all general-purpose tools.
        specialist=set().union(*FAMILY_TOOLS.values())-{'query','urgent_review'}
        selected=set(catalog)-specialist
    else:selected=set(selected)
    if intent['goal']=='diagnostic':
        selected|={'query','period_profit_comparison','unit_profit_bridge',
                    'discount_profit_investigation','sales_growth_investigation'}
    if intent['goal']=='scenario':selected|=FAMILY_TOOLS['scenario']
    return {name:description for name,description in catalog.items() if name in selected}

def verify_plan(intent,plan,allowed_tools,source_question=None):
    """Reject dropped predicates or a changed report grain before calculation."""
    steps=plan.get('steps',[])
    if any(s.get('tool') not in allowed_tools for s in steps):
        raise ValueError('برنامه ابزاری خارج از قابلیت‌های انتخاب‌شده دارد.')
    if plan.get('status')!='ready':return
    contract=intent['contract']
    scenario_tools={'margin_scenario','batch_margin_scenario','scenario_shipping','scenario_cost',
        'scenario_discount','scenario_discount_relative','scenario_volume','target_price_cost','action_sensitivity'}
    association_tools={'discount_association','category_discount_relation','sales_profit_relation',
        'campaign_comparison','basket_margin','basket_pairs'}
    role=contract.get('aggregation')
    if role=='scenario' and not any(s['tool'] in scenario_tools for s in steps):
        raise ValueError('سناریوی فرضی را نمی‌توان با گزارش تاریخی جایگزین کرد.')
    if role=='association' and not any(s['tool'] in association_tools for s in steps):
        raise ValueError('گزارش یا رتبه‌بندی به‌تنهایی تحلیل رابطه نیست؛ ابزار رابطه لازم است.')
    # Specialist capability is declared separately from its incidental request
    # defaults. A full-period shipping total cannot masquerade as a product sum.
    capabilities={
        'annual':{'metrics':{'net_revenue','profit'},'dimensions':{'store'},'aggregations':{'sum','comparison'}},
        'annual_growth':{'metrics':{'net_revenue','profit'},'dimensions':{'store'},'aggregations':{'comparison','ratio'}},
        'monthly_peaks':{'metrics':{'net_revenue','profit'},'dimensions':{'month'},'aggregations':{'ranking','comparison'}},
        # AOV = arithmetic mean of order values = total net / distinct orders.
        # Both semantic descriptions name the same approved statistic.
        'average_order':{'metrics':{'net_revenue','order_count'},'dimensions':{'store'},'aggregations':{'mean','ratio'}},
        'order_status':{'metrics':{'order_count'},'dimensions':{'store'},'aggregations':{'count','ratio'}},
        'order_loss_summary':{'metrics':{'order_count','loss_amount','profit'},'dimensions':{'store'},'aggregations':{'count','sum','ratio'}},
        'discounted_order_loss_summary':{'metrics':{'order_count','loss_amount','profit'},'dimensions':{'store'},'aggregations':{'count','sum','ratio'}},
        'recent_complete_months':{'metrics':{'net_revenue','profit','quantity','margin_percent'},'dimensions':{'store','month'},'aggregations':{'sum','ratio'}},
        'return_orders':{'metrics':{'order_count'},'dimensions':{'store'},'aggregations':{'count','ratio'}},
        'return_refund':{'metrics':{'refund'},'dimensions':{'store'},'aggregations':{'sum'}},
    }
    covered=set()
    for step in steps:
        cap=capabilities.get(step['tool'])
        if cap:
            covered|=cap['metrics']
            if len(steps)==1:
                # In a scalar count the population is orders, while the result
                # is a store aggregate. This is not a request for per-order rows.
                population_count=(intent.get('goal')=='total' and
                    contract.get('aggregation')=='count' and
                    contract['dimension']=='order' and 'order_count' in contract['metrics'] and
                    step['tool'] in ('order_status','order_loss_summary','discounted_order_loss_summary','return_orders'))
                if contract['dimension'] is not None and contract['dimension'] not in cap['dimensions'] and not population_count:
                    raise ValueError('ابزار تخصصی گروه‌بندی خواسته‌شده را تولید نمی‌کند.')
                if set(contract['metrics'])-cap['metrics']:
                    raise ValueError('ابزار تخصصی شاخص خواسته‌شده را تولید نمی‌کند.')
                aggregation=contract.get('aggregation')
                if aggregation and aggregation!='unknown' and aggregation not in cap['aggregations']:
                    raise ValueError('نوع تجمیع ابزار تخصصی با درخواست متفاوت است.')
    queries=[s['request'] for s in steps if s.get('tool')=='query']
    # Dedicated tools may own their grouping/metric internally. Their existing
    # capability validators check them; do not pretend they accept query filters.
    if not queries:
        intrinsic={'order_loss_summary':{'profit_negative'},
                   'discounted_order_loss_summary':{'profit_negative'},
                   'loss_concentration':{'profit_negative'}}
        required=set(contract['conditions'])
        if required and not any(required <= (set(s.get('request',{}).get('conditions',[]))|
                    intrinsic.get(s['tool'],set())) for s in steps):
            raise ValueError('همه شرط‌های همان جمعیت باید در یک ابزار تخصصی مشترک پوشش داده شوند.')
        if 'margin_below_target' in required and contract['margin_threshold'] is not None and not any(
                required<=set(s['request']['conditions']) and s['request']['margin_threshold']==contract['margin_threshold'] for s in steps):
            raise ValueError('آستانهٔ حاشیه در ابزار تخصصی با سؤال متفاوت است.')
        for s in steps:
            if s['tool']=='count_groups':
                if 'order_count' in contract['metrics'] and s['request']['dimension']!='order':
                    raise ValueError('شمارش سفارش باید روی جمعیت سفارش باشد.')
                if 'customer_count' in contract['metrics'] and s['request']['dimension']!='customer':
                    raise ValueError('شمارش مشتری باید روی جمعیت مشتری باشد.')
        return
    requested_counts=set(contract['metrics'])&{'order_count','customer_count'}
    actual_counts={q['metric'] for q in queries if q['metric'] in ('order_count','customer_count')}
    # Distinct IDs are loaded only for the selected count metric; they are not
    # implicit fields of every money query.
    if requested_counts-actual_counts and all(s['tool']=='query' for s in steps):
        raise ValueError('شمارش یکتای درخواستی در هیچ‌یک از ابزارهای اجرا بارگذاری نمی‌شود.')
    if contract.get('aggregation')=='mean':
        from financial_request import normalized
        import re
        explicit_mean=source_question is None or bool(re.search(r'میانگین|متوسط|\bmean\b|\baverage\b',normalized(source_question)))
        standard_margin=all(q['metric']=='margin_percent' for q in queries)
        if explicit_mean or not standard_margin:
            raise ValueError('query جمع و نسبت وزنی می‌دهد، نه میانگین حسابی؛ ابزار میانگین یا اعلام محدودیت لازم است.')
    expected_dim=contract['dimension']
    population_count=(intent.get('goal')=='total' and contract.get('aggregation')=='count'
                      and expected_dim=='order' and contract['metrics']==['order_count'])
    same_grain=[q for q in queries if expected_dim is None or q.get('dimension')==expected_dim or
                population_count and q.get('dimension')=='store' and q.get('metric')=='order_count']
    if not same_grain:
        raise ValueError('گروه‌بندی برنامه با گروه‌بندی فهمیده‌شدهٔ سؤال متفاوت است.')
    required=set(contract['conditions'])
    if required and not any(required<=set(q.get('conditions',[])) for q in same_grain):
        raise ValueError('همهٔ شرط‌های سؤال باید روی یک جمعیت مشترک اعمال شوند؛ شرطی حذف یا جدا شده است.')
    if intent['goal']=='total' and expected_dim=='store' and any(q.get('dimension')!='store' for q in queries):
        raise ValueError('مجموع کل با تفکیک سفارش یا کالا جایگزین شده است.')
    if intent['goal'] in ('total','ranking','breakdown') and len(contract['metrics'])==1 and len(steps)==1:
        if same_grain[0].get('metric')!=contract['metrics'][0]:
            raise ValueError('شاخص برنامه با شاخص فهمیده‌شدهٔ سؤال متفاوت است.')
    if 'margin_below_target' in required and contract['margin_threshold'] is not None:
        if not any(q.get('margin_threshold')==contract['margin_threshold'] and
                   required<=set(q.get('conditions',[])) for q in same_grain):
            raise ValueError('آستانهٔ حاشیهٔ سود در برنامه عوض شده است.')
    if intent['goal']=='ranking':
        for key in ('direction','limit'):
            if contract[key] is not None and any(q.get(key)!=contract[key] for q in same_grain):
                raise ValueError('ترتیب یا تعداد رتبه‌بندی با سؤال سازگار نیست.')
    if contract['scope_mode']=='all_entities' and intent['relation']=='new':
        entity_fields=('product_ids','category_ids','province_ids','city_ids','customer_ids',
                       'brand_ids','supplier_ids','campaign_ids','genders')
        if any(q.get(key) for q in queries for key in entity_fields):
            raise ValueError('برنامه برای سؤال جدید فیلتر جمعیتی درخواست‌نشده اضافه کرده است.')

def verify_compiled_request(request,question):
    """Source checks after period/default compilation; no legacy full-object equality.

    A threshold or explicit entity must survive. Semantic matching of several
    steps is checked once on the complete plan, not against each isolated step.
    """
    from financial_request import margin_literal,normalized,explicit_ids
    request.checked()
    if request.operation in ('report','rank'):
        threshold=margin_literal(question)
        if threshold and ('margin_below_target' not in request.conditions or
                          request.margin_threshold!=float(threshold[1])):
            raise ValueError('آستانهٔ صریح سؤال در درخواست محاسباتی حفظ نشده است.')
    return True

def verify_source_plan(plan,question,interpretation):
    """Cross-check against ORIGINAL user text, not the model's paraphrase.

    Deterministic literal guards complement, rather than duplicate, interpretation.
    They intentionally do not invent a complete intent from a bag of keywords.
    """
    if plan['status']!='ready':return
    import re
    from financial_request import normalized,margin_literal
    text=normalized(question);steps=plan['steps']
    # A default financial total has no positive-profit restriction. A source
    # guard is necessary even when the model's contract and plan agree on the
    # same invented predicate (self-consistency is not semantic correctness).
    if interpretation.get('relation')=='new' and any(
            'profit_nonnegative' in s.get('request',{}).get('conditions',[]) for s in steps):
        if not re.search(r'سودده|سود ده|سود مثبت|غیر منفی|غیر زیان|بدون زیان|زیان ندار|زیان نداشته',text):
            raise ValueError('شرط سود غیرمنفی در سؤال درخواست نشده است؛ آن را به مجموع مالی اضافه نکن.')
    from analysis_contract import requested_jobs
    jobs=requested_jobs(question)
    diagnostic_tools={'period_profit_comparison','unit_profit_bridge','margin_decline',
        'discount_profit_investigation','sales_growth_investigation','shipping_impact',
        'return_impact','action_sensitivity','leakage_actions','urgent_review'}
    if jobs['diagnosis'] and interpretation['answer_kind']=='diagnostic' and not any(
            s['tool'] in diagnostic_tools or s['tool']=='query' and
            s['request']['operation'] in ('explain_change','compare_windows') for s in steps):
        raise ValueError('علت‌یابی با یک گزارش یا رتبه‌بندی تاریخیِ ساده پوشش داده نشده است.')
    threshold=margin_literal(text)
    queries=[s['request'] for s in steps if s['tool']=='query']
    from financial_request import expected_dimension
    requested_group=expected_dimension(question)
    explicit_breakdown=bool(re.search(r'به تفکیک|برای هر|هر یک|کدام\s+',text))
    requires_group=interpretation['answer_kind']!='scalar' or explicit_breakdown
    if requires_group and requested_group and queries and all(q['dimension']!=requested_group and
            q.get('secondary_dimension')!=requested_group and q['operation'] not in
            ('explain_change','compare_windows') for q in queries):
        raise ValueError('گروه‌بندی صریح سؤال اصلی در برنامه حذف شده است.')
    if threshold and queries and not any('margin_below_target' in q['conditions'] and
                                       q['margin_threshold']==float(threshold[1]) for q in queries):
        raise ValueError('شرط صریح حاشیهٔ سود در برنامهٔ نهایی پوشش داده نشده است.')
    # Numeric metric nouns are strong evidence only in an explicit aggregate
    # request. Incidental 'number of items' in a filter is not a count request.
    count_orders=bool(re.search(r'(?:چند|چن\s*تا|چه\s*تعداد|تعداد(?:\s*کل)?)\s+سفارش',text))
    if count_orders and interpretation['answer_kind']=='scalar':
        count_tools={'order_status','order_loss_summary','discounted_order_loss_summary','return_orders'}
        if not any(s['tool'] in count_tools or s['tool']=='count_groups' and s['request']['dimension']=='order' or s['tool']=='query' and
                   s['request']['metric']=='order_count' and s['request']['dimension']=='store' for s in steps):
            raise ValueError('سؤال تعداد یکتای سفارش را می‌خواهد؛ مبلغ فروش یا سود پاسخ آن نیست.')
    for q in queries:verify_compiled_request(__import__('financial_request').FinancialRequest(**q),question)
    if interpretation['relation']=='new' and interpretation['period']['basis'] in ('inherit','inherit_comparison'):
        raise ValueError('سؤال مستقل نمی‌تواند بازهٔ زمانی موضوع قبلی را به ارث ببرد.')
