
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import textwrap

WIDTH, HEIGHT = 1080, 1920

def get_font(size):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]
    for path in paths:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def create_scene_image(scene, output):
    image = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = image.load()

    # Cinematic dark gradient background
    for y in range(HEIGHT):
        for x in range(WIDTH):
            darkness = int(12 + 24 * (y / HEIGHT))
            pixels[x, y] = (
                darkness + 8,
                max(0, darkness - 5),
                max(0, darkness - 8)
            )

    draw = ImageDraw.Draw(image)

    # Atmospheric light
    draw.ellipse(
        (200, 250, 880, 950),
        fill=(35, 25, 28)
    )

    # Scene number
    title_font = get_font(65)
    body_font = get_font(43)

    draw.text(
        (80, 120),
        f"SCENE {scene['scene']}",
        font=title_font,
        fill=(210, 170, 150)
    )

    description = scene.get("visual_description", "")
    lines = textwrap.wrap(description, width=35)

    y = 1250
    for line in lines[:7]:
        draw.text(
            (80, y),
            line,
            font=body_font,
            fill=(235, 225, 220)
        )
        y += 65

    # Cinematic borders
    draw.rectangle(
        (35, 35, WIDTH - 35, HEIGHT - 35),
        outline=(100, 65, 60),
        width=3
    )

    image.save(output, quality=95)

def run_command(command):
    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )

def main():
    stories = sorted(Path("stories").glob("*.json"))

    if not stories:
        raise FileNotFoundError("No story found")

    story_file = stories[-1]

    with open(story_file, encoding="utf-8") as f:
        story = json.load(f)

    story_name = story_file.stem
    audio_dir = Path("audio") / story_name
    image_dir = Path("scene_images") / story_name
    video_dir = Path("videos")

    image_dir.mkdir(parents=True, exist_ok=True)
    video_dir.mkdir(exist_ok=True)

    segments = []

    for scene in story["scenes"]:
        number = scene["scene"]

        audio = audio_dir / f"scene_{number:02d}.mp3"
        image = image_dir / f"scene_{number:02d}.jpg"
        segment = image_dir / f"segment_{number:02d}.mp4"

        if not audio.exists():
            raise FileNotFoundError(f"Missing audio: {audio}")

        create_scene_image(scene, image)

        # Read audio duration
        result = subprocess.check_output([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio)
        ])

        duration = float(result.decode().strip()) + 0.3

        run_command([
            "ffmpeg", "-y",
            "-loop", "1",
            "-framerate", "25",
            "-i", str(image),
            "-i", str(audio),
            "-vf",
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,format=yuv420p",
            "-t", str(duration),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            str(segment)
        ])

        segments.append(segment)

    # Create concat list
    concat_file = image_dir / "concat.txt"

    with open(concat_file, "w") as f:
        for segment in segments:
            f.write(f"file '{segment.resolve()}'\n")

    final_video = video_dir / f"{story_name}.mp4"

    run_command([
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(final_video)
    ])

    print(f"VIDEO CREATED: {final_video}")

if __name__ == "__main__":
    main()
