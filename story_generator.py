
import os
import json
import requests
from datetime import datetime, timezone
from pathlib import Path

API_KEY = os.environ.get("GROQ_API_KEY")
MODEL = "openai/gpt-oss-120b"

def generate_story(language="Arabic"):
    if not API_KEY:
        raise ValueError("GROQ_API_KEY is missing")

    prompt = f"""
Create an original cinematic horror story in {language}.
Duration: 40-60 seconds.
Divide it into exactly 6 scenes.

Return valid JSON only, using this structure:
{{
  "title": "Story title",
  "language": "{language}",
  "scenes": [
    {{
      "scene": 1,
      "visual_description": "Visual details",
      "narration": "Narration text",
      "sound_effect": "Sound effect"
    }}
  ]
}}

Make the story suspenseful, original, and suitable for YouTube Shorts.
"""

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": MODEL,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.8
        },
        timeout=90
    )

    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]

    # Extract and validate JSON
    start = content.find("{")
    end = content.rfind("}") + 1

    if start == -1 or end == 0:
        raise ValueError("Model did not return valid JSON")

    story = json.loads(content[start:end])

    if len(story.get("scenes", [])) != 6:
        raise ValueError("Story must contain exactly 6 scenes")

    # Save story
    output_dir = Path("stories")
    output_dir.mkdir(exist_ok=True)

    filename = datetime.now(timezone.utc).strftime(
        "story_%Y%m%d_%H%M%S.json"
    )

    output_path = output_dir / filename

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(story, file, ensure_ascii=False, indent=2)

    print(f"Story saved successfully: {output_path}")
    print(json.dumps(story, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    generate_story("Arabic")
