"""中文热点：读取百度热搜实时榜，链接指向百度搜索结果。"""
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException
from app.schemas import Response

router = APIRouter(prefix='/news', tags=['新闻'])
HOT_URL = 'https://top.baidu.com/api/board'


def extract_hotspots(payload, fetched_at):
    if not isinstance(payload, dict) or payload.get('success') is not True:
        raise ValueError('invalid response')
    cards = payload.get('data', {}).get('cards', [])
    if not isinstance(cards, list):
        raise ValueError('invalid cards')
    results = []
    for card in cards:
        if not isinstance(card, dict) or card.get('component') not in ('tabTextList', 'hotList'):
            continue
        for group in card.get('content', []):
            if not isinstance(group, dict):
                continue
            for item in (group.get('content') if isinstance(group.get('content'), list) else [group]):
                if not isinstance(item, dict) or item.get('isTop') is True:
                    continue
                title, url = item.get('word'), item.get('url')
                if not isinstance(title, str) or not title.strip() or not isinstance(url, str):
                    continue
                parsed = urlsplit(url)
                if parsed.scheme != 'https' or parsed.hostname not in ('m.baidu.com', 'www.baidu.com'):
                    continue
                results.append({'title': title.strip(), 'source': '百度热搜', 'published_at': None,
                                'fetched_at': fetched_at, 'url': url, 'rank': item.get('index'),
                                'summary': item.get('desc') if isinstance(item.get('desc'), str) else None})
                if len(results) >= 10:
                    return results
    if not results:
        raise ValueError('no hotspots')
    return results


@router.get('', response_model=Response[list[dict]])
async def get_news():
    """返回百度实时热搜话题；链接为搜索结果，抓取时间不代表发布时间。"""
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
            response = await client.get(HOT_URL, params={'platform': 'pc', 'tab': 'realtime'}, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
            response.raise_for_status()
            fetched_at = datetime.now(timezone.utc).isoformat()
            articles = extract_hotspots(response.json(), fetched_at)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=503, detail='热点暂时无法获取，请稍后重试')
    return Response(data=articles)
