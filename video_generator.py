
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
VIDEO_MODEL = "pruna/p-video"

BASE_URL = "https://api.cloudflare.com/client/v4/accounts"


def get_credentials():
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:
        raise RuntimeError(
            "Missing CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN"
        )

    return account_id, api_token


def get_headers():
    _, token = get_credentials()

    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def generate_scene_image(scene, output):
    account_id, _ = get_credentials()

    description = str(
        scene.get("visual_description", "")
    ).strip()

    if not description:
        raise ValueError(
            f"Scene {scene.get('scene')} has no visual_description"
        )

    style = (
        "Photorealistic cinematic horror movie scene, "
        "vertical composition, realistic characters and "
        "environment, dramatic practical lighting, "
        "atmospheric shadows, professional movie cinematography. "
        "Show only the described scene. "
        "No captions, text, letters, logos, borders, "
        "collage, or split screen. "
    )

    prompt = (
        style + "Scene description: " + description
    )[:2048]

    url = (
        f"{BASE_URL}/{account_id}/ai/run/{FLUX_MODEL}"
    )

    response = requests.post(
        url,
        headers=get_headers(),
        json={
            "prompt": prompt,
            "steps": 4,
        },
        timeout=180,
    )

    if not response.ok:
        raise RuntimeError(
            f"FLUX image generation failed: "
            f"{response.status_code}: {response.text[:1500]}"
        )

    if response.headers.get(
        "content-type", ""
    ).startswith("image/"):

        image_bytes = response.content

    else:
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                "Cloudflare returned an invalid image response"
            ) from exc

        result = payload.get("result", payload)

        encoded = (
            result.get("image")
            if isinstance(result, dict)
            else None
        )

        if not encoded:
            raise RuntimeError(
                f"No image found in Cloudflare response: {payload}"
            )

        image_bytes = base64.b64decode(encoded)

    try:
        with Image.open(BytesIO(image_bytes)) as generated:
            generated.convert("RGB").save(
                output,
                format="JPEG",
                quality=92,
                optimize=True,
            )
    except Exception as exc:
        raise RuntimeError(
            f"Invalid generated image for scene {scene.get('scene')}"
        ) from exc

    print(f"IMAGE CREATED: {output}")


def image_to_data_uri(image_path):
    with Image.open(image_path) as img:
        img = img.convert("RGB")

        buffer = BytesIO()

        img.save(
            buffer,
            format="JPEG",
            quality=88,
            optimize=True,
        )

        encoded = base64.b64encode(
            buffer.getvalue()
        ).decode("utf-8")

    return f"data:image/jpeg;base64,{encoded}"


def generate_ai_video(image_path, scene, output, duration):
    account_id, _ = get_credentials()

    description = str(
        scene.get("visual_description", "")
    ).strip()

    motion = str(
        scene.get("motion_prompt", "")
    ).strip()

    if not motion:
        motion = (
            "Animate this exact image into a realistic cinematic "
            "horror movie shot. Make the characters move naturally. "
            "Add realistic environmental movement, subtle body "
            "motion, atmospheric movement and cinematic camera motion. "
            "Preserve the original characters, faces, clothing, "
            "objects and location. Do not create a slideshow. "
            "The scene must look like real moving footage."
        )

    prompt = (
        description + ". " + motion
    )[:5000]

    image_data = image_to_data_uri(image_path)

    url = f"{BASE_URL}/{account_id}/ai/run"

    payload = {
        "model": VIDEO_MODEL,
        "input": {
            "prompt": prompt,
            "image": image_data,
            "duration": max(1, min(20, int(duration))),
            "resolution": "720p",
            "fps": 24,
            "draft": False,
            "save_audio": False,
            "prompt_upsampling": True,
        },
    }

    print(
        f"GENERATING AI VIDEO FOR SCENE {scene.get('scene')}..."
    )

    response = requests.post(
        url,
        headers=get_headers(),
        json=payload,
        timeout=1200,
    )

    if not response.ok:
        raise RuntimeError(
            f"AI video generation failed: "
            f"HTTP {response.status_code}: "
            f"{response.text[:2000]}"
        )

    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError(
            "Cloudflare returned an invalid video response"
        ) from exc

    if result.get("success") is False:
        raise RuntimeError(
            f"Cloudflare video error: "
            f"{result.get('errors', result)}"
        )

    video_result = result.get("result", {})

    video_url = (
        video_result.get("video")
        if isinstance(video_result, dict)
        else None
    )

    if not video_url:
        raise RuntimeError(
            f"No generated video URL found: {result}"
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
            f"Video download failed: HTTP {response.status_code}"
        )

    with open(output, "wb") as file:
        for chunk in response.iter_content(
            chunk_size=1024 * 1024
        ):
            if chunk:
                file.write(chunk)

    if not output.exists() or output.stat().st_size == 0:
        raise RuntimeError("Downloaded video is empty")

    with open(output, "rb") as file:
        if file.read(8)[4:8] != b"ftyp":
            raise RuntimeError(
                "Downloaded file does not appear to be an MP4 video"
            )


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
            "Command failed:\n" + result.stderr[-4000:]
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
    audio_duration = get_audio_duration(audio)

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
        "-t", str(audio_duration),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        str(output),
    ])


def main():
    stories = sorted(
        Path("stories").glob("*.json")
    )

    if not stories:
        raise FileNotFoundError("No story found in stories folder")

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

        print("\n" + "=" * 45)
        print(f"PROCESSING SCENE {number}")
        print("=" * 45)

        audio = audio_dir / f"scene_{number:02d}.mp3"

        image = image_dir / f"scene_{number:02d}.jpg"

        ai_video = image_dir / f"ai_video_{number:02d}.mp4"

        segment = image_dir / f"segment_{number:02d}.mp4"

        if not audio.exists():
            raise FileNotFoundError(
                f"Missing audio: {audio}"
            )

        # 1. Generate the scene image.
        generate_scene_image(scene, image)

        # 2. Read audio duration.
        audio_duration = get_audio_duration(audio)

        # P-Video supports up to 20 seconds per generation.
        video_duration = max(
            1,
            min(20, math.ceil(audio_duration))
        )

        # 3. Generate a real AI video from the image.
        generate_ai_video(
            image,
            scene,
            ai_video,
            video_duration,
        )

        # 4. Add the original scene audio.
        create_scene_segment(
            ai_video,
            audio,
            segment,
        )

        segments.append(segment)

        print(f"SCENE {number} COMPLETED")

    # 5. Join all generated scene videos.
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
        "-movflags", "+faststart",
        str(final_video),
    ])

    print("\n" + "=" * 50)
    print("FINAL AI HORROR VIDEO CREATED")
    print(f"VIDEO: {final_video}")
    print("=" * 50)


if __name__ == "__main__":
    main()
