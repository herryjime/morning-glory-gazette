from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app


def test_task_lifecycle_and_date_isolation():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    def override():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            created = client.post('/api/v1/tasks', json={'date': '2026-11-06', 'title': '  写作业  '})
            assert created.status_code == 201
            item = created.json()['data']
            assert item['title'] == '写作业' and item['completed'] is False
            assert len(client.get('/api/v1/tasks', params={'day': '2026-11-06'}).json()['data']) == 1
            assert client.get('/api/v1/tasks', params={'day': '2026-11-07'}).json()['data'] == []
            assert client.patch('/api/v1/tasks/'+str(item['id']), json={'completed': True}).json()['data']['completed'] is True
            assert client.delete('/api/v1/tasks/'+str(item['id'])).status_code == 200
            assert client.get('/api/v1/tasks', params={'day': '2026-11-06'}).json()['data'] == []
            assert client.post('/api/v1/tasks', json={'date':'2026-11-06','title':'  '}).status_code == 422
            assert client.post('/api/v1/tasks', json={'date':'invalid','title':'任务'}).status_code == 422
            assert client.patch('/api/v1/tasks/999', json={'completed':True}).status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
