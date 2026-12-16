import os
import json
import time
import datetime
import requests
import feedparser
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()

PODCAST_FEEDS = [
    {"name": "The MBW Podcast", "url": "https://media.rss.com/music-business-worldwide/feed.xml", "lang": "EN"},
    {"name": "How Music Charts", "url": "https://feeds.transistor.fm/how-music-charts-from-chartmetric", "lang": "EN"},
    {"name": "The New Music Business", "url": "https://feeds.acast.com/public/shows/6b22dabf-b9be-45c2-bddb-1483c14ab221", "lang": "EN"},
    {"name": "And The Writer Is...", "url": "https://feeds.acast.com/public/shows/05db9598-9baf-443a-ab69-21a77284c034", "lang": "EN"},
    {"name": "Trapital", "url": "https://feeds.megaphone.fm/ALIAL5947999035", "lang": "EN"},
    {"name": "Monte le Son", "url": "https://dans-le-tempo.podigee.io/feed/mp3", "lang": "FR"},
]

MODELS_TO_TRY = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
]


def fetch_latest_podcasts():
    episodes = []
    for feed_info in PODCAST_FEEDS:
        try:
            feed = feedparser.parse(feed_info["url"])
            if feed.entries:
                latest = feed.entries[0]
                episodes.append({
                    "podcast": feed_info["name"],
                    "lang": feed_info["lang"],
                    "title": latest.get("title", "Sans titre"),
                    "published": latest.get("published", ""),
                    "summary_raw": latest.get("summary", "")[:2200],
                    "link": latest.get("link", ""),
                })
        except Exception as e:
            print(f"Erreur podcast {feed_info['name']}: {e}")
    return episodes


def fetch_youtube_music_fr():
    if not YOUTUBE_API_KEY:
        return []
    try:
        url = "https://www.googleapis.com/youtube/v3/videos"
        params = {
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": "FR",
            "videoCategoryId": "10",  # Catégorie Musique
            "maxResults": 12,
            "key": YOUTUBE_API_KEY,
        }
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        items = []
        for idx, v in enumerate(r.json().get("items", []), start=1):
            snip = v.get("snippet", {})
            stats = v.get("statistics", {})
            items.append({
                "rank_fr": idx,
                "title": snip.get("title", ""),
                "channel": snip.get("channelTitle", ""),
                "tags": (snip.get("tags") or [])[:6],
                "views": stats.get("viewCount", ""),
            })
        return items
    except Exception as e:
        print(f"Erreur YouTube API: {e}")
        return []


def generate_daily_briefing():
    raw_podcasts = fetch_latest_podcasts()
    yt_fr = fetch_youtube_music_fr()
    today_str = datetime.date.today().strftime("%Y-%m-%d")

    prompt = f"""
    Tu es un analyste A&R, Publishing et Music Business senior basé à Paris.
    Nous sommes le {today_str}.

    1. Voici les derniers épisodes de podcasts industrie musicale :
    {json.dumps(raw_podcasts, ensure_ascii=False)}

    2. Voici les vidéos musique populaires en France sur YouTube (si vide, appuie-toi sur ta veille du marché FR/EU) :
    {json.dumps(yt_fr, ensure_ascii=False)}

    Génère un objet JSON valide respectant strictement cette structure :
    {{
      "updated_at": "{today_str} 06:00",
      "radar_notes": "Synthèse stratégique en 2 phrases des signaux faibles du jour en France et en Europe (édition, catalogues, formats courts).",
      "podcasts": [
        {{
          "podcast": "Nom du podcast",
          "episode": "Titre de l'épisode",
          "lang": "FR ou EN",
          "key_takeaways": ["Point clé 1", "Point clé 2"]
        }}
      ],
      "trends": [
        {{
          "id": "tr_1",
          "title": "Titre du morceau ou trend",
          "artist": "Nom artiste ou créateur",
          "region": "FR ou EU",
          "platform": "TikTok ou IG Reels ou YT Shorts ou Threads",
          "hashtag": "#hashtag_principal",
          "growth": "ex: +240% / 24h",
          "creations": "ex: 14,2K vidéos",
          "indie": true,
          "genre": "Style musical",
          "insight": "Analyse courte de la dynamique en France ou en Europe et opportunité édition/A&R."
        }}
      ]
    }}
    Fournis entre 6 et 8 entrées variées dans "trends" couvrant France et Europe sur TikTok, IG Reels, YT Shorts et Threads.
    """

    last_error = None
    for model_name in MODELS_TO_TRY:
        for attempt in range(1, 3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.35,
                    ),
                )
                data = json.loads(response.text)
                with open("data.json", "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                print(f"OK via {model_name}")
                return
            except Exception as e:
                last_error = e
                print(f"Échec {model_name} ({attempt}/2): {e}")
                time.sleep(5)

    raise last_error


if __name__ == "__main__":
    generate_daily_briefing()
