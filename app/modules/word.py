"""成员四：每日一单词，接入词库后实现。"""
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix='/word', tags=['每日一单词'])

@router.get('/today')
def get_today_word():
    """获取今日单词。"""
    raise HTTPException(status_code=501, detail='单词模块尚未接入词库')
