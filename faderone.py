import asyncio, socket, secrets, pathlib, sys, time
from aiohttp import web
from contextlib import suppress
from urllib.parse import urlparse
import json

root = pathlib.Path(__file__).parent
import os, re, subprocess

def saved_key():
    folder=pathlib.Path.home()/'Library'/'Application Support'/'FaderOne'
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    file=folder/('demo.key' if demo else 'control.key')
    if not file.exists() or '--reset-link' in sys.argv:
        temp=folder/secrets.token_hex(12)
        with os.fdopen(os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as stream:
            stream.write(secrets.token_urlsafe(24))
        temp.replace(file)
    value=file.read_text().strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{32}',value):
        raise SystemExit('Enlace dañado. Reinicia con --reset-link.')
    return value

async def icon(req):
    return web.FileResponse(root/'icon.png')

async def manifest(req):
    return web.Response(body=(root/'app.webmanifest').read_bytes(),content_type='application/manifest+json')

demo = '--demo' in sys.argv
clients = set()
held = {}
dirty = True
lcd = [' '] * 112
state = dict(demo=demo, ch=0, levels=[9900,8100,11500,7200,5200,10200,8400,9200] if demo else [None]*8,
             names=['Voz','Piano','Bajo','Guit.','Caja','Bombo','Synth','Coros'] if demo else ['']*8,
             leds=[], pan=[6]*8, rx=False)

state["levels"].append(11000 if demo else None)
demo_tracks = [[state['levels'][i%8],state['names'][i] if i<8 else f'Pista{i+1}',6,[]] for i in range(32)]
state.update(offset=0,view=-1,manual=False)
groups=[demo_tracks,[[7500+i*300,['Reverb','Delay','Voces','Batería','Coros','FX','Música','Cue'][i] if i<8 else f'Bus {i+1}',6,[]] for i in range(16)]]
def change_view(v):
    global demo_tracks
    if state['view']==v: return
    if demo:
        navigate(0)
        demo_tracks=groups[v]
        state.update(ch=0,offset=0)
        state['leds']=[n for n in state['leds'] if n>=24]
        for i,(level,name,pan,buttons) in enumerate(demo_tracks[:8]):
            state['levels'][i],state['names'][i],state['pan'][i]=level,name,pan
            state['leds'].extend(b+i for b in buttons)
    else:
        notes=(64,65,62) if v==0 else (67,66)
        for n in notes: send([144,n,127])
        for n in reversed(notes): send([144,n,0])
    state['view']=v
    state['manual']=True

def navigate(delta):
    ch=state['ch']
    if demo:
        off=state['offset']
        target=max(0,min(len(demo_tracks)-1,off+ch+delta))
        for i in range(8):
            demo_tracks[off+i]=[state['levels'][i],state['names'][i],state['pan'][i],[b for b in (0,8,16) if b+i in state['leds']]]
        off=target//8*8
        state['offset']=off
        state['ch']=target-off
        state['leds']=[n for n in state['leds'] if n>=24]
        for i,(level,name,pan,buttons) in enumerate(demo_tracks[off:off+8]):
            state['levels'][i],state['names'][i],state['pan'][i]=level,name,pan
            state['leds'].extend(b+i for b in buttons)
        return
    if abs(delta)==8:
        press(46 if delta<0 else 47)
    elif 0<=ch+delta<8:
        ch+=delta
    else:
        # Move the MCU window one strip, then select the same edge slot.
        press(48 if delta<0 else 49)
    state['ch']=ch
    press(24+ch)

def send(msg):
    if not demo:
        midiout.send_message(msg)

def light(n,on):
    leds = state['leds']
    if on and n not in leds:
        leds.append(n)
    elif not on and n in leds:
        leds.remove(n)

meter_events={}
last_midi=None
def midi_age():
    return None if last_midi is None else int((time.monotonic()-last_midi)*1000)

def receive(m):
    global dirty,last_midi
    if len(m)==2 and m[0]==0xD0 and 0<=m[1]<128:
        slot,code=divmod(m[1],16)
        evt=meter_events.setdefault(slot,[None,None])
        if code<14:
            evt[0]=max(evt[0] or 0,code)
        else:
            evt[1]=code==14
        last_midi=time.monotonic()
        if not state['rx']:
            state['rx']=True
            dirty=True
        return
    if len(m)<3: return
    a,b,c=m[:3]
    if 224<=a<=232:
        if all(item[1]!=a-224 for item in held.values()):
            state['levels'][a-224]=b+128*c
    elif a in (128,144):
        on=a==144 and c>0
        light(b,on)
        if on and 24<=b<32 and 'track' not in held: state['ch']=b-24
    elif a==176 and 48<=b<56:
        state['pan'][b-48]=c&15
    elif m[:4]==[240,0,0,102] and len(m)>7 and m[5]==18:
        for i,v in enumerate(m[7:-1],m[6]):
            if i<112: lcd[i]=chr(v) if 32<=v<127 else ' '
        state['names']=[''.join(lcd[i:i+7]).strip() for i in range(0,56,7)]
    else: return
    last_midi=time.monotonic()
    state['rx']=True
    dirty=True

def release(which):
    global dirty
    if which in held:
        _,slot,_=held.pop(which)
        send([144,104+slot,0])
        dirty=True

state['monitored']=[]
state['learnMon']='--mon-midi' in sys.argv and not demo
state['version']='1.0.2'
monitor_lock=asyncio.Lock()

async def monitor(v):
    if type(v)!=int or not 0<=v<8: return 'Canal incorrecto'
    if state['view']==1: return 'Elige Pistas'
    if 'track' in held: return 'Suelta el fader'
    if v!=track_slot(): return 'Cambió la pista'
    if demo:
        action(None,'monitor',v)
        return 'Demo'
    if state['learnMon']:
        monport.send_message([191, 110, 127])
        try:
            await asyncio.sleep(.10)
        finally:
            monport.send_message([191, 110, 0])
        return 'CC enviado'
    send([144,70,127])
    try:
        await asyncio.sleep(.07)
        if track_slot()!=v: return 'Cambió la pista'
        send([144,v,127])
        try:
            await asyncio.sleep(.08)
        finally:
            send([144,v,0])
        await asyncio.sleep(.04)
    finally:
        send([144,70,0])
    return 'MIDI enviado'

def track_slot():
    armed=[i for i in state['leds'] if 0<=i<8]
    return armed[0] if len(armed)==1 and not state["manual"] else state['ch']

def action(ws,cmd,v):
    global dirty,rewinder
    if type(v)!=int or not isinstance(cmd,str): return
    ch=state['ch']
    if cmd=='key' and v in (91,92,93,94,95) and rewinder:
        rewinder=None
        if v!=93: press(93)
    if cmd=='monitor':
        if state['view']==1 or v!=track_slot() or 'track' in held or not 0<=v<8:
            return False
        if demo:
            index=state['offset']+v
            active=state['monitored']
            if index in active: active.remove(index)
            else: active.append(index)
            dirty=True
        return demo
    if cmd.startswith(('track:', 'master:')):
        which,op=cmd.split(':',1)
        if which in held and held[which][0]!=ws: return
        if op=='touch' and which not in held:
            slot=8 if which=='master' else track_slot()
            if slot!=v or state['levels'][slot] is None: return
            held[which]=(ws,slot,time.monotonic())
            send([144,104+slot,127])
        elif op=='end': release(which)
        elif which in held and op in ('keep','level'):
            slot=held[which][1]
            held[which]=(ws,slot,time.monotonic())
            if op=='level' and 0<=v<=16383:
                state['levels'][slot]=v
                send([224+slot,v&127,v>>7])
    elif 'track' in held and (cmd in ('step','select') or (cmd=='key' and v in (0,46,47))): return
    elif cmd=='view' and v in (0,1) and 'track' not in held:
        change_view(v)
    elif cmd=='auto' and 'track' not in held:
        change_view(0)
        state['manual']=False
    elif cmd=='page' and v in (-8,8) and 'track' not in held:
        if demo: navigate(v)
        else: press(46 if v<0 else 47)
    elif cmd=="jog"  and v in (-1,1):
        send([176,60,65 if v<0 else 1])
    elif cmd=='pan' and v in (-1,1):
        send([176,16+ch,65 if v<0 else 1])
        if demo: state['pan'][ch]=min(11,max(1,state['pan'][ch]+v))
    elif cmd=='step' and 'track' not in held and v in (-8,-1,1,8):
        navigate(v)
    elif cmd=='select' and 'track' not in held and 0<=v<8:
        state.update(ch=v,manual=True)
        press(24+v)
    elif cmd=='key' and v in (0,8,16,42,46,47,74,75,77,78,80,81,86,89,98,99,91,92,93,94,95):
        if "track" in held and v in (46,47): return
        if demo and v in (46,47): return
        press(v+ch if v in (0,8,16) else v)
    dirty=True

def press(n):
    send([144,n,127])
    send([144,n,0])
    if demo:
        if n in (93,94,95):
            for i in (93,94,95): light(i,i==n or (n==95 and i==94))
        elif n in range(74,79):
            for i in range(74,79): light(i,i==n)
        elif n<24 or n in (86,89): light(n,n not in state['leds'])

state['gestures']='--gestures' in sys.argv
rewinder=None
def rewind(ws,mode):
    global rewinder
    if not state['gestures'] or type(mode)!=int: return
    if mode==0:
        if rewinder and rewinder[0] is ws:
            rewinder=None
            press(93)
    elif mode==4:
        if rewinder and rewinder[0] is ws:
            rewinder=(ws,time.monotonic())
    elif not rewinder and 95 not in state['leds']:
        if mode==3:
            press(91)
            rewinder=(ws,time.monotonic())
        elif mode in (1,2) and not demo:
            gestureport.send_message([191,110+mode,127])
            gestureport.send_message([191,110+mode,0])

async def pump(app):
    global dirty
    while True:
        if not demo:
            for _ in range(512):
                m=midiin.get_message()
                if not m: break
                receive(m[0])
        for which,item in list(held.items()):
            if time.monotonic()-item[2]>2: release(which)
        if rewinder and time.monotonic()-rewinder[1]>1.2:
            rewind(rewinder[0],0)
        if dirty:
            dirty=False
            for ws in tuple(clients):
                with suppress(ConnectionError): await ws.send_json(state)
        if meter_events:
            frame=dict(meter_events)
            meter_events.clear()
            for ws in tuple(clients):
                with suppress(ConnectionError): await ws.send_json({'meters':frame})
        await asyncio.sleep(.016)

async def background(app):
    task=asyncio.create_task(pump(app))
    yield
    if rewinder: rewind(rewinder[0],0)
    task.cancel()
    with suppress(asyncio.CancelledError): await task
    for which in list(held): release(which)

async def trailing(req):
    raise web.HTTPFound(req.path+'/')

async def status(req):
    print('Prueba de red recibida.',flush=True)
    return web.Response(text='FaderOne 1.0.2 · Conexión correcta. Abre el QR de Terminal para controlar Logic.',headers={'Cache-Control':'no-store'})

async def home(req):
    print('Panel solicitado.',flush=True)
    return web.FileResponse(root/'panel.html',headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})

async def connect(req):
    if urlparse(req.headers.get('Origin','')).netloc!=req.host: raise web.HTTPForbidden()
    ws=web.WebSocketResponse(heartbeat=10,max_msg_size=256)
    await ws.prepare(req)
    print('Panel conectado.',flush=True)
    clients.add(ws)
    try:
        await ws.send_json(state)
        async for msg in ws:
            if msg.type==web.WSMsgType.TEXT:
                try: cmd,v=json.loads(msg.data)
                except (ValueError,TypeError): continue
                if cmd=='pulse':
                    await ws.send_json({'pong':True,'age':midi_age()})
                    continue
                async with monitor_lock:
                    if cmd=='rewind':
                        rewind(ws,v)
                    elif cmd=='monitor':
                        try:
                            result=await monitor(v)
                        except Exception as exc:
                            print('MON error:',exc,flush=True)
                            result='Error MIDI'
                        print('MON',v,result,flush=True)
                        await ws.send_json({'monitorAck':True,'detail':result})
                    else:
                        action(ws,cmd,v)
    finally:
        clients.discard(ws)
        rewind(ws,0)
        for which,item in list(held.items()):
            if item[0]==ws: release(which)
    return ws

if __name__=='__main__':
    if not demo:
        import rtmidi
        midiin=rtmidi.MidiIn()
        midiin.ignore_types(sysex=False)
        midiin.open_virtual_port('FaderOne desde Logic')
        midiout=rtmidi.MidiOut()
        midiout.open_virtual_port('FaderOne hacia Logic')
        if state['gestures']:
            gestureport=rtmidi.MidiOut()
            gestureport.open_virtual_port('FaderOne Gestos')
            print('Gestos activos · CC 111 y 112 en canal 16')
        if state['learnMon']:
            monport=rtmidi.MidiOut()
            monport.open_virtual_port('FaderOne MON')
            print('MON MIDI · Asigna CC 110, canal 16, a monitorización de entrada en Logic.')
    key=saved_key()
    app=web.Application()
    app.router.add_get('/'+key+'/icon.png',icon)
    app.router.add_get('/'+key+'/app.webmanifest',manifest)
    app.cleanup_ctx.append(background)
    app.router.add_get('/',status)
    app.router.add_get('/'+key+'/',home)
    app.router.add_get('/'+key,trailing)
    app.router.add_get('/'+key+'/ws',connect)
    ip='127.0.0.1'
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1',80))
            ip=sock.getsockname()[0]
    except OSError: pass
    if sys.platform=="darwin":
        choices=[]
        with suppress(OSError,subprocess.SubprocessError):
            for iface in subprocess.check_output(['/sbin/ifconfig','-l'],text=True,timeout=4).split():
                if not re.fullmatch(r'en[0-9]+',iface): continue
                addr=subprocess.run(['/usr/sbin/ipconfig','getifaddr',iface],text=True,capture_output=True,timeout=3).stdout.strip()
                if re.fullmatch(r'(?:10|192[.]168|172[.](?:1[6-9]|2[0-9]|3[01]))[.][0-9.]+',addr) and addr not in choices:
                    choices.append(addr)
        if choices:
            if ip in choices: choices.insert(0,choices.pop(choices.index(ip)))
            ip=choices[0]
            if len(choices)>1 and sys.stdin.isatty():
                print('Elige la IP del Mac que corresponde a la red del móvil.')
                for n,value in enumerate(choices,1): print(n,value)
                pick=input('Número de red o Intro para la primera: ').strip()
                if pick.isdigit() and 1<=int(pick)<=len(choices): ip=choices[int(pick)-1]
    if ip.startswith('127.') or ip=='0.0.0.0':
        raise SystemExit('No se detectó una IP de red. Conecta el Mac a la red del móvil por wifi o Ethernet y vuelve a abrir Iniciar.command.')
    url=f'http://{ip}:8765/{key}/'
    def ready(*args):
        print('FADERONE 1.0.2 · SERVIDOR ACTIVO ·', 'DEMO' if demo else 'MIDI',flush=True)
        print(f'Prueba de red sin clave: http://{ip}:8765/')
        print('Panel privado para el móvil:')
        print(url,flush=True)
        try:
            import qrcode
            qr=qrcode.QRCode(border=4)
            qr.add_data(url)
            qr.print_ascii(invert=True)
        except (ImportError,UnicodeError):
            print('Copia la dirección completa del panel.')
        print('Deja esta ventana abierta. No compartas el QR. Ctrl+C para cerrar.',flush=True)
    try:
        web.run_app(app,host=ip,port=8765,access_log=None,print=ready)
    except OSError as err:
        import errno
        if err.errno==errno.EADDRINUSE:
            raise SystemExit('Puerto 8765 ocupado. Cierra la otra sesión de FaderOne con Ctrl+C y vuelve a iniciar.')
        raise
