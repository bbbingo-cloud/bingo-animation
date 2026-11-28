import ipaddress
import json
import random
import re
import time
from base64 import b64decode, b64encode
from datetime import datetime, timedelta, timezone
from html import unescape
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
from math import log1p, sqrt
from os import urandom
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse
from urllib.request import Request as UrlRequest, urlopen
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_URL = f"sqlite:///{BASE_DIR / 'anime.db'}"
UPLOAD_DIR = BASE_DIR / "uploads"
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
SECRET_KEY = "kunpeng-anime-platform-dev-secret"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 24 * 60
SIMILAR_CACHE = {}

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    nickname: Mapped[str] = mapped_column(String(64))
    avatar_url: Mapped[str] = mapped_column(String(512), default="")
    password_hash: Mapped[str] = mapped_column(String(256))
    # 仅用于管理员鉴权后查看明文密码；老账号为空表示不可还原
    password_enc: Mapped[str] = mapped_column(Text, default="")
    register_ip: Mapped[str] = mapped_column(String(64), default="")
    last_login_ip: Mapped[str] = mapped_column(String(64), default="")
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # 客户端通过 WebRTC 自报的网络信息（浏览器能暴露时才有本地 IP）
    client_local_ip: Mapped[str] = mapped_column(String(64), default="")
    client_public_ip: Mapped[str] = mapped_column(String(64), default="")
    client_stun_ip: Mapped[str] = mapped_column(String(64), default="")
    client_net_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    interests: Mapped[str] = mapped_column(String(256), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Anime(Base):
    __tablename__ = "animes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128), index=True)
    summary: Mapped[str] = mapped_column(Text)
    cover_url: Mapped[str] = mapped_column(String(512))
    tags: Mapped[str] = mapped_column(String(256), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    score: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(32), default="完结")
    episodes: Mapped[int] = mapped_column(Integer, default=12)
    studio: Mapped[str] = mapped_column(String(128), default="未知")
    cast: Mapped[str] = mapped_column(String(256), default="")
    play_url: Mapped[str] = mapped_column(String(512), default="")
    play_source: Mapped[str] = mapped_column(String(64), default="")
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Rating(Base):
    __tablename__ = "ratings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    anime_id: Mapped[int] = mapped_column(ForeignKey("animes.id"))
    score: Mapped[float] = mapped_column(Float)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user: Mapped[User] = relationship()
    anime: Mapped[Anime] = relationship()


class AnimeComment(Base):
    __tablename__ = "anime_comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    anime_id: Mapped[int] = mapped_column(ForeignKey("animes.id"))
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user: Mapped[User] = relationship()
    anime: Mapped[Anime] = relationship()
    replies: Mapped[list["CommentReply"]] = relationship(cascade="all, delete-orphan")


class CommentReply(Base):
    __tablename__ = "comment_replies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comment_id: Mapped[int] = mapped_column(ForeignKey("anime_comments.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    user: Mapped[User] = relationship()
    comment: Mapped[AnimeComment] = relationship()


class CommentLike(Base):
    __tablename__ = "comment_likes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    comment_id: Mapped[int] = mapped_column(ForeignKey("anime_comments.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ReplyLike(Base):
    __tablename__ = "reply_likes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reply_id: Mapped[int] = mapped_column(ForeignKey("comment_replies.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(32), default="like_comment")
    actor_nickname: Mapped[str] = mapped_column(String(64), default="")
    content_preview: Mapped[str] = mapped_column(String(256), default="")
    anime_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    target_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class WatchItem(Base):
    __tablename__ = "watch_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    anime_id: Mapped[int] = mapped_column(ForeignKey("animes.id"))
    state: Mapped[str] = mapped_column(String(32), default="想看")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    anime: Mapped[Anime] = relationship()


class ActionLog(Base):
    __tablename__ = "user_action_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    actor: Mapped[str] = mapped_column(String(64), default="system")
    action: Mapped[str] = mapped_column(String(256))
    ip: Mapped[str] = mapped_column(String(64), default="")
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SystemSetting(Base):
    __tablename__ = "system_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cf_weight: Mapped[float] = mapped_column(Float, default=0.7)
    tag_weight: Mapped[float] = mapped_column(Float, default=0.3)
    page_size: Mapped[int] = mapped_column(Integer, default=20)
    cache_ttl: Mapped[int] = mapped_column(Integer, default=300)
    bangumi_api_key: Mapped[str] = mapped_column(String(256), default="")
    cron_expression: Mapped[str] = mapped_column(String(64), default="0 2 * * *")
    task_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class RegisterIn(BaseModel):
    username: str
    password: str
    nickname: str = "动漫用户"
    interests: list[str] = []


class LoginIn(BaseModel):
    username: str
    password: str


class AnimeIn(BaseModel):
    title: str
    summary: str
    cover_url: str = ""
    tags: list[str]
    year: int
    score: float = 0
    status: str = "完结"
    episodes: int = 12
    studio: str = "未知"
    cast: str = ""
    play_url: str = ""
    play_source: str = ""


class RatingIn(BaseModel):
    score: float = Field(ge=1, le=10)
    comment: str = ""
    long_comment: str = ""


class CommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=2000)


class ReplyIn(BaseModel):
    content: str = Field(min_length=1, max_length=500)


class WatchIn(BaseModel):
    state: str
    progress: int = Field(ge=0)


class InterestsIn(BaseModel):
    interests: list[str]


class ProfileIn(BaseModel):
    nickname: str = Field(min_length=1, max_length=64)
    avatar_url: str = ""


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)


class SettingIn(BaseModel):
    cf_weight: float
    tag_weight: float
    page_size: int
    cache_ttl: int
    bangumi_api_key: str = ""
    cron_expression: str
    task_enabled: bool


class AdminUserUpdateIn(BaseModel):
    nickname: str = ""
    password: str = ""
    is_active: bool | None = None


class AdminPasswordIn(BaseModel):
    admin_password: str


class ClientNetIn(BaseModel):
    public_ip: str = ""
    stun_ip: str = ""
    local_ips: list[str] = []


class BangumiImportIn(BaseModel):
    keywords: list[str] = ["动画", "新番", "热门"]
    max_items: int = Field(default=50, ge=1, le=2000)
    page_size: int = Field(default=20, ge=1, le=50)
    sleep_seconds: float = Field(default=1.0, ge=0.2, le=10)


class BilibiliImportIn(BaseModel):
    max_items: int = Field(default=300, ge=1, le=5000)
    page_size: int = Field(default=20, ge=1, le=30)
    sleep_seconds: float = Field(default=0.4, ge=0.2, le=10)
    enrich_detail: bool = True
    clear_before: bool = False
    order: int = Field(default=2, ge=0, le=10)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    salt = urandom(16)
    digest = pbkdf2_hmac("sha256", password.encode(), salt, 120000)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split(":")
    digest = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 120000)
    return compare_digest(digest.hex(), digest_hex)


# ---- 管理员查看明文密码所需的可逆存储 ----
# 注意：这会额外保存一份可解密密码，仅建议在受控环境使用。
_PASSWORD_ENC_KEY = sha256(SECRET_KEY.encode()).digest()


def encrypt_password(password: str) -> str:
    nonce = urandom(12)
    cipher = AESGCM(_PASSWORD_ENC_KEY).encrypt(nonce, password.encode(), None)
    return b64encode(nonce + cipher).decode()


def decrypt_password(value: str) -> Optional[str]:
    if not value:
        return None
    try:
        raw = b64decode(value)
        return AESGCM(_PASSWORD_ENC_KEY).decrypt(raw[:12], raw[12:], None).decode()
    except Exception:
        return None


_GEO_CACHE: dict[str, tuple[float, str]] = {}


def client_ip(request: Request) -> str:
    """获取真实客户端 IP，优先识别反向代理头。"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip", "")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else ""


def ip_location(ip: str) -> str:
    """解析 IP 归属地；内网/回环地址直接标注，公网地址调用在线库（带 1 小时缓存）。"""
    ip = (ip or "").strip()
    if not ip:
        return "未知"
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "未知"
    if addr.is_loopback:
        return "本机回环"
    if addr.is_private or addr.is_link_local:
        return "内网地址（局域网）"
    now = time.time()
    cached = _GEO_CACHE.get(ip)
    if cached and now - cached[0] < 3600:
        return cached[1]
    location = "未知"
    try:
        req = UrlRequest(
            f"http://ip-api.com/json/{ip}?lang=zh-CN&fields=status,country,regionName,city,isp",
            headers={"User-Agent": "anime-platform"},
        )
        data = json.loads(urlopen(req, timeout=3).read().decode("utf-8"))
        if data.get("status") == "success":
            parts = [data.get("country"), data.get("regionName"), data.get("city")]
            location = " ".join(p for p in parts if p) or "未知"
            if data.get("isp"):
                location += f"（{data['isp']}）"
    except Exception:
        try:
            req = UrlRequest(f"https://ipapi.co/{ip}/json/", headers={"User-Agent": "anime-platform"})
            data = json.loads(urlopen(req, timeout=3).read().decode("utf-8"))
            parts = [data.get("country_name"), data.get("region"), data.get("city")]
            location = " ".join(p for p in parts if p) or "未知"
            if data.get("org"):
                location += f"（{data['org']}）"
        except Exception:
            location = "未知"
    _GEO_CACHE[ip] = (now, location)
    return location


def token_for(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": user.username, "role": user.role, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
    except JWTError:
        raise HTTPException(status_code=401, detail="登录状态无效")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def optional_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Optional[User]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
    except JWTError:
        return None
    return db.query(User).filter(User.username == username).first()


FOREIGN_TEXT_RE = re.compile(r"[\u3040-\u30ff\uac00-\ud7af]|[A-Za-z]{12,}")
TRANSLATION_CACHE = {}
SENSITIVE_WORDS = [
    "情色", "色情", "成人", "露骨", "裸露", "性爱", "性描写", "R18", "r18",
    "涉政", "政治敏感", "反动", "暴政", "政变", "独裁", "恐怖主义",
    "血腥", "虐杀", "猎奇", "自杀", "毒品", "赌博",
]
LOCAL_TRANSLATIONS = {
    "乙女怪獣キャラメリゼ": "少女怪兽焦糖味",
    "ぼっち・ざ・ろっく！": "孤独摇滚！",
}


def translate_to_chinese(text: str) -> str:
    text = (text or "").strip()
    if not text or not FOREIGN_TEXT_RE.search(text):
        return text
    if text in LOCAL_TRANSLATIONS:
        return LOCAL_TRANSLATIONS[text]
    if "恋か、破壊か" in text and "赤石黒絵" in text:
        return "是恋爱，还是毁灭——。女高中生赤石黑绘（克洛伊）被原因不明的病症困扰。笨拙又不擅长与人交往的她，因为一次相遇爱上了班里受欢迎的男生南新汰。当少女意识到自己的恋心时，沉睡的力量被释放……恋爱与理性的冲突，颠覆少女漫画常识的冲击展开即将袭来！"
    if text in TRANSLATION_CACHE:
        return TRANSLATION_CACHE[text]
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=zh-CN&dt=t&q={quote(text[:1800])}"
        req = UrlRequest(url, headers={"User-Agent": "KunpengAnimePlatform/1.0"})
        with urlopen(req, timeout=2) as res:
            data = json.loads(res.read().decode("utf-8"))
        translated = "".join(part[0] for part in data[0] if part and part[0]).strip()
        result = translated or text
        TRANSLATION_CACHE[text] = result
        return result
    except Exception:
        return (
            text.replace("女子高生", "女高中生")
            .replace("原因不明の病", "原因不明的病症")
            .replace("恋か、破壊か", "恋爱，还是毁灭")
            .replace("少女漫画", "少女漫画")
            .replace("日本を襲う", "席卷日本")
        )


def mask_sensitive_text(text: str) -> str:
    if not text:
        return text
    result = text
    for word in SENSITIVE_WORDS:
        result = re.sub(re.escape(word), "*" * len(word), result, flags=re.IGNORECASE)
    return result


def localize_tags(tags: list[str]) -> list[str]:
    mapping = {
        "日本": "日本", "TV": "TV动画", "劇場版": "剧场版", "漫画": "漫画改", "マンガ": "漫画改",
        "小説": "小说改", "恋愛": "恋爱", "学園": "校园", "魔法": "魔法", "日常": "日常",
        "アクション": "动作", "ファンタジー": "奇幻", "コメディ": "搞笑", "SF": "科幻",
    }
    return [mask_sensitive_text(mapping.get(x, translate_to_chinese(x))) for x in tags]


HIDDEN_TAGS = {"B站番剧", "大会员", "会员", "付费", "独家", "限免", "免费", "抢先"}
MAINSTREAM_INTEREST_TAGS = {"热血", "治愈", "搞笑", "恋爱", "校园", "奇幻", "科幻", "战斗", "冒险", "悬疑", "日常", "运动", "音乐", "美食", "国产", "少儿"}
LONG_REVIEW_MIN_LENGTH = 120


def valid_interests(values: list[str]) -> list[str]:
    tags = []
    for value in values:
        tag = unescape(str(value or "").strip())
        if tag in MAINSTREAM_INTEREST_TAGS and tag not in tags:
            tags.append(tag)
    return tags[:10]


def anime_payload(a: Anime, include_summary: bool = False, translate_text: bool = True):
    raw_title = unescape(a.title or "")
    raw_summary = unescape(a.summary or "")
    raw_studio = unescape(a.studio or "")
    raw_cast = unescape(a.cast or "")
    raw_play_url = unescape(a.play_url or "")
    raw_play_source = unescape(a.play_source or "")
    tags = [unescape(x) for x in a.tags.split(",") if x and unescape(x) not in HIDDEN_TAGS]
    play_url = raw_play_url
    if raw_play_source == "哔哩哔哩搜索":
        play_url = f"https://search.bilibili.com/all?keyword={quote(raw_title)}"
    return {
        "id": a.id,
        "title": mask_sensitive_text(translate_to_chinese(raw_title) if translate_text else raw_title),
        "summary": mask_sensitive_text(translate_to_chinese(raw_summary) if translate_text and include_summary else raw_summary),
        "cover_url": a.cover_url,
        "tags": localize_tags(tags) if translate_text else [mask_sensitive_text(x) for x in tags],
        "year": a.year,
        "score": a.score,
        "status": mask_sensitive_text(translate_to_chinese(a.status) if translate_text else a.status),
        "episodes": a.episodes,
        "studio": mask_sensitive_text(translate_to_chinese(raw_studio) if translate_text else raw_studio),
        "cast": mask_sensitive_text(translate_to_chinese(raw_cast) if translate_text else raw_cast),
        "play_url": play_url,
        "play_source": raw_play_source,
        "clicks": a.clicks,
    }


def bj_time(dt: datetime) -> str:
    """UTC 转北京时间 ISO 字符串"""
    return (dt + timedelta(hours=8)).isoformat()


def user_payload(user: User):
    interests = valid_interests(user.interests.split(",") if user.interests else [])
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url or "",
        "role": user.role,
        "interests": interests,
    }


def comment_payload(comment: AnimeComment, user: Optional[User] = None, db: Optional[Session] = None):
    replies = sorted(comment.replies, key=lambda x: x.created_at)
    likes_count = db.query(func.count(CommentLike.id)).filter(CommentLike.comment_id == comment.id).scalar() if db else 0
    liked_by_me = False
    if user and db:
        liked_by_me = db.query(CommentLike).filter(CommentLike.comment_id == comment.id, CommentLike.user_id == user.id).first() is not None
    return {
        "id": comment.id,
        "user": comment.user.nickname,
        "avatar_url": comment.user.avatar_url or "",
        "comment": comment.comment,
        "created_at": comment.created_at.isoformat(),
        "likes": int(likes_count or 0),
        "liked_by_me": liked_by_me,
        "replies": [reply_payload(x, user=user, db=db) for x in replies],
    }


def reply_payload(reply: CommentReply, user: Optional[User] = None, db: Optional[Session] = None):
    likes_count = db.query(func.count(ReplyLike.id)).filter(ReplyLike.reply_id == reply.id).scalar() if db else 0
    liked_by_me = False
    if user and db:
        liked_by_me = db.query(ReplyLike).filter(ReplyLike.reply_id == reply.id, ReplyLike.user_id == user.id).first() is not None
    return {"id": reply.id, "user": reply.user.nickname, "avatar_url": reply.user.avatar_url or "", "content": reply.content, "created_at": reply.created_at.isoformat(), "likes": int(likes_count or 0), "liked_by_me": liked_by_me}


def log_action(db: Session, request: Request, actor: str, action: str, user_id: Optional[int] = None, code: int = 200):
    db.add(ActionLog(user_id=user_id, actor=actor, action=action, ip=client_ip(request), status_code=code))
    db.commit()


def create_notification(db: Session, recipient_id: int, notif_type: str, actor_nickname: str, content_preview: str, anime_id: Optional[int] = None, target_id: Optional[int] = None):
    db.add(Notification(user_id=recipient_id, type=notif_type, actor_nickname=actor_nickname, content_preview=content_preview[:200], anime_id=anime_id, target_id=target_id))
    db.commit()


def notification_payload(n: Notification):
    return {"id": n.id, "type": n.type, "actor_nickname": n.actor_nickname, "content_preview": n.content_preview, "anime_id": n.anime_id, "target_id": n.target_id, "is_read": n.is_read, "created_at": bj_time(n.created_at)}


seed_animes = [
    ("葬送的芙莉莲", "勇者一行打倒魔王后的后日谈，讲述长寿精灵重新理解人类情感的旅程。", "https://images.unsplash.com/photo-1578632767115-351597cf2477?w=600", "奇幻,治愈,冒险", 2023, 9.5, "完结", 28, "Madhouse", "种崎敦美,冈本信彦"),
    ("迷宫饭", "冒险小队在地下迷宫中一边烹饪魔物一边营救伙伴。", "https://images.unsplash.com/photo-1612036782180-6f0b6cd846fe?w=600", "奇幻,美食,冒险", 2024, 9.1, "连载", 24, "TRIGGER", "熊谷健太郎,千本木彩花"),
    ("孤独摇滚！", "社恐少女后藤一里加入乐队后逐渐成长的青春音乐故事。", "https://images.unsplash.com/photo-1511379938547-c1f69419868d?w=600", "日常,音乐,青春", 2022, 9.2, "完结", 12, "CloverWorks", "青山吉能,铃代纱弓"),
    ("进击的巨人", "人类与巨人之间旷日持久的战争逐渐揭开世界真相。", "https://images.unsplash.com/photo-1541562232579-512a21360020?w=600", "热血,悬疑,战斗", 2013, 9.4, "完结", 87, "MAPPA", "梶裕贵,石川由依"),
    ("赛博朋克：边缘行者", "夜之城底层少年在义体与资本夹缝中燃烧生命。", "https://images.unsplash.com/photo-1518709268805-4e9042af2176?w=600", "科幻,战斗,致郁", 2022, 9.0, "完结", 10, "TRIGGER", "KENN,悠木碧"),
    ("夏目友人帐", "能看见妖怪的少年夏目贵志与猫咪老师归还友人帐名字。", "https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=600", "治愈,日常,妖怪", 2008, 9.3, "完结", 74, "Brain's Base", "神谷浩史,井上和彦"),
    ("无职转生", "转生异世界的男主重新学习亲情、友情与责任。", "https://images.unsplash.com/photo-1519681393784-d120267933ba?w=600", "异世界,奇幻,冒险", 2021, 8.7, "连载", 36, "Studio Bind", "内山夕实,杉田智和"),
    ("钢之炼金术师FA", "爱德华兄弟寻找贤者之石并揭开国家炼成阵阴谋。", "https://images.unsplash.com/photo-1601850494422-3cf14624b0b3?w=600", "热血,奇幻,冒险", 2009, 9.6, "完结", 64, "BONES", "朴璐美,钉宫理惠"),
]


def init_db():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        db.execute(text("PRAGMA journal_mode=WAL"))
        db.execute(text("PRAGMA synchronous=NORMAL"))
        db.execute(text("PRAGMA busy_timeout=30000"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_ratings_user_score ON ratings(user_id, score)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_ratings_anime_score ON ratings(anime_id, score)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_watch_items_user_updated ON watch_items(user_id, updated_at)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_comments_user_created ON anime_comments(user_id, created_at)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_comments_anime_created ON anime_comments(anime_id, created_at)"))
        db.execute(text("CREATE INDEX IF NOT EXISTS idx_replies_comment_created ON comment_replies(comment_id, created_at)"))
        db.commit()
        user_columns = [row[1] for row in db.execute(text("PRAGMA table_info(users)")).all()]
        if "avatar_url" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512) DEFAULT ''"))
        if "is_active" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN is_active INTEGER DEFAULT 1"))
        if "password_enc" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN password_enc TEXT DEFAULT ''"))
        if "register_ip" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN register_ip VARCHAR(64) DEFAULT ''"))
        if "last_login_ip" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN last_login_ip VARCHAR(64) DEFAULT ''"))
        if "last_login_at" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN last_login_at DATETIME"))
        if "client_local_ip" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN client_local_ip VARCHAR(64) DEFAULT ''"))
        if "client_public_ip" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN client_public_ip VARCHAR(64) DEFAULT ''"))
        if "client_stun_ip" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN client_stun_ip VARCHAR(64) DEFAULT ''"))
        if "client_net_at" not in user_columns:
            db.execute(text("ALTER TABLE users ADD COLUMN client_net_at DATETIME"))
        anime_columns = [row[1] for row in db.execute(text("PRAGMA table_info(animes)")).all()]
        if "play_url" not in anime_columns:
            db.execute(text("ALTER TABLE animes ADD COLUMN play_url VARCHAR(512) DEFAULT ''"))
        if "play_source" not in anime_columns:
            db.execute(text("ALTER TABLE animes ADD COLUMN play_source VARCHAR(64) DEFAULT ''"))
        db.execute(text("UPDATE animes SET play_source = '哔哩哔哩搜索', play_url = 'https://search.bilibili.com/all?keyword=' || title WHERE COALESCE(play_url, '') = ''"))
        if not db.query(SystemSetting).first():
            db.add(SystemSetting())
        if not db.query(User).filter(User.username == "admin").first():
            db.add(User(username="admin", nickname="系统管理员", password_hash=hash_password("123456"), role="admin", interests="热血,奇幻,科幻"))
        if not db.query(User).filter(User.username == "demo").first():
            db.add(User(username="demo", nickname="演示用户", password_hash=hash_password("123456"), role="user", interests="治愈,奇幻,日常"))
        if db.query(Anime).count() == 0:
            for item in seed_animes:
                db.add(Anime(title=item[0], summary=item[1], cover_url=item[2], tags=item[3], year=item[4], score=item[5], status=item[6], episodes=item[7], studio=item[8], cast=item[9]))
        if db.query(AnimeComment).count() == 0:
            for rating in db.query(Rating).filter(Rating.comment != "").all():
                db.add(AnimeComment(user_id=rating.user_id, anime_id=rating.anime_id, comment=rating.comment, created_at=rating.created_at))
        seen_ratings = {}
        for rating in db.query(Rating).order_by(Rating.created_at.desc()).all():
            key = (rating.user_id, rating.anime_id)
            if key in seen_ratings:
                db.delete(rating)
            else:
                rating.comment = ""
                seen_ratings[key] = rating.id
        db.commit()
    finally:
        db.close()


app = FastAPI(title="Kunpeng Anime Recommendation Platform")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def no_cache_html(request: Request, call_next):
    """禁止缓存入口页，确保前端更新后刷新即可生效。"""
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/index.html") or path.endswith(".html"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.on_event("startup")
def startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat(), "platform": "Kunpeng FusionCompute Ready"}


@app.get("/api/image-proxy")
def image_proxy(url: str):
    target = (url or "").strip()
    parsed = urlparse(target)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="图片地址不合法")
    try:
        req = UrlRequest(target, headers={"User-Agent": "Mozilla/5.0 KunpengAnimePlatform/1.0", "Referer": f"{parsed.scheme}://{parsed.netloc}/"})
        with urlopen(req, timeout=10) as res:
            content_type = res.headers.get_content_type() or "image/jpeg"
            if not content_type.startswith("image/"):
                raise HTTPException(status_code=400, detail="目标地址不是图片")
            content = res.read(5 * 1024 * 1024 + 1)
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="图片过大")
        return Response(content=content, media_type=content_type, headers={"Cache-Control": "public, max-age=86400"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="图片加载失败")


@app.post("/api/auth/register")
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    user = User(
        username=data.username,
        nickname=data.nickname,
        password_hash=hash_password(data.password),
        password_enc=encrypt_password(data.password),
        register_ip=client_ip(request),
        interests=",".join(valid_interests(data.interests)),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_action(db, request, user.username, "用户注册", user.id)
    return {"token": token_for(user), "user": user_payload(user)}


@app.post("/api/auth/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == data.username).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")
    user.last_login_ip = client_ip(request)
    user.last_login_at = datetime.utcnow()
    if not user.register_ip:
        user.register_ip = user.last_login_ip
    log_action(db, request, user.username, "用户登录", user.id)
    return {"token": token_for(user), "user": user_payload(user)}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return user_payload(user)


@app.post("/api/me/client-net")
def report_client_net(data: ClientNetIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """客户端自报本地/公网 IP（浏览器 WebRTC 能获取时）。"""
    def normalize(value: str) -> str:
        try:
            return str(ipaddress.ip_address(value.strip()))
        except ValueError:
            return ""

    def global_ip(value: str) -> str:
        ip = normalize(value) if value else ""
        if ip:
            addr = ipaddress.ip_address(ip)
            if addr.is_private or addr.is_loopback or addr.is_link_local:
                return ""
        return ip

    public_ip = global_ip(data.public_ip)
    stun_ip = global_ip(data.stun_ip)
    local_ip = ""
    for item in data.local_ips[:5]:
        candidate = normalize(item)
        if candidate:
            local_ip = candidate
            break
    user.client_public_ip = public_ip
    user.client_stun_ip = stun_ip
    user.client_local_ip = local_ip
    user.client_net_at = datetime.utcnow()
    db.commit()
    return {"message": "ok"}


@app.put("/api/me/profile")
def update_profile(data: ProfileIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.nickname = data.nickname.strip()
    user.avatar_url = data.avatar_url.strip()
    db.commit()
    log_action(db, request, user.username, "更新个人资料", user.id)
    return user_payload(user)


@app.post("/api/me/avatar")
async def upload_avatar(request: Request, file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="请上传图片文件")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in [".jpg", ".jpeg", ".png", ".gif", ".webp"]:
        ext = ".png"
    filename = f"avatar_{user.id}_{uuid4().hex}{ext}"
    target = UPLOAD_DIR / filename
    content = await file.read()
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="头像图片不能超过 2MB")
    target.write_bytes(content)
    user.avatar_url = f"/uploads/{filename}"
    db.commit()
    log_action(db, request, user.username, "上传头像", user.id)
    return user_payload(user)


@app.put("/api/me/password")
def update_password(data: PasswordIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(data.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    user.password_hash = hash_password(data.new_password)
    user.password_enc = encrypt_password(data.new_password)
    db.commit()
    log_action(db, request, user.username, "修改密码", user.id)
    return {"message": "密码已修改"}


class ResetPasswordIn(BaseModel):
    username: str
    new_password: str = Field(min_length=6, max_length=64)


@app.post("/api/auth/reset-password")
def reset_password(data: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == data.username).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    user.password_hash = hash_password(data.new_password)
    user.password_enc = encrypt_password(data.new_password)
    db.commit()
    log_action(db, request, data.username, "重置密码", user.id)
    return {"message": "密码已重置"}


@app.put("/api/me/interests")
def update_interests(data: InterestsIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    interests = valid_interests(data.interests)
    user.interests = ",".join(interests)
    db.commit()
    log_action(db, request, user.username, "更新兴趣标签", user.id)
    return {"interests": interests}


def _fuzzy_match(query: str, title: str) -> bool:
    q = query.strip().lower().replace(" ", "")
    t = title.lower().replace(" ", "")
    if not q:
        return True
    if q in t or t in q:
        return True
    # 字符重叠率（用于容错错别字）
    q_chars = set(q)
    t_chars = set(t)
    if not q_chars:
        return True
    overlap = len(q_chars & t_chars) / len(q_chars)
    # 如果字符重叠率 >= 0.6 且 query 长度 >= 3，认为是近似匹配
    if len(q) >= 3 and overlap >= 0.6:
        return True
    return False


@app.get("/api/animes")
def list_animes(q: str = "", tag: str = "", year: Optional[int] = None, min_score: float = 0, status_text: str = "", limit: int = 9, offset: int = 0, refresh: bool = False, db: Session = Depends(get_db)):
    query = db.query(Anime)
    if tag:
        query = query.filter(Anime.tags.contains(tag))
    if year:
        query = query.filter(Anime.year == year)
    if min_score:
        query = query.filter(Anime.score >= min_score)
    if status_text:
        query = query.filter(Anime.status == status_text)
    items_all = query.order_by(func.random() if refresh else Anime.score.desc()).all()
    if q:
        q_norm = q.strip().lower().replace(" ", "")
        if q_norm:
            items_all = [x for x in items_all if _fuzzy_match(q_norm, x.title)]
    total = len(items_all)
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = items_all[offset:offset + limit]
    return {"items": [anime_payload(x, translate_text=False) for x in items], "total": total}


@app.get("/api/animes/{anime_id}")
def anime_detail(anime_id: int, request: Request, user: Optional[User] = Depends(optional_user), db: Session = Depends(get_db)):
    anime = db.get(Anime, anime_id)
    if not anime:
        raise HTTPException(status_code=404, detail="动漫不存在")
    anime.clicks += 1
    db.commit()
    comments = db.query(AnimeComment).filter(AnimeComment.anime_id == anime_id).order_by(AnimeComment.created_at.desc()).limit(50).all()
    ratings = db.query(func.avg(Rating.score), func.count(Rating.id)).filter(Rating.anime_id == anime_id).one()
    short_comments = [comment_payload(c, user=user, db=db) for c in comments if len(c.comment.strip()) < LONG_REVIEW_MIN_LENGTH]
    long_reviews = [comment_payload(c, user=user, db=db) for c in comments if len(c.comment.strip()) >= LONG_REVIEW_MIN_LENGTH]
    data = anime_payload(anime, include_summary=True, translate_text=False)
    data["site_score"] = round(float(ratings[0]), 1) if ratings[0] is not None else 0
    data["site_rating_count"] = int(ratings[1] or 0)
    data["short_comments"] = short_comments
    data["long_reviews"] = long_reviews
    data["comments"] = short_comments
    return data


@app.post("/api/animes/{anime_id}/rating")
def rate_anime(anime_id: int, data: RatingIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(Anime, anime_id):
        raise HTTPException(status_code=404, detail="动漫不存在")
    rating = db.query(Rating).filter(Rating.user_id == user.id, Rating.anime_id == anime_id).first()
    if rating:
        rating.score = data.score
        rating.created_at = datetime.utcnow()
    else:
        db.add(Rating(user_id=user.id, anime_id=anime_id, score=data.score))
    if data.comment.strip():
        db.add(AnimeComment(user_id=user.id, anime_id=anime_id, comment=data.comment.strip()[:500]))
    if data.long_comment.strip():
        db.add(AnimeComment(user_id=user.id, anime_id=anime_id, comment=data.long_comment.strip()[:2000]))
    db.flush()
    avg = db.query(func.avg(Rating.score)).filter(Rating.anime_id == anime_id).scalar()
    rating_count = db.query(Rating).filter(Rating.anime_id == anime_id).count()
    db.commit()
    log_action(db, request, user.username, f"评分动漫 {anime_id}", user.id)
    return {"message": "评分成功", "site_score": round(float(avg or 0), 1), "site_rating_count": rating_count}


@app.post("/api/animes/{anime_id}/comments")
def create_comment(anime_id: int, data: CommentIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not db.get(Anime, anime_id):
        raise HTTPException(status_code=404, detail="动漫不存在")
    comment = AnimeComment(user_id=user.id, anime_id=anime_id, comment=data.comment.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    log_action(db, request, user.username, f"评论动漫 {anime_id}", user.id)
    return comment_payload(comment, user=user, db=db) | {"anime": anime_payload(comment.anime)}


@app.post("/api/comments/{comment_id}/upvote")
def like_comment(comment_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    comment = db.get(AnimeComment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")
    existing = db.query(CommentLike).filter(CommentLike.comment_id == comment_id, CommentLike.user_id == user.id).first()
    if not existing:
        db.add(CommentLike(user_id=user.id, comment_id=comment_id))
        db.commit()
        if comment.user_id != user.id:
            create_notification(db, comment.user_id, "like_comment", user.nickname, comment.comment[:80], anime_id=comment.anime_id, target_id=comment.id)
    return comment_payload(comment, user=user, db=db)


@app.delete("/api/comments/{comment_id}/upvote")
def unlike_comment(comment_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    comment = db.get(AnimeComment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")
    existing = db.query(CommentLike).filter(CommentLike.comment_id == comment_id, CommentLike.user_id == user.id).first()
    if existing:
        db.delete(existing)
        db.commit()
    return comment_payload(comment, user=user, db=db)


@app.post("/api/comments/replies/{reply_id}/upvote")
def like_reply(reply_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    reply = db.get(CommentReply, reply_id)
    if not reply:
        raise HTTPException(status_code=404, detail="回复不存在")
    existing = db.query(ReplyLike).filter(ReplyLike.reply_id == reply_id, ReplyLike.user_id == user.id).first()
    if not existing:
        db.add(ReplyLike(user_id=user.id, reply_id=reply_id))
        db.commit()
        if reply.user_id != user.id:
            create_notification(db, reply.user_id, "like_reply", user.nickname, reply.content[:80], anime_id=reply.comment.anime_id, target_id=reply.id)
    return reply_payload(reply, user=user, db=db)


@app.delete("/api/comments/replies/{reply_id}/upvote")
def unlike_reply(reply_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    reply = db.get(CommentReply, reply_id)
    if not reply:
        raise HTTPException(status_code=404, detail="回复不存在")
    existing = db.query(ReplyLike).filter(ReplyLike.reply_id == reply_id, ReplyLike.user_id == user.id).first()
    if existing:
        db.delete(existing)
        db.commit()
    return reply_payload(reply, user=user, db=db)


@app.post("/api/comments/{comment_id}/replies")
def create_reply(comment_id: int, data: ReplyIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    comment = db.get(AnimeComment, comment_id)
    if not comment:
        raise HTTPException(status_code=404, detail="评论不存在")
    reply = CommentReply(comment_id=comment_id, user_id=user.id, content=data.content.strip()[:500])
    db.add(reply)
    db.commit()
    db.refresh(reply)
    log_action(db, request, user.username, f"回复评论 {comment_id}", user.id)
    if comment.user_id != user.id:
        create_notification(db, comment.user_id, "reply_to_comment", user.nickname, data.content[:80], anime_id=comment.anime_id, target_id=reply.id)
    return reply_payload(reply, user=user, db=db)


@app.get("/api/notifications")
def get_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).filter(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return {"notifications": [notification_payload(x) for x in rows], "unread_count": db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read == False).count()}


@app.post("/api/notifications/{notif_id}/read")
def read_notification(notif_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="通知不存在")
    n.is_read = True
    db.commit()
    return notification_payload(n)


@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read == False).update({"is_read": True})
    db.commit()
    return {"message": "全部已读"}


@app.delete("/api/comments/replies/{reply_id}")
def delete_reply(reply_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    reply = db.get(CommentReply, reply_id)
    if not reply or (reply.user_id != user.id and user.role != "admin"):
        raise HTTPException(status_code=404, detail="回复不存在")
    db.delete(reply)
    db.commit()
    log_action(db, request, user.username, f"删除回复 {reply_id}", user.id)
    return {"message": "删除成功"}


@app.put("/api/watchlist/{anime_id}")
def update_watch(anime_id: int, data: WatchIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    anime = db.get(Anime, anime_id)
    if not anime:
        raise HTTPException(status_code=404, detail="动漫不存在")
    state = "看过" if data.progress >= anime.episodes else data.state
    item = db.query(WatchItem).filter(WatchItem.user_id == user.id, WatchItem.anime_id == anime_id).first()
    if item:
        item.state = state
        item.progress = min(data.progress, anime.episodes)
        item.updated_at = datetime.utcnow()
    else:
        db.add(WatchItem(user_id=user.id, anime_id=anime_id, state=state, progress=min(data.progress, anime.episodes)))
    db.commit()
    log_action(db, request, user.username, f"更新追番 {anime.title} 为 {state}", user.id)
    return {"message": "追番状态已更新", "state": state}


@app.get("/api/watchlist")
def watchlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(WatchItem).filter(WatchItem.user_id == user.id).order_by(WatchItem.updated_at.desc()).all()
    return [{"id": x.id, "state": x.state, "progress": x.progress, "anime": anime_payload(x.anime)} for x in rows]


@app.delete("/api/watchlist/{anime_id}")
def delete_watch(anime_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(WatchItem).filter(WatchItem.user_id == user.id, WatchItem.anime_id == anime_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="追番记录不存在")
    title = item.anime.title if item.anime else ""
    db.delete(item)
    db.commit()
    log_action(db, request, user.username, f"删除追番 {title}", user.id)
    return {"message": "追番已删除"}


@app.get("/api/me/ratings")
def my_ratings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Rating).filter(Rating.user_id == user.id).order_by(Rating.created_at.desc()).all()
    return [{"id": x.id, "score": x.score, "created_at": x.created_at.isoformat(), "anime": anime_payload(x.anime)} for x in rows]


@app.get("/api/me/comments")
def my_comments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(AnimeComment).filter(AnimeComment.user_id == user.id).order_by(AnimeComment.created_at.desc()).all()
    return [{"id": x.id, "comment": x.comment, "created_at": x.created_at.isoformat(), "anime": anime_payload(x.anime)} for x in rows]


@app.delete("/api/me/comments/{comment_id}")
def delete_my_comment(comment_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    comment = db.get(AnimeComment, comment_id)
    if not comment or comment.user_id != user.id:
        raise HTTPException(status_code=404, detail="评论不存在")
    anime_id = comment.anime_id
    db.query(CommentReply).filter(CommentReply.comment_id == comment_id).delete()
    db.delete(comment)
    db.commit()
    log_action(db, request, user.username, f"删除评论 {comment_id}", user.id)
    return {"message": "删除成功", "anime_id": anime_id}


def tag_similarity(a: Anime, b: Anime) -> float:
    s1, s2 = set(a.tags.split(",")), set(b.tags.split(","))
    return len(s1 & s2) / max(len(s1 | s2), 1)


def cf_scores(db: Session, user: User):
    liked_ids = {anime_id for (anime_id,) in db.query(Rating.anime_id).filter(Rating.user_id == user.id, Rating.score >= 4).all()}
    if not liked_ids:
        return {}
    other_user_ids = [uid for (uid,) in db.query(Rating.user_id).filter(Rating.anime_id.in_(liked_ids), Rating.score >= 4, Rating.user_id != user.id).distinct().all()]
    if not other_user_ids:
        return {}
    rows = db.query(Rating.anime_id, func.sum(Rating.score)).filter(Rating.user_id.in_(other_user_ids), Rating.score >= 4, ~Rating.anime_id.in_(liked_ids)).group_by(Rating.anime_id).all()
    return {anime_id: float(score or 0) for anime_id, score in rows}


CLICK_WEIGHT = 0.35


@app.get("/api/recommendations")
def recommendations(refresh: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    setting = db.query(SystemSetting).first() or SystemSetting()
    watched = {x.anime_id for x in db.query(WatchItem).filter(WatchItem.user_id == user.id).all()}
    rated = {x.anime_id for x in db.query(Rating).filter(Rating.user_id == user.id).all()}
    interests = set(valid_interests(user.interests.split(",") if user.interests else []))
    cf = cf_scores(db, user)
    animes = db.query(Anime).all()
    max_clicks = max((anime.clicks or 0 for anime in animes), default=0)
    max_click_log = log1p(max_clicks) if max_clicks > 0 else 1
    ranked = []
    for anime in animes:
        if anime.id in watched or anime.id in rated:
            continue
        tag_score = len(interests & set(anime.tags.split(","))) / max(len(set(anime.tags.split(","))), 1)
        click_score = log1p(anime.clicks or 0) / max_click_log
        final = setting.cf_weight * cf.get(anime.id, 0) + setting.tag_weight * tag_score + CLICK_WEIGHT * click_score + anime.score / 20
        ranked.append((final, anime))
    if refresh:
        top_pool = sorted(ranked, key=lambda x: x[0], reverse=True)[: max(setting.page_size * 5, setting.page_size)]
        random.shuffle(top_pool)
        ranked = top_pool
    else:
        ranked.sort(key=lambda x: x[0], reverse=True)
    return [anime_payload(x[1], translate_text=False) | {"recommend_score": round(x[0], 3)} for x in ranked[:setting.page_size]]


@app.get("/api/animes/{anime_id}/similar")
def similar(anime_id: int, refresh: bool = False, db: Session = Depends(get_db)):
    cache_key = str(anime_id)
    now = datetime.utcnow()
    if not refresh and cache_key in SIMILAR_CACHE:
        cached_at, cached_rows = SIMILAR_CACHE[cache_key]
        if now - cached_at < timedelta(minutes=30):
            return cached_rows
    anime = db.get(Anime, anime_id)
    if not anime:
        raise HTTPException(status_code=404, detail="动漫不存在")
    tags = [x.strip() for x in anime.tags.split(",") if x.strip()]
    candidate_query = db.query(Anime).filter(Anime.id != anime_id)
    if tags:
        tag_filters = [Anime.tags.contains(tag) for tag in tags[:3]]
        candidate_query = candidate_query.filter(tag_filters[0] if len(tag_filters) == 1 else tag_filters[0] | tag_filters[1] if len(tag_filters) == 2 else tag_filters[0] | tag_filters[1] | tag_filters[2])
    candidates = candidate_query.order_by(Anime.score.desc()).limit(120).all()
    if len(candidates) < 6:
        candidates = db.query(Anime).filter(Anime.id != anime_id).order_by(Anime.score.desc()).limit(120).all()
    rows = [(tag_similarity(anime, x), x) for x in candidates]
    if refresh:
        pool = sorted(rows, key=lambda x: (x[0], x[1].score), reverse=True)[:36]
        random.shuffle(pool)
        rows = pool
    else:
        rows.sort(key=lambda x: (x[0], x[1].score), reverse=True)
    result = [anime_payload(x[1], translate_text=False) | {"similarity": round(x[0], 2)} for x in rows[:6]]
    if not refresh:
        SIMILAR_CACHE[cache_key] = (now, result)
    return result


@app.get("/api/admin/dashboard")
def dashboard(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    tags = {}
    for anime in db.query(Anime).all():
        for tag in anime.tags.split(","):
            tags[tag] = tags.get(tag, 0) + anime.clicks + 1
    top = db.query(Anime).order_by(Anime.clicks.desc()).limit(10).all()
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    recent_logs = db.query(ActionLog).order_by(ActionLog.created_at.desc()).limit(5).all()
    today_logins = db.query(ActionLog).filter(ActionLog.action == "用户登录", ActionLog.created_at >= today_start).count()
    today_ratings = db.query(ActionLog).filter(ActionLog.action.like("评分%"), ActionLog.created_at >= today_start).count()
    today_comments = db.query(ActionLog).filter(ActionLog.action.like("评论%"), ActionLog.created_at >= today_start).count()
    return {
        "total_users": db.query(User).count(),
        "total_animes": db.query(Anime).count(),
        "total_ratings": db.query(Rating).count(),
        "dau": db.query(ActionLog.user_id).filter(ActionLog.created_at >= now - timedelta(days=1)).distinct().count(),
        "mau": db.query(ActionLog.user_id).filter(ActionLog.created_at >= now - timedelta(days=30)).distinct().count(),
        "tag_heat": tags,
        "top_animes": [anime_payload(x) for x in top],
        "vm_metrics": [{"name": "openEuler-Web", "cpu": 36, "memory": 58, "network": "12MB/s"}, {"name": "openEuler-API", "cpu": 42, "memory": 64, "network": "18MB/s"}],
        "system_status": "运行正常",
        "system_health": "健康",
        "crash_detected": False,
        "recent_logs": [{"actor": x.actor, "action": x.action, "created_at": bj_time(x.created_at)} for x in recent_logs],
        "behavior_stats": {
            "today_logins": today_logins,
            "today_ratings": today_ratings,
            "today_comments": today_comments,
        }
    }


@app.post("/api/admin/animes")
def create_anime(data: AnimeIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    anime = Anime(**data.model_dump(exclude={"tags"}), tags=",".join(data.tags))
    db.add(anime)
    db.commit()
    db.refresh(anime)
    log_action(db, request, admin.username, f"新增动漫 {anime.title}", admin.id)
    return anime_payload(anime)


@app.put("/api/admin/animes/{anime_id}")
def update_anime(anime_id: int, data: AnimeIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    anime = db.get(Anime, anime_id)
    if not anime:
        raise HTTPException(status_code=404, detail="动漫不存在")
    for k, v in data.model_dump(exclude={"tags"}).items():
        setattr(anime, k, v)
    anime.tags = ",".join(data.tags)
    db.commit()
    log_action(db, request, admin.username, f"修改动漫 {anime_id}", admin.id)
    return anime_payload(anime)


@app.delete("/api/admin/animes/{anime_id}")
def delete_anime(anime_id: int, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    anime = db.get(Anime, anime_id)
    if not anime:
        raise HTTPException(status_code=404, detail="动漫不存在")
    db.delete(anime)
    db.commit()
    log_action(db, request, admin.username, f"删除动漫 {anime_id}", admin.id)
    return {"message": "删除成功"}


@app.get("/api/admin/settings")
def get_settings(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    s = db.query(SystemSetting).first()
    return {"cf_weight": s.cf_weight, "tag_weight": s.tag_weight, "page_size": s.page_size, "cache_ttl": s.cache_ttl, "bangumi_api_key": s.bangumi_api_key, "cron_expression": s.cron_expression, "task_enabled": s.task_enabled}


@app.put("/api/admin/settings")
def put_settings(data: SettingIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    s = db.query(SystemSetting).first()
    for k, v in data.model_dump().items():
        setattr(s, k, v)
    db.commit()
    log_action(db, request, admin.username, "更新系统参数", admin.id)
    return {"message": "设置已保存"}


@app.delete("/api/admin/animes")
def clear_animes(request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    from app.bilibili_importer import clear_all_animes
    result = clear_all_animes(db)
    log_action(db, request, admin.username, f"清空动漫库（{result['deleted']} 条）", admin.id)
    return result


@app.post("/api/admin/bilibili/import")
def import_bilibili(data: BilibiliImportIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    from app.bilibili_importer import import_bilibili_animes
    result = import_bilibili_animes(
        db=db,
        max_items=data.max_items,
        page_size=data.page_size,
        sleep_seconds=data.sleep_seconds,
        enrich_detail=data.enrich_detail,
        clear_before=data.clear_before,
        order=data.order,
    )
    log_action(
        db, request, admin.username,
        f"B站导入：清{result['cleared']} 新{result['created']} 改{result['updated']}",
        admin.id,
    )
    return result


@app.post("/api/admin/bangumi/import")
def import_bangumi(data: BangumiImportIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    from app.bangumi_importer import import_bangumi_animes

    setting = db.query(SystemSetting).first()
    result = import_bangumi_animes(
        db=db,
        keywords=data.keywords,
        max_items=data.max_items,
        page_size=data.page_size,
        sleep_seconds=data.sleep_seconds,
        token=setting.bangumi_api_key if setting else "",
    )
    log_action(db, request, admin.username, f"导入 Bangumi 数据：新增 {result['created']}，更新 {result['updated']}", admin.id)
    return result


@app.get("/api/admin/audit-logs")
def audit_logs(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(ActionLog).order_by(ActionLog.created_at.desc()).limit(100).all()
    return [{"id": x.id, "actor": x.actor, "action": x.action, "ip": x.ip, "status_code": x.status_code, "created_at": bj_time(x.created_at)} for x in rows]


@app.get("/api/admin/users")
def admin_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "nickname": u.nickname,
            "role": u.role,
            "is_active": u.is_active,
            "created_at": bj_time(u.created_at) if u.created_at else None,
        }
        for u in rows
    ]


@app.put("/api/admin/users/{user_id}")
def update_admin_user(user_id: int, data: AdminUserUpdateIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.id == admin.id and data.is_active is not None and not data.is_active:
        raise HTTPException(status_code=400, detail="不能禁用当前登录的管理员账号")
    if data.nickname.strip():
        user.nickname = data.nickname.strip()
    if data.password.strip():
        user.password_hash = hash_password(data.password.strip())
        user.password_enc = encrypt_password(data.password.strip())
    if data.is_active is not None:
        user.is_active = data.is_active
    db.commit()
    action = "更新用户信息" if data.is_active is None else ("启用账号" if data.is_active else "禁用账号")
    log_action(db, request, admin.username, action, user.id)
    return {"message": "操作成功"}


@app.post("/api/admin/users/{user_id}/account")
def admin_view_account(user_id: int, data: AdminPasswordIn, request: Request, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """管理员二次鉴权后查看指定账号的注册信息与（可还原的）密码。"""
    if not verify_password(data.admin_password, admin.password_hash):
        log_action(db, request, admin.username, "查看账号-密码校验失败", user_id, code=403)
        raise HTTPException(status_code=403, detail="管理员密码错误")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    register_ip = user.register_ip or ""
    if not register_ip:
        first_log = (
            db.query(ActionLog)
            .filter(ActionLog.user_id == user.id, ActionLog.ip != "")
            .order_by(ActionLog.created_at.asc())
            .first()
        )
        register_ip = first_log.ip if first_log else ""
    plain_password = decrypt_password(user.password_enc) if user.password_enc else None
    last_ip = user.last_login_ip or ""
    log_action(db, request, admin.username, f"查看账号 {user.username}", user.id)
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "role": user.role,
        "created_at": bj_time(user.created_at) if user.created_at else None,
        "register_ip": register_ip or "未知",
        "register_location": ip_location(register_ip) if register_ip else "未知",
        "last_login_ip": last_ip or "暂无",
        "last_login_location": ip_location(last_ip) if last_ip else "暂无",
        "last_login_at": bj_time(user.last_login_at) if user.last_login_at else None,
        "client_local_ip": user.client_local_ip or "",
        "client_local_location": ip_location(user.client_local_ip) if user.client_local_ip else "",
        "client_public_ip": user.client_public_ip or "",
        "client_public_location": ip_location(user.client_public_ip) if user.client_public_ip else "",
        "client_stun_ip": user.client_stun_ip or "",
        "client_stun_location": ip_location(user.client_stun_ip) if user.client_stun_ip else "",
        "proxy_detected": bool(user.client_public_ip and user.client_stun_ip and user.client_public_ip != user.client_stun_ip),
        "client_net_at": bj_time(user.client_net_at) if user.client_net_at else None,
        "password": plain_password,
        "password_available": plain_password is not None,
    }


@app.get("/api/blindbox")
def blindbox(user: User = Depends(current_user), db: Session = Depends(get_db)):
    interests = valid_interests(user.interests.split(",") if user.interests else [])
    watched_ids = {x.anime_id for x in db.query(WatchItem).filter(WatchItem.user_id == user.id).all()}
    rated_ids = {x.anime_id for x in db.query(Rating).filter(Rating.user_id == user.id).all()}
    commented_ids = {x.anime_id for x in db.query(AnimeComment).filter(AnimeComment.user_id == user.id).all()}
    excluded = watched_ids | rated_ids | commented_ids
    all_animes = db.query(Anime).all()
    candidates = []
    for a in all_animes:
        if a.id in excluded:
            continue
        tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
        if interests and any(t in interests for t in tags):
            candidates.append(a)
    if not candidates and all_animes:
        candidates = [a for a in all_animes if a.id not in excluded]
    if not candidates:
        raise HTTPException(status_code=404, detail="没有可推荐的番剧了，你已经全部看过啦")
    pick = random.choice(candidates)
    ratings = db.query(func.avg(Rating.score), func.count(Rating.id)).filter(Rating.anime_id == pick.id).one()
    result = anime_payload(pick, include_summary=True, translate_text=False)
    result["site_score"] = round(float(ratings[0]), 1) if ratings[0] is not None else 0
    result["site_rating_count"] = int(ratings[1] or 0)
    return result


if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
