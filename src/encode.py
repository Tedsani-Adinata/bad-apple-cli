import os
import sys
import time
import argparse
import zlib
import base64
import json
from pathlib import Path
import cv2
import numpy as np

def calculate_grid_size(source_width: int, source_height: int, requested_cols: int, requested_rows: int | None, renderer: str) -> tuple[int, int]:
    if requested_rows is not None:
        rows = requested_rows
    else:
        rows = int(round((source_height / source_width) * requested_cols))
        
    cols = requested_cols

    if renderer == "braille":
        # width multiple of 2, height multiple of 4
        cols = int(round(cols / 2.0)) * 2
        rows = int(round(rows / 4.0)) * 4
    elif renderer == "half-block":
        # height multiple of 2
        rows = int(round(rows / 2.0)) * 2

    # Prevent <= 0
    cols = max(2, cols)
    if renderer == "braille":
        rows = max(4, rows)
    elif renderer == "half-block":
        rows = max(2, rows)
    else:
        rows = max(1, rows)
        
    return cols, rows

def format_video_data(compressed_data):
    b85_str = base64.b85encode(compressed_data).decode('ascii')
    chunk_size = 80
    lines = [b85_str[i:i+chunk_size] for i in range(0, len(b85_str), chunk_size)]
    code = "VIDEO_DATA = (\n"
    for line in lines:
        code += f"    b'{line}'\n"
    code += ")"
    return code

def main():
    parser = argparse.ArgumentParser(description="Rule86.py — Bad Apple Video-to-Code Compiler", formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("video_path", nargs="?", 
                        default=r"assets\badapple.mp4",
                        help="Input video path (default: assets/badapple.mp4)")
    parser.add_argument("--output", default=None, help="Output Python file (default: auto-generated based on video name)")
    
    parser.add_argument("--size-preset", choices=["small", "medium", "large", "xlarge"], default="large", help="Resolution preset (small=96, medium=128, large=160, xlarge=192). Default: large")
    parser.add_argument("--cols", type=int, help="Horizontal bitmap resolution (overrides preset)")
    parser.add_argument("--rows", type=int, help="Vertical bitmap resolution (default: auto)")
    
    parser.add_argument("--fps", type=float, help="Output FPS (default: source FPS)")
    parser.add_argument("--threshold", type=int, default=128, help="B/W threshold (0-255)")
    parser.add_argument("--invert", action="store_true", help="Invert black and white")
    parser.add_argument("--renderer", choices=["half-block", "braille", "ascii", "source-code"], default="braille", help="Default renderer")
    parser.add_argument("--compression", choices=["raw", "zlib", "xor-zlib"], default="xor-zlib", help="Compression mode")
    parser.add_argument("--title", default="Rule 86 — Bad Apple", help="Title for the player")
    parser.add_argument("--no-preview", action="store_true", help="Disable visual preview during encoding")
    parser.add_argument("--max-frames", type=int, help="Limit frames for testing")
    parser.add_argument("--start", type=float, default=0.0, help="Start time in seconds")
    parser.add_argument("--duration", type=float, help="Duration to convert in seconds")
    
    parser.add_argument("--default-scale", type=int, default=1, help="Default playback scale factor")
    parser.add_argument("--default-max-scale", type=int, default=4, help="Maximum scale used by auto-fit. Default: 4")
    parser.add_argument("--default-render-mode", choices=["stream", "precache"], default="stream", help="Generated player render mode. Default: stream")

    group_fit = parser.add_mutually_exclusive_group()
    group_fit.add_argument("--default-fit", action="store_true", dest="default_fit", default=True, help="Enable fit-to-terminal by default.")
    group_fit.add_argument("--no-default-fit", action="store_false", dest="default_fit", help="Disable fit-to-terminal by default.")

    group_center = parser.add_mutually_exclusive_group()
    group_center.add_argument("--default-center", action="store_true", dest="default_center", default=True, help="Center playback by default.")
    group_center.add_argument("--no-default-center", action="store_false", dest="default_center", help="Disable centering by default.")
    
    args = parser.parse_args()

    # Validations
    if args.default_scale < 1 or args.default_scale > 8:
        print("Error: --default-scale must be between 1 and 8.")
        sys.exit(2)
    if args.default_max_scale < 1 or args.default_max_scale > 8:
        print("Error: --default-max-scale must be between 1 and 8.")
        sys.exit(2)
    if args.cols is not None and args.cols <= 0:
        print("Error: --cols must be greater than 0.")
        sys.exit(2)
    if args.rows is not None and args.rows <= 0:
        print("Error: --rows must be greater than 0.")
        sys.exit(2)

    video_path = Path(args.video_path)
    
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = Path("output") / f"{video_path.stem}_player.py"
    
    if not video_path.exists():
        print(f"Error: Input video not found at {video_path}")
        sys.exit(2)
        
    if output_path.resolve() == video_path.resolve():
        print("Error: Output path cannot be the same as input video path.")
        sys.exit(2)
        
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"Error: OpenCV could not open video {video_path}")
        sys.exit(1)

    source_fps = cap.get(cv2.CAP_PROP_FPS)
    if source_fps <= 0 or np.isnan(source_fps):
        source_fps = 30.0
        
    source_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    source_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if source_width <= 0 or source_height <= 0:
        print(f"Error: Invalid source video dimensions ({source_width}x{source_height})")
        sys.exit(1)
        
    if args.cols is not None:
        target_cols = args.cols
    elif args.size_preset == "xlarge":
        target_cols = 192
    elif args.size_preset == "large":
        target_cols = 160
    elif args.size_preset == "medium":
        target_cols = 128
    else:
        target_cols = 96
        
    cols, rows = calculate_grid_size(source_width, source_height, target_cols, args.rows, args.renderer)
        
    target_fps = args.fps if args.fps else source_fps
    if target_fps <= 0:
        print("Error: Target FPS must be greater than 0.")
        sys.exit(2)
    
    start_frame = int(args.start * source_fps)
    end_frame = total_frames
    if args.duration:
        end_frame = start_frame + int(args.duration * source_fps)
        
    if args.max_frames:
        end_frame = min(end_frame, start_frame + args.max_frames)
        
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    
    frames_to_encode = end_frame - start_frame
    if frames_to_encode <= 0:
        print("Error: No frames to encode based on start/duration/max-frames.")
        sys.exit(1)

    # Terminal size prediction for Braille or Half-block
    if args.renderer == "braille":
        out_c, out_l = cols // 2, rows // 4
    elif args.renderer == "half-block":
        out_c, out_l = cols, rows // 2
    else:
        out_c, out_l = cols * 2, rows

    print(f"Input               : {video_path.name}")
    print(f"Source resolution   : {source_width}x{source_height}")
    print(f"Source FPS          : {source_fps:.3f}")
    print(f"Output FPS          : {target_fps:.3f}")
    print(f"Size preset         : {args.size_preset}")
    print(f"Grid                : {cols}x{rows}")
    print(f"Renderer            : {args.renderer}")
    print(f"Terminal size       : {out_c}x{out_l} characters at scale 1")
    print(f"Compression         : {args.compression}")
    print(f"Default fit         : {'enabled' if args.default_fit else 'disabled'}")
    print(f"Default center      : {'enabled' if args.default_center else 'disabled'}")
    print(f"Default render mode : {args.default_render_mode}")
    print("-" * 40)

    encoded_frames = []
    start_time = time.perf_counter()
    encoded_count = 0
    skipped_count = 0
    fps_ratio = source_fps / target_fps
    next_encode_frame = 0.0
    interpolation = cv2.INTER_AREA if (cols < source_width and rows < source_height) else cv2.INTER_LINEAR

    while True:
        current_idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES))
        if current_idx >= end_frame:
            break
            
        ret, frame = cap.read()
        if not ret:
            break
            
        if current_idx - start_frame < int(next_encode_frame):
            skipped_count += 1
            continue
            
        next_encode_frame += fps_ratio

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        resized = cv2.resize(gray, (cols, rows), interpolation=interpolation)
        
        _, bw = cv2.threshold(resized, args.threshold, 255, cv2.THRESH_BINARY)
        if args.invert:
            bw = cv2.bitwise_not(bw)
            
        if not args.no_preview and encoded_count % max(1, int(target_fps/10)) == 0:
            cv2.imshow("Preview", bw)
            cv2.waitKey(1)
            
        bw_1bit = (bw > 0).astype(np.uint8)
        packed = np.packbits(bw_1bit.flatten())
        encoded_frames.append(packed.tobytes())
        
        encoded_count += 1
        
        elapsed = time.perf_counter() - start_time
        fps_current = encoded_count / elapsed if elapsed > 0 else 0
        progress_pct = (encoded_count / (frames_to_encode - skipped_count)) * 100
        sys.stdout.write(f"\rEncoding frame {encoded_count}/{frames_to_encode - skipped_count} | {progress_pct:.1f}% | {fps_current:.1f} fps")
        sys.stdout.flush()

    cap.release()
    if not args.no_preview:
        cv2.destroyAllWindows()
    
    sys.stdout.write("\n")
    
    if not encoded_frames:
        print("Error: No frames were successfully encoded.")
        sys.exit(1)

    print("Compressing data...")
    bytes_per_frame = len(encoded_frames[0])
    raw_size = bytes_per_frame * len(encoded_frames)
    
    compressed_data = b""
    if args.compression == "raw":
        compressed_data = b"".join(encoded_frames)
    elif args.compression == "zlib":
        compressed_data = zlib.compress(b"".join(encoded_frames), level=9)
    elif args.compression == "xor-zlib":
        delta_frames = []
        prev_int = 0
        for frame_bytes in encoded_frames:
            curr_int = int.from_bytes(frame_bytes, 'little')
            delta_int = prev_int ^ curr_int
            delta_frames.append(delta_int.to_bytes(bytes_per_frame, 'little'))
            prev_int = curr_int
        compressed_data = zlib.compress(b"".join(delta_frames), level=9)
        
    compressed_size = len(compressed_data)

    print("Generating standalone python file...")
    
    script_dir = Path(__file__).parent.resolve()
    template_path = script_dir / "player_runtime.py"
    
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            template = f.read()
    except FileNotFoundError:
        print(f"Error: player_runtime.py not found at {template_path}")
        sys.exit(1)
        
    metadata = {
        "title": args.title,
        "cols": cols,
        "rows": rows,
        "frame_count": len(encoded_frames),
        "fps": target_fps,
        "bytes_per_frame": bytes_per_frame,
        "compression": args.compression,
        "renderer": args.renderer,
        "threshold": args.threshold,
        "raw_size": raw_size,
        "compressed_size": compressed_size,
        "duration": len(encoded_frames) / target_fps,
        "default_scale": args.default_scale,
        "default_max_scale": args.default_max_scale,
        "default_fit": args.default_fit,
        "default_center": args.default_center,
        "default_render_mode": args.default_render_mode
    }
    
    metadata_json = json.dumps(metadata)
    video_data_str = format_video_data(compressed_data)
    
    template = template.replace('METADATA_JSON = "{}"', f"METADATA_JSON = '''{metadata_json}'''")
    template = template.replace('VIDEO_DATA = b""', video_data_str)
    
    tmp_path = output_path.with_suffix(".tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(template)
        tmp_path.replace(output_path)
    except Exception as e:
        if tmp_path.exists():
            tmp_path.unlink()
        print(f"Error saving file: {e}")
        sys.exit(1)
        
    final_size = output_path.stat().st_size
        
    print("-" * 40)
    print(f"Output file           : {output_path}")
    print(f"Bitmap grid           : {cols}x{rows}")
    print(f"Default terminal size : {out_c}x{out_l} characters")
    print(f"Default fit           : {'enabled' if args.default_fit else 'disabled'}")
    print(f"Raw bitmap size       : {raw_size} bytes")
    print(f"Compressed size       : {compressed_size} bytes")
    print(f"Python file size      : {final_size} bytes")
    print(f"Compression ratio     : {(compressed_size / raw_size) * 100:.2f}%")
    print(f"Duration              : {metadata['duration']:.2f} seconds")
    print("Done.")

if __name__ == "__main__":
    main()
