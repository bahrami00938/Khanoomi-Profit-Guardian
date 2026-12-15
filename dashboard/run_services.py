"""One launcher; only processes started by this runner are stopped."""
from pathlib import Path
import os,subprocess,sys,time,urllib.request,json
ROOT=Path(__file__).resolve().parent

def health(url):
    try:
        with urllib.request.urlopen(url,timeout=2) as r:return r.read().decode('utf-8')
    except Exception:return None

def main():
    bind_host=os.getenv('FINANCE_BIND_HOST','127.0.0.1')
    runtime=ROOT/'.runtime';runtime.mkdir(exist_ok=True)
    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','FINANCE_API_URL':'http://127.0.0.1:8000'}
    children=[];logs=[]
    def start(args,name):
        log=(runtime/(name+'.log')).open('a',encoding='utf-8');logs.append(log)
        child=subprocess.Popen([sys.executable,*args],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        children.append(child);return child
    try:
        alive=health('http://127.0.0.1:8000/health')
        if alive:
            if json.loads(alive).get('service')!='revenue-guardians-api':raise RuntimeError('Port 8000 belongs to another application.')
        else:
            server=start(['-m','uvicorn','api_server:app','--host',bind_host,'--port','8000','--no-access-log'],'api')
            for _ in range(60):
                if server.poll() is not None:raise RuntimeError('API did not start. See .runtime/api.log')
                if health('http://127.0.0.1:8000/health'):break
                time.sleep(.5)
            else:raise RuntimeError('API startup timed out. See .runtime/api.log')
        print('API: http://127.0.0.1:8000/docs',flush=True)
        if health('http://127.0.0.1:8501/_stcore/health'):
            print('Existing dashboard detected; refresh its page.',flush=True)
        else:
            start(['-m','streamlit','run',str(ROOT/'app.py'),'--server.address',bind_host,'--server.port','8501','--browser.gatherUsageStats','false','--server.headless','true'],'dashboard')
        print('Dashboard: http://127.0.0.1:8501/\nKeep this window open. Ctrl+C stops owned services.',flush=True)
        while True:
            for child in children:
                if child.poll() is not None:raise RuntimeError('A service stopped. See .runtime logs.')
            time.sleep(1)
    except KeyboardInterrupt:pass
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=8)
                except subprocess.TimeoutExpired:child.kill();child.wait()
        for log in logs:log.close()

if __name__=='__main__':main()
