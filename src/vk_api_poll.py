"""Pilot transport using VK's regular messages API, not the Long Poll host.

Reads at most the latest message per recent conversation; new messages only.
No stored history, no group chats, no automatic responses to unpaired users.
"""
import argparse
import threading
import queue
import time
import vk_bot as b

b.METHODS.add("messages.getConversations")

class VKMessagesAPI(b.VKTransport):
    def events(self, since):
        r=self.call("messages.getConversations",group_id=b.GROUP_ID,count=40,filter="all",extended=0)
        if not isinstance(r,dict) or not isinstance(r.get("items"),list):
            raise RuntimeError("Unexpected conversation response")
        return recent_events(r["items"],since)

def recent_events(items,since):
    events=[]
    for item in items:
        if not isinstance(item,dict):continue
        m=item.get("last_message")
        if not isinstance(m,dict) or not isinstance(m.get("date"),int) or m["date"]<since:continue
        if not isinstance(m.get("id"),int) or m["id"]<=0:continue
        event={"type":"message_new","group_id":b.GROUP_ID,"object":{"message":m}}
        if b.unpack(event) is not None:events.append(event)
    return sorted(events,key=lambda e:e["object"]["message"]["date"])

def start_worker(bot, factory):
    """Initialize SQLite and use it in the same worker thread."""
    ready=queue.Queue(1)
    def initialize_and_work():
        try:
            bot.rag=factory()
        except Exception as exc:
            ready.put(exc)
            return
        ready.put(None)
        bot.worker()
    threading.Thread(target=initialize_and_work,daemon=True,name="rag-worker").start()
    error=ready.get()
    if error is not None:raise error

def run(vk):
    bot=b.Bot(vk,None)
    start_worker(bot,b.Rag)
    since=int(time.time())
    # Mark previous messages without displaying, logging or processing them.
    for event in vk.events(since):
        x=b.unpack(event)
        if x:bot.seen[x[2]]=True
    print("VK BOT READY (standard messages API), community",b.GROUP_ID,flush=True)
    print("Send /start (no code required)",flush=True)
    print("Pilot: up to 5 testers; polling every 4 seconds.",flush=True)
    delay=4
    while True:
        try:
            for event in vk.events(since):bot.on_event(event)
            delay=4
        except (OSError,b.VKError,RuntimeError,ValueError,KeyError) as exc:
            print("VK messages API unavailable:",type(exc).__name__,getattr(exc,"code",""),flush=True)
            delay=min(30,delay*2)
        time.sleep(delay)

def selftest():
    item=lambda peer,sender,date,mid,out=0:{"last_message":{"peer_id":peer,"from_id":sender,"date":date,"id":mid,"text":"fixture","out":out}}
    r=recent_events([item(16,16,101,2),item(16,16,99,1),item(17,-b.GROUP_ID,101,3,1),item(2000000001,18,101,4)],100)
    assert len(r)==1 and b.unpack(r[0])==(16,"fixture","16:2")
    import sqlite3
    from types import SimpleNamespace
    done=queue.Queue(1)
    fixture=SimpleNamespace(rag=None)
    def work():
        try:done.put(fixture.rag.execute("select 42").fetchone()[0])
        except Exception as e:done.put(e)
    fixture.worker=work
    start_worker(fixture,lambda:sqlite3.connect(":memory:"))
    assert done.get(timeout=5)==42
    b.selftest()
    print("VK_MESSAGES_API_SELFTEST_OK",flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest();return
    vk=VKMessagesAPI(b.vk_secrets.load())
    vk.events(int(time.time()))
    print("VK standard messages API verified.",flush=True)
    if a.check:return
    print("Loading local V12 index and Qwen...",flush=True)
    run(vk)

if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:print("VK bot stopped.",flush=True)
    except Exception as exc:
        print("VK bot startup failed:",type(exc).__name__,getattr(exc,"code",""),flush=True)
        raise SystemExit(2)
