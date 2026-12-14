"""One read-only aggregation engine for dimensions, metrics and bounded filters."""
from functools import lru_cache
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
import json
from hashlib import sha256
from advanced_tools import COMPONENTS,category_map

AMOUNTS=list(COMPONENTS)+['quantity','net_quantity','net_revenue','returned_quantity']
BATCH_SIZE=150000

@lru_cache(maxsize=2)
def aggregate(signature,start,end,dimension,categories,products,population='{}',secondary=None,count_metric=None):
    paths={name:Path(path) for name,path,mtime,size in signature}
    filters=json.loads(population);dimensions=[dimension]+([secondary] if secondary else [])
    discount=filters.get('discount_analysis',False)
    from discount_calculations import DISCOUNT_COLUMNS,DISCOUNT_SUMS,discount_mask,add_discount_components,add_discount_ratios,BAND_ORDER
    amounts=list(dict.fromkeys(AMOUNTS+DISCOUNT_SUMS)) if discount else AMOUNTS
    p,t=paths['products.csv'],paths['category_tree.csv']
    mapping=category_map(str(p),p.stat().st_mtime_ns,str(t),t.stat().st_mtime_ns) if categories or 'category' in dimensions else None
    columns=['order_id','product_id','order_datetime','quantity','returned_quantity',*COMPONENTS.values()]
    if discount:columns.extend(DISCOUNT_COLUMNS)
    for dim in ('province','city','customer','supplier','campaign'):
        if dim in dimensions or filters.get(dim+'_ids') or (dim=='customer' and count_metric=='customer_count'):
            columns.append(dim+'_id')
    needs_customers=bool(set(dimensions)&{'age_group','gender'} or filters.get('age_min') is not None or filters.get('age_max') is not None or filters.get('genders'))
    customers=None
    if needs_customers:
        columns.append('customer_id')
        customers=pd.read_csv(paths['customers.csv'],usecols=['customer_id','age','gender'])
        if customers.customer_id.duplicated().any():raise ValueError('کلید مشتری تکراری است؛ اتصال قابل اعتماد نیست.')
    brand_map=pd.read_csv(p).set_index('product_id').brand_id if 'brand' in dimensions or filters.get('brand_ids') else None
    columns=list(dict.fromkeys(columns))
    first,last=pd.Timestamp(start),pd.Timestamp(end)+pd.Timedelta(days=1)
    chunks=[];checked=0;distinct=[]
    for batch in pq.ParquetFile(paths['sales.parquet']).iter_batches(batch_size=BATCH_SIZE,columns=columns):
        frame=batch.to_pandas();dates=pd.to_datetime(frame.order_datetime)
        mask=dates.ge(first)&dates.lt(last)
        if categories:mask &= frame.product_id.map(mapping).isin(categories)
        if products:mask &= frame.product_id.isin(products)
        for dim in ('province','city','customer','supplier','campaign'):
            if filters.get(dim+'_ids'):mask &= frame[dim+'_id'].isin(filters[dim+'_ids'])
        if filters.get('brand_ids'):mask &= frame.product_id.map(brand_map).isin(filters['brand_ids'])
        if discount:mask &= discount_mask(frame,filters)
        frame=frame.loc[mask].rename(columns={value:key for key,value in COMPONENTS.items()}).copy()
        if needs_customers:
            frame=frame.merge(customers,on='customer_id',how='left',validate='many_to_one')
            if filters.get('age_min') is not None:frame=frame.loc[frame.age.ge(filters['age_min'])]
            if filters.get('age_max') is not None:frame=frame.loc[frame.age.le(filters['age_max'])]
            if filters.get('genders'):frame=frame.loc[frame.gender.isin(filters['genders'])]
        if frame.empty:continue
        numeric=[*COMPONENTS,'quantity','returned_quantity']
        if frame[numeric].isna().any().any() or any(not pd.api.types.is_integer_dtype(frame[name]) for name in numeric):
            raise ValueError('مبلغ و تعداد باید صحیح و بدون مقدار خالی باشند؛ محاسبه متوقف شد.')
        expected=frame.revenue-frame.cogs-frame.operating_cost-frame.refund+frame.recovered_cost+frame.shipping_charge
        if not expected.eq(frame.profit).all():raise ValueError('فرمول سود در ردیف‌های منبع تطبیق ندارد؛ نتیجه نمایش داده نمی‌شود.')
        frame['net_revenue']=frame.revenue-frame.refund
        frame['net_quantity']=frame.quantity-frame.returned_quantity
        if discount:add_discount_components(frame)
        checked+=len(frame)
        group_columns=[]
        for number,dim in enumerate(dimensions):
            key='group_'+str(number);group_columns.append(key)
            if dim in ('jalali_year','jalali_month','year'):
                days=pd.to_datetime(frame.order_datetime).dt.strftime('%Y-%m-%d')
                if dim=='year':frame[key]=days.str[:4]
                else:
                    import jdatetime
                    lookup={day:jdatetime.date.fromgregorian(date=pd.Timestamp(day).date()).strftime('%Y-%m' if dim=='jalali_month' else '%Y') for day in days.unique()}
                    frame[key]=days.map(lookup)
            elif dim=='month':frame[key]=pd.to_datetime(frame.order_datetime).dt.to_period('M').astype(str)
            elif dim=='category':
                frame[key]=frame.product_id.map(mapping)
                if frame[key].isna().any():raise ValueError('نگاشت دسته برای برخی کالاها موجود نیست.')
            elif dim=='brand':frame[key]=frame.product_id.map(brand_map).fillna('unknown')
            elif dim=='age_group':frame[key]=pd.cut(frame.age,[-1,17,24,34,44,54,64,120],labels=['0-17','18-24','25-34','35-44','45-54','55-64','65-120']).astype('string').fillna('unknown')
            elif dim=='gender':frame[key]=frame.gender.fillna('unknown')
            elif dim=='discount_band':frame[key]=frame.discount_band
            elif dim=='store':frame[key]='store'
            else:frame[key]=frame[dim+'_id'].fillna('unknown')
        frame['net_revenue']=frame.revenue-frame.refund
        frame['net_quantity']=frame.quantity-frame.returned_quantity
        chunks.append(frame.groupby(group_columns,dropna=False)[amounts].sum())
        if count_metric:
            column='order_id' if count_metric=='order_count' else 'customer_id'
            distinct.append(frame[group_columns+[column]].drop_duplicates())
    if not chunks:return [],0
    result=pd.concat(chunks).groupby(level=list(range(len(dimensions)))).sum()
    if count_metric:
        unique=pd.concat(distinct).drop_duplicates()
        result[count_metric]=unique.groupby(group_columns).size()
    result=result.reset_index()
    records=[]
    for row in result.to_dict('records'):
        groups={dim:str(row['group_'+str(i)]) if dim in ('month','year','jalali_year','jalali_month','store','age_group','gender','discount_band') or row['group_'+str(i)]=='unknown' else int(row['group_'+str(i)]) for i,dim in enumerate(dimensions)}
        key=' | '.join(str(v) for v in groups.values()) if secondary else groups[dimension]
        item={'key':key,'group_values':groups,**{name:int(row[name]) for name in amounts}}
        if discount:add_discount_ratios(item)
        if count_metric:item[count_metric]=int(row[count_metric])
        item['margin_percent']=item['profit']/item['net_revenue']*100 if item['net_revenue']>0 else None
        records.append(item)
    return records,checked

class FinancialQueryEngine:
    def __init__(self,finance):self.finance=finance

    def compare_windows(self,plan):
        from temporal_analysis import compare_windows
        return compare_windows(self,plan)

    def signature(self,plan=None):
        paths={item['file']:Path(item['path']) for item in self.finance.manifest['sources']}
        names=['sales.parquet','products.csv','category_tree.csv']
        if plan and (plan.age_min is not None or plan.age_max is not None or plan.genders or set((plan.dimension,plan.secondary_dimension))&{'age_group','gender'}):names.append('customers.csv')
        if any(name not in paths or not paths[name].is_file() for name in names):
            raise ValueError('فایل‌های اصلی داده پیدا نشدند؛ مسیر داده و اجرای نوت‌بوک را بررسی کنید.')
        return tuple((name,str(paths[name]),paths[name].stat().st_mtime_ns,paths[name].stat().st_size) for name in names)

    def period(self,plan):
        manifest=self.finance.manifest
        lower=str(pd.Timestamp(manifest['date_min']).date());upper=str(pd.Timestamp(manifest['date_max']).date())
        requested_start=plan.start_date or lower;requested_end=plan.end_date or upper
        start=max(lower,requested_start);end=min(upper,requested_end)
        if start>end:raise ValueError('بازهٔ سؤال با پوشش داده هم‌پوشانی ندارد.')
        notice='' if (start,end)==(requested_start,requested_end) else 'بازهٔ خواسته‌شده پوشش کامل ندارد؛ نتیجه فقط برای بخش موجود در داده است.'
        return start,end,notice

    def run(self,plan):
        plan.checked()
        if set(plan.conditions)&{'profit_change_negative','sales_change_positive'}:
            raise ValueError('شرط تغییر سالانه فقط در ابزار مقایسه دوره‌ها مجاز است.')
        start,end,coverage=self.period(plan)
        signature=self.signature(plan)
        population_filters={name:getattr(plan,name) for name in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids','discount_analysis','discount_state','discount_min','discount_max','discount_min_exclusive','discount_max_exclusive')}
        calendar_dimension=lambda dim:'jalali_month' if dim=='month' and plan.comparison_calendar=='jalali' else dim
        raw,count=aggregate(signature,start,end,calendar_dimension(plan.dimension),tuple(sorted(plan.category_ids)),tuple(sorted(plan.product_ids)),
            json.dumps(population_filters,sort_keys=True),calendar_dimension(plan.secondary_dimension),plan.metric if plan.metric in ('order_count','customer_count') else None)
        # Keep public dimension names stable; cached rows must never be mutated.
        rows=[{**row,'group_values':{('month' if dim=='jalali_month' else dim):value for dim,value in row['group_values'].items()},'comparison_calendar':plan.comparison_calendar,'display_calendar':plan.display_calendar} for row in raw]
        excluded=[]
        if 'month' in (plan.dimension,plan.secondary_dimension):
            from financial_summary import period_bounds
            excluded=sorted(set(row['group_values']['month'] for row in rows if period_bounds(row['group_values']['month'],plan.comparison_calendar,True)[0]<start
                or period_bounds(row['group_values']['month'],plan.comparison_calendar,True)[1]>end))
            rows=[row for row in rows if row['group_values']['month'] not in excluded]
        population=rows[:]
        mean=sum(row['net_revenue'] for row in rows)/len(rows) if rows else None
        mean_profit=sum(row['profit'] for row in rows)/len(rows) if rows else None
        scope_net=sum(row['net_revenue'] for row in rows)
        scope_margin=sum(row['profit'] for row in rows)/scope_net*100 if scope_net>0 else None
        if 'sales_up_profit_down' in plan.conditions:
            by_key={row['key']:row for row in rows};selected=[]
            for row in rows:
                previous=by_key.get(str(pd.Period(row['key'],'M')-1))
                if previous and row['net_revenue']>previous['net_revenue'] and row['profit']<previous['profit']:
                    selected.append({**row,'previous_month':previous['key'],'sales_change':row['net_revenue']-previous['net_revenue'],'profit_change':row['profit']-previous['profit']})
            rows=selected
        for condition in plan.conditions:
            if condition=='weighted_discount_high':rows=[row for row in rows if row.get('weighted_discount_percent') is not None and row['weighted_discount_percent']>=30]
            elif condition=='profit_negative':rows=[row for row in rows if row['profit']<0]
            elif condition=='profit_nonnegative':rows=[row for row in rows if row['profit']>=0]
            elif condition=='margin_below_target':rows=[row for row in rows if row['margin_percent'] is not None and row['margin_percent']<plan.margin_threshold]
            elif condition=='sales_above_average':rows=[row for row in rows if row['net_revenue']>mean]
            elif condition=='sales_below_average':rows=[row for row in rows if row['net_revenue']<mean]
            elif condition=='margin_above_scope':rows=[row for row in rows if row['margin_percent'] is not None and scope_margin is not None and row['margin_percent']>scope_margin]
            elif condition=='profit_below_average':rows=[row for row in rows if row['profit']<mean_profit]
            elif condition=='margin_below_scope':rows=[row for row in rows if row['margin_percent'] is not None and scope_margin is not None and row['margin_percent']<scope_margin]
            elif condition=='has_loss_lines':rows=[row for row in rows if row['loss_lines']>0]
            elif condition=='has_risky_lines':rows=[row for row in rows if row['risky_line_count']>0]
        # A null margin is not a sortable financial value.
        if plan.metric in ('margin_percent','weighted_discount_percent','refund_quantity_percent'):rows=[row for row in rows if row[plan.metric] is not None]
        matched=len(rows)
        if plan.operation=='rank':
            rows.sort(key=lambda row:((row[plan.metric] if plan.direction=='asc' else -row[plan.metric]),str(row['key'])))
        elif plan.dimension=='discount_band':
            from discount_calculations import BAND_ORDER
            rows.sort(key=lambda row:BAND_ORDER.index(row['group_values']['discount_band']))
        elif plan.dimension=='month':rows.sort(key=lambda row:row['key'])
        else:rows.sort(key=lambda row:(isinstance(row['key'],str),row['key']))
        displayed=rows[:plan.limit]
        if plan.rank_within_secondary:
            groups={}
            for row in rows:
                group=row['group_values'][plan.secondary_dimension]
                if len(groups.setdefault(str(group),[]))<plan.limit:groups[str(group)].append(row)
            displayed=[]
            for group,values in sorted(groups.items()):
                for rank,row in enumerate(values,1):displayed.append({**row,'rank_in_group':rank})
            displayed=displayed[:50]
        total_profit=sum(row['profit'] for row in population)
        total_net=sum(row['net_revenue'] for row in population)
        high_sales=sorted((row for row in population if mean is not None and row['net_revenue']>mean),key=lambda row:-row['net_revenue'])
        result={'dimension':plan.dimension,'metric':plan.metric,'direction':plan.direction,
            'rows':[{**row,'group_values':dict(row['group_values'])} for row in displayed], 'matched_groups':matched,'displayed_groups':len(displayed),
            'groups_checked':len(population),'lines_checked':count,'mean_net_revenue':mean,'mean_profit':mean_profit,'scope_margin_percent':scope_margin,
            'negative_groups':sum(row['profit']<0 for row in population),
            'sales_above_mean_groups':len(high_sales),'sales_above_mean_examples':[{**row,'group_values':dict(row['group_values'])} for row in high_sales[:3]],
            'scope_totals':{'net_revenue':total_net,'profit':total_profit,
                'margin_percent':total_profit/total_net*100 if total_net>0 else None},
            'excluded_partial_months':excluded,'coverage_notice':coverage,
            'effective_start':start,'effective_end':end,'conditions':list(plan.conditions),'margin_threshold':plan.margin_threshold,'secondary_dimension':plan.secondary_dimension,'rank_within_secondary':plan.rank_within_secondary}
        if plan.discount_analysis:
            from discount_calculations import DISCOUNT_SUMS,add_discount_ratios
            totals={name:sum(row[name] for row in population) for name in DISCOUNT_SUMS+['quantity']}
            add_discount_ratios(totals)
            result['scope_totals'].update(totals)
        filters={**plan.as_dict(),'effective_start':start,'effective_end':end}
        report=self.finance._advanced_envelope('query_financial_data',filters,result)
        if any(name=='customers.csv' for name,*rest in signature):
            from advanced_tools import current_hash
            path=next(Path(path) for name,path,*rest in signature if name=='customers.csv')
            digest=current_hash(str(path),path.stat().st_mtime_ns,path.stat().st_size)
            report['provenance']['analysis_source_hashes']['customers.csv']=digest
            report['provenance']['table']+=' + customers.csv'
            report['calculation_id']=sha256((report['calculation_id']+digest).encode()).hexdigest()
        report['provenance']['aggregation']='sales lines grouped by '+plan.dimension
        report['provenance']['calculator_version']='financial_query_v3_discount'
        report['calculation_id']=sha256((report['calculation_id']+'financial_query_v3_discount').encode()).hexdigest()
        if plan.discount_analysis:
            report['provenance']['discount_formulas']={
                'discount_amount':'sum((unit_list_price - unit_sale_price) * quantity), before returns',
                'weighted_discount_percent':'100 * sum(discount_amount) / sum(unit_list_price * quantity)',
                'loss_amount':'sum(-min(line_contribution_profit, 0))',
                'refund_quantity_percent':'100 * sum(returned_quantity) / sum(quantity)',
                'risky_line_count':'count(discount_rate >= .30 AND (profit < 0 OR positive-net-revenue margin < 15))'}
        report['limitations']=['محاسبات قطعی پایتون؛ مبلغ‌ها اسمی و سود از نوع مشارکتی است.',
            'بازپرداخت در فروش خالص لحاظ شده و مرجوعی به تاریخ سفارش نسبت داده شده است.',
            'علت تجاری، تقلب یا اثر علّی تخفیف از هم‌زمانی شاخص‌ها اثبات نمی‌شود.']
        return report

    def explain(self,plan):
        if len(plan.category_ids)>1:raise ValueError('برای تجزیهٔ تغییر سود، یک دسته یا کل فروشگاه را انتخاب کنید.')
        periods=[pd.Period(value,'M') for value in (plan.before_month,plan.after_month)]
        first,last=self.finance.manifest['date_min'],self.finance.manifest['date_max']
        if any(period.start_time.date()<pd.Timestamp(first).date() or period.end_time.date()>pd.Timestamp(last).date() for period in periods):
            raise ValueError('برای مقایسهٔ علت، هر دو ماه باید پوشش کامل داده داشته باشند.')
        category=plan.category_ids[0] if plan.category_ids else None
        # Existing category-level tools provide a tested waterfall and cost drill-down.
        if not plan.product_ids:
            bridge=self.finance.explain_profit_change(category,plan.before_month,plan.after_month)
            evidence=[bridge]
            factors=bridge['result']['analysis']['grouped_effects']
            negative=sorted((f for f in factors if f['profit_effect']<0),key=lambda f:f['profit_effect'])
            if negative and negative[0]['component']=='cogs':
                evidence.append(self.finance.explain_cogs_change(category,
                    str(periods[0].start_time.date()),str(periods[0].end_time.date()),
                    str(periods[1].start_time.date()),str(periods[1].end_time.date())))
            return evidence
        # The same financial definitions are used for a selected product.
        before,after=[aggregate(self.signature(),str(period.start_time.date()),str(period.end_time.date()),
            'store',tuple(plan.category_ids),tuple(plan.product_ids))[0] for period in periods]
        if not before or not after:raise ValueError('برای کالای انتخابی در هر دو ماه دادهٔ مقایسه موجود نیست.')
        before,after=before[0],after[0]
        before,after=dict(before),dict(after)
        labels=[('revenue','فروش قبل از بازپرداخت',1),('cogs','بهای کالا',-1),('operating_cost','هزینه‌های عملیاتی',-1),
            ('refund','بازپرداخت',-1),('recovered_cost','بهای بازیافتی مرجوعی',1),('shipping_charge','ارسال دریافتی',1)]
        factors=[{'component':key,'label_fa':label,'profit_effect':sign*(after[key]-before[key])} for key,label,sign in labels]
        residual=after['profit']-before['profit']-sum(f['profit_effect'] for f in factors)
        if residual:raise ValueError('جمع عوامل با تغییر سود تطبیق ندارد؛ نتیجه نمایش داده نمی‌شود.')
        result={'before':before,'after':after,'factors':factors,'bridge_residual':residual,
            'profit_change':after['profit']-before['profit'],'sales_change':after['net_revenue']-before['net_revenue']}
        return [self.finance._advanced_envelope('explain_product_change',plan.as_dict(),result)]
