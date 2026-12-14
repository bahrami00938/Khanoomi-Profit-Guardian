"""Bind every response to its own request; preserve chronological storage."""
import uuid

def begin_request(messages, question):
    question=question.strip()
    if not question:
        raise ValueError('سؤال خالی است.')
    request={'id':uuid.uuid4().hex,'question':question}
    messages.append({'id':uuid.uuid4().hex,'request_id':request['id'],
                     'role':'user','content':question})
    return request

def finish_request(messages, request, report):
    if report.get('question',request['question']).strip()!=request['question']:
        raise ValueError('پاسخ به سؤال جاری مربوط نیست؛ پاسخ قبلی جایگزین نمی‌شود.')
    if any(m.get('request_id')==request['id'] and m.get('role')=='assistant' for m in messages):
        raise ValueError('این درخواست قبلاً پاسخ داده شده است.')
    report={**report,'question':request['question'],'request_id':request['id']}
    messages.append({'id':uuid.uuid4().hex,'request_id':request['id'],
        'role':'assistant','content':report['answer'],'report':report,'status':report.get('status','answered')})

def fail_request(messages, request, error):
    messages.append({'id':uuid.uuid4().hex,'request_id':request['id'],
        'role':'assistant','status':'error','content':'برای این سؤال، پاسخ نهایی دریافت نشد. '+str(error)})

def conversation_groups(messages):
    """Return original indexes for delete/undo; newest question is displayed first."""
    groups=[]
    for index,message in enumerate(messages):
        if message.get('role')=='user' or not groups:
            groups.append([])
        groups[-1].append((index,message))
    return list(reversed(groups))
