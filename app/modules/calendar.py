"""成员二：日期和节假日；节假日数据待接入。"""
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter
from app.schemas import Response

router = APIRouter(prefix='/calendar', tags=['日期与节假日'])

@router.get('/today')
def get_today():
    """返回北京时间；节假日字段等待数据源接入。"""
    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
    return Response(data={'date': today.isoformat(), 'weekday': weekdays[today.weekday()], 'day_type': None, 'next_holiday': None, 'holiday_data_status': '尚未接入', 'timezone': 'Asia/Shanghai'})
