import os
import requests
import json

API_KEY = os.environ.get("GROQ_API_KEY")

def generate_story(language="Arabic"):
    if not API_KEY:
        raise ValueError("GROQ_API_KEY is missing")

    prompt = f"""
    Write an original cinematic horror story in {language}.
    Duration: 40-60 seconds.
    Divide it into 6 short scenes.
    Each scene must include:
    - Visual description
    - Narration
    - Sound effect suggestion

    Return valid JSON only.
    """

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.8
        },
        timeout=60
    )

    response.raise_for_status()
    result = response.json()
    return result["choices"][0]["message"]["content"]


if __name__ == "__main__":
    story = generate_story("Arabic")
    print(story)
