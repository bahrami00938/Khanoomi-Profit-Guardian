"""Focused project pages: leakage, suspicious cases, causes and review actions."""
import json
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from tables import render as table,fa
from calendar_utils import to_jalali
from monthly_intent import display_month
from project_analysis import leakage_report,suspicious_orders,complete_months,cause_report,default_pair,corrective_actions,RULES

def amount(value):return fa(f'{value:,.0f}')
def month_label(value):return fa(display_month(value,'gregorian','jalali'))
def period_note(start,end,partial):
    st.caption('بازه: '+fa(to_jalali(pd.Timestamp(start).date()))+' تا '+fa(to_jalali(pd.Timestamp(end).date()))+' شمسی؛ '+('سهم دسته‌های منتخب در سفارش‌ها' if partial else 'تمام اقلام سفارش‌ها')+'؛ مبلغ‌ها به «واحد».')

def evidence(title,result,key,start,end,categories,manifest):
    with st.expander('محاسبات و منبع همین گزارش'):
        st.caption('محاسبات پایتون، دادهٔ محلی، دسترسی فقط‌خواندنی. تغییر دادهٔ اصلی، نیازمند بازسازی خروجی‌های تحلیل است.')
        payload=dict(report=title,filters=dict(start_date=str(start),end_date=str(end),category_ids=list(map(int,categories))),
            formula_version=manifest.get('formula_version'),sources=manifest.get('sources',[]),result=result)
        st.json({'filters':payload['filters'],'formula_version':payload['formula_version']})
        st.download_button('دانلود شواهد محاسبات',json.dumps(payload,ensure_ascii=False,indent=2,default=str,allow_nan=False),file_name=key+'.json',mime='application/json',key='project_evidence_'+key)

def plot(fig):
    fig.update_layout(font=dict(family='Vazirmatn, Tahoma',color='#29445f'),paper_bgcolor='white',plot_bgcolor='white',height=350,margin=dict(l=25,r=35,t=35,b=45),showlegend=False,yaxis_title='میلیون واحد')
    st.plotly_chart(fig,width='stretch',config={'displayModeBar':False})

def render_revenue_integrity(report=None):
    with st.container(border=True):
        st.markdown('**نشت درآمد احتمالی · کنترل ثبت فروش**')
        if report is None:
            st.caption('هنوز بررسی نشده؛ با دکمهٔ «شروع بررسی تخفیف و نشت سود» کنترل ثبت فروش را اجرا کنید.')
            return
        checks=report['checks']
        a,b=st.columns(2)
        a.metric('ردیف دارای مغایرت مبلغ فروش',amount(checks['revenue_price']))
        b.metric('ردیف دارای مغایرت نرخ تخفیف با قیمت',amount(checks['discount_rate_price']))
        if checks['revenue_price'] or checks['discount_rate_price']:
            st.warning('نشانهٔ مغایرت در ثبت درآمد وجود دارد؛ صحت قیمت، تخفیف و سند فروش باید بررسی شود. این نتیجه اثبات وصول‌نشدن وجه یا تقلب نیست.')
            examples=[x for x in report['anomaly_examples'] if x.get('reason') in (RULE_REVENUE,RULE_DISCOUNT)]
            if examples:
                table(pd.DataFrame(examples).rename(columns={'order_id':'سفارش','line_number':'ردیف','product_id':'کالا','reason':'دلیل بررسی'}),220)
        else:
            st.success('در کنترل‌های مبلغ فروش و نرخ تخفیف با قیمت، مغایرتی پیدا نشد.')
        st.caption('کنترل مبلغ فروش: تعداد × قیمت فروش واحد، در برابر فروش ثبت‌شده. کنترل نرخ تخفیف: قیمت لیست × (۱ − نرخ تخفیف)، در برابر قیمت فروش با تحمل گردکردن یک واحد. یک ردیف ممکن است در هر دو شاخص باشد؛ تعدادها را جمع نزنید.')
        st.write('**نشت درآمد قطعی و مبلغ قابل‌بازیابی: قابل تعیین نیست.** اسناد وصول وجه، مبلغ مورد انتظار صورتحساب و قواعد مجاز تخفیف در این گزارش موجود نیستند. نبود مغایرت داخلی، نبود نشت درآمد را ثابت نمی‌کند.')

from revenue_leakage import RULE_NAMES as _REVENUE_RULE_NAMES
RULE_REVENUE=_REVENUE_RULE_NAMES['revenue_price']
RULE_DISCOUNT=_REVENUE_RULE_NAMES['discount_rate_price']

def leakage_date_presets(earliest,latest):
    from calendar_utils import from_jalali
    from datetime import timedelta
    presets={'کل دورهٔ داده':(earliest,latest)}
    for year in range(int(to_jalali(earliest)[:4]),int(to_jalali(latest)[:4])+1):
        first=max(earliest,from_jalali(f'{year}/01/01'))
        last=min(latest,from_jalali(f'{year+1}/01/01')-timedelta(days=1))
        presets['سال '+fa(str(year))]=(first,last)
    presets['بازهٔ دلخواه']=None
    return presets

def choose_leakage_dates(presets):
    dates=presets[st.session_state.leakage_date_preset]
    if dates:
        st.session_state.leakage_filter_start=to_jalali(dates[0])
        st.session_state.leakage_filter_end=to_jalali(dates[1])
    st.session_state.pop('leakage_filter_error',None)

def apply_leakage_filters(earliest,latest):
    from calendar_utils import from_jalali
    try:
        first=from_jalali(st.session_state.leakage_filter_start)
        last=from_jalali(st.session_state.leakage_filter_end)
        selected=st.session_state.leakage_filter_categories
        if first>last:raise ValueError('تاریخ شروع باید قبل از پایان باشد.')
        if first<earliest or last>latest:raise ValueError('بازه خارج از پوشش داده است.')
        if not selected:raise ValueError('حداقل یک دسته را انتخاب کنید.')
        st.session_state.effective_dates=(first,last)
        st.session_state.jalali_start=to_jalali(first)
        st.session_state.jalali_end=to_jalali(last)
        st.session_state.categories=selected
        presets=leakage_date_presets(earliest,latest)
        st.session_state.leakage_date_preset=next((k for k,v in presets.items() if v==(first,last)),'بازهٔ دلخواه')
        st.session_state.leakage_run_requested=True
        st.session_state.pop('leakage_filter_error',None)
    except ValueError as error:
        st.session_state.leakage_filter_error=str(error)

def render_leakage(scope,partial,start,end,categories,manifest,scope_id=None,all_categories=None):
    import importlib
    import leakage_workbench_view
    importlib.reload(leakage_workbench_view)
    leakage_workbench_view.render(scope,partial,start,end,categories,manifest,scope_id,all_categories)


def render_suspects(scope,orders,partial,start,end,categories,all_categories,manifest,scope_id,root):
    import importlib
    import suspicion_view
    importlib.reload(suspicion_view)
    return suspicion_view.render(scope,orders,partial,start,end,categories,all_categories,manifest,scope_id,root)

def render_legacy_suspects(scope,orders,partial,start,end,categories,all_categories,manifest,scope_id,root):
    st.subheader('فهرست اقلام مشکوک و نیازمند بررسی')
    st.write('هر مورد همراه دلیل قاعده‌محور نمایش داده می‌شود. سود منفی، حاشیهٔ پایین یا مغایرت، علامت بررسی است؛ اثبات تخلف یا تقلب نیست.')
    period_note(start,end,partial)
    refresh=st.button('بررسی و به‌روزرسانی فهرست',key='project_refresh_suspects',type='primary',use_container_width=True)
    if refresh:
        with st.spinner('کنترل سود، حاشیه، بازپرداخت و تطبیق مالی سفارش‌ها…'):
            rows,rules=suspicious_orders(scope,partial)
        st.success('فهرست با تاریخ و دسته‌های فعال دوباره بررسی شد.')
    else:
        rows,rules=suspicious_orders(scope,partial)
    st.caption('فهرست با تغییر فیلترها خودکار به‌روز می‌شود؛ دکمهٔ بالا همان محدوده را دوباره بررسی می‌کند. برای جزئیات، سفارش را از کادر انتخاب کنید.')
    selected=st.multiselect('دلیل مورد بررسی',rules,default=rules,format_func=lambda x:RULES[x],key='project_risk_rules')
    selected_rows=rows.loc[rows.rule_codes.map(lambda codes:any(code in codes.split(',') for code in selected))]
    a,b=st.columns(2);a.metric('تعداد موارد مطابق دلایل انتخابی',amount(len(selected_rows)));b.metric('مبلغ زیان موارد منفی این فهرست',amount(selected_rows.loss_amount.sum()))
    cols=['order_id','order_datetime','net_revenue','profit','margin_percent','reason']
    display=selected_rows[cols].copy()
    days=pd.to_datetime(display.order_datetime).dt.strftime('%Y-%m-%d')
    lookup={d:to_jalali(pd.Timestamp(d).date()) for d in days.unique()}
    display['order_datetime']=days.map(lookup)
    labels={'order_id':'کد سفارش','order_datetime':'تاریخ شمسی','net_revenue':'فروش خالص','profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','reason':'دلیل بررسی'}
    if selected_rows.empty:st.info('با دلایل و فیلترهای فعلی، موردی یافت نشد.')
    else:
        choices=selected_rows.head(100).order_id.astype(int).tolist()
        order_id=st.selectbox('انتخاب سفارش برای مشاهدهٔ اجزای مالی',choices,key='project_order_detail')
        with st.expander('فهرست سفارش‌ها و دانلود',expanded=False):
            table(display.head(100).rename(columns=labels),360)
            st.caption('نمایش حداکثر ۱۰۰ مورد؛ فایل دانلود تمام موارد منطبق را دارد. ترتیب: مغایرت فرمول و بازپرداخت غیرعادی، سپس سود منفی و مبلغ زیان.')
            st.download_button('دانلود تمام موارد منطبق',display.rename(columns=labels).to_csv(index=False).encode('utf-8-sig'),file_name='suspicious_orders.csv',mime='text/csv',key='project_suspects_csv')
        if partial:
            chosen=selected_rows.loc[selected_rows.order_id.eq(order_id)].iloc[0]
            st.info('سود سهم دسته‌های منتخب در این سفارش: '+amount(chosen.profit)+' واحد. اجزای زیر مربوط به تمام سفارش و با دامنه‌ای متفاوت‌اند.')
        row=orders.loc[orders.order_id.eq(order_id)].iloc[0]
        charge=int(row.allocated_shipping_charge)
        parts=[('فروش پس از تخفیف',int(row.revenue)),('بهای کالا',-int(row.cogs)),('هزینه‌های عملیاتی',-int(row.operating_cost)),('بازپرداخت',-int(row.refund)),('بهای بازیافتی',int(row.recovered_cost)),('ارسال دریافتی تسهیم‌شده',charge)]
        table(pd.DataFrame(parts,columns=['جزء تمام سفارش','اثر بر سود']),260)
        residual=int(row.profit)-sum(value for _,value in parts)
        st.caption('سود ثبت‌شدهٔ تمام سفارش: '+amount(row.profit)+' واحد؛ اختلاف با جمع اجزا: '+amount(residual)+' واحد.')
    with st.expander('بررسی تخفیف‌های نامناسب با شواهد ردیفی',expanded=True):
        st.caption('قاعده: تخفیف حداقل ۳۰٪ همراه سود منفی یا حاشیهٔ کمتر از ۱۵٪. این آستانه‌ها برای غربالگری‌اند و تخفیف بهینه یا اثر علّی تخفیف نیستند. تاریخ و دسته‌ها از فیلترهای اصلی می‌آیند.')
        if st.button('محاسبهٔ موارد تخفیف نیازمند بازبینی',key='project_discount_scan'):
            from tools import FinancialTools
            scopes=[None] if set(categories)==set(all_categories) else list(categories)
            with st.spinner('بررسی ردیف‌های فروش با فیلترهای انتخابی…'):
                try:
                    backend=FinancialTools();reports=[backend.inspect_category_sales(int(c) if c is not None else None,str(start),str(end),'discount',30) for c in scopes]
                    st.session_state.project_discount_reports={'scope_id':scope_id,'reports':reports}
                except ValueError as error:st.error(str(error))
        saved=st.session_state.get('project_discount_reports')
        if saved and saved['scope_id']==scope_id:
            from advanced_panel import show_report
            for report in saved['reports']:show_report(report)
    with st.expander('ثبت نتیجهٔ بررسی انسانی'):
        from advanced_panel import render_tracking
        render_tracking(orders,root)
    evidence('اقلام مشکوک',{'matched_orders':len(selected_rows),'rules':[RULES[c] for c in selected],'target_margin':15,'fraud_proven':False},'suspects',start,end,categories,manifest)

def render_cause(monthly,start,end,categories,all_categories,manifest,scope_id):
    st.subheader('گزارش علت تغییر سود')
    st.write('دو ماه کامل را مقایسه کنید؛ سهم عوامل حسابداری و اقدام پیشنهادی در همان دامنه محاسبه می‌شود.')
    months=complete_months(monthly,start,end,manifest['date_min'],manifest['date_max'])
    if len(months)<2:
        st.session_state.pop('project_cause_report',None);st.info('برای گزارش علت، حداقل دو ماه کامل در فیلتر تاریخ انتخاب کنید.');return
    pair=default_pair(monthly,categories,months)
    a,b=st.columns(2)
    before=a.selectbox('ماه مبنا',months[:-1],index=months[:-1].index(pair[0]),format_func=month_label,key='project_cause_before')
    after_choices=[m for m in months if m>before]
    preferred=pair[1] if pair[1] in after_choices else after_choices[-1]
    after=b.selectbox('ماه مقایسه',after_choices,index=after_choices.index(preferred),format_func=month_label,key='project_cause_after')
    st.caption('مقایسه بر اساس مرز ماه‌های میلادی دیتاست است؛ بازهٔ دقیق هر ماه به شمسی نمایش داده می‌شود. دسته‌ها از فیلتر اصلی‌اند.')
    saved=st.session_state.get('project_cause_report')
    if saved and (saved['scope_id']!=scope_id or saved['report']['before_month']!=before or saved['report']['after_month']!=after):
        st.session_state.pop('project_cause_report',None);saved=None
    if st.button('محاسبهٔ علت تغییر سود',key='project_run_cause',type='primary'):
        try:
            report=cause_report(monthly,categories,before,after)
            saved={'scope_id':scope_id,'report':report};st.session_state.project_cause_report=saved
        except ValueError as error:st.error(str(error))
    if not saved:
        st.info('دو دوره را انتخاب و «محاسبهٔ علت تغییر سود» را بزنید؛ تحلیل و پیشنهادهای مرتبط، زیر همین بخش نمایش داده می‌شوند.');return
    r=saved['report'];a,b=st.columns(2);a.metric('تغییر فروش خالص',amount(r['sales_change']));b.metric('تغییر سود مشارکتی',amount(r['profit_change']))
    factors=pd.DataFrame(r['factors']);negative=factors.loc[factors['اثر بر سود'].lt(0)].sort_values('اثر بر سود')
    if not negative.empty:
        row=negative.iloc[0];st.write('بزرگ‌ترین عامل کاهندهٔ حسابداری: **'+row['عامل']+'** با اثر **'+amount(row['اثر بر سود'])+' واحد** بر تغییر سود.')
    else:st.write('در این مقایسه عامل با اثر منفی بر تغییر سود وجود ندارد.')
    table(factors,300)
    plot(go.Figure(go.Waterfall(x=factors['عامل'].tolist()+['تغییر کل سود'],y=(factors['اثر بر سود']/1e6).tolist()+[r['profit_change']/1e6],measure=['relative']*len(factors)+['total'],increasing={'marker':{'color':'#22998c'}},decreasing={'marker':{'color':'#d36c88'}},totals={'marker':{'color':'#5369ac'}})))
    st.success('جمع اثر عوامل با تغییر سود برابر است؛ اختلاف تطبیق: '+amount(r['residual'])+' واحد.')
    st.caption('اثر منفی افزایش هزینه بر سود، به معنی کاهش مبلغ هزینه نیست. این تجزیه، علت تجاری یا اثر علّی تخفیف و تورم را اثبات نمی‌کند.')
    evidence('گزارش علت',r,'cause',start,end,categories,manifest)
    return r

def render_cause_and_actions(scope,partial,monthly,start,end,categories,all_categories,manifest,scope_id):
    report=render_cause(monthly,start,end,categories,all_categories,manifest,scope_id)
    if report is not None:
        st.divider()
        render_proposals(scope,partial,start,end,categories,manifest,scope_id)

def render_proposals(scope,partial,start,end,categories,manifest,scope_id):
    st.subheader('پیشنهاد اصلاح بر اساس شواهد')
    st.write('پیشنهادها برای بررسی و تصمیم مسئول مالی‌اند. این بخش هیچ پرداخت، تغییر قیمت یا تغییری در داده‌های مالی اجرا نمی‌کند.')
    period_note(start,end,partial);r=leakage_report(scope,partial)
    saved=st.session_state.get('project_cause_report')
    cause=saved['report'] if saved and saved['scope_id']==scope_id else None
    if cause:st.info('مبنای پیشنهادها، گزارش علت از '+month_label(cause['before_month'])+' به '+month_label(cause['after_month'])+' است. مبلغ‌ها اثر بر تغییر سودند؛ سود قابل بازیابی تضمینی نیستند.')
    else:st.caption('مبنای فعلی، فشارهای مالی در بازه و دسته‌های منتخب است. برای پیشنهادهای مربوط به تغییر سود، ابتدا گزارش علت را محاسبه کنید.')
    actions=corrective_actions(r,cause)
    for i,action in enumerate(actions,1):
        with st.container(border=True):
            st.markdown('**'+fa(i)+'. '+action['title']+'**')
            st.write(action['reason']+': **'+amount(action['amount'])+' واحد**')
            st.write('اقدام پیشنهادی: '+action['action']);st.caption(action['caution'])
    if not actions:st.success('در دامنهٔ فعلی، موردی منطبق با قواعد پیشنهادهای مالی یافت نشد؛ این نتیجه تضمین نبود همهٔ مشکلات کسب‌وکار نیست.')
    st.caption('این موارد ممکن است هم‌پوشانی داشته باشند؛ مبلغ‌ها را جمع نزنید. درصد صرفه‌جویی، موفقیت تغییر قیمت یا اثر تقاضا از این گزارش قابل تضمین نیست.')
    st.download_button('دانلود پیشنهادها و مبنای آن‌ها',json.dumps({'actions':actions,'cause':cause,'scope_id':scope_id},ensure_ascii=False,indent=2,default=str),file_name='corrective_actions.json',mime='application/json',key='project_actions_download')
    evidence('پیشنهاد اصلاح',{'actions':actions,'cause':cause},'actions',start,end,categories,manifest)


def render_campaign(start,end,categories,all_categories,manifest,scope_id,scope,partial):
    st.subheader('عملکرد مالی کمپین‌ها')
    st.write('مقایسهٔ فروش، سود، تخفیف و مرجوعی بر اساس کد کمپین ثبت‌شده در داده؛ بدون طراحی یا اجرای کمپین.')
    period_note(start,end,partial)
    st.caption('کد مثبت یعنی دارای کد کمپین؛ صفر یعنی بدون کمپین و مقدار خالی یعنی نامشخص. نام کمپین و گروه کنترل در این گزارش موجود نیست؛ این مقایسه اثر علّی کمپین را اثبات نمی‌کند.')
    if st.button('محاسبهٔ عملکرد کمپین‌ها',key='project_run_campaign',type='primary'):
        try:
            with st.spinner('بررسی ردیف‌های فروش و تطبیق محاسبات کمپین‌ها…'):
                from financial_query import aggregate
                from data_sources import resolve_manifest_sources
                resolved=resolve_manifest_sources(manifest,Path(__file__).parent/'data')
                paths={item['file']:Path(item['path']) for item in resolved['sources']}
                if any(not paths[name].is_file() for name in ('sales.parquet','products.csv','category_tree.csv')):raise ValueError('فایل‌های اصلی داده پیدا نشدند؛ مسیر داده را بررسی کنید.')
                signature=tuple((name,str(paths[name]),paths[name].stat().st_mtime_ns,paths[name].stat().st_size) for name in ('sales.parquet','products.csv','category_tree.csv'))
                rows,checked=aggregate(signature,str(start),str(end),'campaign',tuple(sorted(categories)) if partial else (),(),json.dumps({'discount_analysis':True}),count_metric='order_count')
                if sum(r['net_revenue'] for r in rows)!=int(scope.net_revenue.sum()) or sum(r['profit'] for r in rows)!=int(scope.profit.sum()):
                    raise ValueError('جمع کمپین‌ها با دادهٔ آماده‌شده تطبیق ندارد؛ ابتدا خروجی‌های تحلیل را بازسازی کنید.')
                st.session_state.project_campaign_report={'scope_id':scope_id,'rows':rows,'lines_checked':checked}
        except (ValueError,OSError,KeyError) as error:st.error(str(error));st.session_state.pop('project_campaign_report',None)
    saved=st.session_state.get('project_campaign_report')
    if not saved or saved['scope_id']!=scope_id:
        st.info('برای تهیهٔ گزارش در فیلترهای فعلی، دکمهٔ محاسبه را بزنید. این گزارش به مدل زبانی درخواست نمی‌فرستد.');return
    rows=saved['rows']
    if not rows:st.info('در این محدوده ردیفی یافت نشد.');return
    frame=pd.DataFrame(rows).sort_values('net_revenue',ascending=False)
    label=lambda key: 'نامشخص' if key=='unknown' else ('بدون کمپین' if key==0 else 'کد کمپین '+fa(key))
    frame['campaign_label']=frame['key'].map(label)
    a,b,c=st.columns(3)
    a.metric('فروش خالص کل دامنه',amount(frame.net_revenue.sum()));b.metric('سود مشارکتی کل دامنه',amount(frame.profit.sum()));c.metric('ردیف فروش بررسی‌شده',amount(saved['lines_checked']))
    st.success('جمع فروش خالص و سود تمام کدهای کمپین با گزارش اصلی همین فیلترها تطبیق دارد.')
    columns={'campaign_label':'کمپین','order_count':'تعداد سفارش متمایز','net_revenue':'فروش خالص','profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','discount_amount':'مبلغ تخفیف','weighted_discount_percent':'تخفیف وزنی درصد','refund':'بازپرداخت','refund_quantity_percent':'نرخ مرجوعی تعدادی درصد'}
    table(frame[list(columns)].rename(columns=columns),400)
    st.caption('حاشیه سود = سود ÷ فروش خالص؛ تخفیف وزنی = مبلغ تخفیف ÷ قیمت لیست کل؛ نرخ مرجوعی = تعداد مرجوعی ÷ تعداد فروش. نسبت با مخرج غیرمثبت تعریف نمی‌شود. مبلغ تخفیف قبل از مرجوعی است. شمار سفارش‌ها میان کدها الزاماً جمع‌پذیر نیست.')
    choice=st.radio('شاخص نمودار',['فروش خالص','سود مشارکتی'],horizontal=True,key='project_campaign_metric')
    metric='net_revenue' if choice=='فروش خالص' else 'profit'
    top=frame.sort_values(metric,ascending=False).head(12)
    plot(go.Figure(go.Bar(x=top.campaign_label,y=top[metric]/1e6,marker_color=['#cc7650' if v>=0 else '#b94f70' for v in top[metric]])))
    st.caption('نمودار حداکثر ۱۲ گروه برتر بر اساس شاخص منتخب را نشان می‌دهد؛ جدول و فایل خروجی شامل همهٔ کدها هستند.')
    flagged=frame.loc[frame.profit.lt(0)|frame.margin_percent.lt(15)]
    st.markdown('**کمپین‌های نیازمند بازبینی مالی**')
    if flagged.empty:st.write('هیچ گروهی با سود منفی یا حاشیهٔ سود کمتر از هدف ۱۵٪ یافت نشد.')
    else:
        table(flagged[list(columns)].rename(columns=columns),300)
        st.write('پیشنهاد بررسی: بهای تأمین، هزینه‌های تسهیم‌شده، تخفیف و بازپرداخت این گروه‌ها را کنترل کنید. حاشیهٔ کمتر از هدف الزاماً زیان نیست و مقایسهٔ خام، بازده افزایشی کمپین را مشخص نمی‌کند.')
    st.download_button('دانلود جدول کامل کمپین‌ها',frame[list(columns)].rename(columns=columns).to_csv(index=False).encode('utf-8-sig'),file_name='campaign_performance.csv',mime='text/csv',key='project_campaign_download')
    evidence('عملکرد مالی کمپین‌ها',{'rows':rows,'lines_checked':saved['lines_checked'],'reconciled':True,'causal_effect_proven':False},'campaign',start,end,categories,manifest)


def render_revenue_leakage_detail(scope,partial,start,end,categories,manifest,scope_id):
    st.divider()
    st.markdown('**بررسی تفصیلی تخفیف و سود**')
    st.caption('فقط‌خواندنی؛ روی همهٔ ردیف‌های بازه و دسته‌های انتخاب‌شده، بدون مصرف مدل زبانی.')
    saved=st.session_state.get('project_revenue_leakage')
    scope_changed=bool(saved and saved['scope_id']!=scope_id)
    run_clicked=st.button('شروع بررسی تخفیف و نشت سود',key='project_run_revenue_leakage',type='primary',use_container_width=True)
    if scope_changed:
        st.caption('فیلترها تغییر کرده‌اند؛ گزارش تفصیلی با محدودهٔ جدید دوباره محاسبه می‌شود.')
    requested=st.session_state.pop('leakage_run_requested',False)
    if run_clicked or scope_changed or requested:
        try:
            with st.spinner('بررسی قیمت، تخفیف، مرجوعی، سود و کلید یکتای ردیف‌ها…'):
                from revenue_leakage import scan_revenue_leakage
                from data_sources import resolve_manifest_sources
                resolved=resolve_manifest_sources(manifest,Path(__file__).parent/'data')
                paths={item['file']:Path(item['path']) for item in resolved['sources']}
                signature=tuple((name,str(paths[name]),paths[name].stat().st_mtime_ns,paths[name].stat().st_size) for name in ('sales.parquet','products.csv','category_tree.csv'))
                report=scan_revenue_leakage(signature,str(start),str(end),tuple(sorted(map(int,categories))))
                st.session_state.project_revenue_leakage={'scope_id':scope_id,'report':report,'sources':resolved}
        except (ValueError,OSError,KeyError) as error:
            st.session_state.pop('project_revenue_leakage',None);st.error(str(error))
    saved=st.session_state.get('project_revenue_leakage')
    if not saved or saved['scope_id']!=scope_id:
        render_revenue_integrity()
        st.caption('برای دریافت نتیجهٔ تفصیلی، «شروع بررسی تخفیف و نشت سود» را بزنید. جزئیات سفارش‌ها در بخش‌های بازشدنی پایین قرار دارند.');return
    report=saved['report']
    try:
        current_signature=tuple((name,path,Path(path).stat().st_mtime_ns,Path(path).stat().st_size) for name,path,stamp,size in report['source_signature'])
    except OSError:
        st.info('منبع داده در دسترس نیست؛ مسیر فایل‌ها را بررسی کنید.');return
    if list(current_signature)!=report['source_signature']:
        st.info('منبع داده تغییر کرده است؛ گزارش جامع را دوباره محاسبه کنید.');return
    t=report['totals']
    render_revenue_integrity(report)
    from revenue_leakage import RULE_NAMES
    names={**RULE_NAMES,'duplicate_extra_lines':'ردیف اضافه با کلید تکراری سفارش و شماره ردیف'}
    with st.expander('کنترل صحت داده و تطبیق مالی',expanded=any(report['checks'].values())):
        table(pd.DataFrame([{'کنترل':names[k],'تعداد ردیف مغایر':v} for k,v in report['checks'].items()]),300)
        st.caption('کنترل‌ها روی ردیف‌های همین دامنه‌اند؛ ممکن است یک ردیف چند مغایرت داشته باشد. کلید ردیف، ترکیب order_id و line_number است؛ تکرار خود شمارهٔ سفارش طبیعی است.')
        if report['anomaly_examples']:table(pd.DataFrame(report['anomaly_examples']).rename(columns={'order_id':'سفارش','line_number':'ردیف سفارش','product_id':'کالا','reason':'دلیل بررسی'}),250)
    compatible=t['net_revenue']==int(scope.net_revenue.sum()) and t['profit']==int(scope.profit.sum())
    if any(report['checks'].values()) or not compatible or t['revenue_bridge_residual'] or t['profit_bridge_residual']:
        st.error('کنترل صحت یا تطبیق مالی ناموفق است؛ نتیجهٔ مالی تفصیلی قابل اتکا نیست. مغایرت‌ها و به‌روز بودن خروجی‌های آماده‌سازی داده بررسی شوند.')
        evidence('مغایرت گزارش نشت درآمد و سود',report,'revenue_leakage',start,end,categories,saved['sources']);return
    st.success('فرمول‌های درآمد و سود، کلید یکتای ردیف و جمع فروش و سود با گزارش اصلی همین فیلترها تطبیق دارند.')
    with st.expander('مسیر درآمد، هزینه‌ها و فرمول سود',expanded=False):
        a,b,c=st.columns(3);a.metric('تخفیف ثبت‌شده پیش از مرجوعی',amount(t['discount_amount']));b.metric('بازپرداخت مرجوعی',amount(t['refund']));c.metric('فروش خالص پس از بازپرداخت',amount(t['net_revenue']))
        st.markdown('**از ارزش لیست تا فروش خالص**')
        revenue_steps=[('ارزش لیست کالاهای فروخته‌شده',t['list_amount']),('کسر تخفیف ثبت‌شده',-t['discount_amount']),('فروش پس از تخفیف، پیش از بازپرداخت',t['revenue']),('کسر بازپرداخت',-t['refund']),('فروش خالص',t['net_revenue'])]
        table(pd.DataFrame(revenue_steps,columns=['مرحله','مبلغ']),280)
        plot(go.Figure(go.Waterfall(x=[r[0] for r in revenue_steps],y=[r[1]/1e6 for r in revenue_steps],measure=['absolute','relative','total','relative','total'],decreasing={'marker':{'color':'#ce7692'}},totals={'marker':{'color':'#6375ad'}})))
        st.caption('تخفیف از اختلاف قیمت لیست و قیمت فروش × تعداد محاسبه شده است. این مقایسه، سناریوی فروش همان تعداد بدون تخفیف یا مبلغ قابل‌بازیابی نیست. اختلاف تطبیق مسیر درآمد: '+amount(t['revenue_bridge_residual'])+' واحد.')
        st.markdown('**از فروش خالص تا سود مشارکتی**')
        profit_steps=[('فروش خالص',t['net_revenue']),('کسر بهای کالا',-t['cogs']),('کسر هزینه‌های عملیاتی',-t['operating_cost']),('افزودن بهای بازیافتی مرجوعی',t['recovered_cost']),('افزودن ارسال دریافتیِ تسهیم‌شده',t['shipping_charge']),('سود مشارکتی',t['profit'])]
        table(pd.DataFrame(profit_steps,columns=['جزء','مبلغ']),280)
        st.caption('هزینهٔ ارسال، کارمزد و بازاریابی در هزینه‌های عملیاتی لحاظ شده‌اند؛ بازپرداخت هم در فروش خالص است. هیچ‌یک دوباره کم نمی‌شود. اختلاف تطبیق فرمول سود: '+amount(t['profit_bridge_residual'])+' واحد.')
        a,b,c=st.columns(3)
        a.metric('نرخ وزنی تخفیف',fa(f"{t['weighted_discount_percent']:.2f}")+'٪' if t['weighted_discount_percent'] is not None else 'تعریف‌نشده')
        b.metric('بازپرداخت نسبت به فروش پیش از مرجوعی',fa(f"{t['refund_percent_revenue']:.2f}")+'٪' if t['refund_percent_revenue'] is not None else 'تعریف‌نشده')
        c.metric('فشار مستقیم خالص مرجوعی',amount(t['return_net_pressure']))
        st.caption('فشار مستقیم مرجوعی = بازپرداخت منهای بهای بازیافتی؛ در سود مشارکتی لحاظ شده است. این مقدار هزینهٔ مستقل پردازش یا حمل برگشت را برآورد نمی‌کند.')
    st.markdown('**تخفیف‌های نیازمند بازبینی**')
    a,b=st.columns(2);a.metric('ردیف تخفیف‌دار با زیان یا حاشیهٔ زیر ۱۵٪',amount(t['risky_discount_lines']));b.metric('زیان فقط ردیف‌های تخفیف‌دارِ منفی',amount(t['discounted_negative_line_loss']))
    st.caption('ردیف تخفیف‌دار یعنی نرخ مثبت؛ نیازمند بازبینی یعنی سود همان ردیف منفی یا حاشیه‌اش با فروش خالص مثبت کمتر از ۱۵٪ است. زیان ردیف‌ها با زیان سفارش‌های کامل فرق دارد؛ هم‌زمانی تخفیف و زیان، علت را اثبات نمی‌کند.')
    risky=pd.DataFrame(report['risky_products'])
    if not risky.empty:
        product_id=st.selectbox('کالا را برای مشاهدهٔ نتیجهٔ بررسی انتخاب کنید',risky.product_id.drop_duplicates().tolist(),format_func=lambda x:'کالای '+amount(x),key='leakage_product_selection')
        chosen=risky.loc[risky.product_id.eq(product_id)]
        x,y=st.columns(2)
        x.metric('سود مشارکتی کل کالای منتخب',amount(chosen.profit.sum()))
        y.metric('زیان ردیف‌های تخفیف‌دار کالای منتخب',amount(chosen.discounted_negative_line_loss.sum()))
        st.write('پیشنهاد بررسی برای کالای '+amount(product_id)+': بهای خرید، قیمت و تخفیف، هزینه‌های تسهیم‌شده و مرجوعی‌ها را کنترل کنید. این قاعده علت قطعی زیان را اثبات نمی‌کند.')
    with st.expander('مشاهده و دانلود کالاهای نیازمند بازبینی',expanded=False):
        columns={'category':'دسته','product_id':'کالا','all_line_count':'ردیف فروش','net_revenue':'فروش خالص','profit':'سود مشارکتی کل کالا','risky_discount_lines':'ردیف تخفیف نیازمند بازبینی','discounted_negative_line_loss':'زیان ردیف‌های تخفیف‌دار منفی','margin_percent':'حاشیه سود درصد'}
        risky=pd.DataFrame(report['risky_products'])
        if risky.empty:st.info('ردیف تخفیف‌دار منطبق با قاعدهٔ بازبینی یافت نشد.')
        else:
            table(risky[list(columns)].head(20).rename(columns=columns),350)
            st.caption('۲۰ کالای اول بر اساس مبلغ زیان ردیف‌های تخفیف‌دار، سپس تعداد ردیف نیازمند بازبینی؛ سود کل کالا ممکن است مثبت باشد. فایل شامل تمام کالاهای منطبق است.')
            st.download_button('دانلود همهٔ کالاهای دارای تخفیف نیازمند بازبینی',risky[list(columns)].rename(columns=columns).to_csv(index=False).encode('utf-8-sig'),file_name='revenue_leakage_discount_review.csv',mime='text/csv',key='project_revenue_risk_download')
    with st.expander('مقایسهٔ دسته‌های منتخب',expanded=False):
        st.markdown('**مقایسهٔ دسته‌های منتخب**')
        catcols={'category':'دسته','list_amount':'ارزش لیست','discount_amount':'تخفیف پیش از مرجوعی','refund':'بازپرداخت','net_revenue':'فروش خالص','profit':'سود مشارکتی','weighted_discount_percent':'تخفیف وزنی درصد','margin_percent':'حاشیه سود درصد'}
        table(pd.DataFrame(report['categories'])[list(catcols)].rename(columns=catcols),300)
    st.warning('تخفیف، مرجوعی، کسری ارسال و زیان سفارش‌ها هم‌پوشانی دارند؛ جمع آن‌ها «کل نشت درآمد» نیست. تشخیص وصول‌نشدن وجه یا تخلف قطعی، به اسناد پرداخت و قواعد مصوب نیاز دارد که این گزارش در اختیار ندارد.')
    st.write('پیشنهاد بررسی: از کالاها و سفارش‌های دارای بیشترین زیان شروع کنید؛ اسناد بهای خرید، قیمت و تخفیف، بازپرداخت و تسهیم هزینه را کنترل کنید. هیچ تغییر قیمت، پرداخت یا اصلاح داده خودکار انجام نمی‌شود.')
    evidence('گزارش جامع نشت درآمد و سود',report,'revenue_leakage',start,end,categories,saved['sources'])
