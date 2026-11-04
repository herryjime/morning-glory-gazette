"""成员五：每日图片接口测试。

覆盖：今日图片按北京时间稳定、随机接口换图、非法/缺失图片的降级、
返回字段契约、以及图片文件真实可通过 /static 访问。
"""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules import daily_image

client = TestClient(app)
BEIJING = timezone(timedelta(hours=8))


# ---------------------------------------------------------------- 基础接口

def test_today_returns_contract_fields():
    response = client.get('/api/v1/image/today')
    assert response.status_code == 200
    body = response.json()
    assert body['code'] == 0 and body['message'] == 'success'
    data = body['data']
    assert set(data) == {'title', 'image_url', 'author', 'source_url'}
    assert data['image_url'].startswith('/static/images/')
    assert data['title']


def test_today_image_file_is_reachable():
    """接口下发的地址必须真能打开，否则前端就是破图。"""
    data = client.get('/api/v1/image/today').json()['data']
    image = client.get(data['image_url'])
    assert image.status_code == 200
    assert image.content[:4] in (b'<svg', b'\x89PNG') or image.content[:2] == b'\xff\xd8'
    assert image.headers['content-type'].startswith('image/')


def test_today_is_stable_within_same_day():
    first = client.get('/api/v1/image/today').json()['data']
    second = client.get('/api/v1/image/today').json()['data']
    assert first == second


def test_today_changes_across_days(monkeypatch):
    """跨天应该换图，证明按日期稳定选择而不是随机。"""
    seen = set()
    for offset in range(6):
        day = date(2025, 1, 1) + timedelta(days=offset)
        monkeypatch.setattr(daily_image, 'beijing_today', lambda d=day: d)
        seen.add(client.get('/api/v1/image/today').json()['data']['image_url'])
    assert len(seen) > 1


def test_today_uses_beijing_time(monkeypatch):
    """北京时间比 UTC 早 8 小时：UTC 23:30 时中国已是次日。"""
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2025, 3, 1, 23, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(daily_image, 'datetime', FrozenDatetime)
    assert daily_image.beijing_today() == date(2025, 3, 2)


# ---------------------------------------------------------------- 随机接口

def test_random_returns_valid_image():
    data = client.get('/api/v1/image/random').json()['data']
    assert data['image_url'].startswith('/static/images/')
    assert client.get(data['image_url']).status_code == 200


def test_random_respects_exclude():
    """有 6 张图时，排除当前图后不应再返回它。"""
    images = daily_image.available_images()
    assert len(images) > 1
    current = images[0]['image_url']
    for _ in range(20):
        data = client.get('/api/v1/image/random', params={'exclude': current}).json()['data']
        assert data['image_url'] != current


def test_random_falls_back_when_only_one_image(monkeypatch):
    """只有一张图时，排除参数不能导致空结果。"""
    single = daily_image.IMAGE_CATALOG[:1]
    monkeypatch.setattr(daily_image, 'IMAGE_CATALOG', single)
    data = client.get('/api/v1/image/random', params={'exclude': '/static/images/dawn.svg'}).json()['data']
    assert data['image_url'] == '/static/images/dawn.svg'


def test_exclude_accepts_full_url():
    """前端可能传完整 URL，后端应按路径匹配排除。"""
    images = daily_image.available_images()
    current = images[0]['image_url']
    absolute = f'https://example.com{current}'
    for _ in range(20):
        data = client.get('/api/v1/image/random', params={'exclude': absolute}).json()['data']
        assert data['image_url'] != current


def test_exclude_rejects_overlong_value():
    assert client.get('/api/v1/image/random', params={'exclude': 'x' * 300}).status_code == 422


# ---------------------------------------------------------------- 异常与安全

def test_empty_catalog_returns_503(monkeypatch):
    """数据为空时返回 503 与可读错误，前端据此展示备用画面。"""
    monkeypatch.setattr(daily_image, 'IMAGE_CATALOG', [])
    for path in ('/api/v1/image/today', '/api/v1/image/random'):
        response = client.get(path)
        assert response.status_code == 503
        body = response.json()
        assert body['code'] == 503 and body['data'] is None
        assert '图片' in body['message']


def test_missing_file_is_filtered_out(monkeypatch):
    """清单里有但文件不存在的条目要被过滤，不能下发给前端。"""
    monkeypatch.setattr(daily_image, 'IMAGE_CATALOG', [
        {'file': 'not-exists.svg', 'title': '不存在的图'},
        {'file': 'dawn.svg', 'title': '晨间的山与日出'},
    ])
    data = client.get('/api/v1/image/today').json()['data']
    assert data['image_url'] == '/static/images/dawn.svg'


@pytest.mark.parametrize('bad', [
    'javascript:alert(1)',
    'data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=',
    '//evil.example.com/a.jpg',
    '/static/images/../../app/main.py',
    '/static/images/%2e%2e/main.py',
    '/etc/passwd',
    '',
    None,
])
def test_unsafe_image_urls_are_rejected(bad):
    assert daily_image.is_safe_image_url(bad) is False


def test_safe_urls_are_accepted():
    assert daily_image.is_safe_image_url('/static/images/dawn.svg') is True
    assert daily_image.is_safe_image_url('https://example.com/a.jpg') is True
    assert daily_image.is_safe_image_url('http://example.com/a.jpg') is True


def test_null_author_and_source_stay_null(monkeypatch):
    """没有作者和来源时必须返回 null，而不是空字符串。"""
    monkeypatch.setattr(daily_image, 'IMAGE_CATALOG', [{'file': 'dawn.svg', 'title': '晨间的山与日出'}])
    data = client.get('/api/v1/image/today').json()['data']
    assert data['author'] is None
    assert data['source_url'] is None


def test_unsafe_source_url_becomes_null(monkeypatch):
    monkeypatch.setattr(daily_image, 'IMAGE_CATALOG', [
        {'file': 'dawn.svg', 'title': '晨间的山与日出', 'author': '项目组', 'source_url': 'javascript:alert(1)'},
    ])
    data = client.get('/api/v1/image/today').json()['data']
    assert data['source_url'] is None
    assert data['author'] == '项目组'
