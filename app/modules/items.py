from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import String, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from app.database import Base, get_db
from app.schemas import Response

router = APIRouter(prefix='/items', tags=['示例数据'])

class Item(Base):
    __tablename__ = 'items'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))

class ItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)

@router.get('', response_model=Response[list[dict]])
def list_items(db: Session = Depends(get_db)):
    items = db.scalars(select(Item).order_by(Item.id.desc())).all()
    return Response(data=[{'id': item.id, 'title': item.title} for item in items])

@router.post('', response_model=Response[dict], status_code=201)
def create_item(body: ItemCreate, db: Session = Depends(get_db)):
    title = body.title.strip()
    if not title:
        raise HTTPException(422, '内容不能为空')
    item = Item(title=title)
    db.add(item)
    db.commit()
    db.refresh(item)
    return Response(data={'id': item.id, 'title': item.title})

@router.delete('/{item_id}', response_model=Response[dict])
def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, '记录不存在')
    db.delete(item)
    db.commit()
    return Response(data={'id': item_id})
