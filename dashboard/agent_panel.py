"""Streamlit UI. API key stays in local config or session; never in evidence exports."""
import json
import uuid
import streamlit as st
import importlib
import sys
from pathlib import Path
import agent_charts
importlib.reload(agent_charts)
import monthly_intent
importlib.reload(monthly_intent)
import api_client
importlib.reload(api_client)
import chat_state
importlib.reload(chat_state)
# Streamlit reruns this UI module, but Python otherwise retains its imported
# planner/engine modules. Reload the dependency chain only when source changes.
import financial_assistant as assistant_backend
_assistant_modules=('population_request','discount_request','discount_calculations','temporal_request','temporal_analysis','financial_request','financial_query','financial_summary','discount_summary','shipping_summary','returns_summary','leakage_summary','recommendation_summary','conversation_memory','extended_analytics','loss_summary','clarification_flow','execution_contract','analysis_contract','financial_diagnostics','discount_investigation','discount_comparison','sales_growth','financial_orchestrator','compact_dialogue','dialogue_agent','reliable_query','conversation_state','profit_followup','basket_summary','financial_assistant','agent_charts')
_assistant_signature=tuple((name,(Path(__file__).parent/(name+'.py')).stat().st_mtime_ns,
    (Path(__file__).parent/(name+'.py')).stat().st_size) for name in _assistant_modules)
if getattr(assistant_backend,'_ui_source_signature',None)!=_assistant_signature:
    for _module_name in _assistant_modules:
        if _module_name in sys.modules:importlib.reload(sys.modules[_module_name])
        else:importlib.import_module(_module_name)
    assistant_backend._ui_source_signature=_assistant_signature
FinancialAssistant=assistant_backend.FinancialAssistant
from avalai_agent import AvalAIAgent,AgentError,local_settings,ALLOWED_BASE_URLS,check_connection,try_local_monthly_query

def render(context):
    st.markdown('<div class="assistant-intro"><div class="assistant-symbol">✧</div><div><div class="assistant-kicker">دستیار مالی دیده‌بان سود</div><h3>پرسش شما، تحلیل مستند</h3><p>سؤال مالی را بنویسید؛ عوامل تغییر سود را با محاسبات و شواهد قابل بررسی دنبال کنید.</p><div class="assistant-capabilities"><span>تحلیل سود و زیان</span><span>بررسی تخفیف‌ها</span><span>ریشه‌یابی هزینه</span><span>سناریوی فرضی</span></div></div></div>',unsafe_allow_html=True)
    from question_categories import render_question_topics
    render_question_topics(st)
    try:
        config=local_settings()
    except Exception:
        st.error('تنظیمات محلی AvalAI خوانده نشد؛ ساختار TOML فایل را بررسی کنید.')
        return
    # Apply a changed local model setting to an already-open browser session.
    # Manual model edits remain intact until the configured default changes.
    if st.session_state.get('_avalai_configured_model')!=config['model'] or not str(st.session_state.get('avalai_model') or '').strip():
        st.session_state['avalai_model']=config['model']
        st.session_state['_avalai_configured_model']=config['model']
    with st.popover('تنظیمات اتصال و ابزارهای تکمیلی',use_container_width=True):
        with st.expander('تنظیم اتصال به AvalAI',expanded=not bool(config['api_key'])):
            st.caption('فهم سؤال و شواهد منتخب برای توضیح نتیجه به مدل ارسال می‌شوند؛ فایل خام فروش ارسال نمی‌شود. محاسبات مالی در بک‌اند محلی انجام می‌شوند. سؤال‌های روشنِ پشتیبانی‌شده API مصرف نمی‌کنند.')
            model=st.text_input('شناسهٔ مدل دارای پشتیبانی از Responses و خروجی ساختاریافته',key='avalai_model')
            default_url=config.get('base_url',ALLOWED_BASE_URLS[0])
            base_url=st.selectbox('مسیر اتصال رسمی AvalAI',ALLOWED_BASE_URLS,
                                 index=ALLOWED_BASE_URLS.index(default_url) if default_url in ALLOWED_BASE_URLS else 0,
                                 key='avalai_base_url')
            key=st.text_input('کلید API · فقط در نشست فعلی',type='password',key='avalai_key',
                              help='اگر کلید را در تنظیمات محلی یا متغیر محیطی وارد کرده‌اید، این کادر را خالی بگذارید.')
            if config['api_key']:
                st.caption('کلید از تنظیمات محلی خوانده شده است؛ مقدار آن نمایش داده نمی‌شود.')
            st.caption('در صورت قطع مسیر، دامنهٔ دیگر را انتخاب و اول آزمون اتصال را اجرا کنید. این آزمون متن سؤال یا دادهٔ مالی ارسال نمی‌کند.')
            if st.button('آزمون اتصال',key='avalai_connection_check'):
                try:
                    with st.spinner('بررسی دسترسی به سرور و اعتبار کلید…'):
                        health=api_client.provider_check(key,base_url,model)
                    st.success('ارتباط و اعتبار کلید تأیید شد. این آزمون هنوز پشتیبانی ابزارهای مدل را تضمین نمی‌کند.')
                    if health['model_listed'] is False:
                        st.warning('شناسهٔ انتخابی در فهرست مدل‌های حساب دیده نشد؛ نام مدل را بررسی کنید.')
                except (AgentError,api_client.BackendError) as error:
                    st.error(str(error))
        with st.expander('گزارش مستقیم سفارش‌ها · بدون مصرف API'):
            from tools import FinancialTools
            import pandas as pd
            backend=FinancialTools()
            period=st.selectbox('بازهٔ گزارش سفارش‌ها',['کل دوره']+sorted(backend.frame.month.unique().tolist()),key='order_report_month')
            report_kind=st.radio('نوع گزارش',['سفارش‌های زیان‌ده','موارد مشکوک مالی','تخفیف‌های نیازمند بررسی'],horizontal=True,key='order_report_kind')
            count=st.number_input('تعداد سفارش قابل نمایش',min_value=1,max_value=50,value=10,key='order_report_limit')
            st.caption('این گزارش تمام اقلام هر سفارش را پوشش می‌دهد؛ فیلتر دستهٔ داشبورد روی آن اعمال نمی‌شود. هیچ داده‌ای به سرویس مدل ارسال نمی‌شود.')
            if st.button('محاسبهٔ گزارش محلی',key='local_order_report'):
                month=None if period=='کل دوره' else period
                method=backend.analyze_discount_risk if report_kind=='تخفیف‌های نیازمند بررسی' else (backend.get_loss_orders if report_kind=='سفارش‌های زیان‌ده' else backend.find_suspicious_orders)
                with st.spinner('محاسبه روی کل سفارش‌های بازه…'):
                    ev=method(month,int(count))
                st.session_state.setdefault('financial_chat',[]).append({'role':'assistant','content':'گزارش مستقیم ابزار محاسباتی؛ بدون تفسیر مدل زبانی.',
                    'report':{'evidence':[ev],'verified_facts':[{'شاخص':'تعداد موارد بررسی‌شده','مقدار':ev['result'].get('orders_checked',ev['result'].get('lines_checked'))},{'شاخص':'تعداد موارد منطبق','مقدار':ev['result'].get('matched_orders',ev['result'].get('matched_lines'))},{'شاخص':'جمع مبلغ زیان','مقدار':ev['result']['loss_amount']}]}})
        with st.expander('سؤال‌های ارزیابی و معیار پاسخ درست'):
            from pathlib import Path
            cases=json.loads((Path(__file__).parent/'evaluation_questions.json').read_text(encoding='utf-8'))
            st.caption('این مجموعه معیار ارزیابی است؛ وجود سؤال به معنی قبولی مدل نیست. آزمون خودکار محاسبات از ارزیابی پاسخ زبانی جداست.')
            for case in cases:
                st.markdown('**'+case['question_fa']+'**')
                st.caption(case['acceptance_fa'])
            st.download_button('دانلود سؤال‌ها و معیارها',json.dumps(cases,ensure_ascii=False,indent=2),file_name='evaluation_questions.json',mime='application/json',key='eval_questions_download')
    if 'financial_chat' not in st.session_state:
        st.session_state.financial_chat=[]
    for message in st.session_state.financial_chat:
        message.setdefault('id',uuid.uuid4().hex)
    bar,clear,undo=st.columns([3,1,1])
    bar.markdown('### گفتگوی مالی شما')
    if clear.button('پاک‌کردن گفتگو',key='clear_financial_chat',width='stretch'):
        old_session=st.session_state.get('financial_api_session')
        if old_session:
            try:api_client.call('DELETE','/api/sessions/'+old_session)
            except api_client.BackendError:pass
        st.session_state.pop('financial_api_session',None)
        st.session_state.financial_chat=[]
        st.session_state.pop('deleted_financial_message',None)
        st.rerun()
    if undo.button('بازگردانی حذف',key='undo_financial_delete',disabled='deleted_financial_message' not in st.session_state,width='stretch'):
        position,message=st.session_state.pop('deleted_financial_message')
        st.session_state.financial_chat.insert(min(position,len(st.session_state.financial_chat)),message)
        st.rerun()
    show_details=st.toggle('نمایش جدول‌ها و جزئیات محاسبات در گفتگو',value=False,key='chat_show_details')
    explain_with_model=st.toggle('بازنویسی توضیح با مدل، با مصرف بیشتر API',value=False,key='chat_model_narrative')
    if st.session_state.pop('financial_reset_composer',False):
        st.session_state.financial_question_text=''
    with st.form('financial_question',clear_on_submit=True):
        question=st.text_area('سؤال مالی',height=165,placeholder='سؤال خود را بنویسید یا یکی از سؤال‌های موضوعی بالا را انتخاب کنید…',max_chars=2000,key='financial_question_text')
        st.caption('پاسخ بر اساس ابزارهای پایتون تهیه می‌شود. حذف یک پاسخ، داده‌های مالی را تغییر نمی‌دهد و درخواست API تازه‌ای نمی‌فرستد.')
        submitted=st.form_submit_button('ارسال سؤال و دریافت تحلیل',type='primary',use_container_width=True)
    if submitted:
        if not question.strip():
            st.warning('ابتدا سؤال را بنویسید.')
        else:
            # Capture this submission before any local or model work. Each request
            # owns its response and error; a failure never shows the prior answer.
            history=[m for m in st.session_state.financial_chat if m.get('status')!='error']
            request=chat_state.begin_request(st.session_state.financial_chat,question)
            result=None
            try:
                with st.container(key='financial_generation'), st.status('در حال بررسی سؤال و تهیهٔ پاسخ…',expanded=True) as progress:
                    current_stage=st.empty()
                    from chat_scroll import focus_response
                    focus_response(generating=True)
                    def show_progress(event):
                        progress.update(label=event['label'])
                        tool=event.get('tool')
                        current_stage.markdown(event['label']+(f'  \nابزار در حال اجرا: `{tool}`' if tool else ''))
                    reply=api_client.ask_live(request['question'],request['id'],st.session_state.get('financial_api_session'),history,model,base_url,key,explain_with_model=explain_with_model,on_progress=show_progress)
                    st.session_state.financial_api_session=reply['session_id']
                    result=reply['report']
                    done=result.get('status')=='answered'
                    current_stage.empty()
                    progress.update(label='پاسخ آماده شد.' if done else 'بررسی انجام شد.',state='complete' if done or result.get('status')=='needs_clarification' else 'error',expanded=False)
                chat_state.finish_request(st.session_state.financial_chat,request,result)
            except (AgentError,ValueError) as error:
                if isinstance(error,api_client.BackendError) and error.status==410:
                    st.session_state.pop('financial_api_session',None)
                chat_state.fail_request(st.session_state.financial_chat,request,error)
            except Exception:
                chat_state.fail_request(st.session_state.financial_chat,request,'خطای داخلی در پردازش همین درخواست رخ داد؛ پاسخ قبلی استفاده نشد.')
            st.session_state.financial_chat=st.session_state.financial_chat[-16:]
            st.session_state.financial_reset_composer=True
            st.session_state.financial_focus_response=True
            st.rerun()
    if not st.session_state.financial_chat:
        st.markdown('<div class="chat-empty"><div>✧</div><h3>تحلیل را با یک سؤال شروع کنید</h3><p>دسته، بازهٔ زمانی و موضوع را بنویسید؛ پاسخ و عددهای قابل‌ردیابی همین‌جا نمایش داده می‌شوند.</p></div>',unsafe_allow_html=True)
    with st.container(border=False,key='financial_transcript'):
        groups=chat_state.conversation_groups(st.session_state.financial_chat)
        for group_number,group in enumerate(groups):
            user=next((m for _,m in group if m.get('role')=='user'),None)
            label=('آخرین سؤال: ' if group_number==0 else 'گفتگوی قبلی: ')+(user['content'][:100] if user else 'گزارش مستقیم ابزار')
            with st.expander(label,expanded=group_number==0):
                for position,message in group:
                    with st.chat_message(message['role']):
                        title,download_col,delete_col=st.columns([5,1,1])
                        title.markdown('**دستیار تحلیل مالی**' if message['role']=='assistant' else '**پرسش شما**')
                        if message['role']=='assistant':
                            download_col.download_button('ذخیره پاسخ',message['content'],file_name='financial_answer.txt',mime='text/plain',key='save_answer_'+message['id'],width='stretch')
                            if delete_col.button('حذف پاسخ',key='delete_answer_'+message['id'],width='stretch'):
                                st.session_state.deleted_financial_message=(position,st.session_state.financial_chat.pop(position))
                                st.rerun()
                        if message.get('status')=='error':
                            st.error(message['content'])
                        else:
                            st.markdown(message['content'])
                        if message.get('report',{}).get('response_mode') in ('local_calculation','planned_local_calculation','model_first_dialogue'):
                            st.caption(message['report']['notice'])
                        if message.get('report',{}).get('model_usage'):
                            with st.expander('مصرف توکن و هزینهٔ همین سؤال'):
                                usage=message['report']['model_usage']
                                if message.get('request_id') and st.session_state.get('financial_api_session'):
                                    if st.button('دریافت مبلغ قطعی از AvalAI',key='usage_refresh_'+message['id']):
                                        try:
                                            usage=api_client.call('POST','/api/sessions/'+st.session_state.financial_api_session+'/usage/'+message['request_id']+'/refresh',api_key=key)
                                            message['report']['model_usage']=usage
                                        except api_client.BackendError as error:st.warning(str(error))
                                st.write(f"فراخوانی مدل: {usage['model_calls']} · ورودی: {usage['tokens']['input']:,} · خروجی: {usage['tokens']['output']:,} توکن")
                                if usage.get('provider_queue'):st.caption(f"زمان انتظار ظرفیت مدل: {usage['provider_queue']['wait_ms']/1000:.1f} ثانیه؛ این انتظار توکن مصرف نمی‌کند.")
                                if not usage['tokens_complete']:st.warning('مصرف بعضی تلاش‌ها از سرویس دریافت نشده؛ عدد توکن، جمع بخش‌های معلوم است.')
                                if usage['billing_status']=='local_zero':st.success('بدون فراخوانی مدل؛ هزینهٔ API این سؤال صفر است.')
                                elif usage['billing_status']=='confirmed':
                                    st.write('هزینهٔ قطعی سرویس: '+str(usage['cost_unit'])+' UNIT')
                                    st.caption('پرداخت از موجودی تومانی: '+str(usage['paid_irt'])+' تومان؛ پوشش بسته یا هدیه: '+str(usage['paid_grant_irt'])+' تومان. این مبلغ با واحد مالی دیتاست متفاوت است.')
                                else:
                                    st.info('مبلغ قطعی هنوز کامل دریافت نشده است. حدود ۳۰ ثانیه بعد دکمهٔ دریافت مبلغ را بزنید؛ درخواست تازه‌ای به مدل ارسال نمی‌شود.')
                                    if usage.get('estimated_cost_irt') is not None:st.caption('تخمین سرویس برای این سؤال: '+usage['estimated_cost_irt']+' تومان؛ این عدد هنوز مبلغ قطعی صورتحساب نیست.')
                                st.caption('ورودی شامل متن سؤال، زمینه، دستورها و تعریف ابزارهاست. توکن استدلال بخشی از خروجی است و دوباره جمع نمی‌شود. هزینهٔ اجرای محلی رایانه در این گزارش نیست.')
                                st.json(usage)
                        if message.get("report"):
                            from agent_charts import render_charts
                            render_charts(message["report"], message["id"])
                        if message.get('report',{}).get('verified_facts'):
                            import pandas as pd
                            from tables import render
                            st.markdown('**جدول عددهای تأییدشده**')
                            st.caption('عددهای زیر مستقیماً از ابزار محاسباتی آمده‌اند؛ واحد مبلغ‌ها «واحد» است.')
                            render(pd.DataFrame(message['report']['verified_facts']),200)
                        if show_details:
                            if message.get('report',{}).get('context_state'):
                                with st.expander('برداشت ساختاریافته و زمینهٔ همین کار'):
                                    st.json({'understanding':message['report'].get('request_understanding'),'context':message['report']['context_state']})
                            if message.get('report',{}).get('conversation_memory'):
                                with st.expander('زمینهٔ حفظ‌شدهٔ گفتگو'):
                                    st.json(message['report']['conversation_memory'])
                            if message.get('report',{}).get('dialogue_state'):
                                with st.expander('برداشت سؤال و زمینهٔ گفتگو'):
                                    st.json({'state':message['report']['dialogue_state'],'narrative_status':message['report'].get('narrative_status')})
                            if message.get('report',{}).get('execution_plan') or message.get('report',{}).get('execution_trace'):
                                with st.expander('برنامهٔ اجرا و مسیر ابزارها'):
                                    st.json({'plan':message['report'].get('execution_plan'),'trace':message['report'].get('execution_trace',[]),'authority':message['report'].get('execution_authority')})
                            if message.get('report',{}).get('request_plan'):
                                with st.expander('برداشت ساختاریافته از همین سؤال'):
                                    st.json(message['report']['request_plan'])
                            for advanced_ev in message.get('report',{}).get('evidence',[]):
                                if advanced_ev['tool'] in ['explain_cogs_change','compare_date_ranges','inspect_category_sales','simulate_cost_scenario']:
                                    from advanced_panel import show_report
                                    show_report(advanced_ev)
                            for trend_evidence in message.get('report',{}).get('evidence',[]):
                                if trend_evidence['tool']!='analyze_category_trend':
                                    continue
                                import pandas as pd
                                import plotly.express as px
                                from tables import render
                                trend_result=trend_evidence['result']
                                st.markdown('**یافته‌های قطعی محاسبات**')
                                for finding in trend_result['confirmed_findings_fa']:
                                    st.markdown('• '+finding)
                                if trend_result['partial_months']:
                                    st.caption('ماه‌های ناقص در مجموع لحاظ شده‌اند، ولی در رتبه‌بندی و مقایسه کنار گذاشته شدند: '+ '، '.join(trend_result['partial_months']))
                                monthly_table=pd.DataFrame([{'ماه':r['month'],'فروش خالص':r['net_revenue'],'سود مشارکتی':r['profit'],
                                    'حاشیه سود درصد':r['margin_percent'],'کامل بودن ماه':'کامل' if r['complete_calendar_month'] else 'ناقص'} for r in trend_result['monthly']])
                                weak=trend_result['below_target_months']
                                if weak:
                                    st.markdown('**ماه‌های کامل زیر هدف**')
                                    render(pd.DataFrame([{'ماه':r['month'],'حاشیه سود درصد':r['margin_percent'],'سود مشارکتی':r['profit']} for r in weak]),260)
                                with st.expander('جدول تمام ماه‌های این تحلیل'):
                                    render(monthly_table,330)
                                st.caption(trend_result['caution'])
                            for ev in message.get('report',{}).get('evidence',[]):
                                if ev['tool'] not in ['get_loss_orders','find_suspicious_orders']:
                                    continue
                                import pandas as pd
                                from tables import render as render_table
                                r=ev['result']
                                st.markdown('**شاهد سفارش‌ها و اجزای محاسبهٔ سود**')
                                st.caption('منبع: orders.csv | کل سفارش و همهٔ دسته‌ها | ماه: '+str(ev['filters']['month'] or 'کل دوره')+' | مبلغ‌ها به واحد')
                                if r.get('rule_summary'):
                                    render_table(pd.DataFrame([{'قاعده':x['title_fa'],'تعداد سفارش':x['count'],'دلیل بررسی':x['reason_fa']} for x in r['rule_summary']]),300)
                                    st.caption(r['overlap_notice'])
                                if r['orders']:
                                    names={'order_id':'کد سفارش','order_datetime':'زمان سفارش','revenue':'فروش قبل از بازپرداخت','cogs':'بهای کالا','operating_cost':'هزینه عملیاتی','refund':'بازپرداخت','recovered_cost':'بهای بازیافتی','allocated_shipping_charge':'ارسال دریافتی تسهیم‌شده','profit':'سود مشارکتی','loss_amount':'مبلغ زیان','formula_residual':'اختلاف فرمول','margin_percent':'حاشیه سود درصد'}
                                    rows=pd.DataFrame(r['orders'])
                                    render_table(rows[list(names)].rename(columns=names),420)
                                    st.download_button('دانلود جزئیات سفارش‌های نمایش‌داده‌شده',rows.to_csv(index=False).encode('utf-8-sig'),file_name='order_evidence.csv',mime='text/csv',key='order_csv_'+ev['run_id'])
                                    if 'reasons_fa' in rows:
                                        with st.expander('دلیل بررسی هر سفارش'):
                                            for row in r['orders']:
                                                st.write(str(row['order_id'])+' — '+'؛ '.join(row['reasons_fa']))
                                else:
                                    st.success('هیچ سفارش منطبق با شرایط گزارش وجود ندارد.')
                                st.caption('تعداد نمایش: '+str(r['sample_count'])+'؛ تعداد کل منطبق: '+str(r['matched_orders'])+'؛ جمع‌ها مربوط به تمام سفارش‌های منطبق هستند.')
                                st.caption(r.get('disclaimer',r.get('recommendation','')))
                            for ev in message.get('report',{}).get('evidence',[]):
                                if ev['tool']!='analyze_discount_risk':
                                    continue
                                import pandas as pd
                                from tables import render as render_table
                                r=ev['result']
                                st.markdown('**ردیف‌های دارای تخفیف بالا و سود ضعیف**')
                                st.caption('منبع: sales.parquet | کل دسته‌ها | تخفیف حداقل ۳۰٪ و سود منفی یا حاشیه زیر ۱۵٪ | مبلغ‌ها به واحد')
                                if r['rows']:
                                    names={'order_id':'کد سفارش','line_number':'ردیف سفارش','product_id':'کد کالا','discount_percent':'تخفیف درصد','line_revenue':'فروش قبل از بازپرداخت','line_cogs':'بهای کالا','line_operating_cost':'هزینه عملیاتی','line_refund_amount':'بازپرداخت','line_recovered_cost':'بهای بازیافتی','line_shipping_charge':'ارسال دریافتی','line_contribution_profit':'سود مشارکتی','margin_percent':'حاشیه سود درصد','formula_residual':'اختلاف فرمول'}
                                    frame=pd.DataFrame(r['rows'])
                                    render_table(frame[list(names)].rename(columns=names),420)
                                    st.download_button('دانلود شواهد تخفیف',frame.to_csv(index=False).encode('utf-8-sig'),file_name='discount_evidence.csv',key='discount_'+ev['run_id'])
                                else:
                                    st.info('ردیف منطبق با قاعده در این بازه یافت نشد.')
                                st.caption(r['caution'])
                                for check in r['recommended_checks']:
                                    st.write('• '+check)
                            if message.get('report'):
                                for ev in message['report'].get('evidence',[]):
                                    if ev.get('tool') != 'explain_profit_change':
                                        continue
                                    factors=ev.get('result',{}).get('factors',[])
                                    if not factors:
                                        continue
                                    import pandas as pd
                                    from tables import render
                                    filters=ev['filters']
                                    category=filters['category_id']
                                    analysis=ev['result'].get('analysis',{})
                                    grouped=analysis.get('grouped_effects',[])
                                    if grouped:
                                        st.markdown('**عامل‌های اصلی، با اثر خالص مرجوعی**')
                                        render(pd.DataFrame([{'عامل':f['label_fa'],'اثر بر تغییر سود':f['profit_effect']}
                                                             for f in grouped]),310)
                                    priorities=analysis.get('priorities',[])
                                    if priorities:
                                        st.markdown('**اولویت بررسی براساس اثر مالی**')
                                        for priority in priorities:
                                            with st.expander(f"اولویت {priority['priority']}: {priority['title']}",expanded=priority['priority']==1):
                                                st.write(priority['recommended_check'])
                                                st.caption(priority['caution'])
                                    st.caption(f"سهم عوامل تغییر سود · {'همهٔ دسته‌ها' if category is None else 'دستهٔ '+str(category)} · {filters['before_month']} ← {filters['after_month']}")
                                    factor_table=pd.DataFrame([
                                        {'عامل':f['label_fa'],'اثر بر تغییر سود':f['profit_effect']}
                                        for f in factors
                                    ])
                                    render(factor_table,360)
                                    st.caption(f"جمع اثر عوامل: {sum(f['profit_effect'] for f in factors):,} واحد؛ اثر مثبت یعنی افزایش سود و اثر منفی یعنی کاهش سود.")
                                with st.expander('شواهد محاسباتی این پاسخ'):
                                    for ev in message['report']['evidence']:
                                        st.caption(ev['tool']+' · '+ev['run_id'])
                                        st.json(ev,expanded=False)
    if st.session_state.pop('financial_focus_response',False):
        from chat_scroll import focus_response
        focus_response()
    reports=[m['report'] for _,m in groups[0] if m.get('report')] if groups else []
    if reports:
        st.download_button('دانلود پاسخ آخر و شواهد',json.dumps(reports[-1],ensure_ascii=False,indent=2),
                           file_name='financial_agent_report.json',mime='application/json',key='agent_report')
        st.caption('برداشت سؤال و نتیجه را با شواهد کنترل کنید. هیچ اقدام مالی یا تغییر داده انجام نمی‌شود.')
