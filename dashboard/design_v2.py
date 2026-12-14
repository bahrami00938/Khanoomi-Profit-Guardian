"""Presentation for the optional four-page comparison version."""
import streamlit as st

PAGES = {
    'نمای مدیریتی': ('Executive Overview', 'تصویر کلی عملکرد', 'فروش خالص، سود مشارکتی و روند عملکرد در محدودهٔ انتخاب‌شده'),
    'تحلیل سودآوری': ('Profit Analysis', 'از نتیجه تا عوامل تغییر', 'مقایسهٔ دسته‌ها، تجزیهٔ سود و هزینه و بررسی سناریوهای فرضی'),
    'نشت درآمد و پیگیری': ('Revenue Leakage', 'موارد مهم برای بررسی', 'شناسایی زیان و علائم مالی؛ اولویت‌بندی و ثبت پیگیری انسانی'),
    'دستیار مالی': ('AI Agent Insights', 'پرسش شما، تحلیل مستند', 'پاسخ از ابزارهای محاسباتی، همراه با شواهد و نمودارهای مرتبط'),
}

def install():
    st.markdown('''<style>
    [data-testid="stAppViewContainer"]{background:#f3f5fa;}
    [data-testid="stMainBlockContainer"]{max-width:1620px;padding-top:1.3rem;}
    .rg-v2-hero{display:flex;justify-content:space-between;gap:25px;align-items:center;background:linear-gradient(110deg,#202b48,#493d68 60%,#795675);padding:26px 32px;border-radius:24px;margin-bottom:24px;box-shadow:0 12px 32px #26345118;}
    .rg-v2-brand{font-size:12px;color:#e1d5f4;letter-spacing:1px;direction:ltr;text-align:right;}
    .rg-v2-hero h1{font-size:29px!important;font-weight:850!important;color:#fff!important;margin:6px 0!important;padding:0!important;}
    .rg-v2-hero p{font-size:13px;color:#e6dfee!important;margin:0;line-height:2;}
    .rg-v2-version{border:1px solid #ffffff48;border-radius:20px;padding:8px 15px;color:#f8efff;font-size:12px;white-space:nowrap;}
    .rg-v2-page{display:flex;justify-content:space-between;align-items:end;gap:16px;margin:12px 0 22px;border-bottom:1px solid #dde2ef;padding-bottom:17px;}
    .rg-v2-page h2{font-size:25px!important;font-weight:800;color:#293752;margin:4px 0;padding:0;}
    .rg-v2-page p{color:#67738b;font-size:13px;margin:6px 0;}
    .rg-v2-eyebrow{color:#81609e;font-size:12px;font-weight:650;}
    .rg-v2-en{direction:ltr;font-size:12px;color:#7e8ba3;white-space:nowrap;}
    [data-testid="stSidebar"] [data-testid="stRadio"]>div{gap:8px;}
    [data-testid="stSidebar"] [data-testid="stRadio"] label{background:#242630;border:1px solid #393b49;border-radius:12px;padding:11px 13px;margin:0;}
    [data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked){background:#493a61;border-color:#aa8acb;}
    [data-testid="stSidebar"] [data-testid="stRadio"] label p{font-weight:600!important;}
    .st-key-v2_category_analysis{background:#fff;border:1px solid #e1e6ef;border-radius:20px;padding:24px;margin:10px 0 22px;}
    [data-testid="stMetric"]{box-shadow:0 6px 18px #293b5207;}
    @media(max-width:750px){.rg-v2-hero{padding:20px;}.rg-v2-hero h1{font-size:22px!important;}.rg-v2-version{display:none;}.rg-v2-page{align-items:start;flex-direction:column;}.rg-v2-page h2{font-size:22px!important;}.st-key-v2_category_analysis{padding:12px;}}
    </style>''', unsafe_allow_html=True)

def header():
    st.markdown('''<div class="rg-v2-hero"><div><div class="rg-v2-brand">REVENUE GUARDIANS / KHANOOMI</div><h1>دیده‌بان سود خانومی</h1><p>از شناخت عملکرد تا بررسی عوامل کاهش سود؛ تصمیم‌گیری با شواهد</p></div><div class="rg-v2-version">نسخهٔ دوم · چهار صفحه</div></div>''', unsafe_allow_html=True)

def page_heading(page):
    english, kicker, description = PAGES[page]
    st.markdown(f'<div class="rg-v2-page"><div><div class="rg-v2-eyebrow">{kicker}</div><h2>{page}</h2><p>{description}</p></div><span class="rg-v2-en">{english}</span></div>', unsafe_allow_html=True)
