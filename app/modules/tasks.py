"""日期任务与轻量化用户隔离：支持本机独立空间（X-Task-Space）与账号密码登录跨端同步。"""
from __future__ import annotations

from datetime import date
import hashlib
import hmac
import re
import secrets
from threading import Lock
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, String, inspect, select, text, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config import settings
from app.database import Base, get_db
from app.schemas import Response

router = APIRouter(prefix='/tasks', tags=['日期任务'])

TOKEN_TTL_SECONDS = 30 * 24 * 3600
LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 5
USERNAME_RE = re.compile(r'^[\u4e00-\u9fffA-Za-z0-9_\-]{2,32}$')
_schema_lock = Lock()
_checked_engines: set[int] = set()
_login_lock = Lock()
_LOGIN_FAILURES: dict[str, list[float]] = {}


def clear_login_failures() -> None:
    with _login_lock:
        _LOGIN_FAILURES.clear()


def _login_rate_key(request: Request, username: str) -> str:
    host = request.client.host if request.client and request.client.host else 'unknown'
    return f'{host}:{username.strip().lower()}'


def _check_login_rate_limit(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        attempts = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
        if attempts:
            _LOGIN_FAILURES[key] = attempts
        else:
            _LOGIN_FAILURES.pop(key, None)
        if len(attempts) >= LOGIN_MAX_ATTEMPTS:
            wait_min = max(1, int((LOGIN_WINDOW_SECONDS - (now - attempts[0]) + 59) // 60))
            raise HTTPException(429, f'密码连续错误次数过多，请 {wait_min} 分钟后再试')


def _record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        if key not in _LOGIN_FAILURES and len(_LOGIN_FAILURES) >= 1024:
            expired_keys = [
                k for k, ts in _LOGIN_FAILURES.items()
                if not ts or now - ts[-1] >= LOGIN_WINDOW_SECONDS
            ]
            for k in expired_keys:
                _LOGIN_FAILURES.pop(k, None)
            if len(_LOGIN_FAILURES) >= 1024:
                _LOGIN_FAILURES.pop(next(iter(_LOGIN_FAILURES)), None)
        attempts = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
        attempts.append(now)
        _LOGIN_FAILURES[key] = attempts


def _reset_login_failures(key: str) -> None:
    with _login_lock:
        _LOGIN_FAILURES.pop(key, None)


class TaskUser(Base):
    __tablename__ = 'task_users'

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[int] = mapped_column(default=lambda: int(time.time()))


class Task(Base):
    __tablename__ = 'calendar_tasks'

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64), default='default', index=True)
    task_date: Mapped[str] = mapped_column(String(10), index=True)
    title: Mapped[str] = mapped_column(String(100))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)


def _ensure_schema(db: Session) -> None:
    """兼容旧版 app.db：若已有 calendar_tasks 表缺少 owner_id 列或未建 task_users 表，自动补齐。"""
    bind = db.get_bind()
    engine_id = id(bind)
    if engine_id in _checked_engines:
        return
    with _schema_lock:
        if engine_id in _checked_engines:
            return
        inspector = inspect(bind)
        tables = set(inspector.get_table_names())
        if 'task_users' not in tables:
            TaskUser.__table__.create(bind=bind, checkfirst=True)
        if 'calendar_tasks' in tables:
            cols = {col['name'] for col in inspector.get_columns('calendar_tasks')}
            if 'owner_id' not in cols:
                db.execute(text("ALTER TABLE calendar_tasks ADD COLUMN owner_id VARCHAR(64) NOT NULL DEFAULT 'default'"))
                db.commit()
        _checked_engines.add(engine_id)


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 120_000)
    return f'{salt}${dk.hex()}'


def _verify_password(password: str, stored: str) -> bool:
    if '$' not in stored:
        return False
    salt, _ = stored.split('$', 1)
    return hmac.compare_digest(_hash_password(password, salt), stored)


def _create_token(user_id: int) -> str:
    exp = int(time.time()) + TOKEN_TTL_SECONDS
    payload = f'{user_id}.{exp}'
    sig = hmac.new(settings.secret_key.encode('utf-8'), payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'


def _verify_token(token: str) -> Optional[int]:
    parts = token.strip().split('.')
    if len(parts) != 3:
        return None
    uid_str, exp_str, sig = parts
    if not uid_str.isdigit() or not exp_str.isdigit():
        return None
    if int(exp_str) < int(time.time()):
        return None
    payload = f'{uid_str}.{exp_str}'
    expected = hmac.new(settings.secret_key.encode('utf-8'), payload.encode('utf-8'), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    return int(uid_str)


def _space_owner(space_id: str) -> str:
    digest = hashlib.sha256(space_id.encode('utf-8')).hexdigest()[:24]
    return f'anon:{digest}'


def _resolve_owner(request: Request, db: Session) -> str:
    _ensure_schema(db)
    auth = (request.headers.get('Authorization') or '').strip()
    if auth.lower().startswith('bearer '):
        token = auth[7:].strip()
        uid = _verify_token(token)
        if uid is None or db.get(TaskUser, uid) is None:
            raise HTTPException(401, '登录状态已失效，请重新登录')
        return f'user:{uid}'
    space = (request.headers.get('X-Task-Space') or '').strip()
    if space:
        if len(space) < 8 or len(space) > 128:
            raise HTTPException(400, '设备空间标识格式不正确')
        return _space_owner(space)
    return 'default'


class AuthPayload(BaseModel):
    username: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    claim_space: Optional[str] = Field(default=None, max_length=128)

    @field_validator('username')
    @classmethod
    def check_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not USERNAME_RE.match(cleaned):
            raise ValueError('用户名需为 2~32 位中文、字母、数字、下划线或连字符')
        return cleaned


class TaskCreate(BaseModel):
    date: date
    title: str = Field(min_length=1, max_length=100)

    @field_validator('title')
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('请输入任务内容')
        return cleaned


class TaskUpdate(BaseModel):
    completed: bool


def serialize(item: Task) -> dict:
    return {'id': item.id, 'date': item.task_date, 'title': item.title, 'completed': item.completed}


def _claim_anonymous_tasks(db: Session, claim_space: Optional[str], target_owner: str) -> int:
    if not claim_space:
        return 0
    cleaned = claim_space.strip()
    if len(cleaned) < 8 or len(cleaned) > 128:
        return 0
    anon_owner = _space_owner(cleaned)
    result = db.execute(update(Task).where(Task.owner_id == anon_owner).values(owner_id=target_owner))
    return int(result.rowcount or 0)


@router.post('/auth/register', status_code=201)
def register_account(body: AuthPayload, db: Session = Depends(get_db)):
    _ensure_schema(db)
    existing = db.scalar(select(TaskUser).where(TaskUser.username == body.username))
    if existing is not None:
        raise HTTPException(409, '该用户名已被注册，请直接登录或更换用户名')
    user = TaskUser(username=body.username, password_hash=_hash_password(body.password))
    db.add(user)
    db.flush()
    claimed = _claim_anonymous_tasks(db, body.claim_space, f'user:{user.id}')
    db.commit()
    db.refresh(user)
    return Response(data={'username': user.username, 'token': _create_token(user.id), 'claimed_tasks': claimed})


@router.post('/auth/login')
def login_account(body: AuthPayload, request: Request, db: Session = Depends(get_db)):
    _ensure_schema(db)
    rate_key = _login_rate_key(request, body.username)
    _check_login_rate_limit(rate_key)
    user = db.scalar(select(TaskUser).where(TaskUser.username == body.username))
    if user is None or not _verify_password(body.password, user.password_hash):
        _record_login_failure(rate_key)
        raise HTTPException(401, '用户名或密码不正确')
    _reset_login_failures(rate_key)
    claimed = _claim_anonymous_tasks(db, body.claim_space, f'user:{user.id}')
    if claimed:
        db.commit()
    return Response(data={'username': user.username, 'token': _create_token(user.id), 'claimed_tasks': claimed})


@router.get('/auth/me')
def current_account(request: Request, db: Session = Depends(get_db)):
    owner = _resolve_owner(request, db)
    if not owner.startswith('user:'):
        raise HTTPException(401, '当前未登录账号')
    user = db.get(TaskUser, int(owner.split(':', 1)[1]))
    if user is None:
        raise HTTPException(401, '账号不存在或已失效')
    return Response(data={'username': user.username})


@router.get('')
def list_tasks(
    request: Request,
    day: date = Query(..., description='任务日期，格式 YYYY-MM-DD'),
    db: Session = Depends(get_db),
):
    owner = _resolve_owner(request, db)
    items = db.scalars(
        select(Task)
        .where(Task.owner_id == owner, Task.task_date == day.isoformat())
        .order_by(Task.id.desc())
    ).all()
    return Response(data=[serialize(item) for item in items])


@router.post('', status_code=201)
def create_task(body: TaskCreate, request: Request, db: Session = Depends(get_db)):
    owner = _resolve_owner(request, db)
    item = Task(owner_id=owner, task_date=body.date.isoformat(), title=body.title)
    db.add(item)
    db.commit()
    db.refresh(item)
    return Response(data=serialize(item))


@router.patch('/{task_id}')
def update_task(task_id: int, body: TaskUpdate, request: Request, db: Session = Depends(get_db)):
    owner = _resolve_owner(request, db)
    item = db.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner))
    if item is None:
        raise HTTPException(404, '任务不存在')
    item.completed = body.completed
    db.commit()
    return Response(data=serialize(item))


@router.delete('/{task_id}')
def delete_task(task_id: int, request: Request, db: Session = Depends(get_db)):
    owner = _resolve_owner(request, db)
    item = db.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner))
    if item is None:
        raise HTTPException(404, '任务不存在')
    db.delete(item)
    db.commit()
    return Response(data={'id': task_id})
