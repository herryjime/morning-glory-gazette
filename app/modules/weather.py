"""成员一：天气查询，接入天气服务后实现。"""
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix='/weather', tags=['天气'])

@router.get('')
def get_weather(city: str = Query(..., min_length=1, description='城市名称')):
    """查询城市天气及预报。"""
    raise HTTPException(status_code=501, detail='天气模块尚未接入数据')
