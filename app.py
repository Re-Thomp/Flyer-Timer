import streamlit as st
from moviepy.editor import VideoFileClip
import tempfile
import os
from PIL import Image

def preview_frame(video, time, fps):
    """Extracts a preview frame at the given time, compensating for moviepy errors."""
    try:
        # Convert time to nearest frame to avoid out-of-bounds errors
        frame_number = int(time * fps)
        frame_time = frame_number / fps
        frame = video.get_frame(frame_time)
        return Image.fromarray(frame)
    except Exception as e:
        st.error(f"Error extracting frame at {time:.2f} seconds: {str(e)}")
        return None

def main():
    st.title("Flying Lap Video Timer")
    st.text("By Reno T.")
    st.caption("*For information about accuracy, see bottom of page")
    st.markdown("***")

    # Video import window
    uploaded_file = st.file_uploader(
        "Upload a video file (crop or compress files larger than 200mb)",
        type=["mp4", "mov", "avi", "mkv"],
    )
    st.caption("May take some time to upload")
    st.markdown("***")

    if uploaded_file is not None:
        # Check file size (e.g., 200 MB limit)
        if uploaded_file.size > 200 * 1024 * 1024:
            st.error("File size exceeds 200 MB. Please compress or crop the video.")
            return

        # Save uploaded video file to temp
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as temp_file:
            temp_file.write(uploaded_file.read())
            video_path = temp_file.name

            # Load video and find stats
            try:
                with VideoFileClip(video_path) as video:
                    fps = video.fps
                    duration = video.duration

                    # Select start and end points with frame preview
                    start_time = st.slider(
                        "Select start (seconds): align blade with start line in preview",
                        0.0,
                        duration,
                        0.0,
                        1 / fps,  # Step size based on frame rate
                    )
                    start_frame = preview_frame(video, start_time, fps)
                    if start_frame:
                        st.image(
                            start_frame,
                            caption=f"Start frame at {start_time:.2f} seconds",
                            use_column_width=True,
                        )

                    end_time = st.slider(
                        "Select finish (seconds)",
                        start_time + (1 / fps),  # Ensure end_time > start_time
                        duration,
                        duration,
                        1 / fps,
                    )
                    end_frame = preview_frame(video, end_time, fps)
                    if end_frame:
                        st.image(
                            end_frame,
                            caption=f"End frame at {end_time:.2f} seconds",
                            use_column_width=True,
                        )

                    if st.button("Calculate lap time"):
                        # Results
                        time_elapsed = end_time - start_time
                        st.success(f"Your lap time is {time_elapsed:.2f} seconds!")

            except Exception as e:
                st.error(f"Error processing video: {str(e)}")
            finally:
                # Clean up temporary file
                if os.path.exists(video_path):
                    os.unlink(video_path)

        # Reset button
        if st.button("Upload another video"):
            st.session_state.clear()
            st.rerun()

    st.caption(
        f"""*Disclaimer: To maximize file compatibility, this app uses time increments of approximately ±{1/fps:.3f}s 
        based on the video's frame rate (e.g., {fps:.1f} fps)."""
    )

if __name__ == "__main__":
    main()
