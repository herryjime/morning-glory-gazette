from fastapi.testclient import TestClient
from app.database import SessionLocal, engine
from app.main import app
from app.modules import word as word_module

# 测试不走 lifespan，需手动建表（word 模块在导入时已注册到 Base.metadata）
word_module.Base.metadata.create_all(bind=engine)
client = TestClient(app)


def _clear_words():
    with SessionLocal() as db:
        db.query(word_module.Word).delete()
        db.commit()

    # 词库唯一性由数据库约束保证，逐条用例前清空，避免相互影响


def test_today_word_is_stable_on_same_day():
    response = client.get('/api/v1/word/today')
    assert response.status_code == 200
    body = response.json()
    assert body['code'] == 0
    data = body['data']
    assert data['word']['word']
    assert data['word']['meaning']
    assert data['word']['source'] in (word_module.SOURCE_SAMPLE, word_module.SOURCE_CUSTOM)
    # 同一天重复请求结果一致
    again = client.get('/api/v1/word/today').json()['data']
    assert again['word'] == data['word']
    assert again['date'] == data['date']


def test_random_word_avoids_current_one():
    first = client.get('/api/v1/word/random').json()['data']['word']
    second = client.get(f"/api/v1/word/random?exclude={first['word']}").json()['data']['word']
    assert second['word'] != first['word']  # 词库多于一条时应换得动


def test_missing_fields_are_null_not_strings():
    _clear_words()
    with SessionLocal() as db:
        db.add(word_module.Word(word='laconic', meaning='简洁的', is_sample=False, sort_key=0))
        db.add(word_module.Word(word='test', meaning='测试', pronunciation='  ', is_sample=False, sort_key=1))
        db.commit()
    resp = client.get('/api/v1/word/today').json()['data']['word']
    assert 'example' in resp and resp['example'] is None
    assert resp['part_of_speech'] is None
    assert resp['source'] == word_module.SOURCE_CUSTOM
    for item in (client.get('/api/v1/word/today').json()['data']['word'], client.get('/api/v1/word/random').json()['data']['word']):
        assert item['pronunciation'] is None or item['pronunciation'].strip()


def test_single_word_library_allows_repeat():
    _clear_words()
    with SessionLocal() as db:
        db.add(word_module.Word(word='solitary', meaning='独自的', is_sample=False, sort_key=0))
        db.commit()
    a = client.get('/api/v1/word/random?exclude=solitary').json()['data']['word']['word']
    assert a == 'solitary'


def test_empty_dictionary_is_reseeded_with_samples():
    _clear_words()
    data = client.get('/api/v1/word/today').json()['data']
    assert data['word']['source'] == word_module.SOURCE_SAMPLE
    count = client.get('/api/v1/word/count').json()['data']
    assert count['total'] == len(word_module.SAMPLE_WORDS)
