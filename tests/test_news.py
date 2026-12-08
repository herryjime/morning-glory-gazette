from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from app.main import app
from app.modules import news


def test_news_success_and_filtering():
    news.clear_cache()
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
    news.clear_cache()


def test_news_ranklist_component():
    news.clear_cache()
    payload = {'success': True, 'data': {'cards': [{'component': 'rankList', 'content': [
        {'index': 0, 'word': '机票大跳水', 'url': 'https://www.baidu.com/s?wd=ticket', 'desc': '多条航线降幅超七成。'},
    ]}]}}
    original = httpx.AsyncClient
    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)))
    with patch('app.modules.news.httpx.AsyncClient', side_effect=client):
        response = TestClient(app).get('/api/v1/news')
    assert response.status_code == 200
    items = response.json()['data']
    assert len(items) == 1
    assert items[0]['title'] == '机票大跳水'
    assert items[0]['summary'] == '多条航线降幅超七成。'
    news.clear_cache()


def test_news_upstream_failure():
    news.clear_cache()
    original = httpx.AsyncClient
    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with patch('app.modules.news.httpx.AsyncClient', side_effect=client):
        response = TestClient(app).get('/api/v1/news')
    assert response.status_code == 503
    assert response.json()['data'] is None


def test_news_cache_and_manual_refresh():
    news.clear_cache()
    calls = 0
    original = httpx.AsyncClient

    def handler(request):
        nonlocal calls
        calls += 1
        payload = {'success': True, 'data': {'cards': [{'component': 'tabTextList', 'content': [{'content': [
            {'index': 1, 'word': f'热点{calls}', 'url': 'https://m.baidu.com/s?word=hot'},
        ]}]}]}}
        return httpx.Response(200, json=payload)

    def client(*args, **kwargs):
        return original(transport=httpx.MockTransport(handler))

    with patch('app.modules.news.httpx.AsyncClient', side_effect=client):
        c = TestClient(app)
        first = c.get('/api/v1/news').json()['data'][0]['title']
        second = c.get('/api/v1/news').json()['data'][0]['title']
        refreshed = c.get('/api/v1/news', params={'refresh': 'true'}).json()['data'][0]['title']
    assert first == '热点1'
    assert second == '热点1'
    assert refreshed == '热点2'
    assert calls == 2
    news.clear_cache()
