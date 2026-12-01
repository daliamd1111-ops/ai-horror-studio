
import base64
import json
import math
import os
import subprocess
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image


FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"

VIDEO_MODEL = "xai/grok-imagine-video-1.5-preview"

BASE_URL = "https://api.cloudflare.com/client/v4/accounts/{account_id}"

VIDEO_URL = BASE_URL + "/ai/run"

IMAGE_URL = BASE_URL + "/images/v1"


def get_credentials():
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:
        raise RuntimeError(
            "Missing Cloudflare account credentials."
        )

    return account_id, api_token


def headers():
    _, token = get_credentials()

    return {
        "Authorization": f"Bearer {token}"
    }


def generate_scene_image(scene, output):

    account_id, _ = get_credentials()

    description = str(
        scene.get("visual_description", "")
    ).strip()

    if not description:
        raise ValueError(
            f"Scene {scene.get('scene')} has no description"
        )

    style = (
        "Photorealistic cinematic horror movie still. "
        "Vertical 9:16 composition. "
        "Realistic human characters and environments. "
        "Dark cinematic lighting, realistic textures, "
        "professional horror cinematography. "
        "No captions, no text, no logos."
    )

    prompt = (
        style + " Scene description: " + description
    )[:2048]

    response = requests.post(
        f"{BASE_URL.format(account_id=account_id)}/ai/run/{FLUX_MODEL}",
        headers={
            **headers(),
            "Content-Type": "application/json",
        },
        json={
            "prompt": prompt,
            "steps": 4,
        },
        timeout=180,
    )

    if not response.ok:
        raise RuntimeError(
            f"FLUX error: {response.status_code} "
            f"{response.text[:1000]}"
        )

    if response.headers.get("content-type", "").startswith("image/"):
        image_bytes = response.content

    else:
        payload = response.json()
        result = payload.get("result", payload)

        encoded = (
            result.get("image")
            if isinstance(result, dict)
            else None
        )

        if not encoded:
            raise RuntimeError(
                f"No image returned: {payload}"
            )

        image_bytes = base64.b64decode(encoded)

    with Image.open(BytesIO(image_bytes)) as generated:
        generated.convert("RGB").save(
            output,
            format="JPEG",
            quality=94,
        )

    print(f"IMAGE CREATED: {output}")


def upload_image(image_path):

    account_id, _ = get_credentials()

    endpoint = IMAGE_URL.format(account_id=account_id)

    with open(image_path, "rb") as image_file:

        response = requests.post(
            endpoint,
            headers=headers(),
            files={
                "file": (
                    Path(image_path).name,
                    image_file,
                    "image/jpeg",
                )
            },
            timeout=180,
        )

    if not response.ok:
        raise RuntimeError(
            "Cloudflare image upload failed: "
            f"{response.status_code} "
            f"{response.text[:1200]}"
        )

    payload = response.json()

    if not payload.get("success"):
        raise RuntimeError(
            f"Image upload error: {payload}"
        )

    result = payload.get("result", {})
    variants = result.get("variants", [])

    if not variants:
        raise RuntimeError(
            "Cloudflare returned no public image URL. "
            "Check Cloudflare Images delivery settings."
        )

    image_url = variants[0]

    print("IMAGE UPLOADED")

    return image_url


def generate_ai_video(image_url, scene, output):

    account_id, _ = get_credentials()

    description = str(
        scene.get("visual_description", "")
    ).strip()

    motion = str(
        scene.get("motion_prompt", "")
    ).strip()

    if not motion:
        motion = (
            "Animate the existing scene naturally. "
            "Create realistic character movement, "
            "subtle environmental motion and cinematic "
            "camera movement. Preserve the original "
            "characters, clothing, environment and composition. "
            "Make it look like a real horror movie scene."
        )

    prompt = (
        "Create a cinematic horror movie shot. "
        + description
        + ". "
        + motion
    )[:2000]

    duration = int(
        scene.get("video_duration", 5)
    )

    duration = max(1, min(15, duration))

    endpoint = VIDEO_URL.format(account_id=account_id)

    response = requests.post(
        endpoint,
        headers={
            **headers(),
            "Content-Type": "application/json",
        },
        json={
            "model": VIDEO_MODEL,
            "input": {
                "prompt": prompt,
                "image": {
                    "url": image_url
                },
                "duration": duration,
                "aspect_ratio": "9:16",
                "resolution": "480p",
            },
        },
        timeout=900,
    )

    if not response.ok:
        raise RuntimeError(
            "AI video generation failed: "
            f"HTTP {response.status_code}: "
            f"{response.text[:1500]}"
        )

    payload = response.json()

    result = payload.get("result", {})

    video_url = result.get("video")

    if not video_url:
        raise RuntimeError(
            f"No video returned by Cloudflare: {payload}"
        )

    download_video(video_url, output)

    print(f"AI VIDEO CREATED: {output}")


def download_video(url, output):

    response = requests.get(
        url,
        stream=True,
        timeout=300,
    )

    if not response.ok:
        raise RuntimeError(
            f"Video download failed: {response.status_code}"
        )

    with open(output, "wb") as file:

        for chunk in response.iter_content(
            chunk_size=1024 * 1024
        ):
            if chunk:
                file.write(chunk)

    if not output.exists() or output.stat().st_size == 0:
        raise RuntimeError("Downloaded video is empty")


def run_command(command):

    result = subprocess.run(
        command,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed:\n{result.stderr[-3000:]}"
        )


def get_audio_duration(audio):

    result = subprocess.check_output([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio),
    ])

    return float(result.decode().strip())


def create_scene_segment(video, audio, output):

    duration = get_audio_duration(audio)

    run_command([
        "ffmpeg",
        "-y",
        "-stream_loop", "-1",
        "-i", str(video),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf",
        (
            "scale=1080:1920:"
            "force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            "fps=25,"
            "format=yuv420p"
        ),
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(output),
    ])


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
        raise ValueError("Story has no scenes")

    story_name = story_file.stem

    audio_dir = Path("audio") / story_name
    image_dir = Path("scene_images") / story_name
    video_dir = Path("videos")

    image_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(parents=True, exist_ok=True)

    segments = []

    for scene in scenes:

        number = int(scene["scene"])

        print(f"\nPROCESSING SCENE {number}")

        audio = audio_dir / f"scene_{number:02d}.mp3"

        image = image_dir / f"scene_{number:02d}.jpg"

        ai_video = image_dir / f"ai_video_{number:02d}.mp4"

        segment = image_dir / f"segment_{number:02d}.mp4"

        if not audio.exists():
            raise FileNotFoundError(
                f"Missing audio: {audio}"
            )

        # Step 1: Generate scene image.
        generate_scene_image(scene, image)

        # Step 2: Upload image to Cloudflare Images.
        public_image_url = upload_image(image)

        # Step 3: Generate a real AI video from the image.
        audio_duration = get_audio_duration(audio)

        scene["video_duration"] = min(
            15,
            max(1, math.ceil(audio_duration))
        )

        generate_ai_video(
            public_image_url,
            scene,
            ai_video,
        )

        # Step 4: Add original scene audio.
        create_scene_segment(
            ai_video,
            audio,
            segment,
        )

        segments.append(segment)

        print(f"SCENE {number} COMPLETED")

    # Step 5: Join all scenes.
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
        str(final_video),
    ])

    print("\n" + "=" * 40)
    print("FINAL AI HORROR VIDEO CREATED")
    print(final_video)
    print("=" * 40)


if __name__ == "__main__":
    main()
