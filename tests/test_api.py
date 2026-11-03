from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    assert client.get('/health').json()['data']['status'] == 'ok'


def test_greeting_and_validation():
    response = client.post('/api/v1/example/greet', json={'name': '小组'})
    assert response.json()['data']['greeting'] == '你好，小组！'
    assert client.post('/api/v1/example/greet', json={'name': ''}).status_code == 422
