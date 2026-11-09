from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.modules import daily_image


def test_missing_key_reports_configuration(monkeypatch):
    monkeypatch.setattr(settings, 'unsplash_access_key', '')
    with TestClient(app) as client:
        result = client.get('/api/v1/image/destination')
    assert result.status_code == 503
    assert '密钥' in result.json()['message']


def test_destination_photo_and_same_place(monkeypatch):
    monkeypatch.setattr(settings, 'unsplash_access_key', 'test-key')
    daily_image._destination_cache.clear()
    payload = {'results': [
        {'urls': {'regular': 'https://images.unsplash.com/a'}, 'user': {'name': '摄影师', 'links': {'html': 'https://unsplash.com/@artist'}}, 'links': {'html': 'https://unsplash.com/photos/a'}},
        {'urls': {'regular': 'https://images.unsplash.com/b'}, 'user': {'name': '作者', 'links': {'html': 'https://unsplash.com/@other'}}, 'links': {'html': 'https://unsplash.com/photos/b'}},
    ]}
    original = httpx.AsyncClient
    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)))
    with patch('httpx.AsyncClient', side_effect=client):
        with TestClient(app) as c:
            first = c.get('/api/v1/image/destination').json()['data']
            second = c.get('/api/v1/image/destination', params={'exclude': first['image_url']}).json()['data']
    assert first['title'] == second['title']
    assert first['image_url'] != second['image_url']
    assert first['provider'] == 'Unsplash'
    assert '搜索' in first['notice']
    daily_image._destination_cache.clear()
