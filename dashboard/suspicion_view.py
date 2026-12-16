"""Interactive investigation desk. Review writes only touch a dedicated SQLite DB."""
from pathlib import Path
from datetime import timedelta
import os,json,math,sqlite3
import pandas as pd
import streamlit as st
import plotly.express as px
from calendar_utils import to_jalali,from_jalali
from tables import render as table,fa
from suspicion_engine import GROUPS,DEFAULTS,detect,digest
from suspicion_store import STATUSES,read_reviews,attach_reviews,save_review

def amount(x):return 'ناموجود' if x is None or pd.isna(x) else fa(f'{x:,.2f}'.rstrip('0').rstrip('.'))

def choose_period(earliest,latest):
    year,month=st.session_state.sus_year,st.session_state.sus_month
    if year=='بازهٔ دلخواه':return
    if year=='کل دوره':first,last=earliest,latest
    else:
        year=int(year);first=from_jalali(f'{year}/{month or 1:02d}/01')
        y,m=(year+1,1) if not month or month==12 else (year,month+1)
        last=from_jalali(f'{y}/{m:02d}/01')-timedelta(days=1)
        first,last=max(first,earliest),min(last,latest)
    st.session_state.sus_start=to_jalali(first);st.session_state.sus_end=to_jalali(last)

def display_rows(f):
    return pd.DataFrame({'نوع مورد':f.entity_type,'شناسه':f.entity_id,'نام محصول':f.product_name.fillna('نام در داده نیست'),'نوع هشدار':f.group,
        'شاخص':f.metric,'مقدار':f.value,'دلیل شناسایی':f.reason,'اولویت':f.priority,'پیشنهاد بررسی':f.suggestion,'وضعیت رسیدگی':f.status})

def render(scope,orders,partial,start,end,categories,all_categories,manifest,scope_id,root):
    st.subheader('اقلام مشکوک و نیازمند بررسی')
    st.caption('این موارد نشانهٔ نیاز به بررسی‌اند، نه اثبات تقلب یا تخلف. آستانه‌ها قواعد غربالگری‌اند و می‌توانند با سیاست مصوب سازمان تنظیم شوند.')
    from data_sources import resolve_manifest_sources
    root=Path(root)
    try:
        resolved=resolve_manifest_sources(manifest,root/'data');paths={i['file']:Path(i['path']) for i in resolved['sources']}
        names=['sales.parquet','products.csv','category_tree.csv']
        if (root/'data/orders.csv').is_file():paths['orders.csv']=root/'data/orders.csv';names.append('orders.csv')
        signature=tuple((n,str(paths[n]),paths[n].stat().st_mtime_ns,paths[n].stat().st_size) for n in names)
        catalog=pd.read_csv(paths['products.csv'])
    except (OSError,ValueError,KeyError) as error:st.error('منبع داده در دسترس نیست: '+str(error));return
    earliest,latest=pd.Timestamp(manifest['date_min']).date(),pd.Timestamp(manifest['date_max']).date()
    demo_run=not st.session_state.get('_sus_presentation_ready',False)
    if demo_run:
        st.session_state.update({'sus_year':1403,'sus_month':4,'sus_start':'1403/04/01','sus_end':'1403/04/31','sus_categories':list(all_categories),'sus_product':1})
        st.session_state['_sus_presentation_ready']=True
    st.caption('نمونهٔ آمادهٔ ارائه از دادهٔ واقعی؛ فیلترها قابل تغییرند و برای تغییر گزارش، دکمهٔ اجرا را بزنید.')

    for k,v in [('sus_start',to_jalali(earliest)),('sus_end',to_jalali(latest)),('sus_categories',list(all_categories))]:st.session_state.setdefault(k,v)
    years=list(range(int(to_jalali(earliest)[:4]),int(to_jalali(latest)[:4])+1))
    a,b=st.columns(2)
    year=a.selectbox('سال شمسی',['کل دوره',*years,'بازهٔ دلخواه'],key='sus_year',on_change=choose_period,args=(earliest,latest))
    b.selectbox('ماه شمسی',[None,*range(1,13)],format_func=lambda x:'همهٔ ماه‌ها' if x is None else ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'][x-1],disabled=not isinstance(year,int),key='sus_month',on_change=choose_period,args=(earliest,latest))
    with st.form('suspicion_filters'):
        a,b=st.columns(2);a.text_input('تاریخ شروع',key='sus_start');b.text_input('تاریخ پایان',key='sus_end')
        selected=st.multiselect('دسته‌بندی محصولات',all_categories,key='sus_categories',format_func=lambda x:'دستهٔ '+str(x))
        a,b=st.columns(2)
        pid=a.selectbox('محصول ـ اختیاری؛ جست‌وجو با شناسه',[None,*sorted(catalog.product_id.tolist())],format_func=lambda x:'همهٔ محصولات' if x is None else 'کالای '+str(x),key='sus_product')
        order_text=b.text_input('شناسهٔ سفارش ـ اختیاری',key='sus_order',max_chars=20)
        st.caption('نام محصول در دیتاست موجود نیست. شناسهٔ واقعی نمایش داده می‌شود.')
        types=st.multiselect('نوع هشدار',GROUPS,default=GROUPS,key='sus_types')
        priority=st.selectbox('اولویت بررسی',['همه','بالا','متوسط','پایین'],key='sus_priority')
        a,b=st.columns(2)
        discount=a.number_input('حداکثر تخفیف قابل قبول ٪',min_value=0.,max_value=100.,value=20.,key='sus_discount')
        margin=b.number_input('حداقل حاشیهٔ سود مورد انتظار ٪',min_value=0.,max_value=100.,value=15.,key='sus_margin')
        with st.expander('آستانه‌های بیشتر و قواعد اولویت‌بندی'):
            a,b=st.columns(2)
            shipping=a.number_input('حداکثر نسبت ارسال به فروش خالص ٪',min_value=0.,value=20.,key='sus_shipping')
            returns=b.number_input('حداکثر نرخ مرجوعی ٪',min_value=0.,max_value=100.,value=10.,key='sus_returns')
            a,b=st.columns(2)
            cost=a.number_input('حداکثر افزایش میانگین بهای واحد ٪',min_value=0.,value=20.,key='sus_cost')
            price=b.number_input('حداکثر تغییر قدرمطلق قیمت مؤثر واحد ٪',min_value=0.,value=20.,key='sus_price')
            a,b=st.columns(2)
            minimum=a.number_input('حداقل تعداد فروش برای مقایسه یا نرخ مرجوعی',min_value=1,value=20,step=1,key='sus_min_units')
            high_loss=b.number_input('زیان با اهمیت برای اولویت بالا ـ واحد',min_value=0.,value=1000000.,step=100000.,key='sus_high_loss')
            st.caption('بالا: مغایرت مالی؛ زیان حداقل آستانهٔ اهمیت؛ تخفیف حداقل ۲۰ واحد درصد بالاتر از حد؛ یا ارسال بیش از دو برابر حد همراه با سود منفی. متوسط: سایر زیان‌ها، هزینه/مرجوعی/تغییر قیمت یا بها. پایین: حاشیهٔ مثبت بین نصف هدف و خود هدف. نمونهٔ ناکافی، هشدار قطعی نیست.')
        submitted=st.form_submit_button('اجرای شناسایی',type='primary',use_container_width=True)
    try:
        first,last=from_jalali(st.session_state.sus_start),from_jalali(st.session_state.sus_end)
        if first>last or first<earliest or last>latest:raise ValueError('بازه خارج از پوشش داده یا ترتیب تاریخ نادرست است.')
        if not selected:raise ValueError('حداقل یک دسته را انتخاب کنید.')
        normalized=order_text.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).strip()
        if normalized and (not normalized.isdecimal() or int(normalized)<=0):raise ValueError('کد سفارش باید عدد صحیح مثبت باشد.')
        oid=int(normalized) if normalized else None
        cats=() if set(selected)==set(all_categories) else tuple(sorted(map(int,selected)))
        config=dict(discount=discount,margin=margin,shipping=shipping,returns=returns,cost_change=cost,price_change=price,min_units=int(minimum),high_loss=high_loss)
        params=(signature,str(first),str(last),cats,() if pid is None else (int(pid),),oid,json.dumps(config,sort_keys=True),str(earliest),str(latest))
        view=(tuple(sorted(types)),priority)
    except ValueError as error:st.warning(str(error));return
    if submitted or demo_run:
        st.session_state.pop('suspicion_result',None)
        try:
            with st.spinner('بررسی قواعد مالی، کنترل ردیف‌ها و مقایسه با ماه قبل…'):
                result=detect(*params)
                st.session_state.suspicion_result=dict(params=params,view=view,report=result)
        except (ValueError,OSError,KeyError) as error:st.error('شناسایی انجام نشد: '+str(error));return
    saved=st.session_state.get('suspicion_result')
    if not saved:st.info('با تنظیمات پیش‌فرض همهٔ انواع هشدار بررسی می‌شوند؛ «اجرای شناسایی» را بزنید.');return
    if saved['params']!=params or saved['view']!=view:st.info('فیلتر یا آستانه تغییر کرده؛ برای نتیجهٔ معتبر دوباره «اجرای شناسایی» را بزنید.');return
    report=saved['report'];db=Path(os.getenv('SUSPICION_REVIEW_DB',str(root/'reports/item_reviews.sqlite3'))).resolve()
    try:all_alerts=attach_reviews(report['alerts'],db)
    except (sqlite3.Error,OSError):st.error('وضعیت رسیدگی قابل خواندن نیست؛ برای جلوگیری از نمایش وضعیت نادرست، دفتر بررسی را کنترل کنید.');return
    f=all_alerts.loc[all_alerts.group.isin(types)].copy()
    if priority!='همه':f=f.loc[f.priority.eq(priority)]
    insufficient=report['insufficient'].loc[report['insufficient'].group.isin(types)]
    st.markdown('**نتیجهٔ شناسایی**')
    st.caption('بازهٔ اعمال‌شده: '+to_jalali(first)+' تا '+to_jalali(last)+'؛ دسته‌ها: '+ '، '.join(str(x) for x in sorted(selected))+'؛ کالا: '+('همه' if pid is None else str(pid))+'؛ سفارش: '+('همه' if oid is None else str(oid)))
    values=[('کل هشدارهای منطبق',len(f)),('اولویت بالا',int(f.priority.eq('بالا').sum())),('محصولات کم‌سود یا زیان‌ده',f.loc[f.rule.eq('low_margin'),'product_id'].nunique()),('سفارش‌های غیرعادی',f.loc[f.entity_type.eq('سفارش'),'order_id'].nunique()),('بررسی‌نشده',int(f.status.eq(STATUSES[0]).sum()))]
    for col,(label,value) in zip(st.columns(5),values):col.metric(label,fa(value))
    st.caption('هر هشدار برای یک موجودیت و یک قاعده یکتاست؛ یک سفارش یا کالا می‌تواند چند نوع هشدار داشته باشد. شاخص‌ها پس از فیلتر نوع و اولویت‌اند؛ جست‌وجوی جدول صرفاً برای یافتن مورد است.')
    if report['partial']:st.info('سود و هزینه مربوط به سهم کالاها یا دسته‌های منتخب در سفارش است؛ ارسال با سهم هزینهٔ عملیاتی تسهیم شده. تطبیق با سود کل جدول سفارش در این دامنه انجام نمی‌شود.')
    if not report['comparison']['available']:st.caption('ماه قبل به‌طور کامل در داده نیست؛ افزایش بها و تغییر قیمت بدون مبنا، هشدار قطعی نشده‌اند.')
    with st.expander('اطلاعات ناکافی و محدودیت شواهد ـ '+fa(len(insufficient))+' ارزیابی'):
        if insufficient.empty:st.write('ارزیابی فاقد شواهد کافی در قواعد منتخب ثبت نشد.')
        else:table(insufficient.head(100).rename(columns={'entity_id':'شناسه','group':'نوع بررسی','reason':'علت کافی نبودن اطلاعات'}),300)
        st.caption('این‌ها در تعداد هشدارهای قطعیِ قاعده‌محور حساب نشده‌اند. علت مرجوعی، نام محصول و قواعد مجاز کمپین در داده موجود نیستند. مقایسهٔ بها و قیمت اسمی است؛ تورم یا تقاضا را کنترل نمی‌کند.')
    with st.expander('نتیجهٔ رسیدگی مدیر و معنای درست/نادرست'):
        st.write('تأییدشده توسط مدیر: **'+fa(f.status.eq('تأییدشده').sum())+'**؛ ردشده توسط مدیر: **'+fa(f.status.eq('ردشده').sum())+'**؛ ارزیابی فاقد اطلاعات کافی: **'+fa(len(insufficient))+'**.')
        st.caption('عبور از یک قاعده، درست‌بودن محاسبات هشدار را نشان می‌دهد، نه نامجازبودن تخفیف یا اثبات تقلب. بدون برچسب مستقل، نرخ صحت تجاری اعلام نمی‌شود؛ تصمیم مدیر در SQLite نگهداری می‌شود.')
        evaluation_path=root/'reports/suspicion_evaluation.json'
        if evaluation_path.is_file():
            try:
                tested=json.loads(evaluation_path.read_text(encoding='utf-8'))
                matches=(tested['period_jalali']==[to_jalali(first),to_jalali(last)] and tested['source_signature_digest']==digest(signature) and config==tested['config'] and not cats and pid is None and oid is None and set(types)==set(GROUPS) and priority=='همه')
                if matches:
                    st.write('در ارزیابی مستقل همین بازه و تنظیمات: **'+fa(tested['correct_rule_matches'])+' انطباق صحیح با قاعده**، **'+fa(tested['incorrect_rule_matches'])+' خطای محاسباتی** و **'+fa(tested['insufficient_assessments'])+' ارزیابی فاقد اطلاعات کافی** ثبت شد.')
                    st.download_button('دانلود گزارش ارزیابی مستقل',json.dumps(tested,ensure_ascii=False,indent=2),file_name='suspicion_evaluation.json',key='sus_evaluation_download')
            except (OSError,ValueError,KeyError):pass
    legacy=root/'reports/review_tracking.sqlite3'
    if legacy.exists():
        with st.expander('سوابق دفتر قبلی سفارش‌ها ـ فقط مشاهده'):
            try:
                from contextlib import closing
                with closing(sqlite3.connect(legacy.resolve().as_uri()+'?mode=ro',uri=True)) as old_db:
                    old_records=pd.read_sql_query('SELECT order_id,status,note,owner,updated_at FROM reviews ORDER BY updated_at DESC',old_db)
                st.dataframe(old_records.rename(columns={'order_id':'سفارش','status':'وضعیت قدیمی','note':'یادداشت','owner':'مسئول','updated_at':'زمان ثبت'}),hide_index=True)
                st.caption('سوابق قدیمی حذف نشده‌اند؛ وضعیت قدیمیِ کل سفارش خودکار به تأیید هشدار جدید تبدیل نمی‌شود.')
            except (sqlite3.Error,pd.errors.DatabaseError):st.caption('دفتر قبلی قابل خواندن نیست؛ دفتر جدید مستقل باقی می‌ماند.')
    if f.empty:st.success('با فیلترها و قواعد فعلی هشدار قابل بررسی یافت نشد؛ این نتیجه تضمین نبود مشکل یا تقلب نیست.');return
    a,b=st.columns([2,1]);search=a.text_input('جست‌وجو در شناسه، دلیل و نوع هشدار',key='sus_search')
    sort=b.selectbox('مرتب‌سازی',['اولویت','نوع هشدار','شناسه'],key='sus_sort')
    f['priority_rank']=f.priority.map({'بالا':0,'متوسط':1,'پایین':2})
    keys=['priority_rank','alert_id'] if sort=='اولویت' else ['group','alert_id'] if sort=='نوع هشدار' else ['entity_id','alert_id']
    visible=f.sort_values(keys)
    if search.strip():visible=visible.loc[visible[['entity_id','reason','group']].astype(str).agg(' '.join,axis=1).str.contains(search.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹','0123456789')),regex=False)]
    st.download_button('دانلود همهٔ هشدارهای منطبق با جست‌وجو',display_rows(visible).to_csv(index=False).encode('utf-8-sig'),file_name='suspicious_items.csv',key='sus_download')
    if visible.empty:st.info('جست‌وجو موردی پیدا نکرد.');return
    pages=max(1,math.ceil(len(visible)/100))
    if st.session_state.get('sus_page',1)>pages:st.session_state.sus_page=1
    page_number=st.number_input('صفحهٔ جدول ـ هر صفحه ۱۰۰ مورد',min_value=1,max_value=pages,value=1,step=1,key='sus_page')
    page=visible.iloc[(page_number-1)*100:page_number*100].reset_index(drop=True)
    display=display_rows(page)
    table_key='sus_table_'+digest(page.alert_id.tolist())[:12]
    event=st.dataframe(display,hide_index=True,width='stretch',height=400,on_select='rerun',selection_mode='single-row',key=table_key)
    chosen_rows=event.selection.rows
    marker=(table_key,tuple(chosen_rows))
    if chosen_rows and marker!=st.session_state.get('sus_table_marker'):
        st.session_state.sus_detail_choice=page.iloc[chosen_rows[0]].alert_id
    st.session_state.sus_table_marker=marker
    options=[None,*page.alert_id.tolist()]
    if st.session_state.get('sus_detail_choice') not in options:st.session_state.sus_detail_choice=None
    lookup=page.set_index('alert_id')
    selected_id=st.selectbox('یا مورد را از این فهرست انتخاب کنید',options,key='sus_detail_choice',format_func=lambda x:'انتخاب مورد برای جزئیات و ثبت بررسی' if x is None else lookup.loc[x,'entity_type']+' '+lookup.loc[x,'entity_id']+' ـ '+lookup.loc[x,'group'])
    st.caption('روی ردیف جدول کلیک کنید؛ انتخاب‌گر بالا هم همان جزئیات را باز می‌کند.')
    if selected_id is None:return
    item=page.loc[page.alert_id.eq(selected_id)].iloc[0]
    st.markdown('**جزئیات مورد منتخب: '+item.entity_type+' '+item.entity_id+'**')
    st.write('**دلیل هشدار:** '+item.reason)
    st.write('شاخص: '+item.metric+'؛ مقدار: **'+amount(item.value)+'**؛ آستانه: **'+amount(item.threshold)+'**؛ اولویت: **'+item.priority+'**')
    st.write('**پیشنهاد بررسی مالی:** '+item.suggestion)
    evidence=item.evidence
    labels={'revenue':'فروش پس از تخفیف','net_revenue':'فروش خالص','profit':'سود مشارکتی','margin':'حاشیه سود ٪','discount_amount':'تخفیف اعطاشده','cogs':'بهای کالا','operating_cost':'هزینه عملیاتی','shipping_cost':'هزینه ارسال','refund':'بازپرداخت','recovered_cost':'بهای بازیافتی','unit_cost_mean':'بهای میانگین واحد','unit_sale_mean':'قیمت مؤثر میانگین واحد'}
    financial=[{'شاخص':label,'مقدار':evidence[k]} for k,label in labels.items() if k in evidence]
    if financial:table(pd.DataFrame(financial),280)
    if evidence.get('sample_lines'):
        st.markdown('**نمونهٔ ردیف‌های تخفیف‌دارِ همین هشدار**')
        table(pd.DataFrame(evidence['sample_lines']).rename(columns={'product_id':'کالا','order_id':'سفارش','line_number':'ردیف سفارش','discount_rate':'نرخ تخفیف بین صفر و یک'}),220)
        st.caption('این جدول فقط نمونه است؛ تعداد کل ردیف‌های منطبق در دلیل هشدار آمده است.')
    if evidence.get('previous'):
        st.caption('مقایسه با ماه قبل در همین کالا؛ '+to_jalali(pd.Timestamp(evidence['comparison_start']).date())+' تا '+to_jalali(pd.Timestamp(evidence['comparison_end']).date()))
        table(pd.DataFrame([{'شاخص':labels.get(k,k),'دوره فعلی':evidence.get(k),'دوره قبل':v} for k,v in evidence['previous'].items()]),300)
    with st.expander('شواهد کامل و شناسهٔ قابل ردیابی'):st.json({'alert_id':item.alert_id,'evidence_hash':item.evidence_hash,'evidence':evidence,'config':report['config']})
    reviews=read_reviews(db);old=reviews.get((item.alert_id,item.evidence_hash),{})
    st.markdown('**ثبت نتیجهٔ بررسی انسانی**')
    form_key=item.alert_id[:12]+item.evidence_hash[:12]
    with st.form('sus_review_'+form_key):
        status=st.selectbox('وضعیت رسیدگی',STATUSES,index=STATUSES.index(old.get('status',STATUSES[0])),key='sus_status_'+form_key)
        owner=st.text_input('مسئول بررسی',value=old.get('owner',''),max_chars=100,key='sus_owner_'+form_key)
        note=st.text_area('یادداشت یا دلیل تأیید/رد',value=old.get('note',''),max_chars=2000,key='sus_note_'+form_key)
        save=st.form_submit_button('ذخیرهٔ وضعیت در SQLite',type='primary')
    if save:
        try:save_review(db,item.alert_id,item.evidence_hash,status,note,owner);st.session_state.sus_saved_notice=True;st.rerun()
        except (ValueError,OSError,sqlite3.Error) as error:st.error(str(error))
    if st.session_state.pop('sus_saved_notice',False):st.success('وضعیت ذخیره شد؛ با اجرای دوباره باقی می‌ماند. دادهٔ مالی تغییر نکرد.')
    st.caption('تأییدشده یعنی مسئول، نیاز به بررسی یا مشکل را تأیید کرده؛ اثبات تقلب نیست. تغییر شواهد یا آستانهٔ مؤثر، نسخهٔ تازه‌ای از هشدار می‌سازد و تأیید قدیمی خودکار به آن منتقل نمی‌شود.')
