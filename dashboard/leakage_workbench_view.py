"""Scoped leakage UI; deterministic financial tools and evidence-based advice."""
from pathlib import Path
from datetime import timedelta
import json
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from calendar_utils import to_jalali,from_jalali
from tables import render as table,fa
from leakage_engine import scan_period,comparison_bounds,profit_bridge,recommendations
from revenue_leakage import RULE_NAMES

def amount(x):return fa(f'{x:,.0f}')

def choose_period(earliest,latest):
    year,month=st.session_state.leak_year,st.session_state.leak_month
    if year=='بازهٔ دلخواه':return
    if year=='کل دوره':first,last=earliest,latest
    else:
        year=int(year);first=from_jalali(f'{year}/{month or 1:02d}/01')
        y,m=(year+1,1) if not month or month==12 else (year,month+1)
        last=from_jalali(f'{y}/{m:02d}/01')-timedelta(days=1)
        first,last=max(first,earliest),min(last,latest)
    st.session_state.leak_start=to_jalali(first);st.session_state.leak_end=to_jalali(last)

def chart(fig):
    fig.update_layout(font=dict(family='Vazirmatn, Tahoma',color='#29445f'),height=350,margin=dict(l=25,r=25,t=55,b=45),paper_bgcolor='white',plot_bgcolor='white',legend=dict(orientation='h',y=-.3))
    st.plotly_chart(fig,width='stretch',config={'displayModeBar':False})

def frame(f,cols,key,sort=None):
    f=f.sort_values(sort,ascending=False) if sort else f
    table(f[list(cols)].head(30).rename(columns=cols),300)
    st.caption('نمایش حداکثر ۳۰ مورد؛ دانلود شامل تمام '+amount(len(f))+' مورد منطبق است.')
    st.download_button('دانلود این جدول',f[list(cols)].rename(columns=cols).to_csv(index=False).encode('utf-8-sig'),file_name=key+'.csv',key=key)

def render(scope,partial,start,end,categories,manifest,scope_id,all_categories):
    st.subheader('کشف نشت درآمد و سود')
    st.caption('زیان واقعی، عوامل حسابداری و فرصت فرضی افزایش سود جدا هستند. فیلترهای زیر مخصوص همین گزارش‌اند؛ اطلاعات مالی دستی وارد نمی‌شود.')
    from data_sources import resolve_manifest_sources
    try:
        resolved=resolve_manifest_sources(manifest,Path(__file__).parent/'data')
        paths={s['file']:Path(s['path']) for s in resolved['sources']}
        signature=tuple((n,str(paths[n]),paths[n].stat().st_mtime_ns,paths[n].stat().st_size) for n in ('sales.parquet','products.csv','category_tree.csv'))
        catalog=pd.read_csv(paths['products.csv'])
    except (OSError,ValueError,KeyError) as error:st.error('منبع داده در دسترس نیست: '+str(error));return
    earliest,latest=pd.Timestamp(manifest['date_min']).date(),pd.Timestamp(manifest['date_max']).date()
    demo_run=not st.session_state.get('_leak_presentation_ready',False)
    if demo_run:
        st.session_state.update({'leak_year':1403,'leak_month':2,'leak_start':'1403/02/01','leak_end':'1403/02/31','leak_categories':list(all_categories),'leak_product':None})
        st.session_state['_leak_presentation_ready']=True
    st.caption('نمونهٔ آمادهٔ ارائه از دادهٔ واقعی؛ فیلترها قابل تغییرند و برای تغییر گزارش، دکمهٔ اجرا را بزنید.')

    years=list(range(int(to_jalali(earliest)[:4]),int(to_jalali(latest)[:4])+1))
    for key,value in [('leak_start',to_jalali(earliest)),('leak_end',to_jalali(latest)),('leak_categories',list(all_categories))]:st.session_state.setdefault(key,value)
    st.markdown('**۱. محدوده و معیار تحلیل**')
    a,b=st.columns(2)
    year=a.selectbox('سال شمسی',['کل دوره',*years,'بازهٔ دلخواه'],key='leak_year',on_change=choose_period,args=(earliest,latest))
    b.selectbox('ماه شمسی',[None,*range(1,13)],format_func=lambda m:'همهٔ ماه‌ها' if m is None else ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'][m-1],disabled=not isinstance(year,int),key='leak_month',on_change=choose_period,args=(earliest,latest))
    with st.form('leakage_workbench_filters'):
        a,b=st.columns(2);a.text_input('تاریخ شروع شمسی',key='leak_start');b.text_input('تاریخ پایان شمسی',key='leak_end')
        selected=st.multiselect('دسته‌بندی محصولات',all_categories,key='leak_categories',format_func=lambda c:'دستهٔ '+str(c))
        product=st.selectbox('محصول مشخص ـ اختیاری؛ جست‌وجو با شناسه',[None,*sorted(catalog.product_id.tolist())],format_func=lambda p:'همهٔ محصولات' if p is None else 'کالای '+str(p),key='leak_product')
        st.caption('نام کالا در دیتاست موجود نیست؛ کالا با شناسهٔ واقعی انتخاب می‌شود. سال و ماه تاریخ‌ها را پر می‌کنند؛ ویرایش دستی مجاز است.')
        a,b=st.columns(2)
        target=a.selectbox('حداقل حاشیهٔ سود مورد انتظار',[10,15,20],index=1,format_func=lambda x:fa(str(x))+'٪',key='leak_target')
        compare=b.selectbox('دورهٔ مقایسه',['ماه قبل','سال قبل'],key='leak_compare')
        submitted=st.form_submit_button('اجرای تحلیل',type='primary',use_container_width=True)
    try:
        first,last=from_jalali(st.session_state.leak_start),from_jalali(st.session_state.leak_end)
        if first>last or first<earliest or last>latest:raise ValueError('تاریخ‌ها باید مرتب و در پوشش داده باشند: '+to_jalali(earliest)+' تا '+to_jalali(latest))
        if not selected:raise ValueError('حداقل یک دسته را انتخاب کنید.')
        cats=() if set(selected)==set(all_categories) else tuple(sorted(map(int,selected)))
        params=(signature,str(first),str(last),cats,() if product is None else (int(product),),target)
        mode='month' if compare=='ماه قبل' else 'year'
    except ValueError as error:st.warning(str(error));return
    if submitted or demo_run:
        st.session_state.pop('leakage_workbench_result',None)
        try:
            with st.spinner('کنترل داده و محاسبهٔ گزارش و دورهٔ مقایسه…'):
                result=scan_period(*params);prior=None
                bs,be=comparison_bounds(str(first),str(last),mode)
                note='مبنای مقایسه: '+to_jalali(pd.Timestamp(bs).date())+' تا '+to_jalali(pd.Timestamp(be).date())+'؛ با همان فیلترها.'
                if pd.Timestamp(bs).date()<earliest or pd.Timestamp(be).date()>latest:note='دورهٔ مقایسه کامل در داده نیست؛ مقایسه انجام نشد و صفر فرض نشد.'
                elif not result['empty']:
                    candidate=scan_period(signature,bs,be,cats,params[4],target)
                    if candidate['empty']:note='در دورهٔ مقایسه با همین فیلترها داده وجود ندارد.'
                    elif any(candidate['checks'].values()) or candidate['totals']['profit_residual'] or candidate['totals']['revenue_residual']:note='صحت دورهٔ مقایسه تأیید نشد؛ مقایسه کنار گذاشته شد.'
                    else:
                        prior=candidate
                        if pd.Timestamp(be)>=pd.Timestamp(first):note+=' دو بازه هم‌پوشانی زمانی دارند.'
                st.session_state.leakage_workbench_result=dict(params=params,mode=mode,report=result,previous=prior,note=note)
        except (ValueError,OSError,KeyError) as error:st.error('تحلیل اجرا نشد: '+str(error));return
    saved=st.session_state.get('leakage_workbench_result')
    if not saved:st.info('فیلترها را انتخاب و «اجرای تحلیل» را بزنید.');return
    if saved['params']!=params or saved['mode']!=mode:st.info('فیلترها تغییر کرده‌اند؛ «اجرای تحلیل» را بزنید. نتیجهٔ قبلی نمایش داده نمی‌شود.');return
    r,prev=saved['report'],saved['previous']
    if r['empty']:st.info('با این تاریخ، دسته و کالا داده‌ای یافت نشد.');return
    t,p,o=r['totals'],r['products'],r['orders']
    st.markdown('**۲. نتیجهٔ تحلیل**')
    st.caption('بازه: '+to_jalali(first)+' تا '+to_jalali(last)+'؛ هدف '+fa(str(target))+'٪؛ '+('همهٔ محصولات' if product is None else 'کالای '+str(product))+'؛ دسته‌ها: '+ '، '.join(str(x) for x in sorted(selected)))
    with st.expander('کنترل صحت و شواهد',expanded=any(r['checks'].values())):
        names={**RULE_NAMES,'duplicate_extra_lines':'ردیف اضافه با کلید تکراری'}
        table(pd.DataFrame([{'کنترل':names[k],'تعداد مغایرت':v} for k,v in r['checks'].items()]),300)
        if r['examples']:table(pd.DataFrame(r['examples']).rename(columns={'order_id':'سفارش','line_number':'ردیف','product_id':'کالا','reason':'دلیل'}),240)
        st.caption('تمام ردیف‌های منطبق بررسی شده‌اند. کلید یکتا = سفارش + شماره ردیف؛ شمار مغایرت‌ها ممکن است هم‌پوشان باشد.')
    if any(r['checks'].values()) or t['profit_residual'] or t['revenue_residual']:st.error('کنترل داده یا تطبیق مالی ناموفق است؛ نتیجهٔ سود و فرصت تا بررسی مغایرت‌ها نمایش داده نمی‌شود.');return
    kpis=[('سفارش‌های زیان‌ده',t['loss_orders']),('زیان ثبت‌شدهٔ سفارش‌ها',t['loss_amount']),('تخفیف اعطاشده',t['discount_amount']),('هزینهٔ واقعی ارسال',t['shipping_cost']),('کسری خالص پوشش ارسال',t['shipping_gap']),('فشار خالص مرجوعی بر سود',t['return_pressure']),('فرصت فرضی رسیدن به هدف',t['target_opportunity'])]
    for row in (kpis[:4],kpis[4:]):
        for col,(label,value) in zip(st.columns(len(row)),row):col.metric(label,amount(value)+(' سفارش' if label=='سفارش‌های زیان‌ده' else ' واحد'))
    if r['partial']:st.info('مبلغ‌ها سهم کالاها یا دسته‌های منتخب در سفارش‌اند. هزینهٔ ارسال بر اساس سهم هزینهٔ عملیاتی و نسبت هزینه‌های سفارش تسهیم شده؛ سود ثبت‌شده تغییر نکرده است.')
    st.caption('فرصت هدف یک سناریو با فروش خالص، تعداد و مرجوعی ثابت و کاهش هزینه است؛ با زیان، تخفیف یا کسری ارسال جمع نمی‌شود. هزینهٔ ارسال داخل هزینهٔ عملیاتی و بازپرداخت داخل فروش خالص است.')
    st.write('**جمع‌بندی:** فروش خالص **'+amount(t['net_revenue'])+'** و سود مشارکتی **'+amount(t['profit'])+' واحد** است؛ '+amount(t['loss_orders'])+' سفارش یا سهم سفارش زیان داشته‌اند. ثبت فروش سازگار است؛ نشت وجه قطعی بدون اسناد پرداخت قابل تأیید نیست.')
    st.caption(saved['note']+' مرجوعی‌ها بر مبنای تاریخ سفارش لحاظ شده‌اند؛ مقایسه اسمی و بدون کنترل تورم و فصل است.')
    if prev:
        a,b=st.columns(2);a.metric('تغییر فروش نسبت به دورهٔ مقایسه',amount(t['net_revenue']-prev['totals']['net_revenue']));b.metric('تغییر سود نسبت به دورهٔ مقایسه',amount(t['profit']-prev['totals']['profit']))
    st.markdown('**۳. تحلیل عوامل کاهش سود**')
    pcols={'product_id':'کالا','net_revenue':'فروش خالص','profit':'سود مشارکتی','margin_percent':'حاشیه سود ٪','discount_percent':'تخفیف وزنی ٪','target_gap':'شکاف تا هدف'}
    with st.expander('الف) تخفیف‌ها و بازبینی سیاست تخفیف'):
        flagged=p.loc[p.high_discount_low_margin]
        st.write('تخفیف بالا = نرخ وزنی حداقل ۳۰٪؛ '+amount(len(flagged))+' کالا با تخفیف بالا و حاشیهٔ زیر هدف یا سود منفی.')
        st.write('تخفیف نسبت به ارزش لیست: **'+amount(t['discount_amount'])+' واحد**. در سناریوی حذف تخفیف با تعداد، بازپرداخت و هزینهٔ ثابت، سود همین مقدار افزایش می‌یابد؛ این اثر حسابداری است، نه پیش‌بینی تقاضا یا اثبات اثر علّی تخفیف.')
        if flagged.empty:st.info('کالای منطبق یافت نشد.')
        else:frame(flagged,pcols,'leak_discount_csv','target_gap')
    with st.expander('ب) هزینهٔ ارسال و سفارش‌های با کسری بالا'):
        st.write('هزینهٔ ارسال: '+amount(t['shipping_cost'])+'؛ دریافتی مشتری: '+amount(t['shipping_paid'])+' واحد.')
        st.caption('کسری منفی یعنی مازاد دریافتی. هزینهٔ ارسال دوباره از سود کسر نمی‌شود.')
        frame(o,{'order_id':'سفارش','shipping_cost':'هزینه ارسال','shipping_charge':'ارسال دریافتی','shipping_gap':'کسری پوشش','profit':'سود مشارکتی'},'leak_shipping_csv','shipping_gap')
    with st.expander('ج) مرجوعی‌ها و اثر خالص آن‌ها'):
        table(pd.DataFrame([{'شاخص':'بازپرداخت','مبلغ':t['refund']},{'شاخص':'بهای کالاهای مرجوعی با بهای واحد ثبت‌شده','مبلغ':t['returned_cogs']},{'شاخص':'بهای بازیافتی ثبت‌شده','مبلغ':t['recovered_cost']},{'شاخص':'فشار مستقیم خالص = بازپرداخت − بهای بازیافتی','مبلغ':t['return_pressure']}]),240)
        st.caption('علت مرجوعی و هزینهٔ مستقل پردازش یا حمل برگشت در داده موجود نیست. بازگشت به انبار تأیید فروش مجدد نیست. بهای مرجوعی دوباره از سود کسر نمی‌شود.')
        returned=p.loc[p.returned_quantity.gt(0)]
        if returned.empty:st.info('مرجوعی ثبت نشده است.')
        else:frame(returned,{'product_id':'کالا','quantity':'تعداد فروش','returned_quantity':'تعداد مرجوعی','return_rate':'نرخ مرجوعی ٪','refund':'بازپرداخت'},'leak_returns_csv','return_rate')
    with st.expander('د) سفارش‌های زیان‌ده و عوامل حسابداری آن‌ها'):
        st.write('تعداد: '+amount(t['loss_orders'])+'؛ مجموع زیان: '+amount(t['loss_amount'])+'؛ میانگین زیان: '+amount(t['average_loss'])+' واحد.')
        losses=o.loc[o.profit.lt(0)]
        if losses.empty:st.info('سفارش زیان‌ده یافت نشد.')
        else:
            oid=st.selectbox('انتخاب سفارش زیان‌ده',losses.sort_values('profit').order_id.tolist(),key='leak_work_order')
            row=losses.loc[losses.order_id.eq(oid)].iloc[0]
            table(profit_bridge(row).rename(columns={'factor':'جزء حسابداری','effect':'اثر بر سود'}),280)
            st.caption('جمع اجزا برابر سود سفارش یا سهم منتخب آن است؛ تخفیف از ارزش لیست کم شده و دوباره از فروش کم نمی‌شود.')
            frame(losses,{'order_id':'سفارش','net_revenue':'فروش خالص','profit':'سود مشارکتی','loss_amount':'زیان','shipping_gap':'کسری ارسال','return_pressure':'فشار مرجوعی'},'leak_losses_csv','loss_amount')
    with st.expander('هـ) محصولات کم‌سود و اولویت بازبینی قیمت یا تأمین'):
        kind=st.radio('گروه مورد بررسی',['زیر هدف','پرفروش با حاشیه پایین','حاشیه منفی'],horizontal=True,key='leak_work_product_group')
        low=p.loc[p.below_target if kind=='زیر هدف' else p.high_sales_low_margin if kind=='پرفروش با حاشیه پایین' else p.margin_percent.lt(0)]
        st.caption('پرفروش = چارک بالای فروش خالص کالاها در همین دامنه. حاشیه فقط برای فروش خالص مثبت تعریف می‌شود.')
        if low.empty:st.info('کالایی با این شرط یافت نشد.')
        else:frame(low,pcols,'leak_low_csv','target_gap')
    st.markdown('**۴. نمودارهای تحلیلی**')
    bridge=profit_bridge(t,prev['totals'] if prev else None);a,b=st.columns(2)
    with a:
        title='اثر عوامل بر تغییر سود' if prev else 'از ارزش لیست تا سود؛ اجزای غیرتکراری'
        final=t['profit']-(prev['totals']['profit'] if prev else 0)
        chart(go.Figure(go.Waterfall(x=bridge.factor.tolist()+['جمع سود'],y=(bridge.effect/1e6).tolist()+[final/1e6],measure=['relative']*len(bridge)+['total'])).update_layout(title=title,yaxis_title='میلیون واحد'))
    with b:chart(px.scatter(p,x='net_revenue',y='margin_percent',hover_data=['product_id'],color='below_target',labels={'net_revenue':'فروش خالص ـ واحد','margin_percent':'حاشیه سود ٪','below_target':'زیر هدف'},title='فروش و حاشیه سود محصولات').add_hline(y=target,line_dash='dash',line_color='#aa5674'))
    a,b=st.columns(2)
    with a:
        monthly=r['monthly'].copy();monthly['return_pressure']=monthly.refund-monthly.recovered_cost;fig=go.Figure()
        for key,label in [('profit','سود مشارکتی'),('discount_amount','تخفیف'),('operating_cost','هزینه عملیاتی'),('return_pressure','فشار خالص مرجوعی')]:fig.add_trace(go.Scatter(x=monthly.month,y=monthly[key]/1e6,name=label,mode='lines+markers'))
        chart(fig.update_layout(title='روند ماهانهٔ شمسی؛ مقادیر مستقل',yaxis_title='میلیون واحد'))
    with b:chart(go.Figure(go.Bar(x=['هزینهٔ ارسال','ارسال دریافتی مشتری'],y=[t['shipping_cost']/1e6,t['shipping_paid']/1e6],marker_color=['#ac6683','#498e9b'])).update_layout(title='پوشش هزینهٔ ارسال',yaxis_title='میلیون واحد'))
    st.caption('روند ماه‌ها فقط روزهای داخل بازه را شامل می‌شود؛ ابتدا و انتهای بازه ممکن است ماه ناقص باشند. مبالغ اسمی و بدون تعدیل تورم‌اند.')
    st.markdown('**۵. پیشنهادهای هوشمند برای افزایش سود**')
    actions=recommendations(r,prev)
    st.caption('پیشنهادهای ابزار مالی از همین شواهد محاسبه می‌شوند؛ محاسبات مالی با پایتون است، نه مدل زبانی. هیچ پرداخت یا تغییر مالی اجرا نمی‌شود.')
    for i,item in enumerate(actions,1):
        with st.container(border=True):
            st.markdown('**'+fa(str(i))+'. '+item['title']+'**');st.write(item['evidence']);st.write('پیشنهاد: '+item['action']);st.caption('فرض و محدودیت: '+item['assumption'])
    if not actions:st.info('موردی منطبق با قواعد اولویت‌بندی پیدا نشد.')
    question=st.selectbox('پاسخ سریع مدیریتی',['بیشترین فشار مالی از کدام بخش است؟','کدام محصولات نیازمند اصلاح قیمت‌اند؟','کدام تخفیف‌ها باید بازبینی شوند؟','چه سفارش‌هایی بیشترین زیان را دارند؟','کدام اقدامات بیشترین ظرفیت افزایش سود را دارند؟','اگر حاشیهٔ محصولات به هدف برسد سود چقدر تغییر می‌کند؟'],key='leak_work_question')
    if question.startswith('بیشترین'):
        neg=bridge.loc[bridge.effect.lt(0)].sort_values('effect')
        st.write(('بزرگ‌ترین اثر کاهندهٔ مقایسه: ' if prev else 'بزرگ‌ترین قلم کاهندهٔ حسابداری نسبت به ارزش لیست: ')+(str(neg.iloc[0].factor)+'؛ '+amount(-neg.iloc[0].effect)+' واحد' if not neg.empty else 'عامل منفی یافت نشد.'))
        st.caption('بزرگی هزینه، نشت یا فرصت قابل‌بازیابی را ثابت نمی‌کند.')
    elif question.startswith('چه سفارش'):
        st.write('؛ '.join('سفارش '+str(int(row.order_id))+': '+amount(-row.profit)+' واحد زیان' for row in o.loc[o.profit.lt(0)].nsmallest(5,'profit').itertuples()) or 'سفارش زیان‌ده یافت نشد.')
    elif question.startswith('کدام تخفیف'):
        flagged=p.loc[p.high_discount_low_margin].sort_values('target_gap',ascending=False)
        st.write('کالاهای اولویت‌دار برای بازبینی تخفیف: '+('، '.join(str(int(x)) for x in flagged.product_id.head(10)) or 'موردی یافت نشد.'))
    else:
        low=p.loc[p.target_gap.gt(0)].sort_values('target_gap',ascending=False)
        st.write('کالاهای اولویت‌دار: '+('، '.join(str(int(x)) for x in low.product_id.head(10)) or 'موردی یافت نشد.')+'؛ افزایش فرضی سود تا هدف '+fa(str(target))+'٪ برابر **'+amount(t['target_opportunity'])+' واحد** است؛ با فروش خالص و مرجوعی ثابت و کاهش هزینه، بدون تضمین تحقق.')
    st.caption('پاسخ سریع بالا بدون مصرف مدل است. توضیح تکمیلی زیر فقط با درخواست شما و از شواهد همین گزارش تولید می‌شود.')
    narrative_key=(params,mode,question)
    if st.button('توضیح تکمیلی ایجنت مالی',key='leak_work_explain'):
        try:
            from leakage_narrator import explain
            with st.status('تولید توضیح از شواهد محاسبه‌شده…') as status:
                narrative=explain(question,r,prev)
                st.session_state.leak_work_narrative={'key':narrative_key,**narrative}
                status.update(label='توضیح مستند آماده شد.',state='complete')
        except Exception:
            st.session_state.pop('leak_work_narrative',None)
            st.warning('توضیح مدل دریافت یا تأیید نشد؛ نتایج و پیشنهادهای محاسباتی بالا معتبر و در دسترس‌اند.')
    narrative=st.session_state.get('leak_work_narrative')
    if narrative and narrative['key']==narrative_key:
        st.markdown(narrative['answer'])
        with st.expander('مصرف مدل در توضیح تکمیلی'):st.json(narrative['model_usage'])
    payload=dict(calculator_version=r['calculator_version'],filters=r['filters'],totals=t,checks=r['checks'],comparison_note=saved['note'],comparison_totals=prev['totals'] if prev else None,actions=actions,products=json.loads(p.to_json(orient='records',force_ascii=False)),worst_orders=json.loads(o.nsmallest(50,'profit').to_json(orient='records',force_ascii=False)),source_files=resolved['sources'],partial_cost_allocation=r['partial'],assumptions=['فروش خالص و مرجوعی ثابت در فرصت هدف؛ تحقق تضمین نشده','فرصت با زیان و فشارها جمع نمی‌شود','ارسال جزئی با سهم هزینهٔ عملیاتی تسهیم شده','وصول وجه و علت مرجوعی نامعلوم'])
    st.download_button('دانلود گزارش مدیریتی و شواهد',json.dumps(payload,ensure_ascii=False,indent=2,default=lambda x:x.item() if hasattr(x,'item') else str(x),allow_nan=False),file_name='revenue_profit_leakage_report.json',key='leak_work_download')
