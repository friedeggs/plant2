#!/usr/bin/env python3
"""Stitch the image frames written under viz_outputs/ into an mp4.

Frames are named <frame_number>.jpg and are not contiguous, so they are sorted
numerically and fed to ffmpeg through a concat demuxer list.

Examples:
    python make_video.py                       # latest run -> ./<run>.mp4
    python make_video.py --fps 10 -o out.mp4
    python make_video.py viz_outputs/15:18:41_21-08-2026
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

EXTS = (".jpg", ".jpeg", ".png")


def latest_run(root):
    runs = [os.path.join(root, d) for d in os.listdir(root)
            if os.path.isdir(os.path.join(root, d))]
    if not runs:
        sys.exit(f"no frame directories found under {root}")
    return max(runs, key=os.path.getmtime)


def frame_key(name):
    m = re.search(r"(\d+)", os.path.splitext(name)[0])
    return (int(m.group(1)) if m else -1, name)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("frames_dir", nargs="?",
                   help="directory of frames (default: newest dir under --root)")
    p.add_argument("--root", default="viz_outputs", help="where runs live")
    p.add_argument("-o", "--output", help="output mp4 (default: <run name>.mp4)")
    p.add_argument("--fps", type=float, default=10.0, help="playback frames per second")
    p.add_argument("--crf", type=int, default=18, help="x264 quality, lower is better")
    args = p.parse_args()

    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg not found on PATH")

    frames_dir = args.frames_dir or latest_run(args.root)
    if not os.path.isdir(frames_dir):
        sys.exit(f"not a directory: {frames_dir}")

    frames = sorted((f for f in os.listdir(frames_dir) if f.lower().endswith(EXTS)),
                    key=frame_key)
    if not frames:
        sys.exit(f"no image frames in {frames_dir}")

    # ":" in a leading path component makes ffmpeg read it as a protocol
    out = args.output or os.path.basename(frames_dir.rstrip("/")).replace(":", "-") + ".mp4"
    if os.path.dirname(out) == "":
        out = os.path.join(".", out)
    print(f"{len(frames)} frames from {frames_dir} -> {out} @ {args.fps} fps")

    # concat demuxer: handles gaps in frame numbering and paths with ':' in them
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        listfile = fh.name
        for f in frames:
            path = os.path.abspath(os.path.join(frames_dir, f)).replace("'", r"'\''")
            fh.write(f"file '{path}'\nduration {1.0 / args.fps:.6f}\n")
        fh.write(f"file '{path}'\n")  # last frame repeated so it gets its duration

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",  # x264 needs even dimensions
        "-r", str(args.fps), "-c:v", "libx264", "-crf", str(args.crf),
        "-pix_fmt", "yuv420p", out,
    ]
    try:
        subprocess.run(cmd, check=True)
    finally:
        os.unlink(listfile)
    print(f"wrote {out} ({os.path.getsize(out) / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
