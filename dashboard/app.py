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
st.set_page_config(page_title='دیده‌بان سود | خانومی', page_icon='📊', layout='wide', initial_sidebar_state='expanded')
design.install()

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

design.header()
with st.sidebar:
    st.markdown('<div class="side-brand"><div class="brand-mark">◈</div><div><div class="brand-name">دیده‌بان سود</div><div class="brand-sub">تحلیل مالی خانومی</div></div></div>',unsafe_allow_html=True)
    pages=['دستیار مالی','کشف نشت درآمد و سود','اقلام مشکوک و نیازمند بررسی','داشبورد مدیریتی']
    if st.session_state.get('workspace_page') not in pages:
        st.session_state.workspace_page=pages[0]
    def open_workspace(page):
        st.session_state.workspace_page=page
    with st.container(key='workspace_navigation'):
        for index,page in enumerate(pages):
            st.button(page,key=f'workspace_nav_{index}',
                      type='primary' if st.session_state.workspace_page==page else 'secondary',
                      width='stretch',on_click=open_workspace,args=(page,))
    st.divider()
    st.header('فیلترهای گزارش‌های تحلیلی')
    from calendar_utils import to_jalali,from_jalali
    from tables import fa
    earliest,latest=orders.order_datetime.min().date(),orders.order_datetime.max().date()
    if 'effective_dates' not in st.session_state:
        st.session_state.effective_dates=(earliest,latest)
    st.markdown('<div class="calendar-label">بازهٔ زمانی شمسی</div>',unsafe_allow_html=True)
    st.session_state.setdefault('jalali_start',fa(to_jalali(st.session_state.effective_dates[0])))
    st.session_state.setdefault('jalali_end',fa(to_jalali(st.session_state.effective_dates[1])))
    with st.form('jalali_range_form',border=False):
        first=st.text_input('از تاریخ',placeholder='۱۴۰۳/۰۱/۰۱',key='jalali_start',help='سال، ماه و روز را با / جدا کنید. ارقام فارسی و لاتین پذیرفته می‌شوند.')
        last=st.text_input('تا تاریخ',placeholder='۱۴۰۴/۱۲/۲۹',key='jalali_end')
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
    st.session_state.setdefault('categories',all_categories)
    selected_categories = st.multiselect('دسته‌های اصلی', all_categories,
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
from project_analysis import scope_key
import project_panel
importlib.reload(project_panel)
scope_id=scope_key(start,end,selected_categories,signature)

def show_home():
    st.session_state.dashboard_section=None

if st.session_state.get('dashboard_section') in ('نشت سود','نشت درآمد و سود'):
    st.session_state.dashboard_section='کشف نشت درآمد و سود'
if st.session_state.get('dashboard_section') in ('گزارش علت','پیشنهاد اصلاح','علت و پیشنهاد اصلاح'):
    st.session_state.dashboard_section=None
if st.session_state.get('dashboard_section')=='کمپین':
    st.session_state.dashboard_section=None

if st.session_state.get('dashboard_section') in ('موارد مشکوک','اقلام مشکوک'):
    st.session_state.dashboard_section='اقلام مشکوک و نیازمند بررسی'

section=None if st.session_state.workspace_page=='داشبورد مدیریتی' else st.session_state.workspace_page
if section:
    descriptions={
        'دستیار مالی':'از داده‌ها بپرسید؛ پاسخ مستند و محاسبات قابل بررسی دریافت کنید.',
        'کشف نشت درآمد و سود':'زیان ثبت‌شده، هزینه‌ها و فرصت‌های بهبود سود را در محدودهٔ انتخابی بررسی کنید.',
        'اقلام مشکوک و نیازمند بررسی':'هشدارها را با شواهد ببینید، اولویت‌بندی کنید و وضعیت رسیدگی را ثبت کنید.'}
    st.markdown(f'<div class="workspace-heading"><span>فضای تحلیل خانومی</span><h2>{section}</h2><p>{descriptions[section]}</p></div>',unsafe_allow_html=True)
if section is None:
    design.cards(revenue,profit,m,len(scope),trend)
    design.scope_strip(start,end,len(selected_categories),partial)

    with st.container(key='section_overview'):
        negative_count=int(scope.profit.lt(0).sum())
        low_margin_count=int(((scope.profit>=0)&(scope.net_revenue>0)&(scope.margin_percent<15)).sum())
        base_checks=manifest.get('checks',[])
        design.insights(negative_count,len(scope),low_margin_count,
            int(-scope.loc[scope.profit<0,'profit'].sum()),
            sum(bool(x['passed']) for x in base_checks),len(base_checks),partial)
        st.markdown('<div class="section-eyebrow">عملکرد مالی در یک نگاه</div>',unsafe_allow_html=True)
        trend = monthly_scope(scope)
        trend=trend.assign(month_label=trend.month.map(project_panel.month_label))
        chart_col, mix_col = st.columns([2.15,1])
        with chart_col:
            fig=go.Figure()
            for column,title,color,fill in [('net_revenue','فروش خالص','#287BF0','rgba(40,123,240,.10)'),('profit','سود مشارکتی','#13B976','rgba(19,185,118,.08)')]:
                fig.add_trace(go.Scatter(x=trend.month_label,y=trend[column]/1e6,name=title,mode='lines+markers',line=dict(color=color,width=3,shape='linear'),marker=dict(size=4),fill='tozeroy',fillcolor=fill))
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

    st.divider()

if section=='دستیار مالی':
    with st.container(key='section_assistant_tab'):
        st.markdown('**از سؤال مدیریتی تا پیشنهاد مستند**')
        st.caption('سؤال و زمینهٔ مرتبط ← برنامهٔ تحلیل و اعتبارسنجی ← اجرای ابزارهای مالی Python ← کنترل شواهد ← پاسخ و پیشنهاد')
        st.caption('دامنهٔ پاسخ گفتگو از سؤال و زمینهٔ مرتبط آن تعیین می‌شود؛ فیلترهای کنار صفحه برای گزارش‌های تحلیلی‌اند.')
        agent_panel.render({'start_date':str(start),'end_date':str(end),'category_ids':[int(x) for x in selected_categories]})

if section=='کشف نشت درآمد و سود':
    with st.container(key='section_leakage'):
        project_panel.render_leakage(scope,partial,start,end,selected_categories,manifest,scope_id,all_categories=all_categories)

if section=='اقلام مشکوک و نیازمند بررسی':
    with st.container(key='section_review'):
        project_panel.render_suspects(scope,orders,partial,start,end,selected_categories,all_categories,manifest,scope_id,ROOT)


