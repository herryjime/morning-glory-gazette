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
