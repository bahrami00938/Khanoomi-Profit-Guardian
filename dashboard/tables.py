"""Read-only presentation; escaped HTML, original numeric data remains unchanged."""
from html import escape
import math
import pandas as pd
import streamlit as st

def fa(value):
    return str(value).translate(str.maketrans('0123456789,.','۰۱۲۳۴۵۶۷۸۹٬٫'))

CSS='''<style>
.fin-table-wrap{direction:rtl;background:white;border:1px solid #e3eaf4;border-radius:20px;box-shadow:0 8px 28px #203a6308;margin:6px 0 12px;overflow:hidden;font-family:Vazirmatn,sans-serif;}
.fin-table-toolbar{display:flex;align-items:center;justify-content:space-between;padding:12px 18px;border-bottom:1px solid #e7edf5;background:white;gap:12px;}
.fin-table-label{font-size:12px;font-weight:700;color:#27456c;display:flex;align-items:center;gap:8px;}
.fin-table-label:before{content:'▤';color:#287bf0;font-size:18px;}
.fin-table-count{font-size:10px;color:#8292a9;background:#f0f5fc;border-radius:6px;padding:4px 8px;}
.fin-table-scroll{overflow:auto;scrollbar-width:thin;scrollbar-color:#cbd8e9 #f7faff;}
.fin-table{width:100%;border-collapse:separate;border-spacing:0;direction:rtl;font-family:Vazirmatn,sans-serif;font-size:12px;}
.fin-table th{position:sticky;top:0;z-index:1;background:#f2f6fd;color:#41628e;padding:15px 18px;text-align:right;font-weight:650;font-size:11px;border-bottom:1px solid #dfe8f4;white-space:nowrap;}
.fin-table td{padding:14px 18px;border-bottom:1px solid #edf2f8;color:#344c6c;text-align:right;white-space:nowrap;line-height:1.7;}
.fin-table tr:nth-child(even) td{background:#f9fbfe;}
.fin-table tbody tr:hover td{background:#edf5ff!important;}
.fin-table tr:last-child td{border-bottom:0;}
.fin-table .row-no{color:#a1afc1;font-size:10px;width:32px;}
.fin-table .numeric{font-variant-numeric:tabular-nums;direction:ltr;unicode-bidi:isolate;display:inline-block;font-weight:550;}
.fin-table .positive{color:#089762!important;}
.fin-table .negative{color:#dc5367!important;}
.fin-table .id-value{color:#287bf0;font-weight:700;background:#edf4ff;padding:3px 7px;border-radius:5px;}
.fin-table .muted{color:#a4afbf;}
.table-pill{display:inline-flex;align-items:center;gap:6px;font-size:10px;font-weight:600;padding:4px 9px;border-radius:20px;}
.table-pill:before{content:'';width:5px;height:5px;border-radius:50%;background:currentColor;}
.pill-red{background:#ffedf0;color:#d65268;}.pill-amber{background:#fff4e4;color:#bc831c;}.pill-green{background:#e7f7f0;color:#119365;}.pill-blue{background:#edf3ff;color:#4b7cc7;}
.margin-cell{display:flex;gap:10px;align-items:center;justify-content:space-between;min-width:115px;}
.margin-track{width:48px;height:4px;background:#e7edf5;border-radius:6px;overflow:hidden;direction:ltr;}
.margin-track i{display:block;height:100%;border-radius:6px;}
.fin-table .hash{font:10px Consolas,monospace;direction:ltr;display:inline-block;color:#7c8da5;max-width:290px;overflow:hidden;text-overflow:ellipsis;vertical-align:middle;}
.fin-table-footer{font-size:10px;color:#94a3b9;padding:8px 18px;background:#fbfcff;border-top:1px solid #edf2f8;}
/* Rich section-aware tables: contrast comes from the section palette. */
.fin-table-wrap{border-color:var(--table-accent,#5362b9);border-width:1px;box-shadow:0 9px 24px #2839670d;}
.fin-table-toolbar{background:var(--table-soft,#eceefa);border-bottom:0;padding:15px 18px;}
.fin-table-label{color:var(--table-accent,#5362b9);font-weight:850;font-size:13px;}
.fin-table-label:before{color:var(--table-accent,#5362b9);}
.fin-table-count{background:#ffffffcc;border:1px solid #ffffff;color:var(--table-accent,#5362b9);padding:5px 10px;border-radius:8px;font-weight:650;}
.fin-table th{background:var(--table-accent,#5362b9);color:white;border-bottom:0;font-size:12px;padding:15px 18px;font-weight:750;}
.fin-table thead .row-no{color:#ffffffb5;}
.fin-table td{background:#fff;color:#314464;border-bottom:1px solid #e3e7f1;font-size:12px;}
.fin-table tr:nth-child(even) td{background:var(--table-row,#f2f3fb);}
.fin-table tbody tr:hover td{background:var(--table-soft,#e8ecfc)!important;}
.fin-table .positive{color:#087a54!important;background:#dbf3e8;border-radius:7px;padding:3px 7px;font-weight:750;}
.fin-table .negative{color:#b83754!important;background:#fce0e8;border-radius:7px;padding:3px 7px;font-weight:750;}
.fin-table .id-value{background:var(--table-soft,#eceefa);color:var(--table-accent,#5362b9);border:1px solid #ffffff;border-radius:7px;padding:4px 9px;}
.fin-table-footer{background:var(--table-soft,#eceefa);color:var(--table-accent,#5362b9);font-size:10px;padding:10px 18px;}
.pill-red{background:#f8dce4;color:#a73554;}.pill-amber{background:#f9e5c2;color:#8c5a16;}.pill-green{background:#d4efdf;color:#187449;}
.margin-track{height:6px;background:#dce3ef;}
</style>''' 

def render(frame, height=340):
    st.markdown(CSS,unsafe_allow_html=True)
    aliases={'file':'فایل منبع','sha256':'شناسهٔ SHA-256'}
    html='<div class="fin-table-wrap"><div class="fin-table-toolbar"><span class="fin-table-label">جدول جزئیات</span><span class="fin-table-count">'+fa(len(frame))+' ردیف · '+fa(len(frame.columns))+' ستون</span></div>'
    html+=f'<div class="fin-table-scroll" style="max-height:{height}px"><table class="fin-table"><thead><tr><th scope="col" class="row-no">#</th>'
    html+=''.join('<th scope="col">'+escape(aliases.get(str(c),str(c)))+'</th>' for c in frame.columns)
    html+='</tr></thead><tbody>'
    for row_number,row in enumerate(frame.itertuples(index=False,name=None),1):
        html+='<tr><td class="row-no">'+fa(row_number)+'</td>'
        for name,value in zip(frame.columns,row):
            title=str(name)
            if pd.isna(value):
                cell='<span class="muted">—</span>'
            elif isinstance(value,(int,float)) and not isinstance(value,bool):
                value=float(value)
                is_margin=('درصد' in title or 'margin' in title or 'حاشیه' in title)
                is_id=title in ['کد سفارش','دسته','order_id','category_l1_id']
                is_profit=any(x in title for x in ['سود','اثر بر','تغییر مبلغ']) and not is_margin
                cls='negative' if value<0 else ('positive' if is_profit and value>0 else '')
                text=fa(f'{value:,.2f}' if is_margin or 'ضریب' in title else f'{value:,.0f}')+('٪' if is_margin else '')
                if is_id:
                    cell='<span class="id-value">'+text+'</span>'
                elif is_margin:
                    color='#dc5367' if value<0 else ('#d9a03c' if value<15 else '#18aa7b')
                    width=min(abs(value),100)
                    cell=f'<div class="margin-cell"><span class="numeric {cls}">{text}</span><span class="margin-track"><i style="width:{width}%;background:{color}"></i></span></div>'
                else:
                    cell=f'<span class="numeric {cls}">{text}</span>'
            elif isinstance(value,pd.Timestamp):
                cell='<span class="numeric">'+fa(value.strftime('%Y/%m/%d · %H:%M'))+'</span>'
            elif title in ['وضعیت','status']:
                val=str(value)
                cls='pill-red' if val=='زیان‌ده' else ('pill-amber' if 'زیر' in val else ('pill-green' if 'محدوده' in val else 'pill-blue'))
                cell=f'<span class="table-pill {cls}">{escape(val)}</span>'
            elif title=='sha256':
                cell=f'<span class="hash" title="{escape(str(value),quote=True)}">{escape(str(value))}</span>'
            else:
                cell=escape(fa(value))
            html+='<td>'+cell+'</td>'
        html+='</tr>'
    if frame.empty:
        html+=f'<tr><td colspan="{len(frame.columns)+1}" class="muted">موردی برای نمایش وجود ندارد.</td></tr>'
    html+='</tbody></table></div><div class="fin-table-footer">مبلغ‌ها به واحد · نمایش فقط‌خواندنی</div></div>'
    st.markdown(html,unsafe_allow_html=True)
    with st.expander('نسخهٔ تعاملی جدول · مرتب‌سازی و جست‌وجو',expanded=False):
        config={}
        for column in frame.select_dtypes('number').columns:
            config[column]=st.column_config.NumberColumn(format='%.2f' if any(word in str(column) for word in ('درصد','حاشیه','margin','ضریب')) else 'localized')
        st.dataframe(frame,hide_index=True,width='stretch',height=height,column_config=config)
