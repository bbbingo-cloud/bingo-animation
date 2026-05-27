"""Bilibili 番剧索引导入：把 B 站番剧库批量灌入本地 anime 表。"""
import json
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session
from sqlalchemy import text

from app.main import Anime, AnimeComment, Rating

INDEX_URL = "https://api.bilibili.com/pgc/season/index/result"
SEASON_URL = "https://api.bilibili.com/pgc/view/web/season"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/anime/",
    "Accept": "application/json",
}
TAG_ALIASES = {
    "萌系": "治愈",
    "萌": "治愈",
    "魔法少女": "魔法",
    "穿越": "异世界",
    "智斗": "悬疑",
    "推理": "悬疑",
    "刑侦": "悬疑",
    "武侠": "战斗",
    "竞技": "运动",
    "运动竞技": "运动",
    "特摄": "科幻",
    "机战": "科幻",
    "少儿": "少儿",
    "子供向": "少儿",
    "国创": "国产",
    "中国": "国产",
    "国产动画": "国产",
    "漫画": "漫画改",
    "漫改": "漫画改",
    "小说": "小说改",
    "轻小说": "小说改",
    "轻小说改": "小说改",
}
TAG_PRIORITY = {
    "热血": 1,
    "治愈": 2,
    "搞笑": 3,
    "恋爱": 4,
    "校园": 5,
    "奇幻": 6,
    "科幻": 7,
    "战斗": 8,
    "冒险": 9,
    "悬疑": 10,
    "日常": 11,
    "运动": 12,
    "音乐": 13,
    "美食": 14,
    "少儿": 15,
    "魔法": 16,
    "偶像": 17,
    "国产": 18,
    "异世界": 19,
    "历史": 20,
    "漫画改": 50,
    "小说改": 51,
    "游戏改": 52,
    "原创": 53,
    "剧场版": 54,
}
IGNORED_TAGS = {"B站番剧", "大会员", "会员", "付费", "独家", "限免", "免费", "抢先"}


def _get_json(url: str, timeout: int = 15) -> dict:
    req = Request(url, headers=HEADERS, method="GET")
    with urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def _parse_year(pub_time: str) -> int:
    try:
        return datetime.strptime(pub_time[:10], "%Y-%m-%d").year
    except Exception:
        return datetime.utcnow().year


def _parse_episodes(index_show: str, total: int) -> int:
    if isinstance(total, int) and total > 0:
        return total
    m = re.search(r"(\d+)", index_show or "")
    return int(m.group(1)) if m else 12


def _tag_values(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [x.strip() for x in re.split(r"[,，/、\s]+", value) if x.strip()]
    if isinstance(value, list):
        tags: list[str] = []
        for item in value:
            if isinstance(item, str):
                tags.append(item.strip())
            elif isinstance(item, dict):
                tags.append(str(item.get("name") or item.get("title") or "").strip())
        return [x for x in tags if x]
    return []


def _normalize_tags(brief: dict, detail: dict | None) -> str:
    raw: list[str] = []
    for source in (detail or {}, brief):
        for key in ("styles", "style", "style_name", "new_ep_tags"):
            raw.extend(_tag_values(source.get(key)))
    tags: list[str] = []
    for tag in raw:
        tag = TAG_ALIASES.get(tag, tag)
        if tag and tag not in tags and tag not in IGNORED_TAGS:
            tags.append(tag)
    tags.sort(key=lambda x: (TAG_PRIORITY.get(x, 100), x))
    return ",".join(tags[:8]) if tags else "动画"


def _build_anime(season_id: int, brief: dict, detail: dict | None) -> dict:
    title = (detail or {}).get("title") or brief.get("title") or f"Bilibili-{season_id}"
    cover = (detail or {}).get("cover") or brief.get("cover") or ""
    tags = _normalize_tags(brief, detail)
    rating = ((detail or {}).get("rating") or {}).get("score")
    if not rating:
        try:
            rating = float(brief.get("score") or 0)
        except Exception:
            rating = 0
    publish = (detail or {}).get("publish") or {}
    year = _parse_year(publish.get("pub_time", ""))
    status = "完结" if (publish.get("is_finish") or brief.get("is_finish")) else "连载"
    episodes = _parse_episodes(brief.get("index_show", ""), (detail or {}).get("total", 0))
    summary = (detail or {}).get("evaluate") or brief.get("subTitle") or "B 站番剧，暂无简介。"
    cast = ((detail or {}).get("actors") or "")[:240]
    link = (detail or {}).get("link") or brief.get("link") or f"https://www.bilibili.com/bangumi/play/ss{season_id}"
    return {
        "title": title[:128],
        "summary": summary[:1500],
        "cover_url": cover[:512],
        "tags": tags[:256],
        "year": year,
        "score": float(rating or 0),
        "status": status,
        "episodes": int(episodes or 12),
        "studio": "Bilibili",
        "cast": cast,
        "play_url": link[:512],
        "play_source": "哔哩哔哩",
    }


def clear_all_animes(db: Session) -> dict:
    """删除所有动漫以及关联的评分、评论、追番记录、相似度缓存等。"""
    deleted = db.query(Anime).count()
    db.execute(text("DELETE FROM ratings"))
    db.execute(text("DELETE FROM anime_comments"))
    db.execute(text("DELETE FROM watch_items"))
    db.execute(text("DELETE FROM animes"))
    db.commit()
    try:
        db.execute(text("DELETE FROM sqlite_sequence WHERE name='animes'"))
        db.commit()
    except Exception:
        db.rollback()
    try:
        from app.main import SIMILAR_CACHE  # type: ignore
        SIMILAR_CACHE.clear()
    except Exception:
        pass
    return {"deleted": deleted}


def import_bilibili_animes(
    db: Session,
    max_items: int = 300,
    page_size: int = 20,
    sleep_seconds: float = 0.4,
    enrich_detail: bool = True,
    clear_before: bool = False,
    order: int = 2,
) -> dict:
    max_items = max(1, min(max_items, 5000))
    page_size = max(1, min(page_size, 30))
    cleared = 0
    if clear_before:
        cleared = clear_all_animes(db).get("deleted", 0)

    created = updated = skipped = 0
    errors: list[str] = []
    seen: set[int] = set()
    page = 1

    while created + updated < max_items:
        params = {
            "st": 1, "order": order, "season_version": -1, "spoken_language_type": -1,
            "area": -1, "is_finish": -1, "copyright": -1, "season_status": -1,
            "season_month": -1, "year": -1, "style_id": -1, "sort": 0,
            "page": page, "season_type": 1, "pagesize": page_size, "type": 1,
        }
        url = f"{INDEX_URL}?{urlencode(params)}"
        try:
            data = _get_json(url)
        except HTTPError as exc:
            errors.append(f"page={page}: HTTP {exc.code}")
            break
        except URLError as exc:
            errors.append(f"page={page}: {exc.reason}")
            break

        rows = (data.get("data") or {}).get("list") or []
        if not rows:
            break

        for item in rows:
            season_id = item.get("season_id")
            if not season_id or season_id in seen:
                skipped += 1
                continue
            seen.add(season_id)

            detail = None
            if enrich_detail:
                try:
                    d = _get_json(f"{SEASON_URL}?season_id={season_id}")
                    detail = d.get("result") or {}
                except Exception as exc:
                    errors.append(f"season={season_id}: {exc}")
                time.sleep(max(0.2, sleep_seconds))

            payload = _build_anime(season_id, item, detail)
            exists = db.query(Anime).filter(Anime.title == payload["title"]).first()
            if exists:
                for k, v in payload.items():
                    if v:
                        setattr(exists, k, v)
                updated += 1
            else:
                db.add(Anime(**payload))
                created += 1

            if created + updated >= max_items:
                break

        db.commit()

        if not (data.get("data") or {}).get("has_next"):
            break
        page += 1
        time.sleep(max(0.2, sleep_seconds))

    return {
        "cleared": cleared,
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "errors": errors[:20],
    }
