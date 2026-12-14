"""داشبورد مالی فقط‌خواندنی؛ اجرا: python -m streamlit run app.py"""
from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from finance import margin, select_scope, monthly_scope, bridge
import design
import importlib
importlib.reload(design)
import tables as financial_tables
importlib.reload(financial_tables)
import tools as tool_backend
importlib.reload(tool_backend)
import avalai_agent
importlib.reload(avalai_agent)
import agent_panel
importlib.reload(agent_panel)
import advanced_panel
importlib.reload(advanced_panel)
import report_exports
importlib.reload(report_exports)
import review_tracking
importlib.reload(review_tracking)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
st.set_page_config(page_title='Revenue Guardians | نسخهٔ دوم', page_icon='📊', layout='wide')
design.install()
import design_v2
design_v2.install()

@st.cache_data(show_spinner='در حال خواندن داده‌های تحلیل…', max_entries=2)
def load_data(signature):
    orders = pd.read_csv(DATA/'orders.csv', parse_dates=['order_datetime'])
    detail = pd.read_csv(DATA/'order_category.csv', parse_dates=['order_datetime'])
    monthly = pd.read_csv(DATA/'category_monthly.csv')
    manifest = json.loads((DATA/'manifest.json').read_text(encoding='utf-8'))
    return orders, detail, monthly, manifest

required = ['orders.csv', 'order_category.csv', 'category_monthly.csv', 'manifest.json']
missing = [name for name in required if not (DATA/name).is_file()]
if missing:
    st.error('خروجی‌های تحلیل موجود نیستند: ' + '، '.join(missing))
    st.stop()
signature = tuple((name, (DATA/name).stat().st_mtime_ns) for name in required)
orders, order_category, category_monthly, manifest = load_data(signature)
all_categories = sorted(order_category.category_l1_id.unique().tolist())

def number(value):
    return f'{value:,.0f}'

def chart_style(fig, y_title='میلیون واحد'):
    fig.update_layout(font=dict(family='Vazirmatn, Tahoma', size=12, color='#15233D'),
        paper_bgcolor='white', plot_bgcolor='white',
        margin=dict(l=28,r=30,t=65,b=45), legend=dict(orientation='h',y=1.12,x=1,xanchor='right',title=None),
        title=dict(font=dict(family='Vazirmatn',size=17,color='#15233D'),x=.96,xanchor='right',y=.97),
        xaxis_title=None, yaxis_title=y_title, height=340,
        hovermode='x unified',hoverlabel=dict(bgcolor='white',font_family='Vazirmatn',font_size=12),
        colorway=['#287BF0','#13B976','#8656E8'])
    fig.update_yaxes(gridcolor='#E9EFF6', zerolinecolor='#dce7e5',tickformat=',.0f')
    fig.update_xaxes(showgrid=False,tickfont_size=10,showline=False)
    return fig

def table(frame, height=340):
    financial_tables.render(frame,height)

def download(frame, name, label='دانلود جدول CSV'):
    st.download_button(label, frame.to_csv(index=False).encode('utf-8-sig'),
                       file_name=name, mime='text/csv', key=name)

design_v2.header()
with st.sidebar:
    st.markdown('<div class="side-brand"><div class="brand-mark">◈</div><div><div class="brand-name">دیده‌بان سود</div><div class="brand-sub">تحلیل مالی خانومی</div></div></div>',unsafe_allow_html=True)
    page=st.radio('صفحات داشبورد', ['نمای مدیریتی','تحلیل سودآوری','نشت درآمد و پیگیری','دستیار مالی'], key='v2_page')
    st.divider()
    st.header('فیلترهای گزارش')
    from calendar_utils import to_jalali,from_jalali
    from tables import fa
    earliest,latest=orders.order_datetime.min().date(),orders.order_datetime.max().date()
    if 'effective_dates' not in st.session_state:
        st.session_state.effective_dates=(earliest,latest)
    st.markdown('<div class="calendar-label">بازهٔ زمانی شمسی</div>',unsafe_allow_html=True)
    with st.form('jalali_range_form',border=False):
        first=st.text_input('از تاریخ',value=fa(to_jalali(st.session_state.effective_dates[0])),placeholder='۱۴۰۳/۰۱/۰۱',key='jalali_start',help='سال، ماه و روز را با / جدا کنید. ارقام فارسی و لاتین پذیرفته می‌شوند.')
        last=st.text_input('تا تاریخ',value=fa(to_jalali(st.session_state.effective_dates[1])),placeholder='۱۴۰۴/۱۲/۲۹',key='jalali_end')
        apply_dates=st.form_submit_button('اعمال بازهٔ شمسی',use_container_width=True)
    if apply_dates:
        try:
            requested=(from_jalali(first),from_jalali(last))
            if requested[0]>requested[1]:raise ValueError('تاریخ شروع باید قبل از تاریخ پایان باشد.')
            if requested[0]<earliest or requested[1]>latest:raise ValueError('بازه خارج از پوشش داده است.')
            st.session_state.effective_dates=requested
        except ValueError as error:
            st.error(str(error))
            st.caption('بازهٔ قبلی همچنان فعال است؛ تاریخ‌ها را اصلاح و دوباره اعمال کنید.')
    dates=st.session_state.effective_dates
    st.caption('پوشش داده: '+fa(to_jalali(earliest))+' تا '+fa(to_jalali(latest)))
    selected_categories = st.multiselect('دسته‌های اصلی', all_categories, default=all_categories,
        format_func=lambda c: f'دستهٔ {c}', key='categories')
    st.divider()
    if st.button('بازنشانی فیلترها', width='stretch'):
        for key in ['dates','categories','jalali_start','jalali_end','effective_dates','date_calendar']:
            st.session_state.pop(key, None)
        st.rerun()
    st.caption('واحد پول: «واحد»\n\nمعیار: سود مشارکتی\n\nهدف حاشیهٔ سود: ۱۵٪')
    st.caption('دسترسی فقط‌خواندنی · بدون اختیار اقدام مالی')

if not isinstance(dates, (list, tuple)) or len(dates) != 2:
    st.info('ابتدا و انتهای بازه را انتخاب کنید.')
    st.stop()
if not selected_categories:
    st.info('حداقل یک دسته را انتخاب کنید.')
    st.stop()
start, end = dates
scope, partial = select_scope(orders, order_category, start, end, selected_categories, all_categories)
if scope.empty:
    st.info('برای این محدوده داده‌ای وجود ندارد.')
    st.stop()

if partial:
    st.info('مبلغ‌ها، سود و وضعیت‌ها مربوط به سهم دسته‌های انتخاب‌شده در هر سفارش‌اند؛ نه تمام اقلام آن سفارش. تعداد، شمار سفارش‌های دارای این دسته‌هاست.')
with st.sidebar:
    st.caption(fa(to_jalali(start))+' تا '+fa(to_jalali(end))+' · '+fa(len(selected_categories))+' دسته')
revenue, profit = int(scope.net_revenue.sum()), int(scope.profit.sum())
m = margin(profit, revenue)
trend = monthly_scope(scope)
design_v2.page_heading(page)
if page != 'دستیار مالی':
    design.cards(revenue, profit, m, len(scope), trend)
design.scope_strip(start,end,len(selected_categories),partial)
if page == 'نمای مدیریتی':
    with st.container(key='section_overview'):
        negative_count=int(scope.profit.lt(0).sum())
        low_margin_count=int(((scope.profit>=0)&(scope.net_revenue>0)&(scope.margin_percent<15)).sum())
        base_checks=manifest.get('checks',[])
        design.insights(negative_count,len(scope),low_margin_count,
            int(-scope.loc[scope.profit<0,'profit'].sum()),
            sum(bool(x['passed']) for x in base_checks),len(base_checks),partial)
        st.markdown('<div class="section-eyebrow">عملکرد مالی در یک نگاه</div>',unsafe_allow_html=True)
        trend = monthly_scope(scope)
        chart_col, mix_col = st.columns([2.15,1])
        with chart_col:
            fig=go.Figure()
            for column,title,color,fill in [('net_revenue','فروش خالص','#287BF0','rgba(40,123,240,.10)'),('profit','سود مشارکتی','#13B976','rgba(19,185,118,.08)')]:
                fig.add_trace(go.Scatter(x=trend.month,y=trend[column]/1e6,name=title,mode='lines+markers',line=dict(color=color,width=3,shape='linear'),marker=dict(size=4),fill='tozeroy',fillcolor=fill))
            fig.update_layout(title='روند فروش و سود مشارکتی')
            st.plotly_chart(chart_style(fig),width='stretch',config={'displayModeBar':False})
        with mix_col:
            mix=scope.groupby('status',as_index=False).agg(count=('order_id','size'))
            colors={'در محدودهٔ هدف':'#287BF0','زیر هدف ۱۵٪':'#FFAA4C','زیان‌ده':'#EE6D83','نیازمند بررسی فروش خالص':'#8656E8'}
            fig=go.Figure(go.Pie(labels=mix.status,values=mix['count'],hole=.76,sort=False,marker=dict(colors=[colors.get(x,'#8656E8') for x in mix.status],line=dict(color='white',width=3)),textinfo='none',hovertemplate='%{label}<br>%{value:,} سفارش · %{percent}<extra></extra>'))
            fig.update_layout(title='ترکیب وضعیت سفارش‌ها',annotations=[dict(text=f'<b>{len(scope):,}</b><br><span style="font-size:11px;color:#90a0b5">سفارش در محدوده</span>',x=.5,y=.5,showarrow=False,font_size=20)],showlegend=True)
            chart_style(fig,'')
            fig.update_layout(title=dict(text='ترکیب وضعیت سفارش‌ها',x=.5,xanchor='center',font=dict(size=14),automargin=True),legend=dict(orientation='h',y=-.12,x=.5,xanchor='center',font_size=9),margin=dict(l=18,r=18,t=65,b=50))
            st.plotly_chart(fig,width='stretch',config={'displayModeBar':False})
        st.caption('ماه‌های ابتدا و انتهای بازهٔ انتخاب‌شده ممکن است ناقص باشند؛ نمودار به‌تنهایی رشد قابل‌مقایسه یا اثر تورم را نشان نمی‌دهد.')


if page == 'نمای مدیریتی':
    with st.expander('مقایسه با بازهٔ مشابه سال قبل', expanded=True):
        prior_start=(pd.Timestamp(start)-pd.DateOffset(years=1)).date()
        prior_end=(pd.Timestamp(end)-pd.DateOffset(years=1)).date()
        earliest=orders.order_datetime.min().date()
        if prior_start < earliest:
            st.info('بازهٔ مشابه سال قبل به‌طور کامل در داده‌ها موجود نیست. بازه‌ای کوتاه‌تر در سال دوم انتخاب کنید.')
        else:
            previous,_=select_scope(orders,order_category,prior_start,prior_end,selected_categories,all_categories)
            previous_revenue=int(previous.net_revenue.sum())
            previous_profit=int(previous.profit.sum())
            a,b=st.columns(2)
            a.metric('تغییر فروش خالص نسبت به سال قبل', fa(f'{(revenue/previous_revenue-1)*100:.2f}')+'٪' if previous_revenue>0 else 'قابل محاسبه نیست')
            b.metric('تغییر سود مشارکتی · واحد',fa(f'{profit-previous_profit:,}'))
            st.caption('بازهٔ مبنا: '+fa(to_jalali(prior_start))+' تا '+fa(to_jalali(prior_end))+' | همان دسته‌ها؛ مبلغ‌ها اسمی و بدون تعدیل تورم‌اند. تعداد روزها و تأخیر مرجوعی می‌توانند متفاوت باشند.')

if page == 'تحلیل سودآوری':
    with st.container(key='v2_category_analysis'):
        chosen_detail = order_category.loc[order_category.order_datetime.ge(pd.Timestamp(start))
            & order_category.order_datetime.lt(pd.Timestamp(end)+pd.Timedelta(days=1))
            & order_category.category_l1_id.isin(selected_categories)]
        cats = chosen_detail.groupby('category_l1_id',as_index=False).agg(
            net_revenue=('net_revenue','sum'),profit=('profit','sum'),orders=('order_id','nunique'))
        cats['margin_percent'] = cats.profit/cats.net_revenue.where(cats.net_revenue>0)*100
        st.subheader('نمای کلی دسته‌های کالا')
        bar = cats.assign(category=cats.category_l1_id.map(lambda x:f'دستهٔ {x}'))
        palette=['#287BF0','#8656E8','#14A879','#FF9138','#36A9CE','#E87591','#5161B9']
        c1,c2 = st.columns(2)
        for container, column, title in [(c1,'net_revenue','فروش خالص به تفکیک دسته'),(c2,'profit','سود مشارکتی به تفکیک دسته')]:
            with container:
                fig=px.bar(bar.assign(amount=bar[column]/1e6),x='category',y='amount',color='category',
                    color_discrete_sequence=palette,text='amount',title=title)
                fig.update_traces(texttemplate='%{text:,.0f}',textposition='outside',cliponaxis=False,marker_cornerradius=6,width=.48)
                fig.update_layout(showlegend=False)
                st.plotly_chart(chart_style(fig),width='stretch')
        with st.expander('جدول مالی دسته‌ها و حاشیهٔ سود'):
            table(cats.rename(columns={'category_l1_id':'دسته','net_revenue':'فروش خالص','profit':'سود مشارکتی','orders':'تعداد سفارش','margin_percent':'حاشیه سود درصد'}),270)
            st.caption('یک سفارش ممکن است چند دسته داشته باشد؛ تعداد سفارش دسته‌ها را با هم جمع نزنید.')
    
if page == 'تحلیل سودآوری':
    with st.container(key='section_explanation'):
        from advanced_panel import render_analysis
        render_analysis()
        st.subheader('مقایسهٔ دو ماه و تجزیهٔ تغییر سود')
        st.caption('دسته‌ها از فیلتر اصلی گرفته می‌شوند. فقط ماه‌هایی قابل انتخاب‌اند که تمام روزهایشان داخل بازهٔ انتخابی و دورهٔ داده قرار گرفته باشد. اجزای این بخش در سطح ماه‌اند.')
        month_periods=sorted(pd.Period(m,'M') for m in category_monthly.month.unique())
        available=[str(m) for m in month_periods if m.start_time.date()>=max(start,orders.order_datetime.min().date())
            and m.end_time.date()<=min(end,orders.order_datetime.max().date())]
        if len(available)<2:
            st.info('برای مقایسه، حداقل دو ماه کامل در بازه انتخاب کنید.')
        else:
            a,b=st.columns(2)
            before_month=a.selectbox('ماه مبنا',available,index=0,key='before_month')
            after_options=[m for m in available if m>before_month]
            if not after_options:
                st.info('ماه مبنا را زودتر انتخاب کنید تا ماه بعدی در دسترس باشد.')
            else:
                after_month=b.selectbox('ماه مقایسه',after_options,index=len(after_options)-1,key='after_month')
                cm=category_monthly.loc[category_monthly.category_l1_id.isin(selected_categories)]
                before=cm.loc[cm.month.eq(before_month)].select_dtypes('number').sum()
                after=cm.loc[cm.month.eq(after_month)].select_dtypes('number').sum()
                factors,change=bridge(before,after)
                p1,p2=st.columns(2)
                p1.metric('تغییر فروش خالص · واحد',number(after.net_revenue-before.net_revenue))
                p2.metric('تغییر سود مشارکتی · واحد',number(change))
                fig=go.Figure(go.Waterfall(x=factors['عامل'].tolist()+['تغییر کل سود'],
                    y=(factors['اثر بر سود']/1e6).tolist()+[change/1e6],
                    measure=['relative']*6+['total'],increasing={'marker':{'color':'#148d89'}},
                    decreasing={'marker':{'color':'#cc6057'}},totals={'marker':{'color':'#294b64'}}))
                st.plotly_chart(chart_style(fig),width='stretch')
                table(factors,280)
                worst=factors.sort_values('اثر بر سود').iloc[0]
                if worst['اثر بر سود']<0:
                    st.write(f'بزرگ‌ترین عامل کاهندهٔ حسابداری: «{worst["عامل"]}» با اثر {number(worst["اثر بر سود"])} واحد.')
                st.success('جمع اثر عوامل دقیقاً با تغییر سود برابر است.')
                st.caption('افزایش بهای کل می‌تواند از تعداد فروش، بهای واحد یا ترکیب کالاها باشد. این تجزیه علت تجاری را به‌تنهایی اثبات نمی‌کند. تخفیف در مبلغ فروش لحاظ شده و دوباره کسر نشده است.')
                download(factors,'profit_change_factors.csv')
    

if page == 'تحلیل سودآوری':
    with st.container(key='section_costs'):
        from advanced_panel import render_scenario
        render_scenario(start,end)
        st.subheader('خلاصه‌های تکمیلی · کل دیتاست')
        st.warning('جدول‌های این بخش برای کل دوره و همهٔ دسته‌ها هستند و از فیلترهای نوار کناری پیروی نمی‌کنند.')
        for title,name in [('گروه‌های تخفیف','discount_summary'),('ارسال رایگان و غیررایگان','shipping_summary'),('مرجوعی','returns_summary')]:
            st.markdown('### '+title)
            df=pd.read_csv(DATA/f'{name}.csv')
            mapping={'discount_group':'گروه تخفیف','line_count':'تعداد قلم','net_revenue':'فروش خالص',
                'profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','shipping_type':'نوع ارسال',
                'order_count':'تعداد سفارش','shipping_cost':'هزینه ارسال','shipping_charge':'ارسال دریافتی',
                'shipping_gap':'اختلاف هزینه و دریافتی','returned_units':'تعداد مرجوعی','restocked_units':'تعداد بازگشته به انبار',
                'refund':'بازپرداخت','recovered_cost':'بهای بازیافتی','direct_profit_reduction':'اثر کاهنده مستقیم بر سود'}
            table(df.rename(columns=mapping),220)
        st.caption('هزینهٔ ارسال و اثر مرجوعی قبلاً در سود لحاظ شده‌اند؛ دوباره از سود کم نمی‌شوند. گروه تخفیف شامل اقلام کالاها و سفارش‌های مختلف است. مرجوعی‌های انتهای دوره ممکن است کامل مشاهده نشده باشند.')
    

if page == 'نشت درآمد و پیگیری':
    with st.container(key='section_review'):
        from advanced_panel import render_category_inspection,render_tracking
        render_tracking(orders,ROOT)
        render_category_inspection(start,end)
        st.subheader('سفارش‌های نیازمند بررسی در محدودهٔ انتخاب‌شده')
        statuses = ['زیان‌ده','زیر هدف ۱۵٪','نیازمند بررسی فروش خالص']
        status = st.multiselect('وضعیت مورد بررسی',statuses,default=statuses,key='review_status')
        results = scope.loc[scope.status.isin(status)].sort_values('profit')
        r1,r2,r3=st.columns(3)
        negative=scope.loc[scope.profit<0]
        r1.metric('تعداد موارد انتخاب‌شده',number(len(results)))
        r2.metric('تعداد موارد با سود منفی',number(len(negative)))
        r3.metric('مجموع زیان موارد منفی · واحد',number(-negative.profit.sum()))
        st.caption('تعداد و مبلغ زیان منفی‌ها مستقل از انتخاب وضعیت بالا و مربوط به تمام محدودهٔ اصلی‌اند. مبلغ زیان، زیان کل فروشگاه نیست.')
        cols=['order_id','order_datetime','net_revenue','profit','margin_percent','status']
        labels={'order_id':'کد سفارش','order_datetime':'تاریخ سفارش','net_revenue':'فروش خالص','profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','status':'وضعیت'}
        table(results[cols].head(500).rename(columns=labels))
        st.caption('نمایش حداکثر ۵۰۰ مورد؛ فایل دانلود شامل تمام نتایج انتخاب‌شده است. پرچم مالی به معنی اثبات خطا یا تقلب نیست.')
        download(results[cols], 'filtered_review_orders.csv')
        order_id=st.number_input('کد سفارش برای مشاهدهٔ محاسبه', min_value=1, step=1, value=int(scope.order_id.iloc[0]))
        whole=orders.loc[orders.order_id.eq(order_id)]
        if whole.empty:
            st.info('این کد سفارش در داده موجود نیست.')
        else:
            st.caption('جزئیات زیر، تمام سفارش در دیتاست را نشان می‌دهد و مستقل از فیلتر تاریخ و دسته است.')
            row=whole.iloc[0]
            calc=pd.DataFrame({'جزء':['فروش','بهای کالا','هزینه‌های عملیاتی','بازپرداخت','بهای بازیافتی','ارسال دریافتی'],
                'اثر بر سود':[int(row.revenue),-int(row.cogs),-int(row.operating_cost),-int(row.refund),int(row.recovered_cost),int(row.shipping_charge)]})
            table(calc,250)
            st.write('جمع اجزا / سود ثبت‌شده:',number(calc['اثر بر سود'].sum()),'/',number(row.profit))
    

if page == 'دستیار مالی':
    with st.container(key='section_assistant_tab'):
        agent_panel.render({'start_date':str(start),'end_date':str(end),'category_ids':[int(x) for x in selected_categories]})
    

st.divider()
with st.expander('منابع، کنترل صحت و خروجی گزارش', expanded=False):
    with st.container(key='section_trace'):
        from advanced_panel import render_exports
        render_exports(scope,trend,start,end,selected_categories,manifest)
        design.trace_intro(manifest)
        with st.expander('جزئیات کنترل‌های صحت داده'):
            checks=pd.DataFrame(manifest['checks'])
            checks['نتیجه']=checks.passed.map({True:'موفق',False:'نیازمند بررسی'})
            table(checks[['check','نتیجه']].rename(columns={'check':'شناسهٔ کنترل'}),380)
        with st.expander('شناسنامهٔ فایل‌ها و شناسهٔ SHA-256'):
            st.caption('شناسهٔ محتوا برای ردیابی نسخهٔ فایل منبع است؛ نام فایل به‌تنهایی برای تشخیص تغییر محتوا کافی نیست.')
            table(pd.DataFrame(manifest['sources'])[['file','sha256']],280)
        with st.expander('قواعد زمانی و محدودیت‌های تحلیل'):
            st.markdown('''- تاریخ‌ها میلادی‌اند و مبلغ‌ها اسمی و بدون تعدیل تورم هستند.
    - مرجوعی به تاریخ سفارش نسبت داده شده؛ مرجوعی‌های انتهای دوره ممکن است کامل مشاهده نشده باشند.
    - موجودی، علت مرجوعی، کنسلی و کوپن مستقل در فایل‌ها موجود نیستند.
    - خروجی قواعد مشکوک، اثبات تقلب یا علت قطعی نیست.
    - محاسبات پایتون فقط‌خواندنی‌اند؛ دستیار اختیار پرداخت یا تغییر داده ندارد.''')
        st.markdown('### دریافت شناسنامهٔ گزارش')
        st.caption('فیلترهای انتخابی، شاخص‌های همین محدوده، نسخهٔ فرمول و شناسهٔ منابع در یک فایل ثبت می‌شوند.')
        record={'start':str(start),'end':str(end),'selected_categories':selected_categories,
            'scope':'selected_category_contribution' if partial else 'whole_orders',
            'net_revenue':revenue,'profit':profit,'margin_percent':m,'orders':len(scope),
            'formula_version':manifest.get('formula_version'),'source_hashes':manifest['sources']}
        st.download_button('دانلود شناسنامهٔ این گزارش',json.dumps(record,ensure_ascii=False,indent=2),
            file_name='report_provenance.json',mime='application/json')
        st.caption('منبع محاسبات: خروجی نوت‌بوک 02_financial_analysis_dashboard_ready.ipynb. تغییر داده‌ها نیازمند اجرای دوبارهٔ نوت‌بوک است.')
