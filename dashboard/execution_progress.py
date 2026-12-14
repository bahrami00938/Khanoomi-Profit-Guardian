"""Request-local execution events, never model reasoning or user payloads."""
from contextvars import ContextVar
from contextlib import contextmanager

_sink = ContextVar('execution_progress_sink', default=None)
LABELS = {
    'understanding': 'در حال بررسی سؤال و زمینهٔ گفتگو…',
    'model_requested': 'در انتظار پاسخ مدل برای تنظیم برنامهٔ تحلیل…',
    'tool_started': 'در حال اجرای ابزار مالی پایتون…',
    'preparing_answer': 'در حال کنترل نتیجه و آماده‌سازی پاسخ…',
}

@contextmanager
def progress_scope(sink):
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)

def emit(stage, tool=None):
    sink = _sink.get()
    if sink is None or stage not in LABELS:
        return
    event = {'stage': stage, 'label': LABELS[stage]}
    if isinstance(tool, str) and tool.isascii() and tool.replace('_', '').isalnum() and len(tool) <= 80:
        event['tool'] = tool
    try:
        sink(event)
    except Exception:
        pass  # Presentation telemetry cannot change a financial result.
