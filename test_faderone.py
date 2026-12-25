import unittest
from unittest.mock import Mock,call
import asyncio
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import faderone as f

class Controller(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        f.demo=False
        f.state.update(ch=0,view=0,leds=[],manual=False,gestures=True,learnMon=False)
        f.rewinder=None
        f.held.clear()
        f.gestureport=Mock()
        f.midiout=Mock()

    async def test_mon(self):
        f.state['leds']=[3]
        await f.monitor(3)
        self.assertEqual(f.midiout.send_message.call_args_list,
            [call([144,n,v]) for n,v in [(70,127),(3,127),(3,0),(70,0)]])

    def test_two_faders(self):
        f.state['levels']=[500]*9
        for name,slot in [('track',0),('master',8)]:
            f.action(1,name+':touch',slot)
            f.action(1,name+':level',4000+slot)
        self.assertEqual(f.state['levels'][::8],[4000,4008])
        f.release('track')
        self.assertIn('master',f.held)
        f.release('master')

    def test_gestures(self):
        f.rewind(1,1)
        f.rewind(1,2)
        self.assertEqual(f.gestureport.send_message.call_args_list,
            [call([191,c,v]) for c in (111,112) for v in (127,0)])

    def test_record_lock(self):
        f.state['leds']=[95]
        f.rewind(1,3)
        f.midiout.send_message.assert_not_called()

    async def test_disconnect(self):
        app=web.Application()
        app.router.add_get('/ws',f.connect)
        async with TestClient(TestServer(app)) as client:
            async with client.ws_connect('/ws',origin=str(client.make_url('/'))) as ws:
                self.assertEqual((await ws.receive_json())['version'],'1.0.2')
                await ws.send_json(['rewind',3])
            await asyncio.sleep(.05)
        self.assertEqual(f.midiout.send_message.call_args_list,
             [call([144,n,v]) for n in (91,93) for v in (127,0)])

    def test_original_mode(self):
        f.state['gestures']=False
        f.rewind(1,1)
        f.gestureport.send_message.assert_not_called()
        f.action(1,'key',91)
        f.midiout.send_message.assert_any_call([144,91,127])

    async def test_pulse(self):
        f.last_midi=None
        app=web.Application()
        app.router.add_get('/ws',f.connect)
        async with TestClient(TestServer(app)) as client:
            async with client.ws_connect('/ws',origin=str(client.make_url('/'))) as ws:
                await ws.receive_json()
                await ws.send_json(['pulse',0])
                self.assertIsNone((await ws.receive_json())['age'])
                f.receive([224,0,64])
                await ws.send_json(['pulse',0])
                self.assertLess((await ws.receive_json())['age'],1000)
                f.last_midi-=31
                await ws.send_json(['pulse',0])
                self.assertGreater((await ws.receive_json())['age'],30000)
                f.midiout.send_message.assert_not_called()
