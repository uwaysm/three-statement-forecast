"""Record the offline sample. From the repository root run python scripts/record_demo.py."""

from __future__ import annotations

import argparse
from array import array
from contextlib import contextmanager
from html import escape
import json
from math import cos, sin, tau
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time
from typing import TYPE_CHECKING, Iterator, TypedDict
from urllib.error import URLError
from urllib.request import urlopen
import wave

from openpyxl import load_workbook
from three_statement.reports import aud

if __package__:
    from .capture_screenshots import SIZE, cash_option, open_dashboard, visible_grid, wait_for_view
else:
    from capture_screenshots import SIZE, cash_option, open_dashboard, visible_grid, wait_for_view

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page


class Scene(TypedDict):
    id: str
    action: str
    narration: str
    caption: str
    start: float
    end: float
    narration_seconds: float


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "exports/demo_work"
MEDIA = ROOT / "docs/media"
STAGING = ROOT.parent / "_staging"
FPS = 30


def ffmpeg(*args: object, report: bool = False) -> str:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel",
         "info" if report else "error", *map(str, args)],
        cwd=WORK, check=True, text=True, stderr=subprocess.PIPE if report else None,
    ).stderr or ""


def duration(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ]))


def speech_tempo(seconds: float, count: int) -> float:
    """Keep natural speech when it fits, otherwise target 76 seconds with pauses."""
    padding = .8 * count
    return 1 if 60 <= seconds and seconds + padding <= 88 else seconds / (76 - padding)


def scene_frames(samples: int) -> int:
    """Add the lead and trailing pause, rounding to the nearest video frame."""
    return round((samples / 48000 + .8) * FPS)


def narrate(voice: str) -> list[Scene]:
    scenes: list[Scene] = json.loads((ROOT / "scripts/demo_narration.json").read_text())
    model = Path(voice)
    if not model.is_file():
        model = STAGING / "voices" / model.with_suffix(".onnx")
    piper = STAGING / "tts/bin/piper"
    # Piper writes one timestamped file per line. Load the model only once.
    with TemporaryDirectory(dir=WORK) as tmp:
        subprocess.run([
            piper if piper.exists() else "piper", "-m", model.resolve(),
            "-d", tmp, "--sentence-silence", "0.13",
        ], input="\n".join(s["narration"] for s in scenes), text=True, check=True)
        clips = sorted(Path(tmp).glob("*.wav"), key=lambda p: int(p.stem))
        seconds = sum(map(duration, clips))
        tempo = speech_tempo(seconds, len(scenes))
        with wave.open(str(WORK / "voice.wav"), "wb") as track:
            track.setparams((1, 2, 48000, 0, "NONE", ""))
            frame = 0
            for scene, clip in zip(scenes, clips, strict=True):
                if len(scene["caption"]) > 65:
                    raise ValueError(f"Caption too long in {scene['id']}")
                path = WORK / f"{scene['id']}.wav"
                ffmpeg("-i", clip, "-af", f"atempo={tempo}" if tempo != 1 else "anull",
                       "-ar", 48000, "-ac", 1, path)
                with wave.open(str(path)) as wav:
                    n = wav.getnframes()
                    frames = scene_frames(n)
                    scene.update(start=frame / FPS, end=(frame + frames) / FPS,
                                 narration_seconds=n / 48000)
                    frame += frames
                    lead = 14400  # 300 ms
                    track.writeframes(bytes(lead * 2))
                    track.writeframes(wav.readframes(n))
                    track.writeframes(bytes((frames * (48000 // FPS) - lead - n) * 2))
    (WORK / "timeline.json").write_text(json.dumps(scenes, indent=2) + "\n")
    return scenes


def music() -> None:
    """One seamless loop. Overlap the last two seconds of each chord with the next."""
    rate = 24000
    chords = [(48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 57, 64), (43, 50, 55, 59)]
    samples = array("h", [0]) * (20 * rate)
    for index, chord in enumerate(chords):
        notes = [tau * 440 * 2 ** ((key - 69) / 12) for key in chord]
        for i in range(7 * rate):
            t = i / rate
            ramp = min(t, 2, 7 - t) / 2
            envelope = (1 - cos(tau / 2 * ramp)) / 2
            sound = sum(sin(f * t) + .09 * sin(2 * f * t) for f in notes)
            samples[(index * 5 * rate + i) % len(samples)] += round(850 * envelope * sound)
    with wave.open(str(WORK / "pad.wav"), "wb") as pad:
        pad.setparams((1, 2, rate, 0, "NONE", ""))
        pad.writeframes(samples.tobytes())


LOUDNESS = "loudnorm=I=-16:TP=-2.5:LRA=9"


def measure(path: str) -> dict[str, str]:
    log = ffmpeg("-i", path, "-vn", "-af", LOUDNESS + ":print_format=json",
                 "-f", "null", "-", report=True)
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def mix_audio(total: float) -> dict[str, str]:
    music()
    graph = (
        "[0:a]highpass=f=75,pan=stereo|c0=c0|c1=c0,asplit[voice][key];"
        f"[1:a]atrim=duration={total},lowpass=f=600,pan=stereo|c0=c0|c1=c0,"
        f"adelay=0|17,afade=in:d=2,afade=out:st={total-3}:d=3[pad];"
        "[pad][key]sidechaincompress=threshold=0.045:ratio=3:attack=40:release=650[bed];"
        "[voice][bed]amix=inputs=2:duration=first:normalize=0"
    )
    ffmpeg("-i", "voice.wav", "-stream_loop", -1, "-i", "pad.wav",
           "-filter_complex", graph, "-ar", 48000, "-c:a", "pcm_f32le", "mix.wav")
    levels = measure("mix.wav")
    params = ":".join(f"measured_{key}={levels['input_' + key.lower()]}"
                      for key in ("I", "TP", "LRA", "thresh"))
    ffmpeg("-i", "mix.wav", "-af",
           f"{LOUDNESS}:{params}:offset={levels['target_offset']}:linear=true",
           "-ar", 48000, "-ac", 2, "-c:a", "aac", "-b:a", "160k", "audio.m4a")
    return measure("audio.m4a")


@contextmanager
def serve() -> Iterator[str]:
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    except PermissionError:
        raise SystemExit("Recording needs a local TCP port. This environment blocks loopback sockets.") from None
    url = f"http://127.0.0.1:{port}"
    with (WORK / "streamlit.log").open("w") as log:
        process = subprocess.Popen([
            ROOT / ".venv/bin/streamlit", "run", "app/streamlit_app.py",
            "--server.port", str(port), "--server.address", "127.0.0.1",
            "--server.headless", "true", "--server.fileWatcherType", "none",
        ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    break
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError(f"Streamlit startup timed out. See {log.name}")
            if process.poll() is not None:
                raise RuntimeError(f"Streamlit failed to start. See {log.name}")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def workbook_card(path: Path) -> str:
    """Preview the final year directly from the downloaded comparison sheet."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book["Scenario comparison"]
        rows = list(sheet.iter_rows(min_row=5, values_only=True))
        last = max(row[1] for row in rows)
        table = [f"<strong>{escape(path.name)} · FY{last}</strong>",
                 "<table><tr><th>Scenario</th><th>Revenue</th><th>EBITDA</th>"
                 "<th>Cash</th><th>Total debt</th></tr>"]
        for name, year, *values in rows:
            if year == last:
                cells = "".join(f"<td>{aud(value)}</td>" for value in values)
                table.append(f"<tr><td>{escape(name)}</td>{cells}</tr>")
        sheets = "  ·  ".join(map(escape, book.sheetnames))
        table.append(f"</table><small>{sheets}</small>")
        return "".join(table)
    finally:
        book.close()


def scroll(container: Locator, top: float, ms: int = 1000) -> None:
    container.evaluate("""(el, [top, ms]) => new Promise(resolve => {
        const from = el.scrollTop, start = performance.now();
        const to = Math.min(top, el.scrollHeight - el.clientHeight);
        function tick(now) {
            const t = Math.min(1, Math.max(0, (now-start)/ms));
            el.scrollTop = from + (to-from) * (1-Math.cos(Math.PI*t))/2;
            if (t < 1) requestAnimationFrame(tick);
            else resolve();
        }
        requestAnimationFrame(tick);
    })""", [top, ms])


class Walkthrough:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.main = page.get_by_test_id("stMain")
        self.sidebar = page.get_by_test_id("stSidebarContent")
        self.pointer = (345, 175)
        page.evaluate("""() => {
            const pointer = document.querySelector('#demo-pointer');
            document.addEventListener('mousemove', e => {
                pointer.style.transform = 'translate('+e.clientX+'px,'+e.clientY+'px)';
            }, true);
            document.addEventListener('mousedown', e => {
                const dot = document.createElement('div');
                dot.style.cssText = 'position:fixed;width:32px;height:32px;background:#00786e55;'
                    + 'border:2px solid #00786e;border-radius:50%;pointer-events:none;z-index:2147483644';
                dot.style.left = e.clientX-16+'px';
                dot.style.top = e.clientY-16+'px';
                document.body.append(dot);
                dot.animate([{transform:'scale(.5)'},{transform:'scale(1.5)',opacity:0}],
                            430).finished.then(() => dot.remove());
            }, true);
        }""")
        page.mouse.move(*self.pointer)
        page.wait_for_timeout(500)

    def move(self, x: float, y: float, ms: int = 650) -> None:
        x0, y0 = self.pointer
        start = time.monotonic()
        while True:
            t = min(1, (time.monotonic() - start) * 1000 / ms)
            k = (1 - cos(t * tau / 2)) / 2
            self.page.mouse.move(x0 + (x-x0)*k, y0 + (y-y0)*k)
            if t == 1:
                break
            self.page.wait_for_timeout(24)
        self.pointer = (x, y)

    def point(self, target: Locator, ms: int = 600, fraction: float = .5, dy: float = 0) -> None:
        target.wait_for(state="visible")
        box = target.bounding_box()
        self.move(box["x"] + box["width"] * fraction, box["y"] + box["height"]/2 + dy, ms)

    def click(self, target: Locator, ms: int = 600) -> None:
        self.point(target, ms)
        self.page.wait_for_timeout(160)
        target.click(delay=100)

    def card(self, name: str, html: str = "") -> None:
        self.page.evaluate("""([name, html]) => {
            const card = document.querySelector('#demo-card');
            card.querySelector('section').innerHTML = html;
            card.className = name;
            card.style.opacity = '1';
        }""", [name, html])

    def title(self) -> None:
        self.page.locator("#demo-sync").evaluate("el => el.remove()")

    def metric(self, label: str) -> Locator:
        return self.main.get_by_test_id("stMetric").filter(has_text=label)

    def wait_for_cash(self, amount: str, plots: int = 2) -> None:
        """Confirm the rerun reached the projected cash balance before moving on."""
        self.metric("Cash").get_by_test_id("stMetricValue").filter(has_text=amount).wait_for()
        wait_for_view(self.page, plots=plots)

    def scenario(self, name: str, cash: str, plots: int = 2) -> None:
        self.click(self.sidebar.get_by_role("combobox"), 450)
        self.click(self.page.get_by_role("option").filter(has_text=name), 350)
        self.wait_for_cash(cash, plots)

    def tab(self, name: str, plots: int = 0) -> None:
        self.click(self.main.get_by_role("tab", name=name, exact=True))
        wait_for_view(self.page, plots)

    def overview(self) -> None:
        self.page.locator("#demo-card").evaluate("el => el.style.opacity = '0'")
        self.page.wait_for_timeout(1200)
        self.point(self.main.get_by_text("Liquidity and borrowing", exact=True), 1100)
        self.page.wait_for_timeout(1400)
        self.point(self.metric("Total debt"), 900, .7)
        self.page.wait_for_timeout(1350)
        self.point(self.metric("Cash"), 900, .72)

    def slow_payments(self) -> None:
        self.click(self.sidebar.get_by_text("Working capital", exact=True))
        self.page.wait_for_timeout(350)
        field = self.sidebar.get_by_test_id("stNumberInput").filter(
            has_text="Receivables days"
        ).locator("input[type=number]")
        field.wait_for()
        if field.bounding_box()["y"] > 780:
            scroll(self.sidebar, 200, 550)
        self.click(field, 400)
        self.page.wait_for_timeout(650)
        field.fill("60")
        self.page.wait_for_timeout(350)
        field.press("Enter")
        self.wait_for_cash("A$217,905")
        self.point(self.metric("Cash"), 950, .72)

    def statement_row(self, row: int, count: int) -> None:
        """Point into the first forecast column of the canvas, below its header."""
        grid = visible_grid(self.page)
        height = grid.bounding_box()["height"]
        self.point(grid, 850, .52, height * ((row + .5) / (count + 1) - .5))

    def show_income(self) -> None:
        self.tab("Income statement")
        self.statement_row(1, 10)
        self.page.wait_for_timeout(1100)
        self.statement_row(10, 10)

    def trace_cash(self) -> None:
        self.tab("Cash flow")
        self.statement_row(4, 13)  # Working capital
        self.page.wait_for_timeout(1250)
        self.statement_row(9, 13)  # Draw on the revolver
        self.page.wait_for_timeout(2000)
        self.tab("Balance sheet")
        self.statement_row(10, 13)  # Corresponding liability

    def show_checks(self) -> None:
        self.tab("Overview", plots=2)
        self.move(950, 310, 400)
        scroll(self.main, self.main.evaluate("el => el.scrollHeight"))
        self.point(visible_grid(self.page), 750, .48)
        self.point(visible_grid(self.page), 1250, .93)

    def downside(self) -> None:
        scroll(self.main, 0, 700)
        # Restore the unmodified base case for the side-by-side comparison.
        if self.sidebar.evaluate("el => el.scrollTop"):
            scroll(self.sidebar, 0, 550)
        self.click(self.sidebar.get_by_text("Working capital", exact=True), 450)
        self.click(self.sidebar.get_by_text("Reset selected scenario", exact=True), 450)
        self.wait_for_cash("A$374,367")
        self.scenario("Downside", "A$100,000")
        self.point(self.metric("Revenue"), 650, .72)
        self.page.wait_for_timeout(950)
        self.point(self.metric("Total debt"), 1050, .72)

    def compare_cash(self) -> None:
        self.scenario("Upside", "A$635,483")
        self.point(self.metric("Cash"), 650, .72)
        self.page.wait_for_timeout(400)
        self.tab("Scenarios", plots=1)
        self.click(cash_option(self.page), 350)
        wait_for_view(self.page, plots=1)
        self.move(350, 340, 350)
        scroll(self.main, self.main.get_by_test_id("stTabs").bounding_box()["y"] - 30, 900)

    def download_excel(self) -> None:
        scroll(self.main, 0, 750)
        self.scenario("Base", "A$374,367", plots=1)
        button = self.main.get_by_role("button", name="Download Excel", exact=True)
        self.point(button, 850)
        self.page.wait_for_timeout(350)
        with self.page.expect_download() as download:
            button.click(delay=160)
        path = WORK / "base_forecast.xlsx"
        download.value.save_as(path)
        self.page.wait_for_timeout(400)
        self.card("workbook", workbook_card(path))
        self.page.wait_for_timeout(2700)

    def credits(self) -> None:
        self.card("credits")


def record(url: str, scenes: list[Scene]) -> tuple[int, list[float]]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as api:
        browser = api.chromium.launch()
        context = browser.new_context(
            viewport=SIZE, device_scale_factor=1, accept_downloads=True,
            record_video_dir=WORK, record_video_size=SIZE, record_video_fps=FPS,
        )
        # Cover the dashboard as soon as the parser creates the body, before
        # Streamlit paints. Keep the card in place throughout the cold start.
        overlay = (ROOT / "scripts/demo_overlay.html").read_text()
        context.add_init_script(script="""
            if (window === window.top) {
                const observer = new MutationObserver(() => {
                    if (!document.body) return;
                    observer.disconnect();
                    document.body.insertAdjacentHTML('beforeend', %s);
                });
                observer.observe(document, {childList: true, subtree: true});
            }
        """ % json.dumps(overlay))
        page = context.new_page()
        video = page.video
        try:
            open_dashboard(page, url)
            tour = Walkthrough(page)
            # Record actual boundaries too. A long rerun can borrow time within
            # its own shot without pushing all subsequent actions out of sync.
            start = time.monotonic()
            boundaries = [0.]
            for scene in scenes:
                print(f"Recording {scene['id']}", flush=True)
                getattr(tour, scene["action"])()
                budget = scene["end"] - scene["start"]
                remaining = start + boundaries[-1] + budget - time.monotonic()
                page.wait_for_timeout(max(250, remaining * 1000))
                boundaries.append(time.monotonic() - start)
            # Keep a still tail past Playwright's minimum final frame hold.
            page.wait_for_timeout(1250)
        finally:
            context.close()
            browser.close()
        path = video.path()
    path = path.replace(WORK / "capture.webm")
    return first_title_frame(path), boundaries


def first_title_frame(path: Path) -> int:
    """Find the first clean frame after the grey corner marker disappears."""
    # Decode the actual recording at its native frame rate. Browser startup,
    # static-frame holds and encoder shutdown don't share the action clock.
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-vf",
        "crop=32:32:8:8,scale=1:1,format=gray", "-fps_mode", "passthrough",
        "-f", "rawvideo", "-",
    ])
    marked = 0
    for frame, level in enumerate(pixels):
        if marked >= 3 and level > 200:
            return frame
        marked = marked + 1 if 70 <= level <= 90 else 0
    raise RuntimeError("Opening card timing marker missing from capture")


def ass_time(seconds: float) -> str:
    minutes, ticks = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02}:{ticks//100:02}.{ticks%100:02}"


def captions(scenes: list[Scene]) -> None:
    from PIL import ImageFont

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 1000
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    # libass scales DejaVu Sans to its line height (42 units ≈ 36 px em).
    font = ImageFont.truetype("DejaVuSans.ttf", 36)
    with (WORK / "captions.ass").open("w", encoding="utf-8") as file:
        file.write(header)
        for scene in scenes:
            text = scene["caption"]
            if not text:
                continue
            start, end = ass_time(scene["start"] + .12), ass_time(scene["end"] - .1)
            event = f"{start},{end},Default,,0,0,0,,"
            # Two layers keep the capsule translucent and the lettering opaque.
            w = round(font.getlength(text)) + 84
            if w > SIZE["width"] - 40:
                raise ValueError(f"Caption exceeds frame width in {scene['id']}")
            shape = (f"m 34 0 l {w-34} 0 b {w+11} 0 {w+11} 68 {w-34} 68 "
                     "l 34 68 b -11 68 -11 0 34 0")
            file.write(rf"Dialogue: 0,{event}{{\an7\pos({800-w//2},891)\fad(160,160)"
                       rf"\1c&H462D10&\1a&H18&\p1}}{shape}" + "\n")
            file.write(rf"Dialogue: 1,{event}{{\pos(800,925)\fad(160,160)}}{text}" + "\n")


def render(scenes: list[Scene], first_frame: int, boundaries: list[float]) -> Path:
    captions(scenes)
    # Compress only overruns, linearly within each affected scene.
    pts = "PTS-STARTPTS"
    for scene, a, b in zip(scenes, boundaries[:-1], boundaries[1:], strict=True):
        extra = b - a - (scene["end"] - scene["start"])
        if abs(extra) > .001:
            pts += f"-({extra:.6f}/TB)*clip((T-STARTT-{a:.6f})/{b-a:.6f},0,1)"
    total = scenes[-1]["end"]
    filters = (f"trim=start_frame={first_frame},setpts='{pts}',fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
               f"ass=captions.ass,fade=out:st={total-.45}:d=0.45")
    path = WORK / "demo.mp4"
    for crf in (23, 26, 29, 32):
        ffmpeg("-i", "capture.webm", "-i", "audio.m4a",
               "-vf", filters, "-t", total, "-c:v", "libx264", "-crf", crf,
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", path)
        if path.stat().st_size < 10_000_000:
            return path
    raise RuntimeError("MP4 exceeds 10 MB")


def preview(movie: Path, scenes: list[Scene]) -> Path:
    # Take four seconds apiece, keeping transitions between captions out of the loop.
    timeline = {s["id"]: s for s in scenes}
    inputs = []
    for key in ("collections", "cash", "comparison"):
        scene = timeline[key]
        start = (scene["start"] + scene["end"] - 4) / 2
        if key == "comparison":
            start = scene["end"] - 4.4  # Include the settled three-line cash chart.
        inputs.extend(["-ss", start, "-t", 4, "-i", movie])
    path = WORK / "demo-preview.gif"
    for width, colours in [(800, 256), (800, 128), (760, 96)]:
        graph = (
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0,fps=10,"
            f"scale={width}:-1:flags=lanczos,split[p][v];"
            f"[p]palettegen=max_colors={colours}:stats_mode=diff[map];"
            "[v][map]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        )
        ffmpeg(*inputs, "-filter_complex", graph, "-an", "-loop", 0, path)
        if path.stat().st_size < 8_000_000:
            return path
    raise RuntimeError("Preview exceeds 8 MB")


def check_stills(movie: Path, scenes: list[Scene]) -> None:
    """Sample the encoded movie, including frame zero and the downloaded workbook."""
    folder = WORK / "stills"
    folder.mkdir(exist_ok=True)
    times = {s["id"]: s for s in scenes}
    for i, key in enumerate(("intro", "collections", "cash", "comparison", "export", "outro"), 1):
        scene = times[key]
        at = scene["end"] - 1.5
        if key == "intro":
            at = 0
        ffmpeg("-ss", at, "-i", movie, "-frames:v", 1, folder / f"{i:02}-{key}.png")


def print_script(scenes: list[Scene]) -> None:
    for scene in scenes:
        length = scene["end"] - scene["start"]
        print(f"{scene['id']:12} {length:4.1f}s  {scene['narration']}", flush=True)
    spoken = sum(scene["narration_seconds"] for scene in scenes)
    print(f"Speech {spoken:.1f}s / Total {scenes[-1]['end']:.1f}s including pauses", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en_GB-alba-medium",
                        help="Piper model name in ../_staging/voices or a local .onnx path")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = narrate(args.voice)
    total = scenes[-1]["end"]
    if not 60 <= total <= 90:
        raise RuntimeError(f"Narration outside the 60–90 second window ({total:.1f}s)")
    print_script(scenes)
    levels = mix_audio(total)
    print(f"AAC mix {levels['input_i']} LUFS, {levels['input_tp']} dBTP", flush=True)
    if abs(float(levels["input_i"]) + 16) > 1 or float(levels["input_tp"]) > -1.5:
        raise RuntimeError("Encoded audio outside the target loudness range")
    with serve() as url:
        first_frame, boundaries = record(url, scenes)
    movie = render(scenes, first_frame, boundaries)
    check_stills(movie, scenes)
    gif = preview(movie, scenes)
    MEDIA.mkdir(parents=True, exist_ok=True)
    for path in (movie, gif):
        shutil.copyfile(path, MEDIA / path.name)
        print(f"docs/media/{path.name}  {duration(path):.2f}s  {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
