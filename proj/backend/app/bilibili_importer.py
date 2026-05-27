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


def _build_anime(season_id: int, brief: dict, detail: dict | None) -> dict:
    title = (detail or {}).get("title") or brief.get("title") or f"Bilibili-{season_id}"
    cover = (detail or {}).get("cover") or brief.get("cover") or ""
    styles = (detail or {}).get("styles") or []
    tags = ",".join(styles[:8]) if styles else "B站番剧"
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
