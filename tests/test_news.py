from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from app.main import app


def test_news_success_and_filtering():
    payload = {'success': True, 'data': {'cards': [{'component': 'tabTextList', 'content': [{'content': [
        {'isTop': True, 'word': '置顶', 'url': 'https://m.baidu.com/s?word=top'},
        {'index': 1, 'word': '中文热点', 'url': 'https://m.baidu.com/s?word=test'},
        {'word': '错误链接', 'url': 'https://evil.example/'},
    ]}]}]}}
    original = httpx.AsyncClient
    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)))
    with patch('app.modules.news.httpx.AsyncClient', side_effect=client):
        response = TestClient(app).get('/api/v1/news')
    assert response.status_code == 200
    items = response.json()['data']
    assert len(items) == 1
    assert items[0]['title'] == '中文热点'
    assert items[0]['source'] == '百度热搜'
    assert items[0]['published_at'] is None
    assert items[0]['fetched_at']


def test_news_upstream_failure():
    original = httpx.AsyncClient
    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with patch('app.modules.news.httpx.AsyncClient', side_effect=client):
        response = TestClient(app).get('/api/v1/news')
    assert response.status_code == 503
    assert response.json()['data'] is None
