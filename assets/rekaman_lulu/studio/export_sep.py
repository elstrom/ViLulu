"""Helper ekspor terpisah: audio dibuat sebagai satu jalur timeline, video direkam tanpa audio, lalu digabung di akhir."""
import subprocess
from pathlib import Path

SR = 24000


def build_audio_timeline(wavs, dur, out_path, sr=SR):
    """wavs: list of (mulai_detik, Path). Menghasilkan satu WAV berisi semua klip di posisi waktu yang tepat."""
    import numpy as np
    import soundfile as sf
    buf = np.zeros(int((dur + 1.0) * sr), dtype=np.float32)
    for start_sec, wp in wavs:
        data, src_sr = sf.read(str(wp), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        if src_sr != sr:
            n_out = int(len(data) * sr / src_sr)
            idx = np.linspace(0, len(data) - 1, n_out).astype(np.int64)
            data = data[idx]
        start = int(round(float(start_sec) * sr))
        end = min(len(buf), start + len(data))
        if end > start:
            buf[start:end] += data[: end - start]
    sf.write(str(out_path), np.clip(buf, -1.0, 1.0), sr, subtype="PCM_16")
    return Path(out_path)


def mux_video_audio(ffmpeg_exe, video_path, audio_path, trim_t, out_path, fmt, dur):
    """Potong video di trim_t (= cap_offset, titik timeline nol), lalu pasangkan dengan audio timeline tanpa delay tambahan."""
    vcodec = "h264_nvenc" if fmt == "mp4" else "hevc_nvenc"
    acodec = ["-c:a", "aac", "-b:a", "192k"] if fmt == "mp4" else ["-c:a", "pcm_s16le"]
    cmd = [
        ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", str(trim_t), "-i", str(video_path),
        "-i", str(audio_path),
        "-t", str(dur),
        "-map", "0:v", "-map", "1:a",
        "-c:v", vcodec, "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p",
        *acodec, str(out_path),
    ]
    return subprocess.run(cmd, capture_output=True)
