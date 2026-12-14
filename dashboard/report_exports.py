"""Local report export. No financial input mutation, no external service."""
import base64
from html import escape
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

def report_html(payload):
    font=Path(__file__).parent/'assets/Vazirmatn.woff2'
    face=''
    if font.exists():face='@font-face{font-family:Vazirmatn;src:url(data:font/woff2;base64,'+base64.b64encode(font.read_bytes()).decode()+')}'
    body='<h1>گزارش فروش و سودآوری</h1><p>واحد مبلغ‌ها: واحد | سود مشارکتی | محاسبه با پایتون</p>'
    for section in payload['sections']:
        body+='<section><h2>'+escape(section['title'])+'</h2>'
        if section.get('note'):body+='<p>'+escape(section['note'])+'</p>'
        if section.get('columns'):
            body+='<table><thead><tr>'+''.join('<th>'+escape(str(x))+'</th>' for x in section['columns'])+'</tr></thead><tbody>'
            for row in section['rows']:
                body+='<tr>'+''.join('<td>'+('<bdi dir="ltr">' if isinstance(x,(int,float)) else '')+escape(f'{x:,.2f}' if isinstance(x,float) else f'{x:,}' if isinstance(x,int) else str(x) if x is not None else '—')+('</bdi>' if isinstance(x,(int,float)) else '')+'</td>' for x in row)+'</tr>'
            body+='</tbody></table>'
        body+='</section>'
    return '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><style>'+face+'''body{font:12px Vazirmatn,sans-serif;color:#293d5e;line-height:1.9;margin:0}h1{background:#36537c;color:white;padding:22px;border-radius:12px;font-size:23px}h2{color:#5467a5;font-size:16px;margin:22px 0 10px}p{white-space:pre-wrap;color:#6f7d93}table{width:100%;border-collapse:collapse;font-size:10px;table-layout:fixed}th{background:#e7eef9;color:#294c7c}td,th{padding:8px;border:1px solid #dde5f0;text-align:right;overflow-wrap:anywhere}tr:nth-child(even){background:#f6f8fc}thead{display:table-header-group}tr{break-inside:avoid}section{margin-bottom:18px}@page{size:A4 landscape;margin:14mm}h2{break-after:avoid}</style><body>'''+body+'</body></html>'

def make_export(payload,kind):
    if kind not in ['xlsx','pdf']:raise ValueError('نوع خروجی نامعتبر است.')
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    node=os.getenv('DASHBOARD_NODE') or str(runtime/'bin/node.exe')
    if not Path(node).is_file():node=shutil.which('node')
    modules=os.getenv('DASHBOARD_NODE_MODULES') or str(runtime/'node_modules')
    if not node:raise RuntimeError('Node.js برای ساخت گزارش در دسترس نیست.')
    with tempfile.TemporaryDirectory(prefix='profit-report-') as directory:
        root=Path(directory);source=root/'report.json';target=root/('report.'+kind)
        source.write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        if kind=='pdf':(root/'report.html').write_text(report_html(payload),encoding='utf-8')
        env={**os.environ,'DASHBOARD_NODE_MODULES':modules}
        result=subprocess.run([node,str(Path(__file__).parent/'export_runner.mjs'),str(source),str(target),kind],env=env,capture_output=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode or not target.exists():raise RuntimeError('ساخت گزارش کامل نشد؛ وابستگی‌های خروجی یا مرورگر محلی را بررسی کنید.')
        data=target.read_bytes()
        if kind=='xlsx':
            # Excel RTL sheet view is not exposed by the bundled authoring API.
            from io import BytesIO
            from zipfile import ZipFile,ZIP_DEFLATED
            import xml.etree.ElementTree as ET
            source=ZipFile(BytesIO(data));output=BytesIO()
            with ZipFile(output,'w',ZIP_DEFLATED) as dest:
                for name in source.namelist():
                    raw=source.read(name)
                    if name.startswith('xl/worksheets/sheet') and name.endswith('.xml'):
                        root=ET.fromstring(raw)
                        for view in root.findall('.//{*}sheetView'):view.set('rightToLeft','1')
                        raw=ET.tostring(root,encoding='utf-8',xml_declaration=True)
                    dest.writestr(name,raw)
            source.close();data=output.getvalue()
        return data
