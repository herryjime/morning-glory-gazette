"""每日天气模块。

调用接口盒子（apihz）的城市天气预报接口，把上游返回的原始字段整理成
稳定的结构，前端只依赖本模块定义的字段，不再关心上游字段名。

上游原始返回（节选）::

    {"code": 200, "name": "成都", "sheng": "四川", "weather1": "多云",
     "weather2": "阴", "wd1": "21", "wd2": "15", "uptime": "...",
     "nowinfo": {"temperature": 17.6, "humidity": 79, "feelst": 19.3, ...}}

注意上游用 ``code`` 表示自身业务状态（200 成功，400 查询失败），
和本框架统一响应里的 ``code``（0 成功）不是一回事，这里做了转换。
"""

import time

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.schemas import Response

router = APIRouter(prefix='/weather', tags=['天气模块'])

API_URL = 'https://cn.apihz.cn/api/tianqi/tqyb.php'

# 接口要求“省 + 市”两级，直辖市省市同名。这里收录常用城市，
# 未收录的城市会退化成“城市名 + 城市名”，接口通常也能命中。
CITY_MAP: dict[str, tuple[str, str]] = {
    '北京': ('北京', '北京'),
    '天津': ('天津', '天津'),
    '上海': ('上海', '上海'),
    '重庆': ('重庆', '重庆'),
    '成都': ('四川', '成都'),
    '绵阳': ('四川', '绵阳'),
    '广州': ('广东', '广州'),
    '深圳': ('广东', '深圳'),
    '珠海': ('广东', '珠海'),
    '杭州': ('浙江', '杭州'),
    '宁波': ('浙江', '宁波'),
    '南京': ('江苏', '南京'),
    '苏州': ('江苏', '苏州'),
    '武汉': ('湖北', '武汉'),
    '长沙': ('湖南', '长沙'),
    '西安': ('陕西', '西安'),
    '郑州': ('河南', '郑州'),
    '济南': ('山东', '济南'),
    '青岛': ('山东', '青岛'),
    '合肥': ('安徽', '合肥'),
    '福州': ('福建', '福州'),
    '厦门': ('福建', '厦门'),
    '南昌': ('江西', '南昌'),
    '沈阳': ('辽宁', '沈阳'),
    '大连': ('辽宁', '大连'),
    '哈尔滨': ('黑龙江', '哈尔滨'),
    '长春': ('吉林', '长春'),
    '石家庄': ('河北', '石家庄'),
    '太原': ('山西', '太原'),
    '昆明': ('云南', '昆明'),
    '贵阳': ('贵州', '贵阳'),
    '南宁': ('广西', '南宁'),
    '兰州': ('甘肃', '兰州'),
    '西宁': ('青海', '西宁'),
    '银川': ('宁夏', '银川'),
    '乌鲁木齐': ('新疆', '乌鲁木齐'),
    '拉萨': ('西藏', '拉萨'),
    '海口': ('海南', '海口'),
}

# 简单的进程内缓存：{缓存键: (过期时间戳, 结果)}
_CACHE: dict[str, tuple[float, dict]] = {}


def _split_city(raw: str) -> tuple[str, str]:
    """把前端传进来的城市解析成 (省, 市)。支持“四川 成都”“四川,成都”写法。"""
    city = raw.strip()
    for sep in (' ', '\t', ',', '，', '/', '-'):
        if sep in city:
            prov, place = (part.strip() for part in city.split(sep, 1))
            if prov and place:
                return prov, place
    return CITY_MAP.get(city, (city, city))


async def _fetch(province: str, place: str) -> dict:
    """请求上游接口，返回原始 JSON。网络与协议错误由调用方统一转换为 HTTP 状态码。"""
    params = {
        'id': settings.api_hz_id,
        'key': settings.api_hz_key,
        'sheng': province,
        'place': place,
        'format': 'json',
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get(API_URL, params=params)
        response.raise_for_status()
        return response.json()


def _unify(payload: dict, province: str, place: str) -> dict:
    """把上游字段整理成前端使用的统一结构。"""
    now = payload.get('nowinfo') or {}
    today = {
        'condition': payload.get('weather1'),
        'high': payload.get('wd1'),
        'low': payload.get('wd2'),
        'wind_direction': payload.get('winddirection1'),
        'wind_scale': payload.get('windleve1'),
    }
    # 上游只给出当天与次日的天气现象，气温只有一组，次日气温留空
    tomorrow = {
        'condition': payload.get('weather2'),
        'high': None,
        'low': None,
        'wind_direction': payload.get('winddirection2'),
        'wind_scale': payload.get('windleve2'),
    }

    return {
        'city': payload.get('name') or place,
        'province': payload.get('sheng') or province,
        'updated_at': payload.get('uptime'),
        'now': {
            'temperature': now.get('temperature'),
            'feels_like': now.get('feelst'),
            'humidity': now.get('humidity'),
            'wind_direction': now.get('windDirection'),
            'wind_scale': now.get('windScale'),
            'precipitation': now.get('precipitation'),
            'pressure': now.get('pressure'),
        },
        'today': today,
        'tomorrow': tomorrow,
        'alarms': [item.get('content') or item.get('title') for item in (payload.get('alarm') or []) if item],
    }


# 无需密钥的公开天气源。未列出的城市返回明确提示，避免错误匹配。
OPEN_METEO_CITIES = {
    '成都': (30.67, 104.07), '北京': (39.90, 116.41), '上海': (31.23, 121.47),
    '重庆': (29.56, 106.55), '广州': (23.13, 113.26), '深圳': (22.54, 114.06),
    '杭州': (30.27, 120.15), '武汉': (30.59, 114.31), '西安': (34.34, 108.94),
    '南京': (32.06, 118.80), '天津': (39.12, 117.20), '绵阳': (31.47, 104.75),
}

def _weather_label(code):
    if code == 0: return '晴'
    if code in (1, 2): return '多云'
    if code == 3: return '阴'
    if code in (45, 48): return '雾'
    if code in (51, 53, 55, 56, 57): return '毛毛雨'
    if code in (61, 63, 65, 66, 67, 80, 81, 82): return '雨'
    if code in (71, 73, 75, 77, 85, 86): return '雪'
    if code in (95, 96, 99): return '雷雨'
    return '天气状况未知'

async def _open_meteo(city):
    if city not in OPEN_METEO_CITIES:
        raise HTTPException(400, '暂不支持该城市，请输入成都、北京、上海等支持的城市')
    lat, lon = OPEN_METEO_CITIES[city]
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.get('https://api.open-meteo.com/v1/forecast', params={
                'latitude': lat, 'longitude': lon, 'current': 'temperature_2m,weather_code',
                'timezone': 'Asia/Shanghai', 'forecast_days': 1})
            res.raise_for_status()
            data = res.json()
        current = data['current']
        return {'city': city, 'province': None, 'updated_at': current.get('time'),
                'now': {'temperature': current.get('temperature_2m')},
                'today': {'condition': _weather_label(current.get('weather_code'))},
                'source': 'Open-Meteo'}
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        raise HTTPException(503, '天气服务暂时无法获取，请稍后再试')


@router.get('', response_model=Response[dict])
async def get_weather(city: str = Query('成都', description='城市名称，例如：成都、北京、四川 成都')):
    """查询指定城市的实时天气与今明两天概况。"""
    if not city or not city.strip():
        raise HTTPException(400, '城市不能为空')

    if not settings.api_hz_id or not settings.api_hz_key:
        return Response(data=await _open_meteo(city.strip()[:-1] if city.strip().endswith('市') else city.strip()))

    province, place = _split_city(city)
    cache_key = f'{province}/{place}'

    cached = _CACHE.get(cache_key)
    if cached and cached[0] > time.time():
        return Response(data=cached[1])

    try:
        payload = await _fetch(province, place)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, '天气服务暂时无法获取，请稍后再试')

    if payload.get('code') != 200:
        raise HTTPException(404, payload.get('msg') or '未找到该城市的天气数据')

    data = _unify(payload, province, place)
    _CACHE[cache_key] = (time.time() + settings.weather_cache_seconds, data)
    return Response(data=data)
