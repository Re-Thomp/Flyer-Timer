# Thank you Chat
import streamlit as st
import tempfile
import os
from PIL import Image
import ffmpeg
import numpy as np
import io

def get_frame(video_path, frame_number):
    try:
        out, _ = (
            ffmpeg
            .input(video_path, vf=f'select=eq(n,{frame_number})', vframes=1)
            .output('pipe:', format='image2', vcodec='mjpeg')
            .run(capture_stdout=True, capture_stderr=True)
        )

        # Use io.BytesIO to handle the image data in memory
        image = Image.open(io.BytesIO(out))
        return image
    except Exception as e:
        st.error(f"Error extracting frame at frame number {frame_number}: {e}")
        return None

def main():
    st.title("Flying Lap Video Timer")
    st.text("By Reno T.")
    st.caption("*potentially a little inaccurate, currently debugging")
    st.markdown("***")

    # Import video
    uploaded_file = st.file_uploader("Choose a video file (crop or compress files larger than 200mb)", type=["mp4", "mov", "avi", "mkv"])
    st.caption("*May take some time to upload")
    st.markdown("***")

    if uploaded_file is not None:
        # Save uploaded video file to temp
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded_file.name)[1]) as temp_file:
            temp_file.write(uploaded_file.read())
            temp_file.close()
            video_path = temp_file.name

        # Load video and find stats
        probe = ffmpeg.probe(video_path)
        video_info = next(stream for stream in probe['streams'] if stream['codec_type'] == 'video')
        fps = eval(video_info['avg_frame_rate'])
        total_frames = int(float(video_info['nb_frames']))
        duration = float(video_info['duration'])
        width = video_info['width']
        height = video_info['height']

        # Select start and end points with frame preview
        start_frame_number = st.slider("Select start frame", 0, total_frames-1, 0, 1)
        start_frame = get_frame(video_path, start_frame_number)
        start_time = start_frame_number / fps
        if start_frame:
            st.image(start_frame, caption=f"Start Frame at {start_time:.2f} seconds", use_column_width=True)

        end_frame_number = st.slider("Select end frame", 0, total_frames-1, total_frames-1, 1)
        end_frame = get_frame(video_path, end_frame_number)
        end_time = end_frame_number / fps
        if end_frame:
            st.image(end_frame, caption=f"End Frame at {end_time:.2f} seconds", use_column_width=True)

        if st.button("Calculate lap time"):
            if start_frame_number < end_frame_number:
                time_elapsed = end_time - start_time
                st.success(f"Your lap time is {time_elapsed:.2f} seconds!")
            elif start_frame_number == end_frame_number:
                st.success(f"Zero seconds?")
            else:
                time_elapsed = start_time - end_time
                st.success(f"Your lap time is -{time_elapsed:.2f} seconds?")

        st.markdown("***")
        st.caption("Restart web page to time another video")

        # Clean up
        os.unlink(video_path)

if __name__ == "__main__":
    main()
