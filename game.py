import json
import os
import re
import time
from datetime import datetime
import feedparser
import httpx
from zoneinfo import ZoneInfo

TOPICS = ["science", "tech", "sport", "world", "culture"]
DEFAULT_TOPICS = ["science", "tech"]
DEFAULT_TIME = "08:00"
TIMEZONE = ZoneInfo("Asia/Tashkent")

_FEED_CACHE = {}
CACHE_TTL = 900  # 15 minutes

def load_json_file(filename):
    if not os.path.exists(filename):
        return []
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)

def validate_time(time_str: str) -> str | None:
    if not time_str:
        return None
    time_str = time_str.strip()
    match = re.match(r"^(\d{1,2}):(\d{2})$", time_str)
    if not match:
        return None
    
    hour_str, minute_str = match.groups()
    try:
        hour = int(hour_str)
        minute = int(minute_str)
    except ValueError:
        return None

    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return f"{hour:02d}:{minute:02d}"
    return None

def strip_html(text: str) -> str:
    if not text:
        return ""
    clean = re.sub(r"<[^>]*>", "", text)
    return clean.strip()

def truncate_summary(text: str, max_len: int = 250) -> str:
    clean = strip_html(text)
    if len(clean) <= max_len:
        return clean
    return clean[:max_len].rsplit(" ", 1)[0] + "..."

def fetch_feed(url: str) -> list:
    now = time.time()
    if url in _FEED_CACHE:
        cached = _FEED_CACHE[url]
        if now - cached["timestamp"] < CACHE_TTL:
            return cached["entries"]

    try:
        response = httpx.get(url, timeout=10.0, follow_redirects=True)
        if response.status_code == 200:
            parsed = feedparser.parse(response.text)
            entries = []
            for entry in parsed.entries:
                title = strip_html(getattr(entry, "title", "Untitled"))
                summary = truncate_summary(getattr(entry, "summary", getattr(entry, "description", "")), 250)
                link = getattr(entry, "link", "")
                published_parsed = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
                pub_timestamp = time.mktime(published_parsed) if published_parsed else now
                entries.append({
                    "title": title,
                    "summary": summary,
                    "link": link,
                    "timestamp": pub_timestamp
                })
            _FEED_CACHE[url] = {"timestamp": now, "entries": entries}
            return entries
    except Exception:
        pass
    return []

def get_stories_for_topics(user_topics: list) -> tuple[list[dict], bool]:
    feeds_config = load_json_file("feeds.json")
    all_stories = []

    for topic in user_topics:
        urls = feeds_config.get(topic, [])
        for url in urls:
            entries = fetch_feed(url)
            for e in entries:
                all_stories.append({
                    "topic": topic,
                    "title": e["title"],
                    "summary": e["summary"],
                    "source": url.split("//")[1].split("/")[0],
                    "link": e["link"],
                    "timestamp": e["timestamp"],
                    "is_sample": False
                })

    all_stories.sort(key=lambda x: x["timestamp"], reverse=True)

    if not all_stories:
        samples = load_json_file("sample_news.json")
        filtered_samples = [s for s in samples if s.get("topic") in user_topics]
        if not filtered_samples:
            filtered_samples = samples
        for s in filtered_samples:
            all_stories.append({
                "topic": s.get("topic", "general"),
                "title": s.get("title"),
                "summary": truncate_summary(s.get("summary", ""), 250),
                "source": s.get("source", "Sample Source"),
                "link": s.get("link", ""),
                "timestamp": time.time(),
                "is_sample": True
            })
        return all_stories, True

    return all_stories, False

def build_digest(user_topics: list) -> tuple[list[dict], bool]:
    raw_stories, is_sample = get_stories_for_topics(user_topics)
    raw_stories.sort(key=lambda x: x["timestamp"], reverse=True)

    digest = []
    seen_links = set()
    topic_streak = {}

    for story in raw_stories:
        link = story["link"]
        if link in seen_links:
            continue

        topic = story["topic"]
        streak = topic_streak.get(topic, 0)

        if streak >= 2:
            if len(digest) > 0 and digest[-1]["topic"] == topic and len(digest) > 1 and digest[-2]["topic"] == topic:
                continue

        digest.append(story)
        seen_links.add(link)

        for t in topic_streak:
            topic_streak[t] = 0
        topic_streak[topic] = streak + 1

        if len(digest) >= 6:
            break

    if not digest:
        samples = load_json_file("sample_news.json")
        for s in samples[:6]:
            digest.append({
                "topic": s.get("topic", "general"),
                "title": s.get("title"),
                "summary": truncate_summary(s.get("summary", ""), 250),
                "source": s.get("source", "Sample Source"),
                "link": s.get("link", ""),
                "timestamp": time.time(),
                "is_sample": True
            })
        is_sample = True

    return digest, is_sample

def search_stories(user_topics: list, query: str) -> list[dict]:
    raw_stories, _ = get_stories_for_topics(user_topics)
    query_lower = query.lower()
    matches = []
    for s in raw_stories:
        if query_lower in s["title"].lower() or query_lower in s["summary"].lower():
            matches.append(s)
    return matches[:10]

def load_quiz_questions() -> list:
    return load_json_file("quiz.json")

def get_current_time_str() -> str:
    now = datetime.now(TIMEZONE)
    return now.strftime("%H:%M")

def get_current_date_str() -> str:
    now = datetime.now(TIMEZONE)
    return now.strftime("%Y-%m-%d")
