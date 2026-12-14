"""每日天气模块。

支持两种上游模式：
1. 配置 APIHZ_ID / APIHZ_KEY 时调用接口盒子城市天气预报接口；
2. 无密钥模式下调用 Open-Meteo 实时与当日高低温度接口，并结合 Open-Meteo 地理编码接口
   支持全国及全球任意城市的中文/英文检索，同时配备进程内缓存与上限淘汰机制。
"""

import asyncio
import math
import re
import time
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.schemas import Response

router = APIRouter(prefix='/weather', tags=['天气模块'])

API_URL = 'https://cn.apihz.cn/api/tianqi/tqyb.php'
OPEN_METEO_FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
OPEN_METEO_AIR_QUALITY_URL = 'https://air-quality-api.open-meteo.com/v1/air-quality'
OPEN_METEO_GEOCODE_URL = 'https://geocoding-api.open-meteo.com/v1/search'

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

# 简单的进程内缓存：{缓存键: (过期时间戳, 结果)}，最多保留 128 条；_STALE_CACHE 用于上游临时限流时兜底
MAX_CACHE_SIZE = 128
_CACHE: dict[str, tuple[float, dict]] = {}
_STALE_CACHE: dict[str, dict] = {}
_GEO_CACHE: dict[str, tuple[float, float, str, str | None]] = {}


def _clean_region(value: str, suffixes: tuple[str, ...]) -> str:
    """去掉长度大于 2 的行政区后缀（如“成都市”->“成都”，“四川省”->“四川”），保留“芒市”等双字市名。"""
    text = value.strip()
    for suffix in suffixes:
        if len(text) > 2 and text.endswith(suffix):
            return text[:-len(suffix)]
    return text


def _split_city(raw: str) -> tuple[str, str]:
    """把前端传进来的城市解析成 (省, 市)。支持“四川 成都”“四川省,成都市”等写法。"""
    city = raw.strip()
    for sep in (' ', '\t', ',', '，', '/', '-'):
        if sep in city:
            parts = [part.strip() for part in city.split(sep) if part.strip()]
            if len(parts) >= 2:
                prov = _clean_region(parts[0], ('省', '市', '自治区', '特别行政区'))
                place = _clean_region(parts[-1], ('市',))
                if prov and place:
                    return prov, place
    cleaned = _clean_region(city, ('市',))
    return CITY_MAP.get(cleaned, (cleaned, cleaned))


def _get_cached(key: str) -> dict | None:
    if settings.weather_cache_seconds <= 0:
        return None
    cached = _CACHE.get(key)
    if cached and cached[0] > time.time():
        return cached[1]
    if cached:
        _CACHE.pop(key, None)
    return None


def _set_cached(key: str, data: dict) -> None:
    if settings.weather_cache_seconds <= 0:
        return
    now = time.time()
    expired = [k for k, (exp, _) in _CACHE.items() if exp <= now]
    for k in expired:
        _CACHE.pop(k, None)
    if key not in _CACHE and len(_CACHE) >= MAX_CACHE_SIZE:
        oldest_key = min(_CACHE, key=lambda k: _CACHE[k][0])
        _CACHE.pop(oldest_key, None)
    _CACHE[key] = (now + settings.weather_cache_seconds, data)
    if len(_STALE_CACHE) >= MAX_CACHE_SIZE:
        _STALE_CACHE.pop(next(iter(_STALE_CACHE)), None)
    _STALE_CACHE[key] = data


async def _fetch(province: str, place: str) -> dict:
    """请求上游接口，返回原始 JSON。网络与协议错误由调用方统一转换为 HTTP 状态码。"""
    params = {
        'id': settings.api_hz_id,
        'key': settings.api_hz_key,
        'sheng': province,
        'place': place,
        'format': 'json',
    }
    async with httpx.AsyncClient(timeout=8.0, trust_env=False) as client:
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
    tomorrow = {
        'condition': payload.get('weather2'),
        'high': None,
        'low': None,
        'wind_direction': payload.get('winddirection2'),
        'wind_scale': payload.get('windleve2'),
    }

    raw_aqi = payload.get('aqi') or now.get('aqi')
    air_quality = _aqi_summary(int(float(raw_aqi))) if str(raw_aqi or '').replace('.', '', 1).isdigit() else None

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
        'air_quality': air_quality,
        'alarms': [item.get('content') or item.get('title') for item in (payload.get('alarm') or []) if item],
    }


# 常用城市坐标直查表（首屏 12 城免地理编码请求，响应更快）；其余任意城市自动走 Open-Meteo Geocoding。
OPEN_METEO_CITIES: dict[str, tuple[float, float]] = {
    '成都': (30.67, 104.07), '北京': (39.90, 116.41), '上海': (31.23, 121.47),
    '重庆': (29.56, 106.55), '广州': (23.13, 113.26), '深圳': (22.54, 114.06),
    '杭州': (30.27, 120.15), '武汉': (30.59, 114.31), '西安': (34.34, 108.94),
    '南京': (32.06, 118.80), '天津': (39.12, 117.20), '绵阳': (31.47, 104.75),
}


def _weather_label(code) -> str:
    if code == 0: return '晴'
    if code in (1, 2): return '多云'
    if code == 3: return '阴'
    if code in (45, 48): return '雾'
    if code in (51, 53, 55, 56, 57): return '毛毛雨'
    if code in (61, 63, 65, 66, 67, 80, 81, 82): return '雨'
    if code in (71, 73, 75, 77, 85, 86): return '雪'
    if code in (95, 96, 99): return '雷雨'
    return '天气状况未知'


async def _resolve_coordinates(city: str) -> tuple[float, float, str, str | None]:
    """返回 (lat, lon, 标准城市名, 省份/地区)。常用城市直接命中本地坐标，其他城市走免费地理编码。"""
    if city in OPEN_METEO_CITIES:
        lat, lon = OPEN_METEO_CITIES[city]
        prov = CITY_MAP[city][0] if city in CITY_MAP else None
        return lat, lon, city, prov
    if city in _GEO_CACHE:
        return _GEO_CACHE[city]
    try:
        async with httpx.AsyncClient(timeout=6.0, trust_env=False) as client:
            res = await client.get(
                OPEN_METEO_GEOCODE_URL,
                params={'name': city, 'count': 5, 'language': 'zh', 'format': 'json'},
            )
            res.raise_for_status()
            payload = res.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, '城市定位服务暂时无法访问，请稍后再试')

    results = payload.get('results') if isinstance(payload, dict) else None
    if not isinstance(results, list) or not results:
        raise HTTPException(404, '没有找到该城市，请检查输入名称')

    # 优先选择中国境内的匹配结果（若存在），否则取第一条
    picked = next((r for r in results if isinstance(r, dict) and r.get('country_code') == 'CN'), results[0])
    if not isinstance(picked, dict) or picked.get('latitude') is None or picked.get('longitude') is None:
        raise HTTPException(404, '没有找到该城市的坐标数据')

    lat = float(picked['latitude'])
    lon = float(picked['longitude'])
    raw_name = str(picked.get('name') or city).strip()
    resolved_city = _clean_region(raw_name, ('市',))
    admin1 = str(picked.get('admin1') or '').strip() or None
    info = (lat, lon, resolved_city, admin1)
    if len(_GEO_CACHE) >= 256:
        _GEO_CACHE.pop(next(iter(_GEO_CACHE)), None)
    _GEO_CACHE[city] = info
    return info


# 中国《环境空气质量指数（AQI）技术规定》（HJ 633-2012）浓度限值折算表
_CN_IAQI_TABLES: dict[str, tuple[list[tuple[float, int]], float]] = {
    'pm2_5': ([(0, 0), (35, 50), (75, 100), (115, 150), (150, 200), (250, 300), (350, 400), (500, 500)], 1.0),
    'pm10': ([(0, 0), (50, 50), (150, 100), (250, 150), (350, 200), (420, 300), (500, 400), (600, 500)], 1.0),
    'sulphur_dioxide': ([(0, 0), (150, 50), (500, 100), (650, 150), (800, 200)], 1.0),
    'nitrogen_dioxide': ([(0, 0), (100, 50), (200, 100), (700, 150), (1200, 200), (2340, 300), (3090, 400), (3840, 500)], 1.0),
    'ozone': ([(0, 0), (160, 50), (200, 100), (300, 150), (400, 200), (800, 300), (1000, 400), (1200, 500)], 1.0),
    # Open-Meteo 一氧化碳单位为 μg/m³，国标限值单位为 mg/m³（除以 1000）
    'carbon_monoxide': ([(0, 0), (5, 50), (10, 100), (35, 150), (60, 200), (90, 300), (120, 400), (150, 500)], 0.001),
}


def _calc_iaqi(value: float, breakpoints: list[tuple[float, int]]) -> int:
    if value <= 0:
        return 0
    for i in range(len(breakpoints) - 1):
        bp_lo, i_lo = breakpoints[i]
        bp_hi, i_hi = breakpoints[i + 1]
        if value <= bp_hi:
            return math.ceil((i_hi - i_lo) / (bp_hi - bp_lo) * (value - bp_lo) + i_lo)
    return breakpoints[-1][1]


def _aqi_summary(aqi: int, pm2_5: float | None = None, pm10: float | None = None) -> dict:
    if aqi <= 50:
        level, category = '优', 'good'
    elif aqi <= 100:
        level, category = '良', 'fair'
    elif aqi <= 150:
        level, category = '轻度污染', 'lightly'
    elif aqi <= 200:
        level, category = '中度污染', 'moderately'
    elif aqi <= 300:
        level, category = '重度污染', 'heavily'
    else:
        level, category = '严重污染', 'severely'
    return {
        'aqi': aqi,
        'level': level,
        'category': category,
        'pm2_5': round(pm2_5, 1) if pm2_5 is not None else None,
        'pm10': round(pm10, 1) if pm10 is not None else None,
    }


def _parse_air_quality(payload: dict | None) -> dict | None:
    if not isinstance(payload, dict):
        return None
    current = payload.get('current')
    if not isinstance(current, dict):
        return None
    iaqis: list[int] = []
    for field, (table, scale) in _CN_IAQI_TABLES.items():
        raw = current.get(field)
        if isinstance(raw, (int, float)):
            iaqis.append(_calc_iaqi(float(raw) * scale, table))
    pm2_5 = float(current['pm2_5']) if isinstance(current.get('pm2_5'), (int, float)) else None
    pm10 = float(current['pm10']) if isinstance(current.get('pm10'), (int, float)) else None
    if iaqis:
        return _aqi_summary(max(iaqis), pm2_5=pm2_5, pm10=pm10)
    us_aqi = current.get('us_aqi')
    if isinstance(us_aqi, (int, float)):
        return _aqi_summary(int(round(float(us_aqi))), pm2_5=pm2_5, pm10=pm10)
    return None


async def _fetch_air_quality(client: httpx.AsyncClient, lat: float, lon: float) -> dict | None:
    """获取空气质量；若空气质量子服务超时或不可用，返回 None 不影响主天气展示。"""
    try:
        res = await client.get(
            OPEN_METEO_AIR_QUALITY_URL,
            params={
                'latitude': lat,
                'longitude': lon,
                'current': 'pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone,us_aqi',
                'timezone': 'Asia/Shanghai',
            },
        )
        res.raise_for_status()
        return _parse_air_quality(res.json())
    except (httpx.HTTPError, ValueError, TypeError):
        return None


async def _open_meteo(city: str) -> dict:
    lat, lon, resolved_city, province = await _resolve_coordinates(city)
    try:
        async with httpx.AsyncClient(timeout=8.0, trust_env=False) as client:
            forecast_task = client.get(
                OPEN_METEO_FORECAST_URL,
                params={
                    'latitude': lat,
                    'longitude': lon,
                    'current': 'temperature_2m,weather_code',
                    'daily': 'temperature_2m_max,temperature_2m_min',
                    'timezone': 'Asia/Shanghai',
                    'forecast_days': 1,
                },
            )
            aq_task = _fetch_air_quality(client, lat, lon)
            res, air_quality = await asyncio.gather(forecast_task, aq_task)
            res.raise_for_status()
            data = res.json()
        current = data['current']
        daily = data.get('daily') or {}
        highs = daily.get('temperature_2m_max') or []
        lows = daily.get('temperature_2m_min') or []
        return {
            'city': resolved_city,
            'province': province,
            'updated_at': current.get('time'),
            'now': {'temperature': current.get('temperature_2m')},
            'today': {
                'condition': _weather_label(current.get('weather_code')),
                'high': round(highs[0]) if highs and highs[0] is not None else None,
                'low': round(lows[0]) if lows and lows[0] is not None else None,
            },
            'air_quality': air_quality,
            'source': 'Open-Meteo',
        }
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        raise HTTPException(503, '天气服务暂时无法获取，请稍后再试')


def _translate_wttr_condition(text: str) -> str:
    """将 wttr.in 可能返回的英文天气描述统一映射为中文，避免前端出现英文天气。"""
    raw = (text or '').strip()
    if not raw:
        return '天气状况未知'
    # 如果已经包含中文字符，直接返回
    if any('\u4e00' <= ch <= '\u9fff' for ch in raw):
        return raw
    low = raw.lower()
    if 'thunder' in low or 'storm' in low:
        return '雷雨'
    if 'snow' in low or 'blizzard' in low or 'sleet' in low or 'ice' in low:
        return '雪'
    if 'drizzle' in low:
        return '毛毛雨'
    if 'rain' in low or 'shower' in low:
        return '雨'
    if 'fog' in low or 'mist' in low or 'haze' in low:
        return '雾'
    if 'overcast' in low:
        return '阴'
    if 'partly cloudy' in low or 'cloudy' in low or 'cloud' in low:
        return '多云'
    if 'sunny' in low or 'clear' in low:
        return '晴'
    return raw


async def _wttr_weather(city: str) -> dict:
    """备用免费天气源（wttr.in）：当 Open-Meteo 在云平台共享 IP 下被限流时自动接管。"""
    try:
        async with httpx.AsyncClient(timeout=8.0, trust_env=False, follow_redirects=True) as client:
            res = await client.get(
                f'https://wttr.in/{quote(city)}',
                params={'format': 'j1', 'lang': 'zh'},
                headers={'User-Agent': 'curl/8.0'},
            )
            res.raise_for_status()
            payload = res.json()
        current = (payload.get('current_condition') or [{}])[0]
        today_w = (payload.get('weather') or [{}])[0]
        desc_zh = ((current.get('lang_zh') or [{}])[0]).get('value')
        desc_en = ((current.get('weatherDesc') or [{}])[0]).get('value')
        condition = _translate_wttr_condition(desc_zh or desc_en or '')
        temp_c = current.get('temp_C')
        max_c = today_w.get('maxtempC')
        min_c = today_w.get('mintempC')
        return {
            'city': city,
            'province': CITY_MAP[city][0] if city in CITY_MAP else None,
            'updated_at': current.get('localObsDateTime') or current.get('observation_time'),
            'now': {'temperature': float(temp_c) if temp_c is not None else None},
            'today': {
                'condition': condition,
                'high': round(float(max_c)) if max_c is not None else None,
                'low': round(float(min_c)) if min_c is not None else None,
            },
            'air_quality': None,
            'source': 'wttr.in',
        }
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        raise HTTPException(503, '天气服务暂时无法获取，请稍后再试')


_QWEATHER_CITY_CACHE: dict[str, tuple[str, str, str | None, float, float]] = {}


def _qweather_base_url() -> str:
    host = settings.qweather_host.strip().rstrip('/')
    if not host:
        return ''
    if not host.startswith('http://') and not host.startswith('https://'):
        return f'https://{host}'
    return host


async def _qweather_lookup(
    client: httpx.AsyncClient, base: str, headers: dict, city: str
) -> tuple[str, str, str | None, float, float]:
    if city in _QWEATHER_CITY_CACHE:
        return _QWEATHER_CITY_CACHE[city]
    res = await client.get(f'{base}/geo/v2/city/lookup', params={'location': city, 'number': 1}, headers=headers)
    res.raise_for_status()
    payload = res.json()
    if payload.get('code') != '200' or not payload.get('location'):
        raise HTTPException(404, '没有找到该城市，请检查输入名称')
    loc = payload['location'][0]
    lat_default, lon_default = OPEN_METEO_CITIES.get(city, (30.67, 104.07))
    info = (
        str(loc['id']),
        _clean_region(str(loc.get('name') or city), ('市',)),
        str(loc.get('adm1') or '').strip() or None,
        float(loc['lat']) if loc.get('lat') is not None else lat_default,
        float(loc['lon']) if loc.get('lon') is not None else lon_default,
    )
    if len(_QWEATHER_CITY_CACHE) >= 256:
        _QWEATHER_CITY_CACHE.pop(next(iter(_QWEATHER_CITY_CACHE)), None)
    _QWEATHER_CITY_CACHE[city] = info
    return info


def _parse_qweather_air_v1(payload: dict) -> dict | None:
    """解析和风天气 Air Quality v1 (/airquality/v1/current/{lat}/{lon}) 的中国生态环境部 cn-mee 官方 AQI。"""
    if not isinstance(payload, dict):
        return None
    indexes = payload.get('indexes')
    if not isinstance(indexes, list) or not indexes:
        return None
    chosen = next(
        (item for item in indexes if isinstance(item, dict) and str(item.get('code', '')).startswith('cn-mee')),
        indexes[0] if isinstance(indexes[0], dict) else None,
    )
    if not isinstance(chosen, dict) or chosen.get('aqi') is None:
        return None
    aqi_val = int(round(float(chosen['aqi'])))
    pm25_val, pm10_val = None, None
    for pol in payload.get('pollutants') or []:
        if not isinstance(pol, dict):
            continue
        val = (pol.get('concentration') or {}).get('value')
        if not isinstance(val, (int, float)):
            continue
        if pol.get('code') == 'pm2p5':
            pm25_val = float(val)
        elif pol.get('code') == 'pm10':
            pm10_val = float(val)
    return _aqi_summary(aqi_val, pm2_5=pm25_val, pm10=pm10_val)


async def _qweather_weather(city: str) -> dict:
    """和风天气官方实测接口（对接中国气象局 + 中国环境监测总站 cn-mee 实测 AQI）。"""
    base = _qweather_base_url()
    headers = {'X-QW-Api-Key': settings.qweather_key.strip()}
    try:
        async with httpx.AsyncClient(timeout=8.0, trust_env=False) as client:
            loc_id, resolved_city, province, lat, lon = await _qweather_lookup(client, base, headers, city)
            now_task = client.get(f'{base}/v7/weather/now', params={'location': loc_id}, headers=headers)
            daily_task = client.get(f'{base}/v7/weather/3d', params={'location': loc_id}, headers=headers)
            air_v1_task = client.get(
                f'{base}/airquality/v1/current/{lat:.2f}/{lon:.2f}',
                params={'lang': 'zh'},
                headers=headers,
            )
            now_res, daily_res, air_res = await asyncio.gather(now_task, daily_task, air_v1_task, return_exceptions=True)

            if isinstance(now_res, Exception):
                raise now_res
            now_res.raise_for_status()
            now_payload = now_res.json()
            if now_payload.get('code') != '200':
                raise ValueError('qweather now failed')
            now_info = now_payload.get('now') or {}

            high, low = None, None
            if not isinstance(daily_res, Exception):
                try:
                    daily_res.raise_for_status()
                    d_payload = daily_res.json()
                    if d_payload.get('code') == '200' and d_payload.get('daily'):
                        d0 = d_payload['daily'][0]
                        high = round(float(d0['tempMax'])) if d0.get('tempMax') is not None else None
                        low = round(float(d0['tempMin'])) if d0.get('tempMin') is not None else None
                except (httpx.HTTPError, ValueError, TypeError):
                    pass

            air_quality = None
            if not isinstance(air_res, Exception):
                try:
                    air_res.raise_for_status()
                    air_quality = _parse_qweather_air_v1(air_res.json())
                except (httpx.HTTPError, ValueError, TypeError):
                    pass
            if air_quality is None:
                air_quality = await _fetch_air_quality(client, lat, lon)

            return {
                'city': resolved_city,
                'province': province,
                'updated_at': now_payload.get('updateTime') or now_info.get('obsTime'),
                'now': {
                    'temperature': float(now_info['temp']) if now_info.get('temp') is not None else None,
                    'feels_like': float(now_info['feelsLike']) if now_info.get('feelsLike') is not None else None,
                    'humidity': float(now_info['humidity']) if now_info.get('humidity') is not None else None,
                },
                'today': {
                    'condition': now_info.get('text') or '天气状况未知',
                    'high': high,
                    'low': low,
                },
                'air_quality': air_quality,
                'source': '和风天气',
            }
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        raise HTTPException(503, '和风天气服务暂时无法获取，请稍后再试')


async def _resolve_city_weather(city: str, sem: asyncio.Semaphore | None = None) -> dict:
    """获取单个城市的天气字典（优先命中缓存；缓存未命中时可通过信号量限制上游并发）。"""
    if not city or not city.strip():
        raise HTTPException(400, '城市不能为空')

    province, place = _split_city(city)

    async def _with_sem(coro):
        if sem is None:
            return await coro
        async with sem:
            return await coro

    if settings.qweather_key.strip() and _qweather_base_url():
        cache_key = f'qweather/{place.lower()}'
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached
        try:
            data = await _with_sem(_qweather_weather(place))
            _set_cached(cache_key, data)
            if data.get('city'):
                _set_cached(f"qweather/{str(data['city']).lower()}", data)
            return data
        except HTTPException as exc:
            if exc.status_code != 503:
                raise

    if not settings.api_hz_id or not settings.api_hz_key:
        cache_key = f'open_meteo/{place.lower()}'
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached
        try:
            data = await _with_sem(_open_meteo(place))
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            try:
                data = await _with_sem(_wttr_weather(place))
            except HTTPException:
                stale = _STALE_CACHE.get(cache_key)
                if stale is not None:
                    return stale
                raise
        _set_cached(cache_key, data)
        if data.get('city'):
            _set_cached(f"open_meteo/{str(data['city']).lower()}", data)
        return data

    cache_key = f'{province}/{place}'
    cached = _get_cached(cache_key)
    if cached is not None:
        return cached

    try:
        payload = await _with_sem(_fetch(province, place))
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, '天气服务暂时无法获取，请稍后再试')

    if payload.get('code') != 200:
        raise HTTPException(404, payload.get('msg') or '未找到该城市的天气数据')

    data = _unify(payload, province, place)
    _set_cached(cache_key, data)
    return data


@router.get('', response_model=Response[dict])
async def get_weather(city: str = Query('成都', description='城市名称，例如：成都、桂林、四川 成都')):
    """查询指定城市的实时天气与今日概况。"""
    return Response(data=await _resolve_city_weather(city))


@router.get('/batch', response_model=Response[dict])
async def get_weather_batch(
    cities: str = Query(
        '成都,北京,上海,杭州,重庆,广州,深圳,武汉,西安,南京,天津,绵阳',
        max_length=600,
        description='逗号分隔的城市列表，单次最多 24 个城市',
    ),
):
    """批量查询多个城市天气，内部使用并发信号量控制上游请求峰值，避免触发云平台共享 IP 限流。"""
    parsed = [part.strip() for part in re.split(r'[,，]+', cities or '') if part.strip()]
    if not parsed:
        raise HTTPException(400, '城市列表不能为空')
    if len(parsed) > 24:
        raise HTTPException(400, '单次批量查询最多支持 24 个城市')

    sem = asyncio.Semaphore(3)

    async def _one(raw_city: str) -> dict:
        try:
            data = await _resolve_city_weather(raw_city, sem=sem)
            return {'query': raw_city, 'ok': True, 'data': data}
        except HTTPException as exc:
            return {'query': raw_city, 'ok': False, 'code': exc.status_code, 'message': str(exc.detail), 'data': None}

    items = await asyncio.gather(*(_one(c) for c in parsed))
    succeeded = sum(1 for item in items if item['ok'])
    return Response(data={'items': list(items), 'total': len(items), 'succeeded': succeeded})
