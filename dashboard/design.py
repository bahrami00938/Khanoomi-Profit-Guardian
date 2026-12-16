"""Presentation only: local font, visual theme and real-data metric cards."""
import base64
from html import escape
from pathlib import Path
import streamlit as st

def install():
    font=Path(__file__).parent/'assets/Vazirmatn.woff2'
    face=''
    if font.is_file():
        face="@font-face{font-family:Vazirmatn;src:url(data:font/woff2;base64,"+base64.b64encode(font.read_bytes()).decode()+") format('woff2');font-weight:100 900;font-display:swap;}"
    st.markdown('<style>'+face+CSS+'</style>',unsafe_allow_html=True)

CSS='''
html,body,[data-testid="stAppViewContainer"]{background:#F5F8FC;color:#15233D;font-family:Vazirmatn,'Segoe UI',sans-serif;}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stMainBlockContainer"]{max-width:1600px;padding:1.75rem 4rem 3rem;direction:rtl;}
[data-testid="stSidebar"]{background:#EDF3FA;border-right:1px solid #DCE5EF;direction:rtl;}
[data-testid="stSidebarUserContent"]{padding-top:2rem;}
body,h1,h2,h3,p,label,button,input,select,[data-testid="stMetricLabel"],[data-testid="stCaptionContainer"]{font-family:Vazirmatn,'Segoe UI',sans-serif!important;}
h1,h2,h3{color:#12213D;letter-spacing:-.035em;}
h3{font-size:20px!important;font-weight:800!important;margin-top:15px!important;}
.page-heading{display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:15px;}
.heading-kicker{font-size:11px;color:#97a6bb;margin-top:10px;letter-spacing:.2px;}
.local-badge{display:flex;align-items:center;gap:7px;border:1px solid #dce8f1;background:white;border-radius:30px;padding:8px 13px;color:#6f849f;font-size:11px;white-space:nowrap;}
.local-badge i{display:block;width:6px;height:6px;background:#13b976;border-radius:50%;}
.scope-strip{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:-5px 0 18px;color:#7d90a9;font-size:10px;}
.scope-strip span{border:1px solid #e1e9f4;background:white;border-radius:7px;padding:5px 9px;}
.scope-strip .scope-note{border:0;background:transparent;color:#9aa9bb;}
.insight-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:9px 0 18px;}
.insight{border:1px solid #e3ebf6;border-radius:13px;padding:15px 17px;background:#fff;position:relative;overflow:hidden;}
.insight:before{content:'';position:absolute;top:0;right:0;width:3px;height:100%;background:var(--accent);}
.insight-title{font-size:11px;font-weight:600;color:#6a7e98;}
.insight-value{font-size:20px;font-weight:800;color:#203651;line-height:1.7;}
.insight-note{font-size:10px;color:#91a0b4;line-height:1.8;}
.assistant-intro{background:linear-gradient(120deg,#edf5ff,#f7faff);border:1px solid #dce8fa;border-radius:17px;padding:23px 25px;margin-bottom:16px;display:flex;gap:16px;align-items:center;}
.assistant-symbol{width:48px;height:48px;border-radius:15px;background:#287bf0;color:white;display:grid;place-items:center;font-size:25px;flex:none;box-shadow:0 6px 16px #287bf025;}
.assistant-intro h3{font-size:19px!important;margin:0 0 4px!important;padding:0!important;}
.assistant-intro p{font-size:12px;color:#7b8fa9;margin:0;line-height:2;}
[data-testid="stTabs"] [role="tablist"]{background:white;border:1px solid #e2eaf4;border-radius:12px;padding:5px;gap:4px;margin-bottom:15px;}
[data-testid="stTabs"] [role="tab"]{padding:9px 13px;height:auto;border-radius:8px;border-bottom:0!important;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:#eaf2ff;color:#287bf0;font-weight:700;}
[data-baseweb="tab-highlight"],[data-baseweb="tab-border"]{display:none;}
[data-testid="stChatMessage"]{border:1px solid #e3ebf6;border-radius:15px;background:white;padding:18px;}
[data-testid="stForm"]{background:white;border:1px solid #dde7f4;border-radius:15px;padding:20px;}
[data-testid="stFormSubmitButton"] button{border-radius:9px;background:#287bf0;color:white;border:0;}
[data-testid="stSidebar"] hr{border-color:#dae5f0;}
.dashboard-title{font:800 36px Vazirmatn;color:#12213D;letter-spacing:-.7px;margin:14px 0 8px;}
.hero-sub{color:#74819B;font:14px Vazirmatn;line-height:2;margin-bottom:20px;}
.metric-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:0 0 23px;direction:ltr;}
.kpi{background:#fff;border:1px solid #E7EDF5;border-radius:16px;padding:21px 17px;display:flex;align-items:center;gap:14px;min-height:124px;box-shadow:0 5px 20px rgba(32,58,99,.045);min-width:0;}
.kpi-icon{width:49px;height:49px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:white;font-size:24px;font-weight:800;flex:none;}
.kpi-copy{min-width:0;direction:rtl;}
.kpi-label{color:#74819B;font-weight:600;font-size:12px;margin:0 0 8px;}
.kpi-value{font-weight:800;font-size:clamp(13px,1.2vw,20px);color:#13213D;letter-spacing:-.4px;white-space:nowrap;margin:0;direction:ltr;text-align:right;}
.kpi-unit{font-size:10px;color:#8b98ac;margin-top:4px;}
[data-testid="stPlotlyChart"] text{font-family:Vazirmatn,'Segoe UI',sans-serif!important;}
[data-testid="stPlotlyChart"] .gtitle{font-weight:700!important;}
body{font-feature-settings:"ss01";}
[data-testid="stCaptionContainer"]{font-size:12px;color:#79879B;line-height:1.9;}
[data-testid="stPlotlyChart"]{background:white;border:1px solid #E7EDF5;border-radius:16px;padding:10px 9px 3px;box-shadow:0 5px 20px rgba(32,58,99,.045);overflow:hidden;}
[data-testid="stDataFrame"]{background:white;border-radius:12px;border:1px solid #E7EDF5;}
[data-testid="stSidebar"] label,[data-testid="stSidebar"] p{color:#15233D;font-weight:600;}
[data-testid="stSidebar"] h2{font-size:18px;font-weight:700;}
[data-testid="stMultiSelect"] [data-tag]{background:#d13b51!important;color:#fff!important;border-radius:5px;}
[data-testid="stMultiSelect"] [data-tag] span,[data-testid="stMultiSelect"] [data-tag] button{color:#fff!important;}
[data-testid="stMultiSelect"] [aria-label="Selected values"]{display:flex;flex-flow:row wrap;gap:4px;}
[data-testid="stDateInput"] input{direction:ltr;text-align:left;font-size:11px!important;}
[data-testid="stTabs"] [role="tab"]{font:12px Vazirmatn;white-space:nowrap;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{color:#287BF0;}
[data-testid="stDownloadButton"] button{border-radius:9px;}
[data-testid="stMetric"]{background:white;border:1px solid #E7EDF5;border-radius:16px;padding:18px;}
[data-testid="stMetricValue"]{direction:ltr;text-align:right;font-size:1.3rem;}
code{direction:ltr;unicode-bidi:embed;}
@media(max-width:1100px){[data-testid="stMainBlockContainer"]{padding:2rem 1.5rem;}.kpi{padding:14px 11px;gap:8px;}.kpi-icon{width:36px;height:36px;font-size:20px;}.kpi-value{font-size:13px;}}
@media(max-width:750px){.metric-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}.dashboard-title{font-size:25px;}.kpi-value{font-size:15px;}}
@media(max-width:750px){.insight-grid{grid-template-columns:1fr;gap:8px;}.local-badge{display:none;}.assistant-intro{padding:18px;}.scope-strip{gap:5px;}}
@media(max-width:450px){[data-testid="stMainBlockContainer"]{padding:3.5rem .8rem 3rem;}.kpi{padding:16px 10px;gap:7px;}.kpi-icon{width:30px;height:30px;font-size:18px;}.kpi-value{font-size:11px;}.kpi-label{font-size:10px;}}
'''

def header():
    st.markdown('<div class="page-heading"><div><div class="heading-kicker">خانومی / دیده‌بان سود</div><div class="dashboard-title">دستیار تحلیل سود و کشف نشت درآمد</div><div class="hero-sub">چرا فروش بیشتر شده ولی سود کمتر؟ تحلیل داده، شواهد عددی و پیشنهاد قابل پیگیری</div></div><div class="local-badge"><i></i>فقط‌خواندنی · بدون اختیار اقدام مالی</div></div>',unsafe_allow_html=True)

def scope_strip(start,end,count,partial):
    from calendar_utils import to_jalali
    from tables import fa
    start,end=fa(to_jalali(start)),fa(to_jalali(end))
    st.markdown(f'<div class="scope-strip"><span>بازهٔ شمسی: <bdi>{start} تا {end}</bdi></span><span>{count} دستهٔ اصلی</span><span>{"سهم دسته‌ها در سفارش" if partial else "تمام اقلام سفارش‌ها"}</span><span class="scope-note">مبالغ اسمی · مرجوعی بر مبنای تاریخ سفارش</span></div>',unsafe_allow_html=True)

def insights(negative,total,below,loss,passed,checks,partial):
    values=[('سفارش‌های دارای سود منفی',f'{negative:,}',f'{negative/total*100:.2f}٪ از محدودهٔ انتخاب‌شده · مجموع زیان {loss:,} واحد','#F05B61'),
        ('حاشیهٔ سود غیرمنفی و زیر هدف',f'{below:,}','موارد با فروش خالص مثبت و حاشیهٔ سود کمتر از ۱۵٪','#FF9138'),
        ('کنترل‌های پایهٔ داده',f'{passed} / {checks}','کنترل‌های ثبت‌شدهٔ کل داده؛ مستقل از فیلتر فعلی','#13B976')]
    html='<div class="insight-grid">'
    for title,value,note,color in values:
        if partial and title.startswith('سفارش'):
            title='سهم‌های دارای سود منفی در سفارش'
        html+=f'<div class="insight" style="--accent:{color}"><div class="insight-title">{title}</div><div class="insight-value">{value}</div><div class="insight-note">{note}</div></div>'
    st.markdown(html+'</div>',unsafe_allow_html=True)

def cards(revenue,profit,margin,count,trend):
    wallet='<svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="5" width="18" height="15" rx="3"/><path d="M3 8h18M16 12h5v5h-5a2.5 2.5 0 0 1 0-5Z"/><path d="M6 5V3h12v2"/></svg>'
    bars='<svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20h17M6 17v-5M12 17V7M18 17V3" stroke-linecap="round"/></svg>'
    cart='<svg width="25" height="25" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2 3h3l3 12h11l3-9H6M8 15l-1 3h13" stroke-linejoin="round"/><circle cx="9" cy="21" r="1"/><circle cx="18" cy="21" r="1"/></svg>'
    specs=[('فروش خالص',f'{revenue:,.0f}','واحد',wallet,'#287BF0'),
           ('سود مشارکتی',f'{profit:,.0f}','واحد',bars,'#13B976'),
           ('تعداد سفارش‌ها',f'{count:,}','سفارش',cart,'#8656E8'),
           ('حاشیهٔ سود',f'{margin:.2f}٪' if margin is not None else 'تعریف‌نشده','هدف: ۱۵٪','%','#FF9138')]
    content='<div class="metric-grid">'
    series=['net_revenue','profit','order_count','margin_percent']
    for (label,value,unit,icon,color),field in zip(specs,series):
        value=value.translate(str.maketrans('0123456789,','۰۱۲۳۴۵۶۷۸۹٬'))
        chart=sparkline(trend[field].tolist(),color)
        content+=f'<div class="kpi"><div class="kpi-top"><p class="kpi-label">{label}</p><div class="kpi-icon" style="background:{color}">{icon}</div></div><p class="kpi-value" title="{escape(value)}">{escape(value)}</p><div class="kpi-unit">{unit}</div><div class="kpi-bottom"><span class="spark-label">روند ماهانهٔ بازه</span>{chart}</div></div>'
    st.markdown(content+'</div>',unsafe_allow_html=True)

# Visual system inspired by light sales analytics dashboards.
CSS += """
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 90% 0%,#e8f1ff 0,transparent 36%),#f4f7fc;}
[data-testid="stMainBlockContainer"]{max-width:1700px;padding:1.5rem 2.5rem 4rem;}
[data-testid="stSidebar"]{background:#fff;border-right:1px solid #e5ebf5;}
.side-brand{display:flex;gap:12px;align-items:center;padding:5px 0 22px;border-bottom:1px solid #edf1f7;margin-bottom:22px;}
.brand-mark{display:grid;place-items:center;background:linear-gradient(135deg,#267cf4,#725bed);width:44px;height:44px;color:white;border-radius:14px;font-size:25px;box-shadow:0 8px 18px #387be32b;}
.brand-name{font-weight:900;font-size:19px;color:#172b4d;}.brand-sub{font-size:10px;color:#8c9bb2;letter-spacing:1px;}
.page-heading{position:relative;overflow:hidden;background:linear-gradient(110deg,#183961,#215ac2 70%,#287bf0);border-radius:24px;padding:26px 30px;margin:0 0 22px;box-shadow:0 12px 32px #245aa521;min-height:155px;}
.page-heading:after{content:'';position:absolute;width:230px;height:230px;border:35px solid #ffffff09;border-radius:50%;left:10%;top:-100px;pointer-events:none;}
.heading-kicker{color:#c4d9fa;font-size:11px;margin:0;}.dashboard-title{color:white;font-size:30px;margin:7px 0;letter-spacing:-.5px;}.hero-sub{color:#d0e1fd;font-size:12px;margin:0;}.local-badge{background:#ffffff12;border:1px solid #ffffff30;color:#e1ecff;backdrop-filter:blur(6px);z-index:1;}
.metric-grid{gap:16px;direction:rtl;margin-bottom:16px;}
.kpi{display:block;position:relative;border-radius:20px;padding:20px 20px 12px;overflow:hidden;min-height:172px;border:1px solid #e7edf6;box-shadow:0 7px 22px #203f6d06;transition:transform .2s,box-shadow .2s;}
.kpi:hover{transform:translateY(-3px);box-shadow:0 13px 28px #203f6d12;}
.kpi-top{display:flex;align-items:center;justify-content:space-between;gap:9px;}.kpi-icon{border-radius:13px;width:37px;height:37px;box-shadow:none;}.kpi-label{margin:0;font-size:12px;color:#70839f;}.kpi-value{font-size:clamp(13px,1.35vw,22px);text-align:right;margin:14px 0 3px;font-weight:850;}.kpi-unit{font-size:10px;color:#8a9bb2;}
.kpi-bottom{display:flex;align-items:end;justify-content:space-between;gap:10px;margin-top:12px;}.sparkline{width:100px;height:28px;overflow:visible;}.spark-label{font-size:9px;color:#9caac0;}
.scope-strip{margin:4px 0 18px;gap:7px;}.scope-strip>span{background:#ffffffa8;border:1px solid #e3eaf5;border-radius:8px;padding:6px 10px;}.scope-note{color:#96a4b8!important;}
[data-testid="stTabs"] [role="tablist"]{padding:7px;border-radius:15px;box-shadow:0 3px 12px #223e6604;gap:5px;margin-bottom:20px;}
[data-testid="stTabs"] [role="tab"]{padding:11px 16px;border-radius:10px;font-size:12px;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:#287bf0;color:white!important;box-shadow:0 4px 10px #287bf025;}
.insight-grid{gap:14px;margin-bottom:24px;}.insight{border:1px solid #e5ecf5;border-radius:16px;border-right:4px solid var(--accent);padding:17px 20px;box-shadow:none;background:linear-gradient(100deg,#fff,#fafcff);}.insight-value{font-size:23px;color:#243b5c;}.insight-title{font-size:11px;}.insight-note{font-size:10px;line-height:1.8;}
[data-testid="stPlotlyChart"]{border-radius:20px;padding:12px 9px 5px;border:1px solid #e5ecf6;box-shadow:0 8px 26px #1f3e6a05;}
h3{font-size:18px!important;letter-spacing:0;}
[data-testid="stMultiSelect"] [data-tag]{background:#edf3ff!important;color:#316dc6!important;border-radius:7px;border:1px solid #dbe7fc;}
[data-testid="stMultiSelect"] [data-tag] span,[data-testid="stMultiSelect"] [data-tag] button{color:#316dc6!important;}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button{border:1px solid #dce7f6;border-radius:10px;color:#3f628f;font-size:12px;transition:all .2s;}
[data-testid="stButton"] button:hover{border-color:#287bf0;background:#edf4ff;color:#287bf0;}
[data-testid="stExpander"]{background:white;border-radius:14px;border-color:#e2eaf5;}
[data-testid="stChatMessage"]{box-shadow:0 6px 20px #26446f04;border-radius:20px;}
.section-eyebrow{color:#8a9bb4;font-size:10px;letter-spacing:.4px;margin-bottom:4px;}
@media(max-width:1100px){[data-testid="stMainBlockContainer"]{padding:2rem 1.3rem;}.kpi{padding:16px 12px;}.kpi-value{font-size:14px;}.sparkline{width:76px;}}
@media(max-width:750px){.page-heading{padding:22px;min-height:145px;}.dashboard-title{font-size:24px;}.kpi-value{font-size:16px;}.kpi{min-height:165px;}.kpi-label{font-size:11px;}}
@media(max-width:450px){[data-testid="stMainBlockContainer"]{padding:3.5rem .8rem 3rem;}.kpi-value{font-size:12px;}.kpi-icon{width:29px;height:29px;}.kpi-top{gap:5px;}.sparkline{width:62px;}.spark-label{font-size:8px;}.dashboard-title{font-size:22px;}.hero-sub{font-size:10px;}}
"""

def sparkline(values,color):
    values=[float(v) for v in values if v==v]
    if not values: return ''
    low,high=min(values),max(values)
    points=' '.join(f'{i*100/max(len(values)-1,1):.2f},{25-(v-low)/max(high-low,1)*22:.2f}' for i,v in enumerate(values))
    return f'<svg class="sparkline" viewBox="0 0 100 28" aria-label="روند ماهانه در محدوده انتخابی"><polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'

CSS += """
html,body,[data-testid="stAppViewContainer"]{background:#edf2fa;}
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 100% 0%,#dceaff 0%,transparent 45%),radial-gradient(ellipse at 0% 55%,#e8e9fa 0%,transparent 48%),linear-gradient(150deg,#f0f5fc,#eef2f9 65%,#f4f6fb);}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#ffffff 0%,#f4f7fd 100%);border-right:1px solid #dce5f3;}
[data-testid="stTabs"] [role="tablist"]{background:linear-gradient(110deg,#e0eaf9,#ecf2fc 65%,#e5ebfa);border:1px solid #d4e0f1;box-shadow:inset 0 1px 0 #ffffffbd,0 7px 22px #254e8510;border-radius:19px;padding:8px;gap:7px;min-height:66px;}
[data-testid="stTabs"] [role="tab"]{background:transparent;color:#526b8f;border:1px solid transparent!important;border-radius:13px;padding:12px 16px;transition:background .18s,box-shadow .18s,color .18s;font-weight:600;}
[data-testid="stTabs"] [role="tab"]:hover{background:#ffffffb8;color:#245fc1;border-color:#dce7f8!important;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:linear-gradient(125deg,#1e66d7,#3988fa);color:white!important;border:1px solid #2873e2!important;box-shadow:0 5px 13px #2667c732,inset 0 1px 0 #ffffff30;font-weight:800;}
[data-testid="stTabs"] [role="tab"]:focus-visible{outline:3px solid #739ce9;outline-offset:2px;}
[data-testid="stTabs"] [role="tab"]:before{display:inline-block;font-size:16px;line-height:1;color:#7991b3;margin-left:7px;}
[data-testid="stTabs"] [role="tab"]:nth-child(1):before{content:'▦';}
[data-testid="stTabs"] [role="tab"]:nth-child(2):before{content:'✧';}
[data-testid="stTabs"] [role="tab"]:nth-child(3):before{content:'◎';}
[data-testid="stTabs"] [role="tab"]:nth-child(4):before{content:'↗';}
[data-testid="stTabs"] [role="tab"]:nth-child(5):before{content:'≋';}
[data-testid="stTabs"] [role="tab"]:nth-child(6):before{content:'▤';}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]:before{color:#d9eaff;}
[data-testid="stTabs"] [data-baseweb="tab-highlight"],[data-testid="stTabs"] [data-baseweb="tab-border"]{display:none!important;}
.scope-strip>span{background:#ffffffc4;}
@media(max-width:1200px){[data-testid="stTabs"] [role="tab"]{padding:11px 12px;font-size:11px;}[data-testid="stTabs"] [role="tab"]:before{font-size:14px;margin-left:4px;}}
@media(max-width:750px){[data-testid="stTabs"] [role="tablist"]{min-height:59px;border-radius:16px;padding:6px;gap:3px;}[data-testid="stTabs"] [role="tab"]{padding:11px 12px;}}
"""


CSS += """
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 98% 0%,#dfeaff 0,transparent 38%),radial-gradient(ellipse at 0% 38%,#ece5fa 0,transparent 42%),radial-gradient(ellipse at 95% 88%,#e1f4ed 0,transparent 40%),#f1f4fa;}
[data-testid="stTabs"] [role="tab"]{--tab-color:#287bf0;--tab-soft:#eaf2ff;}
[data-testid="stTabs"] [role="tab"]:nth-child(2){--tab-color:#8056db;--tab-soft:#f0eafa;}
[data-testid="stTabs"] [role="tab"]:nth-child(3){--tab-color:#d96c78;--tab-soft:#fcecf0;}
[data-testid="stTabs"] [role="tab"]:nth-child(4){--tab-color:#159c96;--tab-soft:#e3f5f1;}
[data-testid="stTabs"] [role="tab"]:nth-child(5){--tab-color:#be792c;--tab-soft:#fff2df;}
[data-testid="stTabs"] [role="tab"]:nth-child(6){--tab-color:#606acb;--tab-soft:#eceefa;}
[data-testid="stTabs"] [role="tab"]:before{color:var(--tab-color);}
[data-testid="stTabs"] [role="tab"]:hover{background:var(--tab-soft);color:var(--tab-color);}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:var(--tab-color);border-color:var(--tab-color)!important;box-shadow:0 5px 12px #263a7024;}
.trace-hero{display:flex;align-items:center;justify-content:space-between;gap:18px;background:linear-gradient(110deg,#ececfb,#f5f2fc 52%,#e8f4f3);border:1px solid #dddff2;padding:24px 26px;border-radius:21px;margin:6px 0 20px;}
.trace-hero h3{margin:0 0 7px!important;padding:0!important;color:#414b8b;}.trace-hero p{margin:0;font-size:12px;line-height:2;color:#74809d;}.trace-emblem{display:grid;place-items:center;width:58px;height:58px;border-radius:18px;background:#6966ce;color:white;font-size:30px;flex:none;box-shadow:0 8px 20px #625ec329;}
.trace-title{font-size:15px;font-weight:800;margin:24px 0 12px;color:#334768;}.trace-sub{font-size:11px;color:#8794ac;font-weight:400;margin-right:9px;}
.source-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin-bottom:20px;}
.source-card{background:white;border:1px solid #e3e8f3;border-radius:17px;padding:19px 17px;border-top:3px solid var(--tone);min-width:0;box-shadow:0 7px 22px #2f447005;}
.source-type{background:var(--wash);color:var(--tone);font-size:10px;font-weight:800;display:inline-block;padding:5px 8px;border-radius:7px;letter-spacing:.5px;}.source-card h4{font-size:15px;font-weight:800;margin:12px 0 5px;color:#2c4365;}.source-file{font:11px Consolas,monospace;color:#8592ab;direction:ltr;text-align:right;}.source-card p{font-size:11px;line-height:2;color:#71809c;margin:10px 0 0;}
.definition-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px;}.definition-card{background:var(--wash);border:1px solid #e3e8f2;border-radius:17px;padding:20px;}.definition-card h4{color:var(--tone);font-size:13px;margin:0 0 9px;}.definition-card p{font-size:11px;line-height:2.1;color:#60728f;margin:0;}
.formula-panel{border-radius:18px;background:#fff;border:1px solid #e0e7f3;padding:22px;margin:15px 0;}.formula-chips{display:flex;gap:8px;align-items:center;flex-wrap:wrap;}.formula-chips span{font-size:11px;padding:8px 11px;border-radius:9px;white-space:nowrap;}.formula-plus{background:#e5f5ef;color:#248d72;}.formula-minus{background:#fcedef;color:#c16679;}.formula-result{background:#eceafb;color:#6f5ac5;font-weight:800;}.formula-panel small{display:block;color:#8a98af;margin-top:14px;font-size:10px;line-height:1.9;}
.audit-banner{display:flex;align-items:center;gap:18px;padding:20px 24px;border-radius:17px;background:linear-gradient(100deg,#e9f6f0,#f5faf8);border:1px solid #d5ecdf;margin:12px 0;}.audit-number{font-size:26px;font-weight:900;color:#218b6a;direction:ltr;white-space:nowrap;}.audit-copy{font-size:12px;color:#386d5a;line-height:2;}.audit-copy small{display:block;color:#7c9b8f;font-size:10px;}
.trace-meta{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 20px;}.trace-meta span{padding:8px 12px;background:#fff;border:1px solid #e2e7f2;border-radius:9px;font-size:10px;color:#8291a9;}.trace-meta b{color:#596d90;font-weight:600;}
@media(max-width:1100px){.source-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:750px){.definition-grid{grid-template-columns:1fr;}.trace-hero{padding:18px;}.trace-emblem{width:42px;height:42px;font-size:24px;}.audit-banner{padding:17px;gap:12px;}.trace-sub{display:block;margin:5px 0;}}
@media(max-width:450px){.source-grid{grid-template-columns:1fr;}.trace-hero h3{font-size:16px!important;}}
"""

def trace_intro(manifest):
    st.markdown('<div class="trace-hero"><div><h3>شفافیت در هر عدد</h3><p>منبع داده‌ها، قواعد مالی و کنترل‌های صحت؛ همه در یک مسیر قابل‌ردیابی.</p></div><div class="trace-emblem">▤</div></div>',unsafe_allow_html=True)
    sources={x['file']:x for x in manifest['sources']}
    specs=[('sales.parquet','فروش و سفارش‌ها','PARQUET','هر ردیف، یک قلم سفارش است؛ مبنای محاسبهٔ فروش، هزینه، مرجوعی و سود.','#387be0','#eaf2ff'),
        ('products.csv','کاتالوگ کالاها','CSV','اطلاعات کالا و اتصال آن به ساختار دسته‌بندی؛ برای تحلیل عملکرد دسته‌ها.','#875dce','#f0eafb'),
        ('customers.csv','مشتریان','CSV','مشخصات مشتریان؛ شناسهٔ مشتری سفارش‌ها به این جدول متصل می‌شود.','#239f87','#e4f6f0'),
        ('category_tree.csv','درخت دسته‌بندی','CSV','رابطهٔ دسته‌های سطح اول، دوم و سوم؛ مبنای گروه‌بندی کالاها.','#c28732','#fcf3e3')]
    html='<div class="trace-title">نقشهٔ منابع<span class="trace-sub">نقش هر دیتاست در تحلیل</span></div><div class="source-grid">'
    for file,title,kind,note,color,wash in specs:
        if file in sources:
            html+=f'<div class="source-card" style="--tone:{color};--wash:{wash}"><span class="source-type">{kind}</span><h4>{title}</h4><div class="source-file">{file}</div><p>{note}</p></div>'
    st.markdown(html+'</div>',unsafe_allow_html=True)
    definitions=[('فروش خالص','فروش پس از تخفیف، منهای بازپرداخت مرجوعی. مبلغ ارسال دریافتی از مشتری در این شاخص نیست.','#387be0','#eef4ff'),
        ('حاشیهٔ سود مشارکتی','مجموع سود مشارکتی ÷ مجموع فروش خالص × ۱۰۰؛ برای فروش خالص غیرمثبت تعریف نمی‌شود.','#875dce','#f4effb'),
        ('هدف حاشیهٔ سود','آستانهٔ ارزیابی ۱۵٪ است؛ قاعدهٔ بررسی عملکرد است و به معنی سود خالص شرکت نیست.','#239f87','#edf8f3')]
    html='<div class="trace-title">شاخص‌ها چگونه ساخته می‌شوند؟</div><div class="definition-grid">'
    for title,note,color,wash in definitions:
        html+=f'<div class="definition-card" style="--tone:{color};--wash:{wash}"><h4>{title}</h4><p>{note}</p></div>'
    html+='</div><div class="formula-panel"><div class="formula-chips"><span class="formula-result">سود مشارکتی =</span><span class="formula-plus">فروش پس از تخفیف</span><span class="formula-minus">− بهای کالا</span><span class="formula-minus">− هزینهٔ عملیاتی</span><span class="formula-minus">− بازپرداخت</span><span class="formula-plus">+ بهای بازیافتی</span><span class="formula-plus">+ ارسال دریافتی</span></div><small>تخفیف در مبلغ فروش لحاظ شده است و دوباره کسر نمی‌شود. هزینه‌های سفارش پیش از تجمیع در سطح ردیف تسهیم شده‌اند.</small></div>'
    st.markdown(html,unsafe_allow_html=True)
    checks=manifest['checks'];passed=sum(bool(x['passed']) for x in checks)
    st.markdown(f'<div class="audit-banner"><div class="audit-number">{passed} / {len(checks)}</div><div class="audit-copy">کنترل‌های پایهٔ داده با نتیجهٔ موفق<small>نتیجهٔ اجرای تحلیل روی کل دیتاست؛ مستقل از فیلترهای فعلی داشبورد. جزئیات هر کنترل در بخش زیر قابل مشاهده است.</small></div></div>',unsafe_allow_html=True)
    version=escape(str(manifest.get('formula_version','')))
    date=escape(str(manifest.get('executed_at_utc','')))
    st.markdown(f'<div class="trace-meta"><span>نسخهٔ فرمول: <b dir="ltr">{version}</b></span><span>اجرای تحلیل به UTC: <b dir="ltr">{date}</b></span><span>واحد مبلغ‌ها: <b>واحد</b></span></div>',unsafe_allow_html=True)

CSS += """
[data-testid="stTabs"] [role="tab"]:before{content:''!important;width:7px;height:7px;border-radius:3px;background:var(--tab-color);flex:none;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]:before{background:#ffffffb8;}
"""


CSS += """
.st-key-section_overview{--panel:#eef4ff;--table-accent:#3667ba;--table-soft:#edf3ff;--table-row:#f2f6fd;}
.st-key-section_assistant_tab{--panel:#f1ecfa;--table-accent:#7951b7;--table-soft:#f0e9fa;--table-row:#f6f1fc;}
.st-key-section_review{--panel:#fbedee;--table-accent:#a84664;--table-soft:#f9e9ef;--table-row:#fdf2f5;}
.st-key-section_explanation{--panel:#e7f4f0;--table-accent:#147e79;--table-soft:#e3f3ef;--table-row:#eff8f5;}
.st-key-section_costs{--panel:#fcf1df;--table-accent:#986023;--table-soft:#f9ecd7;--table-row:#fcf6eb;}
.st-key-section_trace{--panel:#edecfa;--table-accent:#5a53a6;--table-soft:#eceafb;--table-row:#f3f1fb;}
.st-key-section_overview,.st-key-section_assistant_tab,.st-key-section_review,.st-key-section_explanation,.st-key-section_costs,.st-key-section_trace{background:linear-gradient(135deg,var(--panel),#ffffff85);border:1px solid #ffffff;border-top:4px solid var(--table-accent);border-radius:22px;padding:22px 22px 28px;box-shadow:0 9px 28px #26395f08;}
.st-key-section_overview h3,.st-key-section_assistant_tab h3,.st-key-section_review h3,.st-key-section_explanation h3,.st-key-section_costs h3,.st-key-section_trace h3{color:var(--table-accent);}
[data-testid="stPlotlyChart"]{border-top:3px solid var(--table-accent,#3667ba);}
.insight{background:white!important;}.insight:nth-child(1){background:linear-gradient(110deg,#fff1f3,#fff8fa)!important;border-color:#f3d6de;}.insight:nth-child(2){background:linear-gradient(110deg,#fff1dc,#fff9ed)!important;border-color:#f0dfc2;}.insight:nth-child(3){background:linear-gradient(110deg,#ddf4e9,#f0faf6)!important;border-color:#c9e8db;}
@media(max-width:750px){.st-key-section_overview,.st-key-section_assistant_tab,.st-key-section_review,.st-key-section_explanation,.st-key-section_costs,.st-key-section_trace{padding:14px 12px 20px;border-radius:17px;}}
"""

CSS += """
/* Refined complementary palettes for costs, provenance and sidebar. */
.st-key-section_costs{--panel:#e3f2f3;--table-accent:#246c78;--table-soft:#daedf0;--table-row:#eef7f8;background:linear-gradient(130deg,#e1f1f3,#f3f9fa 65%,#e7eef9);border-top-color:#246c78;}
.st-key-section_trace{--panel:#e9edfb;--table-accent:#505ca0;--table-soft:#e4e8fa;--table-row:#f1f3fc;background:linear-gradient(130deg,#e5eafb,#f4f5fc 60%,#eae5f7);border-top-color:#505ca0;}
[data-testid="stTabs"] [role="tab"]:nth-child(5){--tab-color:#246c78;--tab-soft:#e0f0f2;}
[data-testid="stTabs"] [role="tab"]:nth-child(6){--tab-color:#505ca0;--tab-soft:#e6eafa;}
.st-key-section_costs [data-testid="stAlert"]{background:#f3fafb;border:1px solid #bbdce1;border-right:4px solid #438d9b;border-radius:12px;}
.st-key-section_costs [data-testid="stAlert"] p{color:#335f6b;}
.st-key-section_trace .trace-hero{background:linear-gradient(115deg,#dce5fa,#eeebfa 60%,#e6eefb);border-color:#d1daf1;}
.st-key-section_trace .trace-emblem{background:linear-gradient(140deg,#4b72ba,#7362b6);}
.st-key-section_trace .source-card{box-shadow:0 5px 16px #46558a09;}
[data-testid="stSidebar"]{background:linear-gradient(165deg,#e1eafa 0%,#edf0fc 45%,#e6edf7 100%);border-right:1px solid #cbd8ed;box-shadow:5px 0 24px #3c528310;}
[data-testid="stSidebarUserContent"]{padding:2rem 1.35rem;}
.side-brand{background:linear-gradient(120deg,#ffffffdd,#f3f5ffb8);border:1px solid #ffffff;border-radius:18px;padding:17px 14px;margin-bottom:25px;box-shadow:0 6px 20px #4d659c0b;}
.brand-mark{background:linear-gradient(140deg,#367bbf,#7b62ba);box-shadow:0 7px 15px #5277b329;}
.brand-name{color:#293f69;}.brand-sub{color:#8392b3;}
[data-testid="stSidebar"] h2{color:#344b76;font-size:17px;}
[data-testid="stSidebar"] label,[data-testid="stSidebar"] p{color:#405578;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#7889a8;font-weight:400;}
[data-testid="stSidebar"] [data-baseweb="input"],[data-testid="stSidebar"] [data-baseweb="select"]>div{background:#ffffffdc!important;border-color:#cbd8ed!important;border-radius:12px;box-shadow:0 3px 12px #3c528306;}
[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag]{background:#e7eafa!important;border-color:#d3dbf0!important;}
[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag] span,[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag] button{color:#53699b!important;}
[data-testid="stSidebar"] [data-testid="stButton"] button{background:linear-gradient(120deg,#446fae,#6d69b2);color:#fff;border:1px solid #667eb6;box-shadow:0 5px 14px #435d9f20;border-radius:12px;}
[data-testid="stSidebar"] [data-testid="stButton"] button:hover{background:linear-gradient(120deg,#375e9b,#5e5ba2);color:white;}
[data-testid="stSidebar"] [data-testid="stButton"] button p{color:white;}
[data-testid="stSidebar"] hr{border-color:#cbd7eb;}
"""

CSS += """
/* Focused revision: review in steel blue, provenance in emerald. */
.st-key-section_review{--panel:#e7eff6;--table-accent:#345c7b;--table-soft:#dfeaf3;--table-row:#eff4f8;background:linear-gradient(130deg,#e3edf5,#f6f9fc 65%,#edf2f8);border-top-color:#345c7b;}
.st-key-section_trace{--panel:#e6f3ed;--table-accent:#28765f;--table-soft:#deefe7;--table-row:#eff7f3;background:linear-gradient(130deg,#e2f1e9,#f6faf7 65%,#edf5ef);border-top-color:#28765f;}
[data-testid="stTabs"] [role="tab"]:nth-child(3){--tab-color:#345c7b;--tab-soft:#e1ebf3;}
[data-testid="stTabs"] [role="tab"]:nth-child(6){--tab-color:#28765f;--tab-soft:#deefe7;}
.st-key-section_review [data-testid="stMetric"]{background:linear-gradient(120deg,#ffffff,#edf3f9);border:1px solid #cfdde9;border-top:3px solid #527d9d;box-shadow:0 5px 15px #345c7b09;}
.st-key-section_review [data-testid="stMetricValue"]{color:#294e6d;}
.st-key-section_trace .trace-hero{background:linear-gradient(115deg,#d8ece2,#eaf5ef 65%,#e0efe8);border-color:#c5dfd1;}
.st-key-section_trace .trace-hero h3{color:#276b55;}
.st-key-section_trace .trace-hero p{color:#5d8172;}
.st-key-section_trace .trace-emblem{background:linear-gradient(140deg,#2a8569,#4a9b7d);box-shadow:0 8px 20px #28765f24;}
.st-key-section_trace .trace-title{color:#315e4c;}
.st-key-section_trace .definition-card{background:#f5faf7;border-color:#d9e8e0;}
.st-key-section_trace .formula-panel{border-color:#d3e5da;}
.st-key-section_trace .formula-result{background:#dceee4;color:#276b55;}
.st-key-section_trace .trace-meta span{border-color:#d3e5da;background:#f9fcfa;}
.st-key-section_trace .trace-meta b{color:#466f5b;}
.st-key-section_trace .source-card{border-color:#dce8e0;box-shadow:0 5px 16px #28765f06;}
[data-testid="stSidebarUserContent"]{padding:2rem 0;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#647998!important;}
[data-testid="stSidebar"] [data-testid="stDateInput"] input{font-size:10px!important;min-width:0;}
"""


CSS += """
.st-key-section_assistant_tab{--panel:#eee9fc;--table-accent:#6b4eb1;--table-soft:#eae2fa;--table-row:#f5f1fc;background:radial-gradient(ellipse at 0 0,#eadcfc,transparent 60%),linear-gradient(125deg,#eeeafb,#e7effa);border-top-color:#7652bc;padding:24px;}
.st-key-section_assistant_tab .assistant-intro{background:linear-gradient(115deg,#55418f,#7a54be 60%,#8c6ac8);border:1px solid #8f76c1;box-shadow:0 10px 26px #6345a125;padding:27px;border-radius:20px;}
.st-key-section_assistant_tab .assistant-intro h3{color:white!important;font-size:23px!important;}.st-key-section_assistant_tab .assistant-intro p{color:#e6dcf7;font-size:13px;}.st-key-section_assistant_tab .assistant-symbol{background:#ffffff20;border:1px solid #ffffff40;box-shadow:none;width:57px;height:57px;font-size:32px;}
.st-key-financial_transcript{background:linear-gradient(140deg,#f8f6fe,#eff4fc);border:1px solid #d8d4ee;border-radius:20px;padding:20px;scrollbar-width:thin;scrollbar-color:#b3a6d8 #f3f0fa;}
.st-key-section_assistant_tab [data-testid="stChatMessage"]{padding:23px;background:#fff;border:1px solid #ded9ed;border-right:4px solid #8e70bf;border-radius:17px;margin-bottom:16px;box-shadow:0 5px 15px #60488809;}
.st-key-section_assistant_tab [data-testid="stChatMessage"] p,.st-key-section_assistant_tab [data-testid="stChatMessage"] li{font-size:14px;line-height:2.2;color:#3d4763;}
.st-key-section_assistant_tab [data-testid="stChatMessage"] [data-testid="stButton"] button,.st-key-section_assistant_tab [data-testid="stChatMessage"] [data-testid="stDownloadButton"] button{font-size:10px;padding:5px 8px;min-height:32px;}
.st-key-section_assistant_tab [data-testid="stChatMessage"] [data-testid="stButton"] button{color:#ad4b67;border-color:#edcfda;background:#fff6f8;}
.st-key-section_assistant_tab [data-testid="stForm"]{background:linear-gradient(120deg,#ffffff,#f5f1fd);border:1px solid #cabbe5;border-top:3px solid #8060ba;border-radius:20px;padding:23px;margin-top:15px;box-shadow:0 7px 22px #6943a10c;}
.st-key-section_assistant_tab textarea{font-size:15px!important;line-height:2!important;background:#fff!important;}
.st-key-section_assistant_tab [data-testid="stFormSubmitButton"] button{background:linear-gradient(110deg,#6446a4,#8660c3);font-weight:750;min-height:47px;}
.chat-empty{background:#ffffff9e;text-align:center;border:1px dashed #c8b9e0;border-radius:18px;padding:30px 22px;margin:10px 0 20px;}.chat-empty>div{font-size:36px;color:#8c68c0;}.chat-empty h3{font-size:18px!important;}.chat-empty p{font-size:12px;color:#8290a9;line-height:2;}
@media(max-width:750px){.st-key-section_assistant_tab{padding:14px 10px;}.st-key-financial_transcript{padding:10px;}.st-key-section_assistant_tab [data-testid="stChatMessage"]{padding:14px;}.st-key-section_assistant_tab .assistant-intro{padding:19px;}.st-key-section_assistant_tab .assistant-intro h3{font-size:19px!important;}}
"""

CSS += """
/* Expressive header with individually tinted navigation tiles. */
.page-heading{background:linear-gradient(112deg,#343365 0%,#6050a2 38%,#a15d9b 72%,#d5898a 100%);border:1px solid #b092c4;box-shadow:0 12px 30px #6f4e9724;}
.page-heading:after{width:280px;height:280px;left:8%;top:-120px;border:40px solid #ffffff0b;}
.heading-kicker{color:#f0dff6;}.hero-sub{color:#f5e8f7;}.local-badge{background:#ffffff18;border-color:#ffffff38;color:#fff3fa;}.local-badge i{background:#98e4c3;box-shadow:0 0 0 4px #9be3c31a;}
[data-testid="stTabs"] [role="tablist"]{background:#ffffff8f;border:1px solid #ffffff;box-shadow:0 7px 20px #49456b0b;padding:8px;gap:8px;}
[data-testid="stTabs"] [role="tab"]{background:var(--tab-soft)!important;color:var(--tab-color)!important;border:1px solid #ffffff!important;box-shadow:inset 0 1px 0 #ffffffa8;padding:12px 15px;}
[data-testid="stTabs"] [role="tab"]:nth-child(1){--tab-color:#3467ac;--tab-soft:#e0ecfc;}
[data-testid="stTabs"] [role="tab"]:nth-child(2){--tab-color:#7b4bac;--tab-soft:#eee0f8;}
[data-testid="stTabs"] [role="tab"]:nth-child(3){--tab-color:#345c7b;--tab-soft:#dfeaf2;}
[data-testid="stTabs"] [role="tab"]:nth-child(4){--tab-color:#17857a;--tab-soft:#d9f0e9;}
[data-testid="stTabs"] [role="tab"]:nth-child(5){--tab-color:#246c78;--tab-soft:#daedf0;}
[data-testid="stTabs"] [role="tab"]:nth-child(6){--tab-color:#28765f;--tab-soft:#ddeddf;}
[data-testid="stTabs"] [role="tab"]:hover{box-shadow:0 4px 10px #4b4a7318,inset 0 1px 0 #ffffff;filter:brightness(.97);}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:var(--tab-color)!important;color:white!important;border-color:var(--tab-color)!important;box-shadow:0 5px 13px #3e38692a;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]:before{background:#fff;}
@media(max-width:1200px){[data-testid="stTabs"] [role="tab"]{padding:11px 12px;}}
"""

CSS += """
.calendar-label{font-size:13px;font-weight:800;color:#3d557c;margin:7px 0 12px;}
[data-testid="stSidebar"] [data-testid="stForm"]{background:#ffffffa1;border:1px solid #d3ddf1;border-radius:16px;padding:15px 13px;box-shadow:0 5px 14px #4b588e08;}
[data-testid="stSidebar"] [data-testid="stForm"] input{direction:ltr;text-align:center;font-size:15px!important;letter-spacing:1px;color:#3f527a;}
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button{background:linear-gradient(110deg,#4d73ac,#7564ac);color:white;border:0;border-radius:10px;min-height:40px;}
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button p{color:white!important;}
.brand-sub{letter-spacing:0;font-size:11px;}
[data-testid="stTabs"] [role="tab"]:nth-child(2){--tab-color:#87549e;--tab-soft:#f0dff1;box-shadow:inset 0 0 0 1px #c6a5d2,0 4px 12px #8c5c9d13;font-weight:850;}
[data-testid="stTabs"] [role="tab"]:nth-child(2):before{width:9px;height:9px;border-radius:50%;background:#ad6caa;box-shadow:0 0 0 4px #e4c6e6;}
[data-testid="stTabs"] [role="tab"]:nth-child(2)[aria-selected="true"]:before{background:#fff;box-shadow:0 0 0 4px #ffffff22;}
.st-key-section_assistant_tab{--table-accent:#825199;--table-soft:#eee1f2;--table-row:#f8f1fa;background:radial-gradient(ellipse at 98% 0,#f5e1ee,transparent 55%),radial-gradient(ellipse at 0 80%,#e3ebfa,transparent 70%),#f4eff9;border-top-color:#9663ac;}
.st-key-section_assistant_tab .assistant-intro{position:relative;overflow:hidden;background:linear-gradient(115deg,#4a426f,#855391 58%,#bc7d9e);border:1px solid #ad8abf;box-shadow:0 10px 24px #79508c21;padding:28px;}
.st-key-section_assistant_tab .assistant-intro h3{font-size:25px!important;letter-spacing:0;}
.st-key-section_assistant_tab .assistant-intro p{font-size:13px;max-width:690px;color:#f0e4f2;}
.assistant-kicker{font-size:10px;color:#e2cde6;margin-bottom:7px;}
.assistant-capabilities{display:flex;gap:8px;flex-wrap:wrap;margin-top:15px;}
.assistant-capabilities span{font-size:10px;color:#f6ecfa;border:1px solid #ffffff35;background:#ffffff12;border-radius:8px;padding:5px 10px;}
.st-key-section_assistant_tab .assistant-symbol{width:65px;height:65px;border-radius:20px;background:#ffffff18;color:#fff3fb;border:1px solid #ffffff35;font-size:34px;}
.st-key-financial_transcript{background:linear-gradient(145deg,#fcf8fd,#f1f4fc);border-color:#d9cbe6;box-shadow:inset 0 1px 0 #fff;}
.st-key-section_assistant_tab [data-testid="stForm"]{border-top-color:#a575b4;border-color:#dac8e4;background:linear-gradient(110deg,#fff,#fbf3fa);}
.st-key-section_assistant_tab [data-testid="stFormSubmitButton"] button{background:linear-gradient(110deg,#795196,#ab729f);box-shadow:0 4px 12px #8d5a9a22;}
@media(max-width:750px){.st-key-section_assistant_tab .assistant-intro{padding:20px;}.st-key-section_assistant_tab .assistant-intro h3{font-size:21px!important;}.st-key-section_assistant_tab .assistant-symbol{width:43px;height:43px;font-size:27px;}.assistant-capabilities{gap:5px;}.assistant-capabilities span{font-size:9px;}}
"""

CSS += """
.st-key-section_assistant_tab{background:linear-gradient(130deg,#f5e5f1 0%,#eee9fa 48%,#e5edf9 100%);border-top:4px solid #a6639a;}
.st-key-section_assistant_tab .assistant-intro{background:linear-gradient(110deg,#333d65 0%,#755486 48%,#ba7390 100%);padding:30px 32px;min-height:172px;border-radius:24px;}
.st-key-section_assistant_tab .assistant-intro h3{font-size:29px!important;font-weight:900!important;}
.st-key-section_assistant_tab .assistant-intro p{font-size:14px;line-height:2;}
.st-key-section_assistant_tab .assistant-capabilities span{background:#ffffff20;font-size:11px;padding:5px 11px;}
.st-key-section_assistant_tab [data-testid="stPopover"] button{background:#ffffffb3;border:1px solid #dbc8e3;border-radius:12px;color:#76538d;min-height:42px;}
.st-key-section_assistant_tab [data-testid="stForm"]{background:linear-gradient(125deg,#fff,#fff8fd);border:1px solid #d7bbdf;border-top:4px solid #ae71a8;border-radius:20px;padding:24px;box-shadow:0 8px 25px #9a609315;}
.st-key-section_assistant_tab [data-testid="stFormSubmitButton"] button{background:linear-gradient(110deg,#6f528d,#b36e95);min-height:50px;font-size:14px;}
.chat-empty{padding:20px;margin:5px 0 12px;background:#ffffff90;}
@media(max-width:750px){.st-key-section_assistant_tab .assistant-intro{padding:20px;}.st-key-section_assistant_tab .assistant-intro h3{font-size:23px!important;}.st-key-section_assistant_tab [data-testid="stForm"]{padding:16px;}}
"""

CSS += """
/* Keep answer prose RTL without reversing chart axes or numeric tables. */
.st-key-financial_transcript [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {
    direction:rtl;text-align:right;line-height:2.15;overflow-wrap:anywhere;
}
.st-key-financial_transcript [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {
    line-height:2.15;margin-bottom:1rem;
}
.st-key-financial_transcript [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ul,
.st-key-financial_transcript [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] ol {
    padding-right:1.5rem;padding-left:0;
}
"""

CSS += """
/* Sidebar shares the main page background; date form stays independent. */
[data-testid="stSidebar"]{background:transparent!important;border-right:1px solid #dce3ee;box-shadow:none;}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] label,[data-testid="stSidebar"] p{color:#405578!important;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p{color:#7889a8!important;}
[data-testid="stSidebar"] [data-testid="stForm"]{background:#ffffff;border:1px solid #d3ddf1;box-shadow:none;}
[data-testid="stSidebar"] [data-baseweb="input"],
[data-testid="stSidebar"] [data-baseweb="base-input"],
[data-testid="stSidebar"] [data-baseweb="select"]>div{background:#ffffff!important;border-color:#cbd8ed!important;box-shadow:none;}
[data-testid="stSidebar"] input,[data-testid="stSidebar"] [data-testid="stForm"] input{background:transparent!important;color:#405578!important;-webkit-text-fill-color:#405578!important;caret-color:#405578;}
[data-testid="stSidebar"] input::placeholder{color:#7889a8!important;-webkit-text-fill-color:#7889a8!important;}
[data-testid="stSidebar"] [data-baseweb="select"]{color:#405578;}
[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag]{background:#EDE6F4!important;border-color:#D9CDE9!important;}
[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag] span,
[data-testid="stSidebar"] [data-testid="stMultiSelect"] [data-tag] button{color:#65527D!important;}
[data-testid="stSidebar"] [data-testid="stButton"] button,
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button{background:#66508c;border:1px solid #9078b7;box-shadow:none;color:#fff!important;}
[data-testid="stSidebar"] [data-testid="stButton"] button:hover,
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button:hover{background:#7b62a5;border-color:#bda4e5;}
[data-testid="stSidebar"] [data-testid="stBaseButton-headerNoPadding"],
[data-testid="stSidebar"] [data-testid="stIconMaterial"]{color:#647998!important;}
[data-testid="stSidebar"] hr{border-color:#cbd7eb;}
"""

CSS += """
/* Preserve the existing light date filter form. */
[data-testid="stSidebar"] [data-testid="stForm"]{background:#edf2fb!important;border:1px solid #d3ddf1!important;box-shadow:0 5px 14px #4b588e08;}
[data-testid="stSidebar"] [data-testid="stForm"] label,
[data-testid="stSidebar"] [data-testid="stForm"] p{color:#405578!important;}
[data-testid="stSidebar"] [data-testid="stForm"] [data-baseweb="input"],
[data-testid="stSidebar"] [data-testid="stForm"] [data-baseweb="base-input"]{background:#ffffff!important;border-color:#cbd8ed!important;}
[data-testid="stSidebar"] [data-testid="stForm"] input{color:#3f527a!important;-webkit-text-fill-color:#3f527a!important;caret-color:#3f527a;}
[data-testid="stSidebar"] [data-testid="stForm"] input::placeholder{color:#7889a8!important;-webkit-text-fill-color:#7889a8!important;}
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button{background:linear-gradient(110deg,#4d73ac,#7564ac)!important;border:0!important;}
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button p{color:#ffffff!important;}
"""

CSS += """
/* Persian reading order and a restrained typography hierarchy. */
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stWidgetLabel"], [data-testid="stExpander"] summary {
    direction:rtl;text-align:right;
}
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    line-height:2;font-weight:400;letter-spacing:normal;
}
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] strong,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {font-weight:750;}
[data-testid="stHeading"] h1,[data-testid="stHeading"] h2,[data-testid="stHeading"] h3 {
    direction:rtl;text-align:right;font-weight:800!important;letter-spacing:normal;
    line-height:1.7;padding-bottom:.6rem;
}
[data-testid="stWidgetLabel"] p {font-weight:650!important;line-height:1.8;}
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] ul,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] ol,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] ul {
    direction:rtl;padding-right:1.5rem;padding-left:0;text-align:right;
}
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] li {line-height:2;margin-bottom:.3rem;}
[data-testid="stMainBlockContainer"] textarea {direction:rtl;text-align:right;line-height:2;}
[data-testid="stMetricLabel"] {direction:rtl;text-align:right;font-weight:650;}
[data-testid="stMetricValue"],.kpi-value {direction:ltr;text-align:right;font-variant-numeric:tabular-nums;}
.kpi-copy,.insight-title,.insight-note,.hero-sub,.heading-kicker {direction:rtl;text-align:right;}
[data-testid="stTabs"] [role="tab"] p {font-weight:600!important;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {font-weight:800!important;}
[data-testid="stMainBlockContainer"] pre,[data-testid="stMainBlockContainer"] code {direction:ltr;text-align:left;unicode-bidi:isolate;}
"""

CSS += """
/* Five focused project sections; assistant is the initial page. */
[data-testid="stTabs"] [role="tab"]:nth-child(1){--tab-color:#7951a3;--tab-soft:#eee1f6;}
[data-testid="stTabs"] [role="tab"]:nth-child(2){--tab-color:#aa526d;--tab-soft:#f6e2e8;}
[data-testid="stTabs"] [role="tab"]:nth-child(3){--tab-color:#345c7b;--tab-soft:#dfeaf2;}
[data-testid="stTabs"] [role="tab"]:nth-child(4){--tab-color:#17857a;--tab-soft:#d9f0e9;}
[data-testid="stTabs"] [role="tab"]:nth-child(5){--tab-color:#9c6a2f;--tab-soft:#f5e9d8;}
.st-key-section_leakage{--panel:#f8e9ef;--table-accent:#a65070;--table-soft:#f8e6ed;--table-row:#fdf3f6;background:linear-gradient(130deg,#f6e5ec,#fff7fa 65%,#ede8f8);border:1px solid #fff;border-top:4px solid #a65070;border-radius:22px;padding:22px 22px 28px;}
.st-key-section_proposals{--panel:#f7efdf;--table-accent:#986b32;--table-soft:#f8eddb;--table-row:#fdf8ef;background:linear-gradient(130deg,#f7eddb,#fffaf1 65%,#eff2e7);border:1px solid #fff;border-top:4px solid #986b32;border-radius:22px;padding:22px 22px 28px;}
.st-key-section_leakage h3{color:#994e6e}.st-key-section_proposals h3{color:#946431}
.local-badge{max-width:320px;white-space:normal;line-height:1.9;flex-shrink:0;}
@media(max-width:750px){.st-key-section_leakage,.st-key-section_proposals{padding:14px 12px 20px;}.local-badge{max-width:100%;}}
"""

CSS += """
[data-testid="stTabs"] [role="tab"]:nth-child(6){--tab-color:#ab603b;--tab-soft:#fae6d9;}
.st-key-section_campaign{--panel:#faebdf;--table-accent:#ab603b;--table-soft:#fae9dd;--table-row:#fdf6ef;background:linear-gradient(130deg,#fae8db,#fff9f0 65%,#f6e5ed);border:1px solid #fff;border-top:4px solid #ab603b;border-radius:22px;padding:22px 22px 28px;}
.st-key-section_campaign h3{color:#995a35}
"""

CSS += """
/* Financial navigation: individual color accents and a raised active state. */
.st-key-dashboard_section{margin:0 0 24px;direction:rtl;background:linear-gradient(110deg,#fffaf4,#f5edf9 55%,#eef5f5);border:1px solid #fff;border-radius:22px;padding:12px;box-shadow:0 8px 26px #61496b0d;}
.st-key-dashboard_section [data-testid="stButtonGroup"]>div{gap:10px;flex-wrap:wrap;}
.st-key-dashboard_section button{--nav:#7951a3;--soft:#f0e5f8;position:relative;min-height:57px;flex:1;justify-content:center;gap:10px;border-radius:15px!important;padding:12px 19px!important;border:1px solid color-mix(in srgb,var(--nav) 23%,white)!important;background:linear-gradient(135deg,white,var(--soft))!important;color:var(--nav)!important;box-shadow:0 3px 9px #30234306;transition:transform .18s ease,box-shadow .18s ease,background .18s ease;}
.st-key-dashboard_section button p{font-size:14px!important;font-weight:800!important;white-space:nowrap;}
.st-key-dashboard_section button::before{content:'✦';font-size:20px;line-height:1;color:var(--nav);}
.st-key-dashboard_section button:nth-child(2){--nav:#ac526e;--soft:#f9e6ed;}
.st-key-dashboard_section button:nth-child(2)::before{content:'↘';}
.st-key-dashboard_section button:nth-child(3){--nav:#376b91;--soft:#e6f0fa;}
.st-key-dashboard_section button:nth-child(3)::before{content:'⌕';}
.st-key-dashboard_section button:nth-child(4){--nav:#188578;--soft:#e0f3ed;}
.st-key-dashboard_section button:nth-child(4)::before{content:'↗';}
.st-key-dashboard_section button:nth-child(5){--nav:#996b2e;--soft:#fbefd9;}
.st-key-dashboard_section button:nth-child(5)::before{content:'✓';}
.st-key-dashboard_section button:nth-child(6){--nav:#b3673d;--soft:#fbe8da;}
.st-key-dashboard_section button:nth-child(6)::before{content:'◈';}
.st-key-dashboard_section button:hover{transform:translateY(-2px);box-shadow:0 7px 17px #56416419;border-color:var(--nav)!important;}
.st-key-dashboard_section button[aria-pressed="true"]{background:linear-gradient(120deg,var(--nav),color-mix(in srgb,var(--nav) 78%,#34233e))!important;color:white!important;border-color:var(--nav)!important;box-shadow:0 7px 18px color-mix(in srgb,var(--nav) 25%,transparent);}
.st-key-dashboard_section button[aria-pressed="true"]::before{color:white;}
.st-key-dashboard_section button:focus-visible{outline:3px solid #b39bc8!important;outline-offset:3px;}
@media(max-width:750px){.st-key-dashboard_section{padding:9px;border-radius:17px;}.st-key-dashboard_section button{padding:9px 12px!important;min-height:48px;}.st-key-dashboard_section button p{font-size:12px!important;}}
@media(prefers-reduced-motion:reduce){.st-key-dashboard_section button{transition:none;transform:none!important;}}
"""

CSS += """
/* Keep the colored navigation, without decorative symbols. */
.st-key-dashboard_section button::before{content:none!important;display:none!important;}
"""

CSS += """
/* Full-width navigation header with readable, unclipped labels. */
.st-key-dashboard_section{width:100%;box-sizing:border-box;padding:19px 20px 21px;border-radius:22px;border:1px solid #fff;border-top:4px solid #7951a3;background:linear-gradient(125deg,#eee4f5,#fff9f3 60%,#e9f1f5);box-shadow:0 9px 28px #26395f08;overflow:visible;}
.st-key-dashboard_section [data-testid="stButtonGroup"],
.st-key-dashboard_section [data-testid="stButtonGroup"]>div{width:100%;max-width:100%;overflow:visible;}
.st-key-dashboard_section [data-testid="stButtonGroup"]>div{display:flex;flex-wrap:wrap;gap:12px;}
.st-key-dashboard_section button{flex:1 1 145px;min-width:145px;max-width:100%;min-height:60px;height:auto!important;box-sizing:border-box;padding:14px 18px!important;white-space:normal!important;overflow:visible!important;}
.st-key-dashboard_section button>div{overflow:visible!important;max-width:100%;}
.st-key-dashboard_section button p{white-space:normal!important;overflow:visible!important;text-overflow:clip!important;font-size:15px!important;line-height:1.9!important;text-align:center;word-break:normal;}
.st-key-dashboard_section button::before{content:none!important;display:none!important;}
@media(max-width:750px){.st-key-dashboard_section{padding:14px 12px;}.st-key-dashboard_section button{flex:1 1 135px;min-width:125px;min-height:54px;padding:11px 12px!important;}.st-key-dashboard_section button p{font-size:13px!important;}}
"""

CSS += """
.st-key-financial_question_topics{background:linear-gradient(120deg,#f3eaf8,#fff9f4);border:1px solid #e1d1e9!important;border-radius:20px;padding:20px!important;margin:15px 0;}
.st-key-financial_question_topics h3{color:#76518c;font-size:20px!important;}
.st-key-financial_question_topics button{white-space:normal!important;min-height:54px;border-radius:13px!important;border:1px solid #dac5e5!important;background:#fff!important;color:#704d86!important;}
.st-key-financial_question_topics button p{white-space:normal!important;line-height:1.9;font-weight:650;}
"""

# Right-hand workspace navigation; presentation only, financial logic unchanged.
CSS += """
[data-testid="stAppViewContainer"]{flex-direction:row-reverse;background:radial-gradient(ellipse at 85% 0%,#e9e6f4 0,transparent 45%),#f7f8fc;}
[data-testid="stSidebar"]{left:auto;right:0;border-right:0!important;border-left:1px solid #e3deee;background:linear-gradient(180deg,#f9f6fc,#f1f3fa)!important;box-shadow:-6px 0 30px #31215106;}
[data-testid="stSidebarUserContent"]{padding:1.6rem 1.1rem!important;direction:rtl;}
[data-testid="stSidebarCollapsedControl"]{left:auto;right:1rem;}
[data-testid="stMainBlockContainer"]{padding-top:1.7rem;}
.side-brand{padding:0 6px 20px;margin-bottom:20px;}
.brand-mark{background:linear-gradient(140deg,#51417f,#966bb7);border-radius:15px;}
.brand-name{color:#352953;font-size:21px;}.brand-sub{letter-spacing:0;font-size:11px;}
.st-key-workspace_page [role="radiogroup"]{gap:9px;}
.st-key-workspace_page [role="radiogroup"]>label{display:flex;align-items:center;gap:12px;width:100%;min-height:54px;padding:12px 14px;box-sizing:border-box;border:1px solid transparent;border-radius:13px;background:#ffffffa8;transition:background .15s,border-color .15s;}
.st-key-workspace_page [role="radiogroup"]>label:hover{background:#eee7f6;border-color:#dacee7;}
.st-key-workspace_page [role="radiogroup"]>label:has(input:checked){background:linear-gradient(110deg,#ede4f6,#e4eafb);border-color:#c8b7dd;box-shadow:0 4px 12px #58417d0a;}
.st-key-workspace_page [role="radiogroup"]>label p{font-size:13px!important;font-weight:700;line-height:1.8;text-align:right;white-space:normal;}
.page-heading{background:linear-gradient(115deg,#282846,#514071 60%,#826494);border:1px solid #74628c;border-radius:24px;padding:29px 30px;min-height:148px;box-shadow:0 12px 35px #39305216;}
.page-heading .dashboard-title{font-size:31px;color:#fff;line-height:1.7;}.page-heading .hero-sub{color:#e1daee;line-height:2;font-size:13px;}.heading-kicker{color:#c6bbda;font-size:12px;}
.workspace-heading{background:linear-gradient(115deg,#fff,#f1edf8);border:1px solid #e2d9ec;border-right:4px solid #8a65ac;border-radius:19px;padding:20px 25px;margin-bottom:22px;box-shadow:0 5px 20px #42335e05;}
.workspace-heading>span{font-size:11px;color:#89759e;}.workspace-heading h2{color:#473259;font-size:25px!important;margin:3px 0!important;padding:0!important;}.workspace-heading p{color:#7b6f87;font-size:13px;margin:6px 0 0;line-height:2;}
.kpi{border-radius:20px;border-color:#e6e1ef;box-shadow:0 7px 25px #47355e07;}.kpi:nth-child(1){background:linear-gradient(145deg,#fff,#edf3ff);}.kpi:nth-child(2){background:linear-gradient(145deg,#fff,#eaf7f0);}.kpi:nth-child(3){background:linear-gradient(145deg,#fff,#f2edfc);}.kpi:nth-child(4){background:linear-gradient(145deg,#fff,#fff3e7);}
@media(max-width:750px){.page-heading{padding:22px;}.page-heading .dashboard-title{font-size:24px;}.workspace-heading{padding:17px;}.workspace-heading h2{font-size:21px!important;}}
"""

CSS += """
/* Sidebar sections are full-width header buttons, not radio choices. */
.st-key-workspace_navigation{display:flex;flex-direction:column;gap:12px;padding:4px 0 12px;}
[data-testid="stSidebar"] .st-key-workspace_navigation [data-testid="stButton"] button{position:relative;min-height:72px;padding:17px 19px!important;border-radius:16px;border:1px solid #e1d8eb;background:linear-gradient(115deg,#fff,#f8f5fc);box-shadow:0 4px 14px #4c356309;color:#514165!important;justify-content:flex-start;text-align:right;transition:background .15s,box-shadow .15s;}
[data-testid="stSidebar"] .st-key-workspace_navigation [data-testid="stButton"] button p{color:inherit!important;font-size:15px!important;font-weight:750!important;line-height:1.9;white-space:normal;text-align:right;}
[data-testid="stSidebar"] .st-key-workspace_navigation [data-testid="stButton"] button:hover{border-color:#bca5d2;background:linear-gradient(115deg,#f6effc,#eee8f7);box-shadow:0 6px 18px #60437d13;}
[data-testid="stSidebar"] .st-key-workspace_navigation [data-testid="stButton"] button[kind="primary"]{background:linear-gradient(110deg,#55416f,#806294)!important;color:#fff!important;border-color:#785c8e;box-shadow:0 7px 20px #5d427b28;}
[data-testid="stSidebar"] .st-key-workspace_navigation [data-testid="stButton"] button[kind="primary"]::after{content:'';position:absolute;right:0;top:20%;bottom:20%;width:4px;background:#d8b8ec;border-radius:4px 0 0 4px;}
"""
