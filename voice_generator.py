
import asyncio
import json
from pathlib import Path

import edge_tts

STORIES_DIR = Path("stories")
AUDIO_DIR = Path("audio")

VOICES = {
    "Arabic": "ar-EG-SalmaNeural",
    "English": "en-US-AriaNeural"
}

async def generate_voice():
    files = sorted(STORIES_DIR.glob("*.json"))

    if not files:
        raise FileNotFoundError("No story found in stories folder")

    story_file = files[-1]

    with open(story_file, "r", encoding="utf-8") as file:
        story = json.load(file)

    language = story.get("language", "Arabic")
    voice = VOICES.get(language, VOICES["Arabic"])

    story_name = story_file.stem
    output_dir = AUDIO_DIR / story_name
    output_dir.mkdir(parents=True, exist_ok=True)

    for scene in story.get("scenes", []):
        number = scene["scene"]
        narration = scene.get("narration", "").strip()

        if not narration:
            continue

        output_file = output_dir / f"scene_{number:02d}.mp3"

        communicator = edge_tts.Communicate(
            narration,
            voice
        )

        await communicator.save(str(output_file))

        print(f"Audio created: {output_file}")

    print("All scene audio files generated successfully!")

if __name__ == "__main__":
    asyncio.run(generate_voice())
