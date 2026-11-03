"""成员三：新闻查询，接入新闻数据源后实现。"""
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix='/news', tags=['新闻'])

@router.get('')
def get_news(category: str = 'general'):
    """查询指定分类的新闻列表。"""
    raise HTTPException(status_code=501, detail='新闻模块尚未接入数据')
