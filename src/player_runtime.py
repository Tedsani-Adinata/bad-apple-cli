import os
import sys
import time
import argparse
import zlib
import base64
import shutil
import ctypes
import json
import math

# --- INJECT DATA HERE ---
METADATA_JSON = "{}"
VIDEO_DATA = b""
# ------------------------

COLORS = {
    'mono': '',
    'cyan': '\x1b[38;2;0;255;255m',
    'red': '\x1b[38;2;255;64;64m',
    'green': '\x1b[38;2;64;255;96m',
    'amber': '\x1b[38;2;255;191;0m',
    'magenta': '\x1b[38;2;255;64;255m',
}

BG_COLORS = {
    'mono': '',
    'cyan': '\x1b[48;2;0;255;255m',
    'red': '\x1b[48;2;255;64;64m',
    'green': '\x1b[48;2;64;255;96m',
    'amber': '\x1b[48;2;255;191;0m',
    'magenta': '\x1b[48;2;255;64;255m',
}

RESET_COLOR = '\x1b[0m'
BLACK_BG = '\x1b[48;2;0;0;0m'
HIDE_CURSOR = '\x1b[?25l'
SHOW_CURSOR = '\x1b[?25h'
CLEAR_SCREEN = '\x1b[2J\x1b[H'
CURSOR_HOME = '\x1b[H'

def enable_vt_mode():
    if hasattr(sys.stdout, 'encoding') and sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except Exception:
            pass

    if os.name == 'nt':
        try:
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            kernel32.GetConsoleMode(handle, ctypes.byref(mode))
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            pass

def decompress_frames(compressed_data, metadata):
    raw_data = zlib.decompress(compressed_data)
    frame_size = metadata['bytes_per_frame']
    frame_count = metadata['frame_count']
    mode = metadata['compression']
    
    frames = []
    if mode in ('raw', 'zlib'):
        for i in range(frame_count):
            frames.append(raw_data[i*frame_size:(i+1)*frame_size])
    elif mode == 'xor-zlib':
        prev_int = 0
        for i in range(frame_count):
            delta_bytes = raw_data[i*frame_size:(i+1)*frame_size]
            delta_int = int.from_bytes(delta_bytes, 'little')
            current_int = prev_int ^ delta_int
            frames.append(current_int.to_bytes(frame_size, 'little'))
            prev_int = current_int
    return frames

def get_rendered_dimensions(bitmap_width, bitmap_height, scale, renderer):
    scaled_w = bitmap_width * scale
    scaled_h = bitmap_height * scale
    if renderer == "braille":
        return math.ceil(scaled_w / 2), math.ceil(scaled_h / 4)
    elif renderer == "half-block":
        return scaled_w, math.ceil(scaled_h / 2)
    elif renderer in ("ascii", "source-code"):
        return scaled_w * 2, scaled_h
    return scaled_w, scaled_h

def render_frame_braille(frame, cols, map_x, map_y, color, invert, padding_str):
    out = []
    scaled_w = len(map_x)
    scaled_h = len(map_y)
    out_cols = math.ceil(scaled_w / 2)
    out_rows = math.ceil(scaled_h / 4)
    
    color_prefix = COLORS.get(color, '') if color != 'mono' else ''
    if color_prefix: out.append(color_prefix)
    
    for r in range(out_rows):
        if padding_str: out.append(padding_str)
        line = []
        for c in range(out_cols):
            mask = 0
            for dy, dx, dot in [
                (0, 0, 0x01), (1, 0, 0x02), (2, 0, 0x04),
                (0, 1, 0x08), (1, 1, 0x10), (2, 1, 0x20),
                (3, 0, 0x40), (3, 1, 0x80)
            ]:
                y = r * 4 + dy
                x = c * 2 + dx
                if x < scaled_w and y < scaled_h:
                    idx = map_y[y] * cols + map_x[x]
                    pixel = (frame[idx // 8] >> (7 - (idx & 7))) & 1
                    if invert: pixel = 1 - pixel
                    if pixel: mask |= dot
                elif invert:
                    mask |= dot
            line.append(chr(0x2800 + mask))
        out.append("".join(line))
        out.append("\n")
    if color_prefix: out.append(RESET_COLOR)
    return "".join(out)

def render_frame_half_block(frame, cols, map_x, map_y, color, invert, padding_str):
    out = []
    scaled_w = len(map_x)
    scaled_h = len(map_y)
    out_rows = math.ceil(scaled_h / 2)
    
    fg = COLORS.get(color, '') if color != 'mono' else ''
    bg_color = BG_COLORS.get(color, '') if color != 'mono' else ''
    current_fg = None
    current_bg = None

    for r in range(out_rows):
        if padding_str: out.append(padding_str)
        line = []
        for c in range(scaled_w):
            y1 = r * 2
            y2 = r * 2 + 1
            x = c
            
            p1 = 0
            if y1 < scaled_h:
                idx1 = map_y[y1] * cols + map_x[x]
                p1 = (frame[idx1 // 8] >> (7 - (idx1 & 7))) & 1
            
            p2 = 0
            if y2 < scaled_h:
                idx2 = map_y[y2] * cols + map_x[x]
                p2 = (frame[idx2 // 8] >> (7 - (idx2 & 7))) & 1
            
            if invert:
                p1 = 1 - p1
                p2 = 1 - p2

            req_fg = fg if p1 else ''
            req_bg = bg_color if p2 else BLACK_BG
            
            if req_fg != current_fg or req_bg != current_bg:
                line.append(RESET_COLOR)
                if req_fg: line.append(req_fg)
                if req_bg: line.append(req_bg)
                current_fg = req_fg
                current_bg = req_bg
            
            line.append("▀")
        out.append("".join(line))
        out.append(RESET_COLOR + "\n")
        current_fg = None
        current_bg = None
    return "".join(out)

def render_frame_ascii(frame, cols, map_x, map_y, color, invert, active_char, inactive_char, padding_str):
    out = []
    scaled_w = len(map_x)
    scaled_h = len(map_y)
    
    color_prefix = COLORS.get(color, '') if color != 'mono' else ''
    if color_prefix: out.append(color_prefix)
    
    for r in range(scaled_h):
        if padding_str: out.append(padding_str)
        line = []
        for c in range(scaled_w):
            idx = map_y[r] * cols + map_x[c]
            pixel = (frame[idx // 8] >> (7 - (idx & 7))) & 1
            if invert: pixel = 1 - pixel
            line.append(active_char if pixel else inactive_char)
        out.append("".join(line))
        out.append("\n")
    if color_prefix: out.append(RESET_COLOR)
    return "".join(out)

def calculate_scale(term_cols, term_lines, bmp_w, bmp_h, renderer, max_scale, fit_width):
    margin_x = 2
    margin_y = 2
    usable_cols = max(1, term_cols - margin_x)
    usable_lines = max(1, term_lines - margin_y)
    
    best_scale = 1
    for s in range(1, max_scale + 1):
        out_c, out_l = get_rendered_dimensions(bmp_w, bmp_h, s, renderer)
        if fit_width:
            if out_c <= usable_cols:
                best_scale = s
            else:
                break
        else:
            if out_c <= usable_cols and out_l <= usable_lines:
                best_scale = s
            else:
                break
    return best_scale

def get_centering_padding(term_cols, term_lines, out_cols, out_lines):
    start_col = max(1, (term_cols - out_cols) // 2 + 1)
    start_row = max(1, (term_lines - out_lines) // 2 + 1)
    return start_row, start_col

def render_one_frame(frame_bytes, metadata, renderer_name, scale, color, invert, center, term_cols, term_lines):
    bmp_w = metadata['cols']
    bmp_h = metadata['rows']
    
    map_x = [cx // scale for cx in range(bmp_w * scale)]
    map_y = [cy // scale for cy in range(bmp_h * scale)]
    
    out_c, out_l = get_rendered_dimensions(bmp_w, bmp_h, scale, renderer_name)
    
    pad_str = ""
    prefix = ""
    
    if center:
        sr, sc = get_centering_padding(term_cols, term_lines, out_c, out_l)
        pad_str = "\x1b[" + str(sc) + "G" # Move to column
        prefix = f"\x1b[{sr};1H" # Move to start row
    else:
        prefix = CURSOR_HOME

    if renderer_name == "braille":
        res = render_frame_braille(frame_bytes, bmp_w, map_x, map_y, color, invert, pad_str)
    elif renderer_name == "half-block":
        res = render_frame_half_block(frame_bytes, bmp_w, map_x, map_y, color, invert, pad_str)
    elif renderer_name == "ascii":
        res = render_frame_ascii(frame_bytes, bmp_w, map_x, map_y, color, invert, "██", "  ", pad_str)
    elif renderer_name == "source-code":
        res = render_frame_ascii(frame_bytes, bmp_w, map_x, map_y, color, invert, "[]", "  ", pad_str)
    else:
        res = ""
        
    return prefix + res

def main():
    parser = argparse.ArgumentParser(description="Rule 86 — Bad Apple Player", formatter_class=argparse.RawTextHelpFormatter)
    
    parser.add_argument("--renderer", choices=["half-block", "braille", "ascii", "source-code"], help="Override default renderer")
    parser.add_argument("--fps", type=float, help="Override playback FPS")
    parser.add_argument("--loop", action="store_true", help="Loop playback")
    parser.add_argument("--invert", action="store_true", help="Invert pixels")
    parser.add_argument("--color", choices=["mono", "cyan", "red", "green", "amber", "magenta"], default="mono")
    parser.add_argument("--no-color", action="store_true", help="Disable color")
    parser.add_argument("--no-clear", action="store_true", help="Do not clear screen before playback")
    parser.add_argument("--stats", action="store_true", help="Show stats and exit")
    parser.add_argument("--benchmark", action="store_true", help="Benchmark rendering without sleep")
    parser.add_argument("--start-frame", type=int, default=0, help="Start frame index")
    parser.add_argument("--end-frame", type=int, help="End frame index")
    
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--scale", type=int, help="Enlarge the decoded bitmap by an integer factor")
    group.add_argument("--fit", action="store_true", help="Select the largest scale that fits the terminal")
    group.add_argument("--fit-width", action="store_true", help="Fit based primarily on terminal width")
    
    parser.add_argument("--max-scale", type=int, default=None, help="Maximum scale used by --fit.")
    
    group_center = parser.add_mutually_exclusive_group()
    group_center.add_argument("--center", action="store_true", help="Center the animation in the terminal")
    group_center.add_argument("--no-center", action="store_true", help="Render from the top-left corner")
    
    parser.add_argument("--allow-crop", action="store_true", help="Allow output larger than the terminal")
    parser.add_argument("--render-mode", choices=["stream", "precache"], default=None, help="stream or precache.")

    args = parser.parse_args()

    enable_vt_mode()
    
    if not METADATA_JSON or not VIDEO_DATA:
        print("Error: No video data embedded. This file must be generated by encode.py.")
        sys.exit(1)

    metadata = json.loads(METADATA_JSON)
    
    max_scale = args.max_scale if args.max_scale is not None else metadata.get('default_max_scale', 4)
    if max_scale < 1:
        print("Error: --max-scale must be at least 1.")
        sys.exit(2)
        
    try:
        compressed_data = base64.b85decode(VIDEO_DATA)
    except Exception as e:
        print(f"Error decoding base85 data: {e}")
        sys.exit(1)

    if not args.stats:
        sys.stdout.write("Decompressing frames...\r")
        sys.stdout.flush()
        
    frames = decompress_frames(compressed_data, metadata)
    
    bmp_w = metadata['cols']
    bmp_h = metadata['rows']
    renderer_name = args.renderer or metadata['renderer']
    fps = args.fps or metadata['fps']
    color = "mono" if args.no_color else args.color
    
    term_size = shutil.get_terminal_size()
    
    # Determine scale
    scale = 1
    fit_mode = False
    
    if args.scale is not None:
        if args.scale < 1:
            print("Error: --scale must be at least 1.")
            sys.exit(2)
        scale = args.scale
    elif args.fit or args.fit_width:
        fit_mode = True
        scale = calculate_scale(term_size.columns, term_size.lines, bmp_w, bmp_h, renderer_name, max_scale, args.fit_width)
    elif metadata.get('default_fit', True) and args.scale is None:
        fit_mode = True
        scale = calculate_scale(term_size.columns, term_size.lines, bmp_w, bmp_h, renderer_name, max_scale, False)
    else:
        scale = metadata.get('default_scale', 1)
        
    out_c, out_l = get_rendered_dimensions(bmp_w, bmp_h, scale, renderer_name)
    
    # Determine center
    if args.center:
        center = True
    elif args.no_center:
        center = False
    else:
        center = metadata.get('default_center', True)
        
    render_mode = args.render_mode if args.render_mode is not None else metadata.get('default_render_mode', 'stream')
        
    if args.stats:
        print(f"Title              : {metadata.get('title', 'Rule 86')}")
        print(f"Frames             : {metadata['frame_count']}")
        print(f"FPS                : {metadata['fps']}")
        print(f"Compression Mode   : {metadata['compression']}")
        print(f"Source bitmap grid : {bmp_w}x{bmp_h}")
        print(f"Renderer           : {renderer_name}")
        if fit_mode:
            print(f"Requested sizing   : fit")
        print(f"Default fit        : {'enabled' if metadata.get('default_fit', True) else 'disabled'}")
        print(f"Default center     : {'enabled' if metadata.get('default_center', True) else 'disabled'}")
        print(f"Render mode        : {render_mode}")
        print(f"Selected scale     : {scale}")
        print(f"Scaled bitmap      : {bmp_w * scale}x{bmp_h * scale}")
        print(f"Scale {scale} output   : {out_c}x{out_l} characters")
        print(f"Terminal size      : {term_size.columns}x{term_size.lines}")
        fits = out_c <= term_size.columns and out_l <= term_size.lines
        print(f"Fits terminal      : {'yes' if fits else 'no'}")
        sys.exit(0)

    if not args.allow_crop and (out_c > term_size.columns or out_l > term_size.lines):
        print(f"Warning: Output requires {out_c}x{out_l} terminal characters, but the current terminal is {term_size.columns}x{term_size.lines}.")
        print("The animation will be cropped. Resize your terminal to view the full image.")
        print("Starting in 3 seconds...")
        time.sleep(3)

    start_frame = max(0, args.start_frame)
    end_frame = min(len(frames), args.end_frame) if args.end_frame else len(frames)
    frames_to_play = frames[start_frame:end_frame]
    
    if render_mode == "precache":
        est_mem = (out_c * out_l * len(frames_to_play) * 1.5) / (1024 * 1024)
        if est_mem > 500:
            print(f"Warning: Estimated pre-render memory: {est_mem:.1f} MB.")
            print("Use --render-mode stream or reduce --scale to avoid high memory usage.")
            sys.exit(1)
        sys.stdout.write(f"Precaching {len(frames_to_play)} frames...\r")
        sys.stdout.flush()
        precached_strings = []
        for f in frames_to_play:
            precached_strings.append(render_one_frame(f, metadata, renderer_name, scale, color, args.invert, center, term_size.columns, term_size.lines))
            
    if not args.no_clear and not args.benchmark:
        sys.stdout.write(CLEAR_SCREEN)

    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()

    try:
        while True:
            if args.benchmark:
                b_start = time.perf_counter()
                for i, f in enumerate(frames_to_play):
                    if render_mode == "stream":
                        render_one_frame(f, metadata, renderer_name, scale, color, args.invert, center, term_size.columns, term_size.lines)
                    else:
                        _ = precached_strings[i]
                duration = time.perf_counter() - b_start
                if duration == 0: duration = 0.0001
                print(f"Renderer          : {renderer_name}")
                print(f"Scale             : {scale}")
                print(f"Frames rendered   : {len(frames_to_play)}")
                print(f"Elapsed           : {duration:.2f} seconds")
                print(f"Average render FPS: {len(frames_to_play)/duration:.1f}")
                print(f"Required FPS      : {fps}")
                print(f"Realtime capable  : {'yes' if (len(frames_to_play)/duration) >= fps else 'no'}")
                break

            start_time = time.perf_counter()
            skipped = 0
            
            for frame_index in range(len(frames_to_play)):
                if fit_mode and frame_index % 30 == 0:
                    new_term = shutil.get_terminal_size()
                    if new_term != term_size:
                        term_size = new_term
                        scale = calculate_scale(term_size.columns, term_size.lines, bmp_w, bmp_h, renderer_name, max_scale, args.fit_width)
                        if not args.no_clear:
                            sys.stdout.write(CLEAR_SCREEN)
                            
                target_time = start_time + frame_index / fps
                now = time.perf_counter()
                
                # If we are more than one frame behind, skip rendering but stay in sync
                if now > target_time + (1 / fps):
                    skipped += 1
                    continue
                
                if render_mode == "stream":
                    frame_str = render_one_frame(frames_to_play[frame_index], metadata, renderer_name, scale, color, args.invert, center, term_size.columns, term_size.lines)
                else:
                    frame_str = precached_strings[frame_index]
                    
                sys.stdout.write(frame_str)
                sys.stdout.flush()
                
                now = time.perf_counter()
                remaining = target_time - now
                if remaining > 0:
                    time.sleep(remaining)
            
            if not args.loop:
                break
            start_time = time.perf_counter() # Reset for loop
            
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:
        pass
    finally:
        sys.stdout.write(RESET_COLOR + SHOW_CURSOR)
        # Move cursor to bottom so prompt doesn't overwrite center
        if center:
            sys.stdout.write(f"\x1b[{term_size.lines};1H\n")
        else:
            sys.stdout.write("\n")
        sys.stdout.flush()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        print("\n=== FATAL ERROR ===")
        traceback.print_exc()
        print("===================")
        try:
            input("Press Enter to exit...")
        except:
            pass
