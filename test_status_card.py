import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class CardTests(unittest.TestCase):
    def test_offline_cache_preserves_zero_fraction_and_pet_switch(self):
        from device.passport_card_v1 import Card
        with TemporaryDirectory() as tmp:
            p=str(Path(tmp)/'cache')
            card=Card(p)
            self.assertEqual(card.values({'id':'a','growth':3}),('3','--'))
            card.update({'received':'11/29 18:29','growth':{'a':0,'b':2.75}})
            self.assertEqual(Card(p).values({'id':'a','growth':3}),('0','11/29 18:29'))
            self.assertEqual(Card(p).values({'id':'b'}),('2.75','11/29 18:29'))

    def test_legacy_bitmap_date_keeps_its_ink(self):
        from PIL import Image
        from prepare import CREAM,label,rgb565
        from device.passport_card_v1 import old_date
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'pose0.rgb'
            for growth in (0,12.75,999):
                image=Image.new('RGB',(240,240),CREAM)
                label(image,(12,222),'成长 %s  ·  同步 12/31 23:14'%growth,12)
                raw=rgb565(image)
                path.write_bytes(raw)
                width,pixels=old_date(path)
                ink=image.convert('L').point(lambda v:255 if v<190 else 0)
                end=ink.getbbox()[2]
                # The original last line contains its entire date, including the leading 1.
                self.assertTrue(65<=width<=85)
                start=raw.find(pixels[:2*width],221*480)
                self.assertGreaterEqual(start,221*480)
                self.assertEqual((start%480)//2+width,end)
                self.assertLessEqual(len(pixels)//(2*width),12)

    def test_live_reply_updates_guest_and_offline_does_not_advance_received(self):
        from unittest.mock import Mock,patch
        from types import SimpleNamespace
        import json,sys
        from device import passport_card_v1 as cards
        class Link:
            def __init__(self):self.sock=None;self.calls=[]
            def start(self,host,port,token,path,data,now):
                self.calls.append(path)
                self.sock=True
            def step(self,now):
                self.sock=None
                return b'{"growth":{"home":1,"guest":2.5},"received":"11/30 17:40"}'
        with TemporaryDirectory() as tmp:
            face=Path(tmp)/'face';face.write_bytes(b'fixture')
            link=Link()
            session=SimpleNamespace(starter=False,book=SimpleNamespace(path=str(Path(tmp)/'room')),config={'host':'fixture','port':1,'token':'fixture'},net=SimpleNamespace(sock=None),tick=lambda now,online:None)
            home,guest=({'id':k,'atlas_updated':'11/27 12:00','growth':0,'dir':k+'/'} for k in ('home','guest'))
            ui=dict(session=session,BASE=tmp+'/',pet=guest,pets=[home,guest],index=0,standby=False,picking=False,trips={},screen_power=SimpleNamespace(dark=False),display=Mock())
            with patch.dict(sys.modules,{'bridge_sync':SimpleNamespace(BridgeSync=lambda:link)}),patch.object(cards,'FACE',str(face)),patch.object(cards,'bands',return_value=[]) as bands,patch.object(cards.time,'ticks_diff',lambda a,b:a-b,create=True):
                cards.attach(ui)
                session.tick(0,False)
                self.assertEqual(link.calls,[])
                session.tick(1,True);session.tick(2,True)
                self.assertEqual(bands.call_args.args[1:4],('2.5','11/27 12:00','11/30 17:40'))
                ui['picking']=True;ui['growth_line']()
                self.assertEqual(bands.call_args.args[1:4],('1','11/27 12:00','11/30 17:40'))
                session.tick(70000,False)
                self.assertEqual(link.calls,['pet-status'])
                self.assertEqual(json.loads(Path(session.book.path+'-card.json').read_text())['received'],'11/30 17:40')
