"""Charts built only from local, traceable financial tool results."""
import pandas as pd
import plotly.graph_objects as go

LABELS = {'volume_common':'تعداد فروش کالاهای مشترک','mix_common':'ترکیب فروش',
          'unit_cost_common':'بهای واحد ثبت‌شده','entered_products':'کالاهای واردشده',
          'exited_products':'کالاهای خارج‌شده'}

def build_charts(ev, question=""):
    r, tool = ev.get('result', {}), ev.get('tool')
    charts = []
    def add(fig, title, caption, percent=False):
        fig.update_layout(title=title, font=dict(family='Vazirmatn', size=13),
            paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            height=360, margin=dict(l=35,r=20,t=65,b=45),
            legend=dict(orientation='h',y=1.15), hovermode='closest')
        fig.update_yaxes(title_text='درصد' if percent else 'میلیون واحد', gridcolor='#E8EAF2', zerolinecolor='#A1A8BD')
        charts.append((fig, caption))
    if tool=='loss_concentration':
        v=r.get('derived',{})
        if v.get('total_loss',0)>0:
            fig=go.Figure(go.Bar(x=['گروه زیان‌ده‌ترین سفارش‌ها','سایر سفارش‌های زیان‌ده'],y=[v['selected_loss']/1e6,(v['total_loss']-v['selected_loss'])/1e6],marker_color=['#DF6E93','#6274E8']))
            add(fig,'تمرکز مبلغ زیان سفارش‌ها','مبنای سهم، مجموع مبلغ زیان سفارش‌های زیان‌ده است؛ سود سفارش‌های مثبت کسر نشده است.')
        return charts
    if tool=='discount_summary' and r.get('summary_kind')=='discount_association':
        rows=r.get('facts',[])
        if rows:
            fig=go.Figure()
            for field,color in [('نرخ وزنی تخفیف درصد','#6274E8'),('حاشیه سود درصد','#16A896')]:
                fig.add_trace(go.Scatter(x=[x['ماه شمسی'] for x in rows],y=[x[field] for x in rows],mode='lines+markers',name=field,line=dict(color=color)))
            add(fig,'روند ماهانهٔ تخفیف و حاشیهٔ سود','ماه‌های کامل شمسی؛ همراهی آماری، نه اثبات اثر علّی تخفیف.',True)
        return charts
    if tool=='query_financial_data':
        rows=r.get('rows',[])
        if rows and r['dimension']!='store':
            from financial_assistant import group_label,LABELS as METRIC_LABELS
            metric=r['metric'];count=metric in ('quantity','net_quantity','returned_quantity','order_count','customer_count','risky_line_count','discounted_lines');percent=metric in ('margin_percent','weighted_discount_percent','refund_quantity_percent')
            labels=[group_label(row,r['dimension']) for row in rows]
            fig=go.Figure(go.Bar(x=labels,y=[row[metric] if count or percent else row[metric]/1e6 for row in rows],marker_color='#6274E8'))
            fig.update_xaxes(type='category',categoryorder='array',categoryarray=labels)
            add(fig,METRIC_LABELS[metric],'همان ردیف‌ها و همان ترتیب پاسخ؛ محاسبه روی تمام داده‌های دامنه، نه نمونه‌گیری.',percent)
            if count:fig.update_yaxes(title_text=METRIC_LABELS[metric])
            if ev.get('filters',{}).get('discount_analysis'):
                fig=go.Figure()
                for field,label,color in [('net_revenue','فروش خالص','#6274E8'),('profit','سود مشارکتی','#16A896')]:
                    fig.add_bar(x=labels,y=[row[field]/1e6 for row in rows],name=label,marker_color=color)
                fig.update_xaxes(type='category',categoryorder='array',categoryarray=labels)
                fig.update_layout(barmode='group')
                add(fig,'فروش و سود در همین دامنهٔ تخفیف','تفاوت گروه‌ها توصیفی است؛ اثر علّی تخفیف را اثبات نمی‌کند.')
        return charts
    if tool=='rank_products':
        rows=r.get('rows',[])
        if rows:
            metric=r['metric'];count=metric in ('quantity','net_quantity')
            fig=go.Figure(go.Bar(x=[str(x['product_id']) for x in rows],y=[x[metric] if count else x[metric]/1e6 for x in rows],marker_color='#6274E8'))
            fig.update_xaxes(type='category',title_text='کد واقعی کالا')
            add(fig,'رتبه‌بندی کالاها','محاسبه روی کل ردیف‌های فروش در دامنهٔ انتخاب‌شده؛ کد کالا، نه ماه.')
            if count:fig.update_yaxes(title_text='تعداد کالا')
        return charts
    if tool == 'analyze_category_trend':
        from monthly_intent import monthly_intent, ranked_months, month_name
        if monthly_intent(question)=='negative_profit':
            from monthly_intent import negative_profit_months
            selected,*_=negative_profit_months(r,question)
            if selected:
                fig=go.Figure(go.Bar(x=[month_name(x['month']) for x in selected],y=[x['profit']/1e6 for x in selected],marker_color='#DF6E93'))
                fig.update_xaxes(type='category')
                add(fig,'ماه‌های منطبق با سود مشارکتی منفی','فقط ماه‌های دارای سود کمتر از صفر که شرایط سؤال را دارند؛ مبلغ‌ها میلیون واحد هستند.')
            return charts
        if monthly_intent(question)=='sales_ranking':
            selected,field,low=ranked_months(r,question)
            if selected:
                fig=go.Figure(go.Bar(x=[month_name(x['month']) for x in selected],y=[x[field]/1e6 for x in selected],marker_color='#6274E8'))
                fig.update_xaxes(type='category',categoryorder='array',categoryarray=[month_name(x['month']) for x in selected])
                add(fig,'رتبه‌بندی فروش ماهانه','فروش خالص پس از بازپرداخت؛ فقط ماه‌های کامل و به ترتیب رتبه.' if field=='net_revenue' else 'فروش قبل از بازپرداخت؛ فقط ماه‌های کامل و به ترتیب رتبه.')
            return charts
        rows = r.get('monthly', [])
        if rows:
            frame = pd.DataFrame(rows).set_index('month')
            months = pd.period_range(frame.index.min(), frame.index.max(), freq='M').astype(str)
            frame = frame.reindex(months)
            complete = frame['complete_calendar_month'].eq(True)
            fig = go.Figure()
            for field, label, color in [('net_revenue','فروش خالص','#6274E8'),('profit','سود مشارکتی','#16A896')]:
                fig.add_scatter(x=months,y=(frame[field].where(complete)/1e6).tolist(), name=label,
                    mode='lines+markers',connectgaps=False,line=dict(color=color,width=3))
            add(fig,'روند فروش و سود','ماه‌ها میلادی هستند؛ ماه‌های ناقص و ماه‌های فاقد داده در خطوط متصل نمی‌شوند.')
            fig = go.Figure(go.Scatter(x=months,y=frame['margin_percent'].where(complete).tolist(),
                mode='lines+markers',connectgaps=False,line=dict(color='#9860CE',width=3),name='حاشیه سود'))
            fig.add_hline(y=15,line_dash='dash',line_color='#F49A45',annotation_text='هدف ۱۵٪')
            add(fig,'روند حاشیهٔ سود','فقط ماه‌های کامل؛ حاشیه = سود مشارکتی ÷ فروش خالص × ۱۰۰.',True)
    elif tool in ('explain_profit_change','explain_cogs_change','explain_product_change'):
        cost = tool == 'explain_cogs_change'
        factors = r.get('factors',[]) if cost else r.get('analysis',{}).get('grouped_effects',r.get('factors',[]))
        if factors:
            values=[f['effect'] if cost else f['profit_effect'] for f in factors]
            labels=[LABELS.get(f.get('factor'),f.get('factor','')) if cost else f['label_fa'] for f in factors]
            fig=go.Figure(go.Waterfall(x=labels+['جمع تغییر'],y=[v/1e6 for v in values]+[0],
                measure=['relative']*len(values)+['total'],
                increasing=dict(marker_color='#E46B85' if cost else '#16A896'),
                decreasing=dict(marker_color='#16A896' if cost else '#E46B85'),
                totals=dict(marker_color='#7164CC')))
            add(fig,'عوامل تغییر بهای کالا' if cost else 'سهم عوامل در تغییر سود',
                'اثر مثبت یعنی افزایش بهای کالا و فشار بر سود؛ این تجزیه به‌تنهایی علت اقتصادی را اثبات نمی‌کند.' if cost else
                'اثر مثبت سود را افزایش می‌دهد؛ اثر منفی سود را کاهش می‌دهد. ستون آخر جمع اثر عوامل است.')
    elif tool in ('compare_periods','compare_date_ranges','compare_windows'):
        if 'before' in r and 'after' in r:
            fig=go.Figure()
            for key,label,color in [('net_revenue','فروش خالص','#6274E8'),('profit','سود مشارکتی','#16A896')]:
                fig.add_bar(x=['دورهٔ قبل','دورهٔ بعد'],y=[r['before'][key]/1e6,r['after'][key]/1e6],name=label,marker_color=color)
            fig.update_layout(barmode='group')
            add(fig,'مقایسهٔ فروش و سود دو دوره','فروش خالص پس از بازپرداخت مرجوعی محاسبه شده است.')
    elif tool == 'simulate_cost_scenario':
        fig=go.Figure(go.Bar(x=['وضعیت پایه','سناریوی فرضی'],
            y=[r['base']['profit']/1e6,r['scenario_profit']/1e6],marker_color=['#6274E8','#16A896']))
        add(fig,'سود پایه و سود سناریوی فرضی','سناریو پیش‌بینی نیست؛ با ثابت فرض کردن تقاضا، قیمت و مرجوعی محاسبه می‌شود.')
    elif tool in ('get_loss_orders','find_suspicious_orders','analyze_discount_risk','inspect_category_sales'):
        rows=r.get('orders',r.get('rows',[]))
        losses=sorted([row for row in rows if row.get('profit',row.get('line_contribution_profit',0))<0],
            key=lambda row:row.get('profit',row.get('line_contribution_profit',0)))[:10]
        if losses:
            labels=[str(row['order_id'])+(' / '+str(row['line_number']) if 'line_number' in row else '') for row in losses]
            fig=go.Figure(go.Bar(x=labels,y=[-row.get('profit',row.get('line_contribution_profit',0))/1e6 for row in losses],marker_color='#DF6E93'))
            fig.update_xaxes(type='category',title_text='شناسهٔ سفارش / ردیف در صورت وجود')
            add(fig,'مبلغ زیان موارد نمایش‌داده‌شده','حداکثر ده مورد از ردیف‌های گزارش ابزار؛ توزیع یا جمع زیان کل فروشگاه نیست. دامنهٔ دسته یا کل سفارش مطابق فیلترهای زیر است.')
    return charts

def render_charts(report, message_id):
    import streamlit as st
    evidence=report.get('evidence',[])
    refs=report.get('evidence_run_ids')
    if refs:
        evidence=[ev for ev in evidence if ev.get('run_id') in refs]
    # A bridge already explains the period comparison; avoid redundant bars.
    has_bridge=any(ev.get('tool')=='explain_profit_change' for ev in evidence)
    seen=set()
    for index,ev in enumerate(evidence):
        if has_bridge and ev.get('tool')=='compare_periods':
            continue
        identity=ev.get('calculation_id',ev.get('run_id',str(index)))
        if identity in seen:
            continue
        seen.add(identity)
        charts=build_charts(ev,report.get("question",""))
        if not charts:
            continue
        st.markdown('**نمای تصویری محاسبات**')
        st.caption(chart_scope_caption(report,ev))
        for number,(figure,caption) in enumerate(charts):
            st.plotly_chart(figure,width='stretch',key=f'answer_chart_{message_id}_{index}_{number}')
            st.caption(caption)


def chart_scope_caption(report,ev):
    """Display scope from executed filters; calendar changes labels only."""
    import re
    filters=ev.get('filters',{})
    request=filters.get('request',filters)
    plan=report.get('request_plan') or {}
    calendar=plan.get('display_calendar','jalali')
    if calendar=='native':calendar=plan.get('comparison_calendar','gregorian')
    scope=[]
    for key,label in (('category_ids','دسته'),('product_ids','کالا'),('province_ids','استان'),('city_ids','شهر'),('customer_ids','مشتری')):
        if request.get(key):scope.append(label+' '+ '، '.join(map(str,request[key])))
    if filters.get('category_id') is not None:scope.append('دستهٔ '+str(filters['category_id']))
    periods=[]
    for key in ('month','before_month','after_month','start_month','end_month','before_start','before_end','after_start','after_end','start_date','end_date'):
        value=filters.get(key) or request.get(key)
        if not value:continue
        value=str(value)
        if calendar=='jalali':
            if re.fullmatch(r'\d{4}-\d{2}',value):
                from monthly_intent import display_month
                value=display_month(value,'gregorian','jalali')
            elif re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
                from calendar_utils import to_jalali
                value=to_jalali(pd.Timestamp(value).date())
        periods.append(value)
    return 'دامنهٔ محاسبه: '+('؛ '.join(scope) or 'همهٔ دسته‌ها')+(' | تاریخ '+('شمسی' if calendar=='jalali' else 'میلادی')+': '+' ← '.join(periods) if periods else ' | بازهٔ ابزار')
