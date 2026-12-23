from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, secrets, time, threading
ROOT=Path(__file__).resolve().parent
rooms={}
lock=threading.Lock()
TTL=30
def clean():
    now=time.time()
    for code,r in list(rooms.items()):
        if now-r['host_seen']>TTL or (r['guest'] and now-r['guest_seen']>TTL):
            del rooms[code]
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,status,data,typ='application/json'):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if self.path.split('?')[0] in ('/','/index.html'):
            self.send(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        else: self.send(404,{'error':'Não encontrado'})
    def do_POST(self):
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<=size<=1500000: raise ValueError()
            d=json.loads(self.rfile.read(size) or b'{}')
            action=self.path.removeprefix('/api/')
            with lock:
                clean(); now=time.time()
                if action=='create':
                    if len(rooms)>=100: return self.send(503,{'error':'Servidor cheio'})
                    while True:
                        code=str(100000+secrets.randbelow(900000))
                        if code not in rooms: break
                    token=secrets.token_urlsafe(24)
                    rooms[code]={'host':token,'guest':None,'host_seen':now,'guest_seen':now,'started':False,'state':None,'input':{},'commands':[]}
                    return self.send(200,{'code':code,'token':token})
                code=str(d.get('code','')); r=rooms.get(code)
                if not r: return self.send(404,{'error':'Sala não encontrada'})
                if action=='join':
                    if r['guest'] or r['started']: return self.send(409,{'error':'Sala cheia'})
                    token=secrets.token_urlsafe(24); r['guest']=token; r['guest_seen']=now
                    return self.send(200,{'code':code,'token':token})
                token=d.get('token')
                if token==r['host']: role='host'
                elif r['guest'] and token==r['guest']: role='guest'
                else: return self.send(403,{'error':'Acesso negado'})
                r[role+'_seen']=now
                if action=='leave':
                    del rooms[code]; return self.send(200,{'ok':True})
                if action=='start':
                    if role!='host' or not r['guest'] or r['started']: return self.send(409,{'error':'Não é possível iniciar'})
                    r['started']=True; return self.send(200,{'ok':True})
                if action=='poll':
                    if role=='host':
                        if r['started'] and isinstance(d.get('state'),dict): r['state']=d['state']
                        commands=r['commands']; r['commands']=[]
                        return self.send(200,{'connected':bool(r['guest']),'input':r['input'],'commands':commands})
                    inp=d.get('input',{})
                    if isinstance(inp,dict):
                        r['input']={k:inp.get(k,0) for k in ('x','y','aim','fire')}
                        cmds=inp.get('commands',[])
                        if isinstance(cmds,list): r['commands']=(r['commands']+cmds)[-100:]
                    return self.send(200,{'started':r['started'],'state':r['state']})
                return self.send(404,{'error':'Ação inválida'})
        except (ValueError,TypeError,KeyError):
            return self.send(400,{'error':'Dados inválidos'})
if __name__=='__main__':
    import os
    port=int(os.environ.get('PORT','8000'))
    print('Zombie Survival online: http://localhost:'+str(port),flush=True)
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
