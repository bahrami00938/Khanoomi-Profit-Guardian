"""One input form, one result, and optional detail for financial leakage review."""
from pathlib import Path
import pandas as pd
import streamlit as st
from calendar_utils import to_jalali
from tables import render as table
from project_analysis import leakage_report
from project_panel import (amount,period_note,evidence,leakage_date_presets,
                          choose_leakage_dates,apply_leakage_filters,render_revenue_integrity)

def render_available_controls(report):
    from revenue_leakage import RULE_NAMES
    checks=report['checks']
    names={**RULE_NAMES,'duplicate_extra_lines':'ردیف اضافه با کلید تکراری سفارش و شمارهٔ ردیف'}
    failed=any(checks.values())
    if not failed:
        st.success('کنترل‌های موجودِ ثبت فروش، تخفیف، بهای کالا، سود، تعداد، مرجوعی و کلید ردیف‌ها بدون مغایرت بودند.')
    with st.expander('نتیجهٔ کنترل‌های مالی قابل انجام با این داده',expanded=failed):
        rows=[{'کنترل':names.get(code,code),'وضعیت':'نیازمند بررسی' if count else 'بدون مغایرت','تعداد ردیف مغایر':count} for code,count in checks.items()]
        table(pd.DataFrame(rows),350)
        st.caption('تعدادها مربوط به همین بازه و دسته‌ها هستند. یک ردیف ممکن است چند مغایرت داشته باشد؛ شمارش‌ها را جمع نزنید. تعداد کلید تکراری فقط ردیف‌های اضافه را می‌شمارد.')
        examples=report.get('anomaly_examples',[])
        if examples:
            st.markdown('**نمونهٔ موارد علامت‌خورده و دلیل بررسی**')
            frame=pd.DataFrame(examples).rename(columns={'order_id':'سفارش','line_number':'ردیف سفارش','product_id':'کالا','reason':'دلیل بررسی'})
            table(frame,300)
            st.caption('نمونه‌ها محدودند؛ تعداد واقعی مغایرت‌ها در جدول کنترل‌هاست.')
            st.download_button('دانلود نمونه‌های مغایرت',frame.to_csv(index=False).encode('utf-8-sig'),file_name='financial_anomaly_examples.csv')
        st.caption('وصول‌نشدن وجه، تخفیف خارج از مجوز و پرداخت تکراری بدون اسناد مستقل قابل تأیید نیستند و در این کنترل‌ها نتیجه‌سازی نمی‌شوند.')


def render(scope,partial,start,end,categories,manifest,scope_id,all_categories):
    st.subheader('نشت درآمد و کاهش سود')
    st.write('این گزارش دو چیز را مشخص می‌کند: آیا ثبت فروش مغایرت دارد؟ کدام سفارش‌ها و تخفیف‌ها نیازمند بررسی سود هستند؟')
    st.markdown('**۱. محدودهٔ بررسی را انتخاب کنید**')
    earliest=pd.Timestamp(manifest['date_min']).date()
    latest=pd.Timestamp(manifest['date_max']).date()
    presets=leakage_date_presets(earliest,latest)
    current=(str(start),str(end),tuple(categories))
    if st.session_state.get('leakage_filter_scope')!=current:
        st.session_state.leakage_filter_start=to_jalali(pd.Timestamp(start).date())
        st.session_state.leakage_filter_end=to_jalali(pd.Timestamp(end).date())
        st.session_state.leakage_filter_categories=list(categories)
        st.session_state.leakage_filter_scope=current
        dates=(pd.Timestamp(start).date(),pd.Timestamp(end).date())
        st.session_state.leakage_date_preset=next((k for k,v in presets.items() if v==dates),'بازهٔ دلخواه')
    st.selectbox('بازهٔ آماده',list(presets),key='leakage_date_preset',on_change=choose_leakage_dates,args=(presets,))
    with st.form('leakage_inline_filters'):
        a,b=st.columns(2)
        a.text_input('از تاریخ شمسی',key='leakage_filter_start')
        b.text_input('تا تاریخ شمسی',key='leakage_filter_end')
        st.multiselect('دسته‌های مورد بررسی',all_categories or list(categories),key='leakage_filter_categories',format_func=lambda x:'دستهٔ '+str(x))
        st.form_submit_button('محاسبه و نمایش نتیجه',type='primary',use_container_width=True,on_click=apply_leakage_filters,args=(earliest,latest))
    if st.session_state.get('leakage_filter_error'):
        st.error(st.session_state.leakage_filter_error)
    if (st.session_state.leakage_filter_start!=to_jalali(pd.Timestamp(start).date()) or st.session_state.leakage_filter_end!=to_jalali(pd.Timestamp(end).date())):
        st.info('تاریخ جدید هنوز اعمال نشده؛ دکمهٔ «محاسبه و نمایش نتیجه» را بزنید. نتیجهٔ موجود مربوط به بازهٔ اعمال‌شدهٔ زیر است.')
    requested=st.session_state.pop('leakage_run_requested',False)
    saved=st.session_state.get('project_revenue_leakage')
    if requested or (saved and saved['scope_id']!=scope_id):
        try:
            from data_sources import resolve_manifest_sources
            from revenue_leakage import scan_revenue_leakage
            with st.spinner('در حال بررسی فروش، تخفیف و سود در محدودهٔ انتخاب‌شده…'):
                resolved=resolve_manifest_sources(manifest,Path(__file__).parent/'data')
                paths={item['file']:Path(item['path']) for item in resolved['sources']}
                signature=tuple((name,str(paths[name]),paths[name].stat().st_mtime_ns,paths[name].stat().st_size) for name in ('sales.parquet','products.csv','category_tree.csv'))
                report=scan_revenue_leakage(signature,str(start),str(end),tuple(sorted(map(int,categories))))
                saved={'scope_id':scope_id,'report':report,'sources':resolved}
                st.session_state.project_revenue_leakage=saved
        except (ValueError,OSError,KeyError) as error:
            st.session_state.pop('project_revenue_leakage',None)
            st.error('گزارش تولید نشد: '+str(error));return
    st.markdown('**۲. نتیجهٔ بررسی**')
    if not saved or saved['scope_id']!=scope_id:
        st.info('هنوز گزارشی اجرا نشده است. تاریخ و دسته‌ها را انتخاب کنید و «محاسبه و نمایش نتیجه» را بزنید.')
        return
    report=saved['report']
    try:
        signature=[(name,path,Path(path).stat().st_mtime_ns,Path(path).stat().st_size) for name,path,stamp,size in report['source_signature']]
        if signature!=report['source_signature']:
            st.warning('دادهٔ اصلی تغییر کرده؛ برای دریافت نتیجهٔ معتبر دوباره محاسبه کنید.');return
    except OSError:
        st.error('فایل دادهٔ اصلی در دسترس نیست؛ نتیجهٔ قبلی نمایش داده نمی‌شود.');return
    period_note(start,end,partial)
    st.caption('دسته‌های اعمال‌شده: '+ '، '.join(amount(c) for c in categories))
    t=report['totals']
    render_available_controls(report)
    valid=(not any(report['checks'].values()) and t['net_revenue']==int(scope.net_revenue.sum()) and t['profit']==int(scope.profit.sum()) and not t['revenue_bridge_residual'] and not t['profit_bridge_residual'])
    if not valid:
        st.error('مغایرت داده یا محاسبه پیدا شد؛ پیش از نتیجه‌گیری دربارهٔ سود، مغایرت‌ها را بررسی کنید.')
        render_revenue_integrity(report)
        evidence('مغایرت‌های گزارش',report,'revenue_leakage',start,end,categories,saved['sources']);return
    r=leakage_report(scope,partial)
    a,b,c=st.columns(3)
    a.metric('تعداد سفارش‌های زیان‌ده',amount(r['negative_orders']))
    b.metric('مجموع زیان این سفارش‌ها',amount(r['loss_amount'])+' واحد')
    c.metric('سود مشارکتی کل محدوده',amount(r['net_profit'])+' واحد')
    if partial:st.caption('در انتخاب بخشی از دسته‌ها، زیان و سود فقط سهم همین دسته‌ها در سفارش‌اند.')
    if r['negative_orders']:
        st.write('**برداشت اصلی:** فروشگاه در این محدوده '+('در مجموع سود مشارکتی مثبت دارد' if r['net_profit']>0 else 'سود مشارکتی مثبت ندارد')+'؛ با این حال '+amount(r['negative_orders'])+' سفارش دارای زیان است. بررسی را از سفارش‌های با بیشترین زیان شروع کنید.')
    else:st.success('در محدودهٔ انتخاب‌شده سفارش با سود مشارکتی منفی پیدا نشد.')
    findings=[
        {'موضوع':'ثبت مالی و نشت احتمالی','نتیجه':'در کنترل‌های موجودِ فروش، تخفیف، بهای کالا، سود، تعداد و کلید ردیف مغایرتی یافت نشد.','اقدام بعدی':'نتیجهٔ هر کنترل در بخش بازشدنی بالاست؛ نشت وجه قطعی از این داده قابل تعیین نیست.'},
        {'موضوع':'سفارش‌های زیان‌ده','نتیجه':amount(r['negative_orders'])+' سفارش؛ '+amount(r['loss_amount'])+' واحد زیان','اقدام بعدی':'سفارش‌های دارای بیشترین زیان را بررسی کنید.' if r['negative_orders'] else 'مورد زیان‌ده در این دامنه یافت نشد.'},
        {'موضوع':'تخفیف‌های نیازمند بازبینی','نتیجه':amount(t['risky_discount_lines'])+' ردیف تخفیف‌دار با زیان یا حاشیهٔ زیر ۱۵٪','اقدام بعدی':'بهای خرید، تخفیف و مرجوعی کالاهای مربوط را کنترل کنید.' if t['risky_discount_lines'] else 'ردیف منطبق با قاعدهٔ بازبینی یافت نشد.'},
    ]
    table(pd.DataFrame(findings),230)
    st.caption('نشت درآمد قطعی هنوز قابل تعیین نیست؛ سازگاری ثبت فروش، وصول وجه را تأیید نمی‌کند. تخفیف و هزینه‌های ارسال و مرجوعی را با زیان سفارش‌ها جمع نزنید.')
    st.markdown('**۳. اگر لازم است، مورد مشخصی را بررسی کنید**')
    detail=st.selectbox('جزئیات موردنظر', ['سفارش‌های زیان‌ده','کالاهای تخفیف‌دار','هزینهٔ ارسال و مرجوعی','کنترل درآمد و فرمول‌ها'],index=None,placeholder='برای دیدن جزئیات، یک موضوع انتخاب کنید…',key='leakage_detail_view')
    if detail=='سفارش‌های زیان‌ده':
        top=scope.loc[scope.profit.lt(0)].sort_values(['profit','order_id']).head(20)
        if top.empty:st.info('سفارش زیان‌دهی پیدا نشد.')
        else:
            oid=st.selectbox('انتخاب سفارش',top.order_id.tolist(),key='leakage_order_selection',format_func=lambda x:'سفارش '+amount(x))
            chosen=top.loc[top.order_id.eq(oid)].iloc[0]
            st.write('زیان سفارش انتخاب‌شده: **'+amount(-chosen.profit)+' واحد**؛ فروش خالص: **'+amount(chosen.net_revenue)+' واحد**.')
            table(top[['order_id','net_revenue','profit']].rename(columns={'order_id':'سفارش','net_revenue':'فروش خالص','profit':'سود مشارکتی'}),300)
            st.caption('۲۰ سفارش اول بر اساس بیشترین زیان. اجزای مالی کامل در سربرگ «اقلام مشکوک» قابل بررسی‌اند.')
    elif detail=='کالاهای تخفیف‌دار':
        risky=pd.DataFrame(report['risky_products'])
        if risky.empty:st.info('کالایی منطبق با قاعدهٔ بازبینی یافت نشد.')
        else:
            pid=st.selectbox('انتخاب کالا',risky.product_id.drop_duplicates().tolist(),key='leakage_product_selection',format_func=lambda x:'کالای '+amount(x))
            chosen=risky.loc[risky.product_id.eq(pid)]
            st.write('سود مشارکتی کل کالای منتخب: **'+amount(chosen.profit.sum())+' واحد**؛ زیان فقط ردیف‌های تخفیف‌دار منفی آن: **'+amount(chosen.discounted_negative_line_loss.sum())+' واحد**.')
            st.caption('سود کل کالا ممکن است مثبت باشد. هم‌زمانی تخفیف و زیان، علت را اثبات نمی‌کند.')
            cols={'product_id':'کالا','profit':'سود مشارکتی کل کالا','risky_discount_lines':'ردیف نیازمند بازبینی','discounted_negative_line_loss':'زیان ردیف‌های تخفیف‌دار منفی'}
            table(risky[list(cols)].head(20).rename(columns=cols),300)
            st.download_button('دانلود تمام کالاهای نیازمند بازبینی',risky.to_csv(index=False).encode('utf-8-sig'),file_name='discount_review.csv')
    elif detail=='هزینهٔ ارسال و مرجوعی':
        if partial:st.info('هزینهٔ کل ارسال و مرجوعی سفارش به دسته‌های منتخب نسبت داده نشده؛ برای این مقایسه همهٔ دسته‌ها را انتخاب کنید.')
        else:
            table(pd.DataFrame([{'شاخص':'هزینهٔ ارسال','مبلغ':r['shipping_cost']},{'شاخص':'ارسال دریافتی از مشتری','مبلغ':r['shipping_paid']},{'شاخص':'کسری خالص ارسال','مبلغ':r['shipping_net_gap']},{'شاخص':'بازپرداخت منهای بهای بازیافتی مرجوعی','مبلغ':r['return_net_pressure']}]),250)
            st.caption('این موارد قبلاً در سود منظور شده‌اند؛ دوباره از سود کم نکنید.')
    elif detail=='کنترل درآمد و فرمول‌ها':
        render_revenue_integrity(report)
        st.write('سود مشارکتی = فروش خالص − بهای کالا − هزینه‌های عملیاتی + بهای بازیافتی مرجوعی + ارسال دریافتی تسهیم‌شده')
        st.caption('تطبیق فرمول‌ها، کلید یکتای ردیف‌ها و جمع فروش و سود موفق بود. مبالغ اسمی و محاسبات فقط‌خواندنی‌اند.')
    evidence('نتیجهٔ نشت درآمد و کاهش سود',report,'revenue_leakage',start,end,categories,saved['sources'])
