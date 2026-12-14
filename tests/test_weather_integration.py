from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.modules import weather


def test_default_weather_is_chengdu(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', 'test')
    monkeypatch.setattr(settings, 'api_hz_key', 'test')
    weather._CACHE.clear()
    with patch('app.modules.weather._fetch', new_callable=AsyncMock, return_value={'code': 200, 'name': '成都', 'weather1': '多云', 'nowinfo': {'temperature': 20}}) as fetch:
        with TestClient(app) as client:
            result = client.get('/api/v1/weather')
    assert result.status_code == 200
    assert result.json()['data']['city'] == '成都'
    assert result.json()['data']['now']['temperature'] == 20
    fetch.assert_awaited_once_with('四川', '成都')
    weather._CACHE.clear()


def test_no_key_uses_open_meteo_with_cache(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', '')
    monkeypatch.setattr(settings, 'api_hz_key', '')
    weather._CACHE.clear()
    data = {'city': '成都', 'now': {'temperature': 18}, 'today': {'condition': '多云', 'high': 21, 'low': 13}, 'source': 'Open-Meteo'}
    with patch('app.modules.weather._open_meteo', new_callable=AsyncMock, return_value=data) as fetch:
        with TestClient(app) as client:
            first = client.get('/api/v1/weather', params={'city': '四川省 成都市'})
            second = client.get('/api/v1/weather', params={'city': '成都'})
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()['data']['source'] == 'Open-Meteo'
    fetch.assert_awaited_once_with('成都')
    weather._CACHE.clear()


def test_open_meteo_geocodes_arbitrary_city(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', '')
    monkeypatch.setattr(settings, 'api_hz_key', '')
    weather._CACHE.clear()
    weather._GEO_CACHE.clear()
    original = httpx.AsyncClient

    def handler(request: httpx.Request):
        url = str(request.url)
        if 'geocoding-api.open-meteo.com' in url:
            return httpx.Response(200, json={'results': [
                {'name': '桂林市', 'latitude': 25.28, 'longitude': 110.29, 'country_code': 'CN', 'admin1': '广西'}
            ]})
        if 'air-quality-api.open-meteo.com' in url:
            return httpx.Response(200, json={
                'current': {'pm2_5': 21.0, 'pm10': 36.0, 'nitrogen_dioxide': 18.0, 'ozone': 62.0, 'us_aqi': 45},
            })
        return httpx.Response(200, json={
            'current': {'time': '2026-12-08T16:00', 'temperature_2m': 21.6, 'weather_code': 0},
            'daily': {'temperature_2m_max': [24.8], 'temperature_2m_min': [15.2]},
        })

    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(handler))

    with patch('app.modules.weather.httpx.AsyncClient', side_effect=client):
        with TestClient(app) as c:
            res = c.get('/api/v1/weather', params={'city': '桂林'})
    assert res.status_code == 200
    body = res.json()['data']
    assert body['city'] == '桂林'
    assert body['today']['condition'] == '晴'
    assert body['today']['high'] == 25
    assert body['today']['low'] == 15
    assert body['air_quality']['aqi'] == 36
    assert body['air_quality']['level'] == '优'
    assert body['air_quality']['category'] == 'good'
    assert body['air_quality']['pm2_5'] == 21.0
    weather._CACHE.clear()
    weather._GEO_CACHE.clear()


def test_open_meteo_503_falls_back_to_wttr(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', '')
    monkeypatch.setattr(settings, 'api_hz_key', '')
    weather._CACHE.clear()
    weather._STALE_CACHE.clear()
    wttr_data = {'city': '成都', 'now': {'temperature': 14.0}, 'today': {'condition': '多云', 'high': 16, 'low': 9}, 'air_quality': None, 'source': 'wttr.in'}
    with patch('app.modules.weather._open_meteo', new_callable=AsyncMock, side_effect=weather.HTTPException(503, 'rate limited')):
        with patch('app.modules.weather._wttr_weather', new_callable=AsyncMock, return_value=wttr_data) as wttr:
            with TestClient(app) as c:
                res = c.get('/api/v1/weather', params={'city': '成都'})
    assert res.status_code == 200
    assert res.json()['data']['source'] == 'wttr.in'
    assert res.json()['data']['today']['condition'] == '多云'
    wttr.assert_awaited_once_with('成都')
    weather._CACHE.clear()
    weather._STALE_CACHE.clear()


def test_weather_batch_endpoint(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', '')
    monkeypatch.setattr(settings, 'api_hz_key', '')
    monkeypatch.setattr(settings, 'qweather_key', '')
    weather._CACHE.clear()

    async def fake_open_meteo(city: str):
        if city == '不存在城':
            raise weather.HTTPException(404, '没有找到该城市')
        return {'city': city, 'now': {'temperature': 16}, 'today': {'condition': '晴', 'high': 20, 'low': 10}, 'air_quality': {'aqi': 35, 'level': '优', 'category': 'good'}, 'source': 'Open-Meteo'}

    with patch('app.modules.weather._open_meteo', side_effect=fake_open_meteo):
        with TestClient(app) as c:
            res = c.get('/api/v1/weather/batch', params={'cities': '成都,北京,不存在城'})
    assert res.status_code == 200
    payload = res.json()['data']
    assert payload['total'] == 3 and payload['succeeded'] == 2
    assert payload['items'][0]['ok'] is True and payload['items'][0]['data']['city'] == '成都'
    assert payload['items'][1]['ok'] is True and payload['items'][1]['data']['city'] == '北京'
    assert payload['items'][2]['ok'] is False and payload['items'][2]['code'] == 404
    weather._CACHE.clear()


def test_qweather_air_v1_cn_mee_parsing(monkeypatch):
    monkeypatch.setattr(settings, 'qweather_key', 'test-qw-key')
    monkeypatch.setattr(settings, 'qweather_host', 'example.re.qweatherapi.com')
    weather._CACHE.clear()
    weather._QWEATHER_CITY_CACHE.clear()
    original = httpx.AsyncClient

    def handler(request: httpx.Request):
        path = request.url.path
        if '/geo/v2/city/lookup' in path:
            return httpx.Response(200, json={'code': '200', 'location': [{'id': '101270101', 'name': '成都', 'adm1': '四川省', 'lat': '30.66', 'lon': '104.10'}]})
        if '/v7/weather/now' in path:
            return httpx.Response(200, json={'code': '200', 'updateTime': '2026-12-14T10:00+08:00', 'now': {'temp': '6', 'feelsLike': '3', 'humidity': '90', 'text': '阴'}})
        if '/v7/weather/3d' in path:
            return httpx.Response(200, json={'code': '200', 'daily': [{'tempMax': '8', 'tempMin': '4'}]})
        if '/airquality/v1/current/' in path:
            return httpx.Response(200, json={
                'indexes': [
                    {'code': 'us-epa', 'aqi': 132},
                    {'code': 'cn-mee', 'aqi': 68, 'category': '良'},
                ],
                'pollutants': [
                    {'code': 'pm2p5', 'concentration': {'value': 49.0}},
                    {'code': 'pm10', 'concentration': {'value': 55.0}},
                ],
            })
        return httpx.Response(404)

    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(handler))

    with patch('app.modules.weather.httpx.AsyncClient', side_effect=client):
        with TestClient(app) as c:
            res = c.get('/api/v1/weather', params={'city': '成都'})
    assert res.status_code == 200
    data = res.json()['data']
    assert data['source'] == '和风天气'
    assert data['air_quality']['aqi'] == 68
    assert data['air_quality']['level'] == '良'
    assert data['air_quality']['pm2_5'] == 49.0
    weather._CACHE.clear()
    weather._QWEATHER_CITY_CACHE.clear()
