"""日期任务：按日期创建、查看、完成和删除。"""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from app.database import Base, get_db
from app.schemas import Response

router = APIRouter(prefix='/tasks', tags=['日期任务'])

class Task(Base):
    __tablename__ = 'calendar_tasks'
    id: Mapped[int] = mapped_column(primary_key=True)
    task_date: Mapped[str] = mapped_column(String(10), index=True)
    title: Mapped[str] = mapped_column(String(100))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)

class TaskCreate(BaseModel):
    date: date
    title: str = Field(min_length=1, max_length=100)
    @field_validator('title')
    @classmethod
    def title_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('请输入任务内容')
        return value

class TaskUpdate(BaseModel):
    completed: bool

def serialize(item):
    return {'id': item.id, 'date': item.task_date, 'title': item.title, 'completed': item.completed}

@router.get('')
def list_tasks(day: date = Query(..., description='任务日期，格式 YYYY-MM-DD'), db: Session = Depends(get_db)):
    items = db.scalars(select(Task).where(Task.task_date == day.isoformat()).order_by(Task.id.desc())).all()
    return Response(data=[serialize(item) for item in items])

@router.post('', status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    item = Task(task_date=body.date.isoformat(), title=body.title)
    db.add(item)
    db.commit()
    db.refresh(item)
    return Response(data=serialize(item))

@router.patch('/{task_id}')
def update_task(task_id: int, body: TaskUpdate, db: Session = Depends(get_db)):
    item = db.get(Task, task_id)
    if item is None:
        raise HTTPException(404, '任务不存在')
    item.completed = body.completed
    db.commit()
    return Response(data=serialize(item))

@router.delete('/{task_id}')
def delete_task(task_id: int, db: Session = Depends(get_db)):
    item = db.get(Task, task_id)
    if item is None:
        raise HTTPException(404, '任务不存在')
    db.delete(item)
    db.commit()
    return Response(data={'id': task_id})
