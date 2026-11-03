"""成员五：每日图片，接入图片数据源后实现。"""
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix='/image', tags=['每日图片'])

@router.get('/today')
def get_today_image():
    """获取今日图片及来源。"""
    raise HTTPException(status_code=501, detail='图片模块尚未接入数据')
