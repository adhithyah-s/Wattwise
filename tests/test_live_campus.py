import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app import live


class LiveCampus(unittest.TestCase):
    def test_weather_form_uses_only_coordinates_and_handles_outage(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, WATTWISE_DB=str(Path(temp) / "weather.db")), \
                TestClient(app) as api, patch.object(live, "fetch_weather") as fetch:
            for params in ({"latitude": 0}, {"longitude": 0}, {"latitude": 91, "longitude": 0},
                           {"latitude": 0, "longitude": -181}):
                self.assertEqual(api.get("/api/account/weather", params=params).status_code, 422)
            fetch.assert_not_called()
            point = {"latitude": 12.97, "longitude": 77.59}
            fetch.return_value = httpx.Response(200, request=httpx.Request("GET", "https://api.open-meteo.com"),
                                                json={"current": {"time": 100, "temperature_2m": 23.5, "weather_code": 3}})
            weather = api.get("/api/account/weather", params=point)
            self.assertEqual(weather.status_code, 200)
            self.assertEqual(weather.json()["temperature_c"], 23.5)
            fetch.assert_called_once_with({**point, "current": "temperature_2m,weather_code", "timeformat": "unixtime"})
            fetch.side_effect = httpx.ConnectError("offline")
            self.assertEqual(api.get("/api/account/weather", params=point).status_code, 503)

    def test_room_feed_weather_and_account_isolation(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,WATTWISE_DB=str(Path(temp)/'db')), TestClient(app) as api:
            stamp=datetime.now(timezone.utc).replace(second=0,microsecond=0)
            stamp=stamp.replace(minute=(stamp.minute//15)*15)
            setup={"campus":"Test","tariff":7,"emissions":0.7,"datasets":{
                "rooms":"room,name,type,capacity,idle_kw\na,Lab,lab,20,0.4",
                "readings":f"room,interval_end,kw\na,{stamp.isoformat()},2.4"},
                "name":"Analyst","password":"pass-for-tests","email":"a@demo.test"}
            session=api.post('/api/auth/register',json=setup).json()
            api.headers['X-CSRF-Token']=session['csrf']
            key=api.post('/api/account/devices/key?room=a').json()['key']
            def send(token,**values):
                return api.post('/api/campus/readings',json={'interval_end':stamp.isoformat(),**values},headers={'X-Device-Key':token})
            self.assertEqual(send('unknown',kw=2.1).status_code,401)
            self.assertEqual(send(key,kw=2.0).status_code,200)
            self.assertEqual(send(key,occupants=0).status_code,200)
            self.assertEqual(send(key,kw=2.0).status_code,200)
            self.assertEqual(send(key,kw=2.4).status_code,409)
            data=api.get('/api/account/workspace').json()
            self.assertEqual(data['kwh'],0.5)
            self.assertEqual(len(data['tables']['readings']),1)
            self.assertEqual(data['signals'][1]['value'],'0')
            self.assertTrue(all(s['received'] for s in data['signals']))
            later=stamp+timedelta(seconds=1)
            if later < datetime.now(timezone.utc):
                self.assertEqual(api.post('/api/campus/readings',json={'interval_end':later.isoformat(),'occupants':3},headers={'X-Device-Key':key}).status_code,200)
                self.assertEqual(api.get('/api/account/workspace').json()['signals'][1]['value'],'3')
            api.post('/api/account/devices/key?room=a')
            self.assertEqual(send(key,kw=2).status_code,401)
            api.post('/api/auth/logout')
            api.post('/api/auth/register',json={**setup,'email':'other@demo.test'})
            self.assertEqual(api.get('/api/account/workspace').json()['devices'],[])
            with patch.object(live.httpx,'get') as fetch:
                fetch.return_value=httpx.Response(200,request=httpx.Request('GET','https://api.open-meteo.com'),json={
                    'current':{'time':100,'temperature_2m':25,'weather_code':1},
                    'hourly':{'time':[0,3600],'temperature_2m':[24,26]}})
                bundle,failed=live.weather('13.0,77.0')
                self.assertFalse(failed)
                self.assertEqual(bundle['forecast'][0]['temperature_c'],26)
                self.assertEqual(live.weather('13.0,77.0'),(bundle,False))
                fetch.assert_called_once()
                args = fetch.call_args.kwargs["params"]
                self.assertEqual((args["latitude"], args["longitude"]), ("13.0", "77.0"))
                self.assertEqual((args["hourly"], args["forecast_hours"]), ("temperature_2m", 25))
