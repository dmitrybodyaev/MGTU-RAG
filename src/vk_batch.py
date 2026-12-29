"""Sequential, bounded test batches; one completed answer delivered at a time."""
import re
import time
import json
import vk_bot as b

MAX_QUESTIONS=100
MAX_BATCH_CHARS=MAX_QUESTIONS*(b.MAX_TEXT+2)

def split_questions(text):
    text=text.strip()
    if not text:return []
    if '?' not in text:return [text]
    parts=text.split('?')
    questions=[]
    for i,part in enumerate(parts):
        part=part.strip()
        if not part:continue
        part=re.sub(r'^\s*\d+[.)]\s+', '', part).strip()
        if part:questions.append(part+('?' if i<len(parts)-1 else ''))
    return questions

class BatchBot(b.Bot):
    def __init__(self,transport,rag):
        super().__init__(transport,rag)
        self.collecting={}

    def _seen(self,key):
        if key in self.seen:return True
        self.seen[key]=True
        while len(self.seen)>4096:self.seen.popitem(last=False)
        return False

    def on_event(self,event):
        x=b.unpack(event)
        if x is None:return
        peer,text,key=x
        if peer not in self.allowed or text.startswith('/start'):
            return super().on_event(event)
        if self._seen(key):return
        if text=='/help':
            self.send(peer,'Один вопрос или список до 100 вопросов через ?. Для длинного списка: /batch 100, затем весь список; бот соберёт части. /cancel — отменить ещё не отправленный пакет.',key,'help');return
        if text=='/cancel':
            removed=self.collecting.pop(peer,None)
            self.send(peer,'Сбор пакета отменён.' if removed else 'Нет пакета на стадии сбора. Уже запущенная обработка продолжается.',key,'cancel');return
        if peer in self.pending:
            self.send(peer,'Предыдущий пакет ещё обрабатывается. Дождитесь его окончания.',key,'busy');return
        if text.startswith('/batch'):
            match=re.fullmatch(r'/batch\s+(\d{1,3})(?:\s+([\s\S]*))?',text)
            if not match or not 1<=int(match[1])<=MAX_QUESTIONS:
                self.send(peer,'Формат: /batch 100, затем вопросы, каждый заканчивается знаком ? (максимум 100).',key,'bad-batch');return
            self.collecting[peer]={'expected':int(match[1]),'text':match[2] or '', 'key':key}
            self._collect(peer,key,initial=True)
            return
        if peer in self.collecting:
            state=self.collecting[peer]
            state['text']+='\n'+text
            self._collect(peer,key)
            return
        self._enqueue(peer,split_questions(text),key)

    def _collect(self,peer,key,initial=False):
        state=self.collecting[peer]
        text=state['text']
        questions=split_questions(text)
        # A partial trailing question is not counted until its delimiter arrives.
        complete=split_questions(text[:text.rfind('?')+1]) if '?' in text else []
        n=state['expected']
        if len(text)>MAX_BATCH_CHARS or len(complete)>n or (len(complete)==n and len(questions)>n):
            self.collecting.pop(peer,None)
            self.send(peer,'Пакет отклонён: вопросов больше выбранного количества или превышен лимит текста. Начните заново с /batch N.',key,'bad-batch');return
        if len(complete)==n and not text[text.rfind('?')+1:].strip():
            self.collecting.pop(peer,None)
            self._enqueue(peer,complete,state['key'])
        elif initial:
            self.send(peer,f'Собираю пакет из {n} вопросов. Получено {len(complete)}/{n}; отправьте оставшийся текст через ?.',key,'collect')

    def _enqueue(self,peer,questions,key):
        if not questions or len(questions)>MAX_QUESTIONS or any(len(q)>b.MAX_TEXT for q in questions):
            self.send(peer,'Допустимо от 1 до 100 вопросов, каждый до 1600 символов. Разделяйте вопросы знаком ?.',key,'length');return
        with self.lock:
            if peer in self.pending or self.q.full():
                accepted=False
            else:
                self.pending.add(peer)
                accepted=True
        if not accepted:
            self.send(peer,'Очередь занята. Попробуйте позже.',key,'full');return
        try:
            # Confirm receipt before the worker can begin processing.
            self.vk.send(peer,f'Принял вопросов: {len(questions)}. Отправлю итог каждого по порядку, включая результат расширенного поиска при необходимости.',key,'batch-ack',self.sid)
            self.q.put_nowait((peer,questions,key))
        except Exception as exc:
            with self.lock:self.pending.discard(peer)
            print('Batch enqueue failed:',type(exc).__name__,getattr(exc,'code',''),flush=True)

    def deliver(self,peer,text,key,role):
        # Reuse the same event/role ids so retries do not duplicate replies.
        for attempt in range(3):
            try:
                self.vk.send(peer,text,key,role,self.sid)
                return True
            except Exception as exc:
                print('Batch delivery failure:',type(exc).__name__,getattr(exc,'code',''),flush=True)
                if attempt<2:time.sleep(2**attempt)
        return False

    def process_batch(self,peer,questions,key):
        total=len(questions)
        completed=0
        for i,question in enumerate(questions,1):
            t=time.perf_counter()
            try:
                # Rag.answer includes the base route, fallback and final validation.
                reply,row=self.rag.answer(question)
            except Exception as exc:
                print('Batch RAG exception:',type(exc).__name__,flush=True)
                self.deliver(peer,f'Вопрос {i}/{total}: техническая ошибка. Пакет остановлен; обработано {completed}. Следующие вопросы не запускались.',key,f'answer-{i}')
                return
            if row.get('status')=='technical_error':
                self.deliver(peer,f'Вопрос {i}/{total}: техническая ошибка. Пакет остановлен; обработано {completed}.',key,f'answer-{i}')
                return
            prefix=f'Вопрос {i}/{total}\n\n' if total>1 else ''
            if not self.deliver(peer,prefix+reply,key,f'answer-{i}'):
                print('Batch stopped: final delivery failed at',i,'of',total,flush=True)
                return
            completed=i
            row.update(batch_number=i,batch_total=total,wall_seconds=round(time.perf_counter()-t,3))
            try:
                with self.log.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
            except OSError as exc:print('VK statistics write failed:',type(exc).__name__,flush=True)
            print('Request finished:',i,'/',total,row.get('status'),row.get('route',''),row['wall_seconds'],'s',flush=True)
        if total>1:self.deliver(peer,f'Пакет завершён: {completed}/{total}.',key,'batch-done')

    def worker(self):
        while True:
            peer,questions,key=self.q.get()
            try:self.process_batch(peer,questions,key)
            finally:
                with self.lock:self.pending.discard(peer)
                self.q.task_done()

def selftest():
    from types import SimpleNamespace
    from tempfile import TemporaryDirectory
    from pathlib import Path
    q=split_questions('1. Первый?\n2. Второй?? Третий?')
    assert q==['Первый?','Второй?','Третий?']
    assert len(split_questions(''.join(f'{i} вопрос?' for i in range(100))))==100
    events=[]
    class Transport:
        def send(self,*args):events.append(('send',args[1],args[3]))
    def answer(question):
        events.append(('infer',question))
        # A final refusal is a completed pipeline result and must not stop the batch.
        return 'final '+question,{'status':'insufficient' if question=='Второй?' else 'answer'}
    bot=BatchBot(Transport(),SimpleNamespace(answer=answer));bot.allowed.add(1)
    event=lambda i,t:{'type':'message_new','group_id':b.GROUP_ID,'object':{'message':{'from_id':1,'peer_id':1,'id':i,'text':t}}}
    with TemporaryDirectory() as d:
        bot.log=Path(d)/'fixture.jsonl'
        bot.on_event(event(1,'/batch 3 Первый? Вто'))
        assert bot.q.empty()
        bot.on_event(event(2,'рой? Третий?'))
        peer,questions,key=bot.q.get_nowait();assert len(questions)==3
        # Single-message path, real question order, and a refusal between successes.
        bot.pending.clear();events.clear()
        bot.on_event(event(3,'Первый? Второй? Третий?'))
        peer,questions,key=bot.q.get_nowait()
        bot.process_batch(peer,questions,key)
        seq=[(e[0], e[2] if e[0]=='send' else e[1]) for e in events]
        assert seq==[('send','batch-ack'),('infer','Первый?'),('send','answer-1'),('infer','Второй?'),('send','answer-2'),('infer','Третий?'),('send','answer-3'),('send','batch-done')],seq
        assert len(bot.log.read_text(encoding='utf-8').splitlines())==3
    print('VK_BATCH_SELFTEST_OK: 100 questions, multipart collection, strict infer/deliver ordering, final refusal, numbered results',flush=True)
