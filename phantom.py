import os
import sys
import json
import argparse
from pathlib import Path

try:
    from PIL import Image
    import piexif
except ImportError:
    print("  missing dependencies. run: pip install Pillow piexif")
    sys.exit(1)

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:
    HEIC_SUPPORTED = False


VERSION = "1.0.0"

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}

COLORS = {
    "green":  "\033[92m",
    "yellow": "\033[93m",
    "orange": "\033[33m",
    "grey":   "\033[90m",
    "white":  "\033[97m",
    "cyan":   "\033[96m",
    "red":    "\033[91m",
    "reset":  "\033[0m"
}

EXIF_TAGS = {
    "GPSInfo":           "GPS coordinates",
    "Make":              "camera make",
    "Model":             "camera model",
    "Software":          "software",
    "DateTime":          "date taken",
    "DateTimeOriginal":  "date taken (original)",
    "DateTimeDigitized": "date digitized",
    "Artist":            "artist",
    "Copyright":         "copyright",
    "ImageDescription":  "description",
    "UserComment":       "user comment",
    "XPComment":         "comment",
    "XPAuthor":          "author",
    "XPTitle":           "title",
    "LensModel":         "lens model",
    "LensMake":          "lens make",
    "SerialNumber":      "serial number",
    "BodySerialNumber":  "body serial number",
}


def c(text, color):
    return f"{COLORS.get(color, '')}{text}{COLORS['reset']}"


def load_config(path="config.json"):
    defaults = {
        "output_folder": "output",
        "show_preview": True,
        "in_place": False
    }
    if not os.path.exists(path):
        return defaults
    with open(path, "r", encoding="utf-8") as f:
        try:
            return {**defaults, **json.load(f)}
        except json.JSONDecodeError:
            return defaults


def save_config(config, path="config.json"):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)


def pick_folder(title="Select folder"):
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title=title)
        root.destroy()
        return folder if folder else None
    except Exception:
        return None


def pick_files(title="Select images"):
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        files = filedialog.askopenfilenames(
            title=title,
            filetypes=[("Image files", "*.jpg *.jpeg *.png *.webp *.heic *.heif"), ("All files", "*.*")]
        )
        root.destroy()
        return list(files) if files else []
    except Exception:
        return []


def collect_images(path):
    path = Path(path)
    images = []
    if path.is_file():
        if path.suffix.lower() in SUPPORTED:
            images.append(path)
        else:
            print(f"  {c('unsupported format:', 'orange')} {path.suffix}")
    elif path.is_dir():
        for f in sorted(path.rglob("*")):
            if f.suffix.lower() in SUPPORTED:
                images.append(f)
    return images


def read_metadata(filepath):
    found = {}
    try:
        img = Image.open(filepath)
        exif_data = img.info.get("exif")
        if not exif_data:
            return found
        exif_dict = piexif.load(exif_data)
        for ifd_name, ifd in exif_dict.items():
            if not isinstance(ifd, dict):
                continue
            for tag_id, value in ifd.items():
                tag_name = piexif.TAGS.get(ifd_name, {}).get(tag_id, {}).get("name", str(tag_id))
                if tag_name in EXIF_TAGS:
                    label = EXIF_TAGS[tag_name]
                    if tag_name == "GPSInfo":
                        found[label] = "present"
                    elif isinstance(value, bytes):
                        try:
                            found[label] = value.decode("utf-8", errors="ignore").strip("\x00").strip()
                        except Exception:
                            found[label] = "(binary data)"
                    elif isinstance(value, tuple) and len(value) == 2:
                        found[label] = f"{value[0]}/{value[1]}"
                    else:
                        found[label] = str(value)
    except Exception:
        pass
    return found


def strip_metadata(filepath, output_path):
    try:
        img = Image.open(filepath)
        data = list(img.getdata())
        clean = Image.new(img.mode, img.size)
        clean.putdata(data)
        os.makedirs(os.path.dirname(str(output_path)) if os.path.dirname(str(output_path)) else ".", exist_ok=True)
        clean.save(str(output_path))
        return True
    except Exception as e:
        print(f"  {c('error', 'red')} processing {Path(filepath).name}: {e}")
        return False


def print_metadata_preview(images):
    print(c("\n  METADATA PREVIEW\n", "cyan"))
    any_found = False
    for filepath in images:
        meta = read_metadata(filepath)
        if meta:
            any_found = True
            print(f"  {c(Path(filepath).name, 'white')}")
            for label, value in meta.items():
                print(f"    {c(label + ':', 'grey')} {value}")
            print()
    if not any_found:
        print(f"  {c('no sensitive metadata found in any file', 'green')}\n")
    return any_found


def run(images, config, preview_only=False, in_place=False):
    if not images:
        print(f"\n  {c('no supported images found', 'orange')}\n")
        return

    print(f"\n  found {c(str(len(images)), 'white')} image(s)\n")

    if config.get("show_preview") or preview_only:
        has_meta = print_metadata_preview(images)
        if preview_only:
            return
        if not has_meta:
            print("  nothing to strip.")
            return
        ans = input("  strip all metadata from these files? (y/n): ").strip().lower()
        if ans != "y":
            print("  cancelled.\n")
            return

    output_folder = config.get("output_folder", "output")
    use_in_place = in_place or config.get("in_place", False)

    print()
    success = 0
    failed = 0

    for filepath in images:
        filepath = Path(filepath)
        if use_in_place:
            output_path = filepath
        else:
            output_path = Path(output_folder) / filepath.name

        ok = strip_metadata(filepath, output_path)
        if ok:
            success += 1
            dest = "overwritten" if use_in_place else str(output_path)
            print(f"  {c('stripped', 'green')} {filepath.name}  →  {dest}")
        else:
            failed += 1

    print(f"\n  {c(str(success), 'green')} file(s) cleaned" + (f"  {c(str(failed) + ' failed', 'red')}" if failed else "") + "\n")


def interactive_setup(config):
    print(f"\n  {c('Phantom', 'white')} — EXIF metadata stripper")
    print(f"  {c('v' + VERSION, 'grey')}\n")

    print("  what do you want to process?")
    print("  (1) select a folder")
    print("  (2) select individual files")
    print()
    choice = input("  > ").strip()

    images = []
    if choice == "1":
        folder = pick_folder("Select input folder")
        if not folder:
            print("  no folder selected.\n")
            return
        images = collect_images(folder)
    elif choice == "2":
        files = pick_files("Select images")
        if not files:
            print("  no files selected.\n")
            return
        images = [Path(f) for f in files if Path(f).suffix.lower() in SUPPORTED]
    else:
        print("  invalid choice.\n")
        return

    if not images:
        print(f"  {c('no supported images found', 'orange')}\n")
        return

    print(f"\n  {len(images)} image(s) selected")
    print("\n  where do you want to save the clean copies?")
    print("  (1) select output folder")
    print("  (2) use current output folder: " + c(config.get("output_folder", "output"), "grey"))
    print("  (3) overwrite originals (in-place)")
    print()
    out_choice = input("  > ").strip()

    in_place = False
    if out_choice == "1":
        out_folder = pick_folder("Select output folder")
        if not out_folder:
            print("  no folder selected, using default.\n")
        else:
            config["output_folder"] = out_folder
            save_config(config)
            print(f"  output folder saved to config: {c(out_folder, 'cyan')}")
    elif out_choice == "3":
        in_place = True

    run(images, config, in_place=in_place)


def main():
    parser = argparse.ArgumentParser(prog="phantom", add_help=True)
    parser.add_argument("path", nargs="?", help="file or folder to process")
    parser.add_argument("--preview", action="store_true", help="show metadata without stripping")
    parser.add_argument("--in-place", action="store_true", help="overwrite originals instead of saving copies")
    parser.add_argument("--version", action="store_true", help="print version")
    args = parser.parse_args()

    if args.version:
        print(f"\n  Phantom v{VERSION}\n")
        return

    config = load_config()

    if args.path:
        images = collect_images(args.path)
        run(images, config, preview_only=args.preview, in_place=args.in_place)
    else:
        interactive_setup(config)


if __name__ == "__main__":
    main()