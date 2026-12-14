from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.modules import tasks as tasks_module


def _with_test_db():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)

    def override():
        with factory() as db:
            yield db

    return engine, override


def test_task_lifecycle_and_date_isolation():
    engine, override = _with_test_db()
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            created = client.post('/api/v1/tasks', json={'date': '2026-11-06', 'title': '  写作业  '})
            assert created.status_code == 201
            item = created.json()['data']
            assert item['title'] == '写作业' and item['completed'] is False
            assert len(client.get('/api/v1/tasks', params={'day': '2026-11-06'}).json()['data']) == 1
            assert client.get('/api/v1/tasks', params={'day': '2026-11-07'}).json()['data'] == []
            assert client.patch('/api/v1/tasks/' + str(item['id']), json={'completed': True}).json()['data']['completed'] is True
            assert client.delete('/api/v1/tasks/' + str(item['id'])).status_code == 200
            assert client.get('/api/v1/tasks', params={'day': '2026-11-06'}).json()['data'] == []
            assert client.post('/api/v1/tasks', json={'date': '2026-11-06', 'title': '  '}).status_code == 422
            assert client.post('/api/v1/tasks', json={'date': 'invalid', 'title': '任务'}).status_code == 422
            assert client.patch('/api/v1/tasks/999', json={'completed': True}).status_code == 404
    finally:
        tasks_module.clear_login_failures()
        app.dependency_overrides.pop(get_db, None)
        tasks_module._checked_engines.discard(id(engine))
        engine.dispose()


def test_device_space_isolation_and_account_claim():
    engine, override = _with_test_db()
    app.dependency_overrides[get_db] = override
    space_a = {'X-Task-Space': 'device-space-alpha-0001'}
    space_b = {'X-Task-Space': 'device-space-bravo-0002'}
    try:
        with TestClient(app) as client:
            created = client.post('/api/v1/tasks', json={'date': '2026-12-08', 'title': '准备答辩PPT'}, headers=space_a)
            assert created.status_code == 201
            task_id = created.json()['data']['id']

            # 另一台设备不能看到、修改或删除设备 A 的任务
            assert client.get('/api/v1/tasks', params={'day': '2026-12-08'}, headers=space_b).json()['data'] == []
            assert client.patch(f'/api/v1/tasks/{task_id}', json={'completed': True}, headers=space_b).status_code == 404
            assert client.delete(f'/api/v1/tasks/{task_id}', headers=space_b).status_code == 404

            # 注册账号并认领设备 A 的任务
            reg = client.post('/api/v1/tasks/auth/register', json={
                'username': '晨光同学',
                'password': 'password123',
                'claim_space': 'device-space-alpha-0001',
            })
            assert reg.status_code == 201
            assert reg.json()['data']['claimed_tasks'] == 1

            # 重复注册与错误密码校验
            assert client.post('/api/v1/tasks/auth/register', json={'username': '晨光同学', 'password': 'password123'}).status_code == 409
            assert client.post('/api/v1/tasks/auth/login', json={'username': '晨光同学', 'password': 'wrongpassword'}).status_code == 401

            # 在设备 B 上登录该账号即可跨端同步看到任务
            login = client.post('/api/v1/tasks/auth/login', json={'username': '晨光同学', 'password': 'password123'})
            assert login.status_code == 200
            token = login.json()['data']['token']
            auth_headers = {**space_b, 'Authorization': f'Bearer {token}'}
            synced = client.get('/api/v1/tasks', params={'day': '2026-12-08'}, headers=auth_headers).json()['data']
            assert len(synced) == 1 and synced[0]['title'] == '准备答辩PPT'
    finally:
        tasks_module.clear_login_failures()
        app.dependency_overrides.pop(get_db, None)
        tasks_module._checked_engines.discard(id(engine))
        engine.dispose()


def test_login_rate_limiting():
    engine, override = _with_test_db()
    app.dependency_overrides[get_db] = override
    tasks_module.clear_login_failures()
    try:
        with TestClient(app) as client:
            client.post('/api/v1/tasks/auth/register', json={'username': '限流测试', 'password': 'password123'})
            for _ in range(tasks_module.LOGIN_MAX_ATTEMPTS):
                res = client.post('/api/v1/tasks/auth/login', json={'username': '限流测试', 'password': 'wrongpassword'})
                assert res.status_code == 401
            locked = client.post('/api/v1/tasks/auth/login', json={'username': '限流测试', 'password': 'password123'})
            assert locked.status_code == 429
            assert '次数过多' in locked.json()['message']
    finally:
        tasks_module.clear_login_failures()
        app.dependency_overrides.pop(get_db, None)
        tasks_module._checked_engines.discard(id(engine))
        engine.dispose()
