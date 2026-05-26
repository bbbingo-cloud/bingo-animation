import json
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.main import Anime

BANGUMI_SEARCH_URL = "https://api.bgm.tv/v0/search/subjects"
USER_AGENT = "KunpengAnimePlatform/1.0 (student training project; contact: local)"


def _post_json(url: str, payload: dict, token: str = "", timeout: int = 20) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, data=body, headers=headers, method="POST")
    with urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def _year_from_date(value: str) -> int:
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").year
    except Exception:
        return datetime.utcnow().year


def _status_from_date(value: str) -> str:
    if not value:
        return "完结"
    try:
        return "连载" if datetime.strptime(value[:10], "%Y-%m-%d") > datetime.utcnow() else "完结"
    except Exception:
        return "完结"


def _subject_to_anime(subject: dict) -> dict:
    title = subject.get("name_cn") or subject.get("name") or f"Bangumi-{subject.get('id')}"
    tags = [x.get("name") for x in subject.get("tags", []) if x.get("name")]
    if not tags:
        tags = [x for x in subject.get("meta_tags", []) if x]
    images = subject.get("images") or {}
    rating = subject.get("rating") or {}
    date = subject.get("date") or ""
    return {
        "title": title[:128],
        "summary": subject.get("summary") or "暂无简介，数据来源：Bangumi。",
        "cover_url": images.get("large") or images.get("common") or images.get("medium") or "",
        "tags": ",".join(tags[:8])[:256] or "Bangumi,动画",
        "year": _year_from_date(date),
        "score": float(rating.get("score") or 0),
        "status": _status_from_date(date),
        "episodes": int(subject.get("eps") or subject.get("total_episodes") or 12),
        "studio": "Bangumi",
        "cast": subject.get("name") or "",
    }


def import_bangumi_animes(db: Session, keywords: list[str], max_items: int = 100, page_size: int = 20, sleep_seconds: float = 1.0, token: str = "") -> dict:
    max_items = max(1, min(max_items, 2000))
    page_size = max(1, min(page_size, 50))
    keywords = [x.strip() for x in keywords if x.strip()] or ["动画"]
    created = 0
    updated = 0
    skipped = 0
    errors = []
    seen_subjects = set()
    for keyword in keywords:
        offset = 0
        while created + updated < max_items:
            url = f"{BANGUMI_SEARCH_URL}?{urlencode({'limit': page_size, 'offset': offset})}"
            payload = {"keyword": keyword, "sort": "rank", "filter": {"type": [2]}}
            try:
                data = _post_json(url, payload, token=token)
            except HTTPError as exc:
                errors.append(f"{keyword} offset={offset}: HTTP {exc.code}")
                break
            except URLError as exc:
                errors.append(f"{keyword} offset={offset}: {exc.reason}")
                break
            rows = data.get("data", [])
            if not rows:
                break
            for subject in rows:
                subject_id = subject.get("id")
                if subject_id in seen_subjects:
                    skipped += 1
                    continue
                seen_subjects.add(subject_id)
                item = _subject_to_anime(subject)
                exists = db.query(Anime).filter(Anime.title == item["title"]).first()
                if exists:
                    exists.summary = item["summary"] or exists.summary
                    exists.cover_url = item["cover_url"] or exists.cover_url
                    exists.tags = item["tags"] or exists.tags
                    exists.year = item["year"] or exists.year
                    exists.score = item["score"] or exists.score
                    exists.status = item["status"] or exists.status
                    exists.episodes = item["episodes"] or exists.episodes
                    exists.studio = item["studio"] or exists.studio
                    exists.cast = item["cast"] or exists.cast
                    updated += 1
                else:
                    db.add(Anime(**item))
                    created += 1
                if created + updated >= max_items:
                    break
            db.commit()
            if created + updated >= max_items:
                break
            offset += page_size
            time.sleep(max(0.2, sleep_seconds))
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors, "keywords": keywords}
