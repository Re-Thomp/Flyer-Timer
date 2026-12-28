import io
import json

import av
import streamlit as st

MAX_BYTES = 190_000_000

PANEL = """
<div class="viewer" data-name="{name}" tabindex="0">
  <div class="title">{title}</div>
  <canvas></canvas>
  <div class="info"></div>
  <input type="range" min="0" value="0" step="1" aria-label="{title}">
  <div class="row">
    <button data-step="-1">-1 frame</button>
    <button data-step="1">+1 frame</button>
  </div>
</div>
"""
HTML = PANEL.format(name="start", title="Start frame") + PANEL.format(name="finish", title="Finish frame")

CSS = """
.viewer { outline: none; margin-bottom: 32px; font-family: var(--st-font); color: var(--st-text-color); }
.title { font-weight: 600; margin-bottom: 8px; }
canvas { display: block; max-width: 100%; max-height: 70vh; margin: auto; }
.info { text-align: center; margin: 8px 0; font-variant-numeric: tabular-nums; }
input { width: 100%; margin: 8px 0; accent-color: var(--st-primary-color); }
.row { display: flex; gap: 8px; margin-top: 8px; }
button { flex: 1; padding: 10px 4px; font: inherit; cursor: pointer; color: inherit;
  background: var(--st-secondary-background-color);
  border: 1px solid var(--st-border-color); border-radius: 8px; touch-action: manipulation; }
"""

JS = """
const loaded = new WeakSet();

export default function ({ data, parentElement, setStateValue }) {
  if (loaded.has(parentElement)) return;
  loaded.add(parentElement);

  const headerSize = new DataView(data.buffer, data.byteOffset).getUint32(0);
  const { times, sizes } = JSON.parse(
    new TextDecoder().decode(data.subarray(4, 4 + headerSize)));
  const offsets = [4 + headerSize];
  sizes.forEach((size, i) => offsets.push(offsets[i] + size));

  const last = times.length - 1;
  const marks = { start: 0, finish: last };
  let timer;

  parentElement.querySelectorAll(".viewer").forEach((viewer) => {
    const name = viewer.dataset.name;
    const canvas = viewer.querySelector("canvas");
    const slider = viewer.querySelector("input");
    const info = viewer.querySelector(".info");
    const context = canvas.getContext("2d");
    let drawing = false;
    slider.max = last;

    async function draw() {
      if (drawing) return;
      drawing = true;
      let shown = -1;
      while (shown !== marks[name]) {
        const i = marks[name];
        const jpeg = new Blob([data.subarray(offsets[i], offsets[i + 1])], { type: "image/jpeg" });
        const image = await createImageBitmap(jpeg);
        if (canvas.width !== image.width || canvas.height !== image.height) {
          canvas.width = image.width;
          canvas.height = image.height;
        }
        context.drawImage(image, 0, 0);
        image.close();
        info.textContent = `Frame ${i + 1} / ${last + 1} | ${times[i].toFixed(4)} s`;
        shown = i;
      }
      drawing = false;
    }

    function show(i) {
      marks[name] = Math.max(0, Math.min(last, i));
      slider.value = marks[name];
      draw();
    }

    function move(i) {
      show(i);
      clearTimeout(timer);
      timer = setTimeout(() => setStateValue("marks", { ...marks }), 200);
    }

    slider.oninput = () => move(Number(slider.value));
    viewer.onkeydown = (e) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!step) return;
      e.preventDefault();
      move(marks[name] + step);
    };
    viewer.querySelectorAll("button").forEach((button) => {
      button.onclick = () => move(marks[name] + Number(button.dataset.step));
    });

    show(marks[name]);
  });
}
"""

frame_viewer = st.components.v2.component("frame_viewer", html=HTML, css=CSS, js=JS)


def decode(container, stream):
    for packet in container.demux(stream):
        try:
            yield from packet.decode()
        except av.error.InvalidDataError:
            continue


def to_image(frame, max_width=None):
    scale = min(1, max_width / max(frame.width, frame.height)) if max_width else 1
    image = frame.to_image(width=round(frame.width * scale), height=round(frame.height * scale))
    return image.rotate(frame.rotation, expand=True) if frame.rotation else image


@st.cache_resource(max_entries=2, show_spinner=False)
def load_video(file_id, preview_size, _file):
    pts, times, sizes, jpegs = [], [], [], []
    total = 0
    _file.seek(0)
    with av.open(_file) as container:
        stream = container.streams.video[0]
        stream.codec_context.thread_type = "AUTO"
        fps = float(stream.average_rate or 30)
        progress = st.progress(0.0, "Reading frames...")

        for i, frame in enumerate(decode(container, stream)):
            buffer = io.BytesIO()
            to_image(frame, preview_size).save(buffer, "JPEG", quality=80)
            jpegs.append(buffer.getvalue())
            sizes.append(len(jpegs[-1]))
            pts.append(frame.pts)
            times.append(i / fps if frame.pts is None else float(frame.pts * frame.time_base))
            total += sizes[-1]
            if total > MAX_BYTES:
                progress.empty()
                raise ValueError("Too many frames for this preview size. Choose a smaller one or trim the video.")
            if i % 20 == 0:
                done = i / stream.frames if stream.frames else 0
                progress.progress(min(done, 1.0), f"Reading frames... {i}")
        progress.empty()

    if not times:
        raise ValueError("No video frames found in this file.")
    times = [t - times[0] for t in times]
    header = json.dumps({"times": times, "sizes": sizes}).encode()
    blob = len(header).to_bytes(4, "big") + header + b"".join(jpegs)
    return blob, times, pts


@st.cache_data(max_entries=10, show_spinner="Loading full resolution frame...")
def full_frame(file_id, index, target_pts, _file):
    for use_seek in (True, False):
        if use_seek and target_pts is None:
            continue
        _file.seek(0)
        with av.open(_file) as container:
            stream = container.streams.video[0]
            stream.codec_context.thread_type = "AUTO"
            if use_seek:
                container.seek(target_pts, stream=stream)
            for i, frame in enumerate(decode(container, stream)):
                if use_seek and frame.pts is not None and frame.pts > target_pts:
                    break
                if (frame.pts == target_pts) if use_seek else (i == index):
                    return to_image(frame)


def frame_gap(times, i):
    gaps = [times[j + 1] - times[j] for j in (i - 1, i) if 0 <= j < len(times) - 1]
    return max(gaps, default=0)


def main():
    st.title("Flying Lap Video Timer")
    st.text("By Reno T.")
    st.caption("*For information about accuracy, see bottom of page")
    st.divider()

    file = st.file_uploader(
        "Upload a video file (crop or compress files larger than 200mb)",
        type=["mp4", "mov", "avi", "mkv"],
    )
    preview_size = st.selectbox(
        "Preview size (smaller loads faster)", [640, 960, 1280], index=1, format_func=lambda s: f"{s} px"
    )
    st.divider()

    if file is not None:
        try:
            blob, times, pts = load_video(file.file_id, preview_size, file)
        except (av.error.FFmpegError, IndexError, ValueError) as e:
            st.error(f"Could not read this video: {e}")
            st.stop()

        st.caption("Drag each slider, then use the buttons or arrow keys to move one frame at a time.")
        result = frame_viewer(
            key=f"viewer_{file.file_id}_{preview_size}",
            data=blob,
            on_marks_change=lambda: None,
        )
        marks = result.marks or {"start": 0, "finish": len(times) - 1}
        start, finish = int(marks["start"]), int(marks["finish"])

        lap = times[finish] - times[start]
        error = (frame_gap(times, start) + frame_gap(times, finish)) / 2
        if lap > 0:
            st.success(f"Your lap time is {lap:.3f} s (±{error:.3f} s)")
        else:
            st.warning("The finish must be after the start.")

        if st.toggle("Show full resolution frames"):
            for name, i in (("Start", start), ("Finish", finish)):
                image = full_frame(file.file_id, i, pts[i], file)
                if image:
                    st.image(image, caption=f"{name}: frame {i + 1} at {times[i]:.4f} s", width="stretch")
        st.divider()

    st.caption(
        "*Times come from the timestamp stored with each frame, so variable frame rates are handled. "
        "The ± value assumes you picked the frame closest to each crossing: "
        "about ±0.017 s at 60 fps and ±0.033 s at 30 fps."
    )


if __name__ == "__main__":
    main()
