import hashlib
import json
import os
from datetime import datetime, timezone

import feedparser
import firebase_admin
from firebase_admin import credentials, firestore

# 1. 初始化 Firebase Admin SDK（從 GitHub Secrets 讀取 JSON）
service_account_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT")
if not service_account_json:
    raise ValueError("找不到環境變數 FIREBASE_SERVICE_ACCOUNT，請確認 GitHub Secrets 設定。")

cred_dict = json.loads(service_account_json)
if not firebase_admin._apps:
    cred = credentials.Certificate(cred_dict)
    firebase_admin.initialize_app(cred)

db = firestore.client()

# 2. 設定 RSS 車訊來源清單（可依需求增減）
RSS_FEEDS = [
    {"source": "Motor1", "url": "https://www.motor1.com/rss/news/all/"},
    {"source": "Car and Driver", "url": "https://www.caranddriver.com/rss/all.xml/"},
]

# 3. 常見汽車品牌清單（用於從標題中初步辨識品牌）
KNOWN_BRANDS = [
    "Toyota", "Lexus", "Honda", "Nissan", "Mazda", "Subaru", "Mitsubishi",
    "Hyundai", "Kia", "BMW", "Mercedes-Benz", "Audi", "Volkswagen", "Porsche",
    "Volvo", "Tesla", "Ford", "Chevrolet", "Jeep", "Rivian", "Lucid", "BYD",
    "MG", "Luxgen", "Ferrari", "Lamborghini", "McLaren", "Aston Martin"
]

# 4. 新車發表相關關鍵字
RELEASE_KEYWORDS = [
    "debut", "reveal", "unveil", "new", "2026", "2027", "launch",
    "price", "pricing", "electric", "ev", "hybrid", "first drive"
]


def detect_brand(text: str) -> str:
    lower_text = text.lower()
    for brand in KNOWN_BRANDS:
        if brand.lower() in lower_text:
            return brand
    return "Other"


def is_release_news(title: str, summary: str) -> bool:
    combined = f"{title} {summary}".lower()
    return any(kw in combined for kw in RELEASE_KEYWORDS)


def make_doc_id(link: str) -> str:
    # 使用連結的 SHA-256 雜湊作為 Document ID，確保同一篇報導不會重複建立
    return hashlib.sha256(link.encode("utf-8")).hexdigest()[:28]


def fetch_and_store():
    saved_count = 0

    for feed_info in RSS_FEEDS:
        source_name = feed_info["source"]
        feed_url = feed_info["url"]
        print(f"正在抓取 {source_name}: {feed_url}")

        parsed = feedparser.parse(feed_url)
        for entry in parsed.entries[:20]:  # 每次每個來源最多處理最新 20 筆
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            summary = entry.get("summary", "").strip()
            published = entry.get("published", "")

            if not title or not link:
                continue

            if not is_release_news(title, summary):
                continue

            doc_id = make_doc_id(link)
            brand = detect_brand(f"{title} {summary}")

            doc_data = {
                "brand": brand,
                "title": title,
                "summary": summary[:300],
                "source": source_name,
                "source_url": link,
                "published_raw": published,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

            db.collection("cars").document(doc_id).set(doc_data, merge=True)
            saved_count += 1

    print(f"完成！共更新/寫入 {saved_count} 筆新車相關資訊至 Firestore (cars)。")


if __name__ == "__main__":
    fetch_and_store()
