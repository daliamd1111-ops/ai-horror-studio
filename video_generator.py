
import base64
import json
import os
import subprocess
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

CLOUDFLARE_MODEL = "@cf/black-forest-labs/flux-1-schnell"

CLOUDFLARE_API_URL = (
    "https://api.cloudflare.com/client/v4/accounts/"
    "{account_id}/ai/run/" + CLOUDFLARE_MODEL
)


def generate_scene_image(scene, output):
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:
        raise RuntimeError(
            "Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN "
            "GitHub secrets."
        )

    description = str(
        scene.get("visual_description", "")
    ).strip()

    if not description:
        raise ValueError(
            f"Scene {scene.get('scene')} has no visual_description"
        )

    style = (
        "Photorealistic cinematic horror film still, "
        "vertical composition, realistic environment and "
        "natural textures, dramatic practical lighting, "
        "atmospheric shadows, professional movie cinematography. "
        "Show only the described scene. "
        "No captions, text, letters, logos, borders, "
        "collage, or split screen. "
    )

    prompt = (style + "Scene description: " + description)[:2048]

    response = requests.post(
        CLOUDFLARE_API_URL.format(account_id=account_id),
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        },
        json={
            "prompt": prompt,
            "steps": 4
        },
        timeout=180,
    )

    if not response.ok:
        raise RuntimeError(
            f"Cloudflare image generation failed for scene "
            f"{scene.get('scene')}: "
            f"HTTP {response.status_code}: "
            f"{response.text[:1200]}"
        )

    if response.headers.get("content-type", "").startswith("image/"):
        image_bytes = response.content

    else:
        try:
            payload = response.json()

        except ValueError as exc:
            raise RuntimeError(
                "Cloudflare returned an unreadable image response"
            ) from exc

        if payload.get("success") is False:
            raise RuntimeError(
                f"Cloudflare API error: {payload.get('errors', payload)}"
            )

        result = payload.get("result", payload)

        encoded = (
            result.get("image")
            if isinstance(result, dict)
            else None
        )

        if not encoded:
            raise RuntimeError(
                "Cloudflare response contained no image. "
                f"Response keys: {list(payload.keys())}"
            )

        try:
            image_bytes = base64.b64decode(
                encoded,
                validate=True
            )

        except (ValueError, TypeError) as exc:
            raise RuntimeError(
                "Cloudflare returned invalid base64 image data"
            ) from exc

    try:
        with Image.open(BytesIO(image_bytes)) as generated:
            generated.convert("RGB").save(
                output,
                format="JPEG",
                quality=94,
                optimize=True
            )

    except Exception as exc:
        raise RuntimeError(
            f"Generated image for scene "
            f"{scene.get('scene')} is invalid"
        ) from exc

    print(f"IMAGE CREATED: {output}")


def run_command(command):
    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )


def get_audio_duration(audio):
    result = subprocess.check_output([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio)
    ])

    return float(result.decode().strip()) + 0.3


def main():
    stories = sorted(
        Path("stories").glob("*.json")
    )

    if not stories:
        raise FileNotFoundError("No story found")

    story_file = stories[-1]

    with open(story_file, encoding="utf-8") as file:
        story = json.load(file)

    scenes = story.get("scenes")

    if not isinstance(scenes, list) or not scenes:
        raise ValueError(
            "Story JSON must contain a non-empty scenes list"
        )

    story_name = story_file.stem

    audio_dir = Path("audio") / story_name
    image_dir = Path("scene_images") / story_name
    video_dir = Path("videos")

    image_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)

    segments = []

    for scene in scenes:

        number = int(scene["scene"])

        audio = audio_dir / f"scene_{number:02d}.mp3"
        image = image_dir / f"scene_{number:02d}.jpg"
        segment = image_dir / f"segment_{number:02d}.mp4"

        if not audio.exists():
            raise FileNotFoundError(
                f"Missing audio: {audio}"
            )

        # Generate a separate AI image for this scene.
        generate_scene_image(scene, image)

        duration = get_audio_duration(audio)

        # Digital camera movement on the generated image.
        video_filter = (
            "scale=1080:1920:"
            "force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            "zoompan="
            "z='min(zoom+0.0005,1.08)':"
            "x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':"
            "d=1:"
            "s=1080x1920:"
            "fps=25,"
            "format=yuv420p"
        )

        run_command([
            "ffmpeg",
            "-y",
            "-loop", "1",
            "-framerate", "25",
            "-i", str(image),
            "-i", str(audio),
            "-vf", video_filter,
            "-t", str(duration),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            str(segment)
        ])

        segments.append(segment)

    # Join all scene videos.
    concat_file = image_dir / "concat.txt"

    with open(concat_file, "w", encoding="utf-8") as file:
        for segment in segments:
            file.write(
                f"file '{segment.resolve()}'\n"
            )

    final_video = video_dir / f"{story_name}.mp4"

    run_command([
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(final_video)
    ])

    print(f"VIDEO CREATED: {final_video}")


if __name__ == "__main__":
    main()
