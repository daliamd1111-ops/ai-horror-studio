
import os
import json
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YOUTUBE_REFRESH_TOKEN"]

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def main():
    videos = list(Path("videos").glob("*.mp4"))

    if not videos:
        raise FileNotFoundError("No MP4 video found in videos/")

    video_path = max(videos, key=lambda p: p.stat().st_mtime)

    story_path = Path("stories") / f"{video_path.stem}.json"
    title = video_path.stem.replace("_", " ")
    description = "A cinematic horror story. Subscribe for more!"

    if story_path.exists():
        with open(story_path, "r", encoding="utf-8") as f:
            story = json.load(f)
            title = story.get("title", title)

    credentials = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=SCOPES
    )

    youtube = build("youtube", "v3", credentials=credentials)

    request = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title[:100],
                "description": description,
                "categoryId": "24",
                "tags": ["horror", "shorts", "scary story"]
            },
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": False
            }
        },
        media_body=MediaFileUpload(
            str(video_path),
            mimetype="video/mp4",
            resumable=True
        )
    )

    response = request.execute()
    print("Upload successful!")
    print("YouTube Video ID:", response["id"])

if __name__ == "__main__":
    main()
