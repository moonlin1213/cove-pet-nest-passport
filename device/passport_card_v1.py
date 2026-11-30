"""Public Passport card. Cache only values acknowledged by the paired home."""
import json
import os
import time

FACE = '/nest/card-face-v1.bin'
CHARS = '0123456789./: -'
HEIGHT = 12


class Card:
    def __init__(self, path):
        self.path=path
        self.data={'received':'','growth':{}}
        try:
            with open(path) as f:
                self.data=self.checked(json.load(f))
        except (OSError,ValueError,KeyError,TypeError):
            pass

    def checked(self, data):
        if not isinstance(data,dict) or not isinstance(data.get('growth'),dict):
            raise ValueError('invalid growth')
        stamp=data.get('received')
        if stamp!='' and (not isinstance(stamp,str) or len(stamp)!=11 or
                stamp[2]!='/' or stamp[5]!=' ' or stamp[8]!=':' or
                not (stamp[:2]+stamp[3:5]+stamp[6:8]+stamp[9:]).isdigit()):
            raise ValueError('invalid receipt date')
        if any(not isinstance(v,(int,float)) or not 0<=v<1e16 for v in data['growth'].values()):
            raise ValueError('invalid growth value')
        return data

    def update(self, data):
        self.checked(data)
        if data==self.data:return False
        with open(self.path+'.new','w') as f:json.dump(data,f)
        os.rename(self.path+'.new',self.path)
        self.data=data
        return True

    def values(self, member):
        value=self.data['growth'].get(member['id'],member.get('growth'))
        growth='--' if value is None else ('%.2f'%value).rstrip('0').rstrip('.')
        return growth,self.data['received'] or '--'


def old_date(path):
    # Older rooms only stored the date as ink after “成长 … · 同步”.
    # Locate the dot and both full-width glyphs before copying the date pixels.
    with open(path,'rb') as f:
        f.seek(221*480)
        raw=f.read(19*480)
    if len(raw)!=19*480:return None
    runs=[]
    paper0,paper1=raw[0],raw[1]
    start=None
    for x in range(241):
        ys=[y for y in range(19) if raw[y*480+2*x]!=paper0 or raw[y*480+2*x+1]!=paper1] if x<240 else []
        if ys:
            if start is None:start=x;top=19;bottom=0
            top=min(top,ys[0]);bottom=max(bottom,ys[-1])
        elif start is not None:
            runs.append((start,x,top,bottom))
            start=None
    for i,(a,b,t,h) in enumerate(runs[:-3]):
        if b-a>3 or h-t>3 or not 4<=t<=10:continue
        first,second,number=runs[i+1:i+4]
        if not (8<=first[1]-first[0]<=13 and 8<=second[1]-second[0]<=13):continue
        left=number[0];width=runs[-1][1]-left
        if not 54<=width<=95:continue
        top=min(r[2] for r in runs[i+3:])
        end=max(r[3] for r in runs[i+3:])+1
        if end-top>HEIGHT:return None
        return width,b''.join(raw[(y*240+left)*2:(y*240+left+width)*2] for y in range(top,end))
    return None


def bands(face, growth, atlas, received, legacy):
    import framebuf
    pal=framebuf.FrameBuffer(memoryview(face)[:8],4,1,framebuf.RGB565)
    buf=bytearray(480*HEIGHT)
    row=framebuf.FrameBuffer(buf,240,HEIGHT,framebuf.RGB565)
    mv=memoryview(face)
    offset=8+len(CHARS)*24
    for i,fields in enumerate((((40,growth),(146,atlas)),((66,received),))):
        row.blit(framebuf.FrameBuffer(mv[offset:],240,HEIGHT,framebuf.GS2_HMSB),0,0,-1,pal)
        offset+=720
        for x,text in fields:
            for char in text:
                n=CHARS.find(char)
                if n<0:break
                glyph=framebuf.FrameBuffer(mv[8+n*24:8+(n+1)*24],8,HEIGHT,framebuf.GS2_HMSB)
                row.blit(glyph,x,0,-1,pal)
                x+=7
        if i==0 and legacy:
            w,data=legacy
            for y in range(len(data)//(2*w)):
                pos=y*480+288
                buf[pos:pos+w*2]=data[y*w*2:(y+1)*w*2]
        yield buf


def attach(ui):
    session=ui.get('session')
    if session is None:return
    from bridge_sync import BridgeSync
    try:
        with open(FACE,'rb') as f:face=bytearray(f.read())
    except OSError as exc:
        if exc.args[0]==2:return
        raise
    card=Card(session.book.path+'-card.json')
    net=BridgeSync()
    checked=None
    dirty=False
    last_art=None
    legacy=None

    def member():
        return ui['pets'][ui['index']] if ui['picking'] else ui['pet']

    def caption():
        nonlocal last_art,legacy
        m=member()
        growth,stamp=card.values(m)
        atlas=m.get('atlas_updated','')
        if session.starter:
            value=(ui['pending']('/starter-care.json') or {}).get('growth',{}).get(m['id'],0)
            growth=('%.2f'%value).rstrip('0').rstrip('.')
        if m['id']!=last_art:
            legacy=old_date(ui['BASE']+m.get('dir','')+'pose0.rgb') if not atlas and not session.starter else None
            last_art=m['id']
        return bands(face,growth,atlas or ('' if legacy else '--'),stamp,legacy)

    def paint(value=None):
        if ui['standby'] or (not ui['picking'] and ui['pet']['id'] in ui['trips']):return
        for i,part in enumerate(caption()):
            ui['display'].blit(part,0,216+i*HEIGHT,240,HEIGHT)

    if 'menu' in ui:
        from panel import present,rows
        def menu(display,base,image,status,buttons,growth):
            with open(base+image+'.rgb','rb') as photo, open(base+status+'.rgb','rb') as note, open(base+buttons+'.rgb','rb') as foot:
                buf=memoryview(bytearray(3840))
                def page():
                    yield from rows(photo,216*480,buf)
                    yield from caption()
                    yield from rows(note,32*480,buf)
                    yield from rows(foot,48*480,buf)
                present(display,0,0,240,320,page())
        ui['menu']=menu
    ui['growth_line']=paint
    original=session.tick
    def tick(now,online):
        nonlocal checked,dirty
        result=original(now,online)
        if session.starter:return result
        if result:dirty=True
        try:
            if net.sock is not None:
                reply=net.step(now)
                if reply is not None and card.update(json.loads(reply.decode())):
                    if not ui['screen_power'].dark:paint()
            elif online and session.net.sock is None and (checked is None or time.ticks_diff(now,checked)>=(2000 if dirty else 60000)):
                checked,dirty=now,False
                cfg=session.config
                net.start(cfg['host'],cfg['port'],cfg['token'],'pet-status',b'',now)
        except (OSError,ValueError,KeyError,MemoryError):
            net.close()
        return result
    session.tick=tick
    paint()
