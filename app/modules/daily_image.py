"""成员五：每日图片模块。

提供今日图片与随机图片接口，图片全部为站内资源，按北京时间日期稳定选取。

数据来源：`app/static/images/` 下的插画由项目自行绘制（分层 SVG，
不含任何第三方素材），以 CC0 1.0 公共领域贡献声明发布，详见
`app/static/images/NOTICE.md`。因此 author 为本项目作者名，
source_url 指向本仓库，两者均非必填，缺省时为 null。
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.schemas import Response

router = APIRouter(prefix='/image', tags=['每日图片'])

# 北京时间固定 UTC+8，无夏令时。
BEIJING_TZ = timezone(timedelta(hours=8))
IMAGE_PREFIX = '/static/images'
MAX_IMAGE_BYTES = 2 * 1024 * 1024
ALLOWED_IMAGE_SUFFIXES = ('.svg', '.jpg', '.jpeg', '.png', '.webp')
STATIC_IMAGES_DIR = Path(__file__).resolve().parent.parent / 'static' / 'images'


class ImageInfo(BaseModel):
    """图片卡片数据。没有作者或来源时使用 null，不用空字符串冒充。"""

    title: str
    image_url: str
    author: Optional[str] = None
    source_url: Optional[str] = None


# 图片清单：新增图片时同步登记标题、作者与来源。
IMAGE_CATALOG: list[dict] = [
    {'file': 'dawn.svg', 'title': '晨间的山与日出', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
    {'file': 'lake.svg', 'title': '湖面上的第一缕光', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
    {'file': 'forest.svg', 'title': '雾气里的松林', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
    {'file': 'dunes.svg', 'title': '沙丘上的晴空', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
    {'file': 'harbor.svg', 'title': '清晨的港口', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
    {'file': 'field.svg', 'title': '稻田里的薄雾', 'author': '晨光早报项目组', 'source_url': 'https://gitee.com/herryjime/morning-glory-gazette'},
]


# ---------------------------------------------------------------- 工具函数

def beijing_today() -> date:
    """返回北京时间的“今天”，与服务器时区无关，避免部署在 UTC 机器上错一天。"""
    return datetime.now(BEIJING_TZ).date()


def is_safe_image_url(url: Optional[str]) -> bool:
    """只允许站内 /static/images/ 下的图片，或可信的 http/https 链接。"""
    if not url or not isinstance(url, str):
        return False
    if url.startswith('/'):
        # 只放行本站图片目录，排除 ".." 越权和协议相对地址 "//evil.com"。
        if not url.startswith(IMAGE_PREFIX + '/') or '..' in url or url[1:2] == '/':
            return False
        target = (STATIC_IMAGES_DIR / url[len(IMAGE_PREFIX) + 1:]).resolve()
        try:
            target.relative_to(STATIC_IMAGES_DIR.resolve())
        except ValueError:
            return False
        return target.is_file() and target.stat().st_size <= MAX_IMAGE_BYTES
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)


def is_safe_source_url(url: Optional[str]) -> bool:
    """来源链接只需是可信的 http/https 链接，用于署名跳转。"""
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)


def available_images() -> list[dict]:
    """过滤掉文件缺失、体积异常或路径不合法的条目，保证接口不下发破图地址。"""
    result = []
    for item in IMAGE_CATALOG:
        url = f"{IMAGE_PREFIX}/{item['file']}"
        if item['file'].lower().endswith(ALLOWED_IMAGE_SUFFIXES) and is_safe_image_url(url):
            result.append({**item, 'image_url': url})
    return result


def to_payload(item: dict) -> ImageInfo:
    """只暴露约定字段，避免把内部文件名等细节泄漏出去。"""
    return ImageInfo(
        title=item.get('title') or '晨光一景',
        image_url=item['image_url'],
        author=item.get('author') or None,
        source_url=item.get('source_url') if is_safe_source_url(item.get('source_url')) else None,
    )


def pick_by_date(day: date, images: list[dict]) -> dict:
    """按日期稳定选图：同一天多次请求结果一致，跨天自然轮换。"""
    return images[day.toordinal() % len(images)]


# ---------------------------------------------------------------- 接口

@router.get('/today', response_model=Response[ImageInfo], summary='获取今日图片')
def get_today_image() -> Response[ImageInfo]:
    """按北京时间日期稳定返回当天图片；无可用图片时返回 503，前端展示备用画面。"""
    images = available_images()
    if not images:
        raise HTTPException(status_code=503, detail='图片资源暂不可用，请稍后再试')
    return Response(data=to_payload(pick_by_date(beijing_today(), images)))


@router.get('/random', response_model=Response[ImageInfo], summary='获取随机图片')
def get_random_image(
    exclude: Optional[str] = Query(
        default=None,
        max_length=255,
        description='上一张图片的 image_url，传入时尽量避开，用于“换一张”不重复',
    ),
) -> Response[ImageInfo]:
    """随机返回一张图片，可排除当前图片；只有一张可用时仍返回该图。"""
    images = available_images()
    if not images:
        raise HTTPException(status_code=503, detail='图片资源暂不可用，请稍后再试')
    # exclude 可能传完整 URL 或站内路径，统一取 path 再比较。
    exclude_path = urlparse(exclude).path if exclude else None
    candidates = [item for item in images if item['image_url'] != exclude_path] or images
    return Response(data=to_payload(random.choice(candidates)))

_discover_cache: dict[int, tuple[float, list[ImageInfo]]] = {}


async def _http_get_json(url: str, *, params: dict, headers: Optional[dict] = None, timeout: float = 5.0):
    """优先使用默认网络环境请求；若本机代理失效导致连接错误，自动直连重试一次。"""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()
    except httpx.TransportError:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()


@router.get('/discover', response_model=Response[ImageInfo], summary='探索更多图片')
async def discover_image(
    exclude: Optional[str] = Query(default=None, max_length=255),
    daily: bool = Query(default=False, description='为 true 时按北京时间稳定返回今日精选在线图片'),
) -> Response[ImageInfo]:
    """优先从 Lorem Picsum 获取图片；服务不可用时回退站内插画。"""
    import time
    import httpx
    try:
        ordinal = beijing_today().toordinal()
        page = (ordinal % 10) + 1 if daily else random.randint(1, 10)
        now = time.monotonic()
        cached = _discover_cache.get(page)
        if cached and now - cached[0] < 3600:
            choices = cached[1]
        else:
            items = await _http_get_json('https://picsum.photos/v2/list', params={'page': page, 'limit': 50}, timeout=5.0)
            if not isinstance(items, list):
                raise ValueError('invalid response')
            choices = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                photo_id = item.get('id')
                if not isinstance(photo_id, str) or not photo_id.isdigit():
                    continue
                image_url = f'https://picsum.photos/id/{photo_id}/800/533'
                source = item.get('url')
                parsed_source = urlparse(source) if isinstance(source, str) else None
                if not parsed_source or parsed_source.scheme != 'https' or parsed_source.hostname not in ('unsplash.com', 'www.unsplash.com'):
                    continue
                choices.append(ImageInfo(title='今日精选摄影' if daily else '发现一张照片', image_url=image_url,
                                         author=item.get('author') if isinstance(item.get('author'), str) else None,
                                         source_url=source))
            if choices:
                _discover_cache.clear()
                _discover_cache[page] = (now, choices)
        filtered = [c for c in choices if c.image_url != exclude] if exclude else choices
        pool = filtered or choices
        if pool:
            picked = pool[ordinal % len(pool)] if (daily and not exclude) else random.choice(pool)
            return Response(data=picked)
    except (httpx.HTTPError, ValueError, TypeError):
        pass
    return get_today_image() if (daily and not exclude) else get_random_image(exclude=exclude)

# 地点主题为人工整理的搜索词；搜索结果不保证拍摄地点完全准确。
DESTINATIONS = [
    {'country': '中国', 'place': '桂林', 'query': 'Guilin China landscape', 'description': '桂林以喀斯特山水景观闻名。'},
    {'country': '日本', 'place': '富士山', 'query': 'Mount Fuji Japan landscape', 'description': '富士山位于日本本州中部。'},
    {'country': '意大利', 'place': '多洛米蒂山', 'query': 'Dolomites Italy landscape', 'description': '多洛米蒂山位于意大利北部的阿尔卑斯山区。'},
    {'country': '挪威', 'place': '罗弗敦群岛', 'query': 'Lofoten Norway landscape', 'description': '罗弗敦群岛位于挪威北部，以山海景观闻名。'},
    {'country': '新西兰', 'place': '米尔福德峡湾', 'query': 'Milford Sound New Zealand landscape', 'description': '米尔福德峡湾位于新西兰南岛峡湾国家公园。'},
    {'country': '加拿大', 'place': '班夫国家公园', 'query': 'Banff National Park Canada landscape', 'description': '班夫国家公园位于加拿大落基山脉。'},
]
_destination_cache = {}


async def destination_photos(destination, key):
    """服务端保存密钥，缓存搜索结果一小时；不将查询结果当作已核实拍摄地。"""
    import time
    cache_key = (destination['query'], key)
    cached = _destination_cache.get(cache_key)
    if cached and time.monotonic() - cached[0] < 3600:
        return cached[1]
    payload = await _http_get_json(
        'https://api.unsplash.com/search/photos',
        params={'query': destination['query'], 'orientation': 'landscape', 'per_page': 20},
        headers={'Authorization': f'Client-ID {key}', 'Accept-Version': 'v1'},
        timeout=6.0,
    )
    results = payload.get('results', []) if isinstance(payload, dict) else []
    if not isinstance(results, list):
        raise ValueError('invalid response')
    photos = []
    for photo in results:
        if not isinstance(photo, dict):
            continue
        urls = photo.get('urls') or {}; user = photo.get('user') or {}; links = user.get('links') or {}
        image_url = urls.get('regular'); profile = links.get('html'); photo_page = (photo.get('links') or {}).get('html')
        def allowed(url, hosts):
            if not isinstance(url, str): return False
            parsed = urlparse(url)
            return parsed.scheme == 'https' and parsed.hostname in hosts
        if not (allowed(image_url, {'images.unsplash.com'}) and allowed(profile, {'unsplash.com', 'www.unsplash.com'}) and allowed(photo_page, {'unsplash.com', 'www.unsplash.com'})):
            continue
        if not isinstance(user.get('name'), str) or not user['name'].strip():
            continue
        photos.append({'image_url': image_url, 'author': user['name'].strip(), 'author_url': profile,
                       'source_url': photo_page})
    if not photos:
        raise ValueError('no usable photos')
    _destination_cache.clear()
    _destination_cache[cache_key] = (time.monotonic(), photos)
    return photos


@router.get('/destination', summary='今日地点主题图片')
async def destination_image(exclude: Optional[str] = Query(default=None, max_length=2048)):
    """今日地点按北京时间选取；换图仍使用同一地点的搜索结果。"""
    import httpx
    from app.config import settings
    destination = DESTINATIONS[beijing_today().toordinal() % len(DESTINATIONS)]
    key = settings.unsplash_access_key.strip()
    if not key:
        raise HTTPException(status_code=503, detail='尚未配置 Unsplash 密钥，暂无法获取地点照片')
    try:
        photos = await destination_photos(destination, key)
        available = [p for p in photos if p['image_url'] != exclude] or photos
        photo = random.choice(available) if exclude else photos[0]
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=503, detail='地点照片暂时无法获取，请稍后重试')
    return Response(data={**photo, 'title': f"{destination['country']} · {destination['place']}",
                          'description': destination['description'], 'notice': '按地点关键词搜索，拍摄地请以图片来源为准',
                          'provider': 'Unsplash'})
