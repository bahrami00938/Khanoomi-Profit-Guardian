"""Extended analyses and a separate local review workflow."""
import json
from pathlib import Path
import pandas as pd
import streamlit as st
from tools import FinancialTools
from tables import render as table

LABELS={'volume_common':'تغییر تعداد فروش کالاهای مشترک','mix_common':'تغییر ترکیب کالاهای مشترک','unit_cost_common':'تغییر بهای میانگین واحد','entered_products':'کالاهای واردشده به دورهٔ دوم','exited_products':'کالاهای خارج‌شده از دورهٔ دوم',
    'product_id':'کد کالا','quantity_before':'تعداد قبل','quantity_after':'تعداد بعد','cogs_before':'بهای کل قبل','cogs_after':'بهای کل بعد','unit_cost_before':'بهای واحد قبل','unit_cost_after':'بهای واحد بعد','cost_change':'تغییر بهای کل','status':'وضعیت کالا',
    'order_id':'کد سفارش','line_number':'ردیف سفارش','order_datetime':'زمان سفارش','revenue':'فروش پس از تخفیف','cogs':'بهای کالا','operating_cost':'هزینهٔ عملیاتی','refund':'بازپرداخت','recovered_cost':'بهای بازیافتی','shipping_charge':'ارسال دریافتی','profit':'سود مشارکتی','net_revenue':'فروش خالص','quantity':'تعداد کالا','discount_percent':'تخفیف درصد','formula_residual':'اختلاف فرمول'}

def show_report(report):
    r=report['result'];name=report['tool']
    st.caption('دامنهٔ این محاسبه: '+json.dumps(report['filters'],ensure_ascii=False))
    if name=='explain_cogs_change':
        a,b,c=st.columns(3);a.metric('بهای کل قبل',f"{r['cogs_before']:,}");b.metric('بهای کل بعد',f"{r['cogs_after']:,}");c.metric('تغییر بهای کالا',f"{r['cost_change']:,}")
        table(pd.DataFrame([{'عامل':LABELS[x['factor']],'اثر بر تغییر بها':x['effect']} for x in r['factors']]),290)
        st.caption('اختلاف تطبیق جمع عوامل: '+str(r['residual'])+' واحد؛ اثر مثبت این جدول، افزایش بها است و سود را کاهش می‌دهد.')
        table(pd.DataFrame(r['products']).head(50).rename(columns=LABELS),380)
        st.caption('جدول ۵۰ کالای دارای بیشترین قدرمطلق تغییر بها را نشان می‌دهد؛ فایل دانلود شامل تمام کالاهای تحلیل‌شده است.')
        st.download_button('دانلود تجزیهٔ همهٔ کالاها',pd.DataFrame(r['products']).to_csv(index=False).encode('utf-8-sig'),file_name='product_cost_decomposition.csv',key='product_download_'+report['run_id'])
    elif name=='inspect_category_sales':
        a,b,c=st.columns(3);a.metric('ردیف‌های بررسی‌شده',f"{r['totals']['lines']:,}");b.metric('موارد منطبق',f"{r['matched']:,}");c.metric('جمع زیان موارد منطبق',f"{r['loss_amount']:,}")
        st.info('برای دستهٔ مشخص، مبالغ فقط سهم اقلام همان دسته در سفارش‌اند؛ کل سفارش نیستند. قاعده: '+r['rule'])
        if r['rows']:table(pd.DataFrame(r['rows']).rename(columns=LABELS),380)
        else:st.success('مورد منطبق یافت نشد.')
    elif name=='compare_date_ranges':
        st.caption(str(r['days_per_period'])+' روز در هر دوره؛ تاریخ‌ها شامل روز پایان‌اند.')
        table(pd.DataFrame([{'شاخص':LABELS.get(k,k),'دوره قبل':r['before'][k],'دوره بعد':r['after'][k],'تغییر':r['after'][k]-r['before'][k]} for k in ['net_revenue','profit','cogs','operating_cost','refund']]),330)
        table(pd.DataFrame([{'عامل':LABELS[x['factor']],'اثر بر تغییر سود':x['effect']} for x in r['effects']]),320)
        st.caption('اختلاف تطبیق تغییر سود: '+str(r['residual']))
    elif name=='simulate_cost_scenario':
        a,b,c=st.columns(3);a.metric('سود مبنا',f"{r['base']['profit']:,}");b.metric('سود فرضی',f"{r['scenario_profit']:,.2f}");c.metric('بهبود فرضی سود',f"{r['profit_improvement']:,.2f}")
        for assumption in r['assumptions']:st.caption('• '+assumption)
    if r.get('caution'):st.warning(r['caution'])
    st.download_button('دانلود محاسبات و شواهد این تحلیل',json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),file_name=name+'.json',mime='application/json',key='advanced_'+report['run_id'])

def category_input(key):
    return st.selectbox('دامنهٔ دسته',[None,*range(1,8)],format_func=lambda x:'کل فروشگاه' if x is None else 'دستهٔ '+str(x),key=key)

def render_analysis():
    backend=FinancialTools()
    with st.expander('ریشه‌یابی بهای کالا و مقایسهٔ بازه‌های هم‌طول'):
        with st.form('advanced_comparison'):
            category=category_input('advanced_compare_category')
            mode=st.radio('نوع تحلیل',['ریشه‌یابی بهای کالا','مقایسهٔ بازه‌های هم‌طول'],horizontal=True)
            a,b=st.columns(2)
            before=a.date_input('بازهٔ قبل',value=(pd.Timestamp('2025-10-01').date(),pd.Timestamp('2025-10-30').date()),key='advanced_before')
            after=b.date_input('بازهٔ بعد',value=(pd.Timestamp('2025-11-01').date(),pd.Timestamp('2025-11-30').date()),key='advanced_after')
            st.caption('تاریخ‌ها میلادی‌اند. بازهٔ دلخواه می‌تواند ماهانه یا فصلی باشد؛ مقایسهٔ هم‌طول فقط با تعداد روز برابر و بدون هم‌پوشانی اجرا می‌شود.')
            submitted=st.form_submit_button('اجرای تحلیل مقایسه‌ای')
        if submitted:
            try:
                if len(before)!=2 or len(after)!=2:raise ValueError('ابتدا و انتهای هر دو بازه را انتخاب کنید.')
                method=backend.explain_cogs_change if mode=='ریشه‌یابی بهای کالا' else backend.compare_date_ranges
                with st.spinner('محاسبه روی تمام ردیف‌های بازه‌ها…'):report=method(category,*map(str,[*before,*after]))
                st.session_state.advanced_comparison_result=report
            except ValueError as error:st.error(str(error))
        if st.session_state.get('advanced_comparison_result'):show_report(st.session_state.advanced_comparison_result)

def render_scenario(start,end):
    with st.expander('شبیه‌سازی کاهش هزینه · بدون تغییر داده'):
        with st.form('advanced_scenario'):
            category=category_input('scenario_category')
            a,b=st.columns(2);cogs=a.slider('کاهش فرضی بهای کالا · درصد',0,100,5);op=b.slider('کاهش فرضی هزینه عملیاتی · درصد',0,100,5)
            st.caption('بازهٔ شبیه‌سازی از فیلتر تاریخ اصلی می‌آید: '+str(start)+' تا '+str(end))
            submitted=st.form_submit_button('محاسبهٔ سناریوی فرضی')
        if submitted:
            try:st.session_state.scenario_result=FinancialTools().simulate_cost_scenario(category,str(start),str(end),cogs,op)
            except ValueError as error:st.error(str(error))
        if st.session_state.get('scenario_result'):show_report(st.session_state.scenario_result)

def render_category_inspection(start,end):
    with st.expander('سفارش و تخفیف با فیلتر دسته · شواهد دقیق'):
        with st.form('category_inspection'):
            category=category_input('inspection_category')
            mode=st.radio('نوع غربالگری',['سهم سفارش‌های زیان‌ده','ردیف‌های تخفیف بالا و سود ضعیف'],horizontal=True)
            limit=st.number_input('تعداد موارد قابل نمایش',min_value=1,max_value=50,value=10,key='inspection_limit')
            st.caption('تاریخ از فیلتر اصلی؛ دسته از انتخاب همین فرم. برای دستهٔ مشخص، اجزای سود فقط به همان دسته تعلق دارند.')
            submitted=st.form_submit_button('بررسی دسته در بازهٔ انتخابی')
        if submitted:
            try:
                with st.spinner('غربالگری کل ردیف‌های دسته…'):st.session_state.inspection_result=FinancialTools().inspect_category_sales(category,str(start),str(end),'loss' if mode.startswith('سهم') else 'discount',int(limit))
            except ValueError as error:st.error(str(error))
        if st.session_state.get('inspection_result'):show_report(st.session_state.inspection_result)

def render_tracking(orders,root):
    from review_tracking import STATUSES,read_reviews,save_review
    st.subheader('دفتر پیگیری سفارش‌ها')
    with st.container(border=True, key='review_tracking_panel'):
        st.caption('این دفتر فقط یادداشت و وضعیت بررسی کل سفارش را ذخیره می‌کند. ثبت در این دفتر، خطا یا تقلب را اثبات نمی‌کند.')
        path=Path(root)/'reports/review_tracking.sqlite3'
        with st.form('review_tracking'):
            order=st.number_input('کد سفارش مورد پیگیری',min_value=1,step=1,value=1,key='tracking_order')
            status=st.selectbox('وضعیت پیگیری',STATUSES,key='tracking_status')
            owner=st.text_input('مسئول بررسی',max_chars=100,key='tracking_owner')
            note=st.text_area('یادداشت و نتیجه بررسی',max_chars=2000,key='tracking_note')
            submitted=st.form_submit_button('ثبت وضعیت در دفتر پیگیری')
        if submitted:
            try:
                if not orders.order_id.eq(order).any():raise ValueError('این کد سفارش در داده وجود ندارد.')
                path.parent.mkdir(exist_ok=True)
                save_review(path,int(order),status,note,owner);st.success('وضعیت ثبت شد؛ داده مالی تغییر نکرد.')
            except (ValueError,OSError) as error:st.error(str(error))
        rows=read_reviews(path)
        if rows:
            frame=pd.DataFrame(rows).rename(columns={'order_id':'کد سفارش','status':'وضعیت پیگیری','note':'یادداشت','owner':'مسئول','updated_at':'آخرین تغییر UTC'})
            table(frame,300)
            st.download_button('دانلود دفتر پیگیری',frame.to_csv(index=False).encode('utf-8-sig'),file_name='review_tracking.csv',key='tracking_export')
            if st.toggle('نمایش تاریخچهٔ تغییر وضعیت‌ها',key='tracking_history'):st.dataframe(pd.DataFrame(read_reviews(path,True)),hide_index=True)
        else:st.caption('هنوز موردی ثبت نشده است.')

def render_exports(scope,trend,start,end,categories,manifest):
    from report_exports import make_export
    with st.expander('خروجی قابل ارائه · PDF و Excel'):
        summary=[['فروش خالص',int(scope.net_revenue.sum())],['سود مشارکتی',int(scope.profit.sum())],['تعداد سفارش',len(scope)]]
        scope_note=f'بازهٔ میلادی {start} تا {end}؛ دسته‌ها: '+','.join(map(str,categories))+'؛ واحد مبلغ: واحد؛ '+('تمام سفارش' if len(categories)==7 else 'سهم دسته‌ها در سفارش')
        question=st.text_input('عنوان یا سؤال گزارش',value='مرور عملکرد مالی',max_chars=200,key='export_question')
        st.caption('خروجی شامل فیلترها، شاخص‌ها، روند ماهانه، حداکثر ۵۰ مورد زیان‌ده و شناسنامهٔ منابع است. تعداد و جمع‌ها از کل محدوده‌اند.')
        kind=st.radio('قالب گزارش',['PDF','Excel'],horizontal=True,key='export_kind')
        # JSON intermediates preserve numeric types and contain no configuration/credentials.
        weak=scope.loc[scope.profit.lt(0)].nsmallest(50,'profit')[['order_id','net_revenue','profit']]
        payload={'sections':[
            dict(title=question,note=scope_note,columns=['شاخص','مقدار'],rows=summary),
            dict(title='روند ماهانه',note='منبع: orders.csv یا سهم دسته‌های order_category.csv؛ ماه‌های لبه ممکن است ناقص باشند.',columns=['ماه','فروش خالص','سود مشارکتی','تعداد سفارش','حاشیه سود درصد'],rows=json.loads(trend[['month','net_revenue','profit','order_count','margin_percent']].to_json(orient='values'))),
            dict(title='نمونهٔ موارد زیان‌ده',note='حداکثر ۵۰ مورد؛ منبع و فیلتر همان محدودهٔ بالای گزارش.',columns=['کد سفارش','فروش خالص','سود مشارکتی'],rows=json.loads(weak.to_json(orient='values'))),
            dict(title='پیشنهاد بررسی',note='ابتدا موارد با بیشترین زیان بررسی شوند. بهای خرید، هزینه تسهیم‌شده و مرجوعی با سند کنترل شوند. این پیشنهاد اجرای تغییر مالی یا اثبات علت نیست.'),
            dict(title='قواعد و منابع',note='سود مشارکتی است، نه سود خالص شرکت. مبلغ‌ها اسمی‌اند. مرجوعی بر مبنای تاریخ سفارش. نمونه‌ها علت قطعی یا تقلب را اثبات نمی‌کنند.',columns=['منبع','شناسه محتوا'],rows=[[x['file'],x['sha256']] for x in manifest['sources']])
        ]}
        signature=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        if st.button('ساخت گزارش قابل دانلود',key='build_export'):
            try:
                with st.spinner('ساخت گزارش محلی…'):data=make_export(payload,'pdf' if kind=='PDF' else 'xlsx')
                st.session_state.generated_export=(signature,kind,data)
            except (RuntimeError,OSError,TimeoutError) as error:st.error(str(error))
        existing=st.session_state.get('generated_export')
        if existing and existing[:2]==(signature,kind):
            extension='pdf' if kind=='PDF' else 'xlsx'
            st.download_button('دانلود گزارش '+kind,existing[2],file_name='financial_report.'+extension,key='download_generated_report')
