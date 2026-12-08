"""中文热点：读取百度热搜实时榜（兼容 rankList / tabTextList / hotList），并配备今日头条热榜备用源与服务端缓存。"""
from datetime import datetime, timezone
import time
from urllib.parse import quote, urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.schemas import Response

router = APIRouter(prefix='/news', tags=['新闻'])
HOT_URL = 'https://top.baidu.com/api/board'
TOUTIAO_HOT_URL = 'https://www.toutiao.com/hot-event/hot-board/'
BROWSER_UA = (
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
)

# (过期单调时间戳, 新闻列表)
_NEWS_CACHE: tuple[float, list[dict]] | None = None


def clear_cache() -> None:
    global _NEWS_CACHE
    _NEWS_CACHE = None


def extract_hotspots(payload, fetched_at):
    if not isinstance(payload, dict) or payload.get('success') is not True:
        raise ValueError('invalid response')
    cards = payload.get('data', {}).get('cards', [])
    if not isinstance(cards, list):
        raise ValueError('invalid cards')
    results = []
    for card in cards:
        if not isinstance(card, dict) or card.get('component') not in ('rankList', 'tabTextList', 'hotList'):
            continue
        for group in card.get('content', []):
            if not isinstance(group, dict):
                continue
            items = group.get('content') if isinstance(group.get('content'), list) else [group]
            for item in items:
                if not isinstance(item, dict) or item.get('isTop') is True:
                    continue
                title = item.get('word') or item.get('query')
                raw_url = item.get('url') or item.get('appUrl') or item.get('rawUrl')
                if not isinstance(title, str) or not title.strip() or not isinstance(raw_url, str):
                    continue
                url = 'https://' + raw_url[7:] if raw_url.startswith('http://') else raw_url
                parsed = urlsplit(url)
                if parsed.scheme != 'https' or parsed.hostname not in ('m.baidu.com', 'www.baidu.com'):
                    continue
                summary = item.get('desc') if isinstance(item.get('desc'), str) and item.get('desc').strip() else None
                results.append({
                    'title': title.strip(),
                    'source': '百度热搜',
                    'published_at': None,
                    'fetched_at': fetched_at,
                    'url': url,
                    'rank': item.get('index'),
                    'summary': summary.strip() if summary else None,
                })
                if len(results) >= 10:
                    return results
    if not results:
        raise ValueError('no hotspots')
    return results


def _extract_toutiao(payload, fetched_at) -> list[dict]:
    items = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError('invalid fallback response')
    results = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        title = item.get('Title')
        if not isinstance(title, str) or not title.strip():
            continue
        url = f"https://www.baidu.com/s?wd={quote(title.strip())}"
        raw_link = item.get('Url')
        if isinstance(raw_link, str):
            parsed = urlsplit(raw_link)
            if parsed.scheme == 'https' and parsed.hostname in ('www.toutiao.com', 'm.toutiao.com'):
                url = raw_link
        results.append({
            'title': title.strip(),
            'source': '今日热榜',
            'published_at': None,
            'fetched_at': fetched_at,
            'url': url,
            'rank': idx + 1,
            'summary': None,
        })
        if len(results) >= 10:
            break
    if not results:
        raise ValueError('no fallback hotspots')
    return results


async def _fetch_articles() -> list[dict]:
    fetched_at = datetime.now(timezone.utc).isoformat()
    headers = {'User-Agent': BROWSER_UA, 'Accept': 'application/json'}
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, trust_env=False) as client:
        try:
            response = await client.get(HOT_URL, params={'platform': 'pc', 'tab': 'realtime'}, headers=headers)
            response.raise_for_status()
            return extract_hotspots(response.json(), fetched_at)
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            fallback = await client.get(TOUTIAO_HOT_URL, params={'origin': 'toutiao_pc'}, headers=headers)
            fallback.raise_for_status()
            return _extract_toutiao(fallback.json(), fetched_at)


@router.get('', response_model=Response[list[dict]])
async def get_news(refresh: bool = Query(False, description='为 true 时跳过缓存重新抓取')):
    """返回中文实时热搜话题；默认缓存 5 分钟以加快加载并降低上游请求频率。"""
    global _NEWS_CACHE
    now = time.monotonic()
    if not refresh and settings.news_cache_seconds > 0 and _NEWS_CACHE and _NEWS_CACHE[0] > now:
        return Response(data=_NEWS_CACHE[1])

    try:
        articles = await _fetch_articles()
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        if _NEWS_CACHE is not None and not refresh:
            return Response(data=_NEWS_CACHE[1])
        raise HTTPException(status_code=503, detail='热点暂时无法获取，请稍后重试')

    if settings.news_cache_seconds > 0:
        _NEWS_CACHE = (now + settings.news_cache_seconds, articles)
    return Response(data=articles)
