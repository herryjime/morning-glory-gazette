from unittest.mock import AsyncMock, patch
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


def test_no_key_uses_open_meteo(monkeypatch):
    monkeypatch.setattr(settings, 'api_hz_id', '')
    monkeypatch.setattr(settings, 'api_hz_key', '')
    data = {'city': '成都', 'now': {'temperature': 18}, 'today': {'condition': '多云'}, 'source': 'Open-Meteo'}
    with patch('app.modules.weather._open_meteo', new_callable=AsyncMock, return_value=data) as fetch:
        with TestClient(app) as client:
            result = client.get('/api/v1/weather')
    assert result.status_code == 200
    assert result.json()['data']['source'] == 'Open-Meteo'
    fetch.assert_awaited_once_with('成都')
