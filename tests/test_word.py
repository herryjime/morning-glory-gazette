import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import get_db
from app.main import app
from app.modules import word as word_module


@pytest.fixture
def word_db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'words.db'}")
    word_module.Word.__table__.create(engine)
    sessions = sessionmaker(bind=engine)

    def override_get_db():
        with sessions() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    try:
        yield sessions
    finally:
        engine.dispose()


@pytest.fixture
def client(word_db):
    return TestClient(app)


def test_today_word_is_stable_on_same_day(client):
    response = client.get('/api/v1/word/today')
    assert response.status_code == 200
    body = response.json()
    assert body['code'] == 0
    data = body['data']
    assert data['word']
    assert data['meaning']
    assert data['source'] in (word_module.SOURCE_SAMPLE, word_module.SOURCE_CUSTOM)
    # 同一天重复请求结果一致
    again = client.get('/api/v1/word/today').json()['data']
    assert again['word'] == data['word']
    assert again['date'] == data['date']


def test_random_word_avoids_current_one(client):
    first = client.get('/api/v1/word/random').json()['data']
    second = client.get(f"/api/v1/word/random?exclude={first['word']}").json()['data']
    assert second['word'] != first['word']  # 词库多于一条时应换得动


def test_missing_fields_are_null_not_strings(client, word_db):
    with word_db() as db:
        db.add(word_module.Word(word='laconic', meaning='简洁的', is_sample=False, sort_key=0))
        db.add(word_module.Word(word='test', meaning='测试', pronunciation='  ', is_sample=False, sort_key=1))
        db.commit()
    resp = client.get('/api/v1/word/today').json()['data']
    assert 'example' in resp and resp['example'] is None
    assert resp['part_of_speech'] is None
    assert resp['source'] == word_module.SOURCE_CUSTOM
    for item in (client.get('/api/v1/word/today').json()['data'], client.get('/api/v1/word/random').json()['data']):
        assert item['pronunciation'] is None or item['pronunciation'].strip()


def test_single_word_library_allows_repeat(client, word_db):
    with word_db() as db:
        db.add(word_module.Word(word='solitary', meaning='独自的', is_sample=False, sort_key=0))
        db.commit()
    a = client.get('/api/v1/word/random?exclude=solitary').json()['data']['word']
    assert a == 'solitary'


def test_empty_dictionary_is_reseeded_with_samples(client):
    data = client.get('/api/v1/word/today').json()['data']
    assert data['source'] == word_module.SOURCE_SAMPLE
    count = client.get('/api/v1/word/count').json()['data']
    assert count['total'] == len(word_module.SAMPLE_WORDS)
