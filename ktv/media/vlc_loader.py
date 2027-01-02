"""VLC runtime discovery, architecture matching, and python-vlc loader."""

import os
import struct
import sys


def _setup_vlc_path():
    """Locate VLC (bundled or system) and handle 32-bit / 64-bit matching."""
    python_bits = struct.calcsize("P") * 8  # 32 or 64

    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "vlc"))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(os.path.join(meipass, "vlc"))

    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    if python_bits == 64:
        candidates += [
            os.path.join(program_files, "VideoLAN", "VLC"),
            os.path.join(program_files_x86, "VideoLAN", "VLC"),
        ]
    else:
        candidates += [
            os.path.join(program_files_x86, "VideoLAN", "VLC"),
            os.path.join(program_files, "VideoLAN", "VLC"),
        ]

    for path in candidates:
        dll = os.path.join(path, "libvlc.dll")
        if os.path.isfile(dll):
            os.environ["PYTHON_VLC_MODULE_PATH"] = path
            os.environ["PYTHON_VLC_LIB_PATH"] = dll
            plugins_dir = os.path.join(path, "plugins")
            if os.path.isdir(plugins_dir):
                os.environ["VLC_PLUGIN_PATH"] = plugins_dir
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(path)
            return path
    return None


vlc_path = _setup_vlc_path()
VLC_ERROR = None  # message to show if VLC could not be loaded (then vlc is None)
try:
    import vlc
except (FileNotFoundError, OSError, NotImplementedError, ImportError) as exc:
    vlc = None
    _bits = struct.calcsize("P") * 8
    VLC_ERROR = (
        f"Could not load VLC.\n\n"
        f"Your Python is {_bits}-bit but VLC may be missing or a different architecture.\n"
        f"Please install the {_bits}-bit version of VLC, or install "
        f"{'64' if _bits == 32 else '32'}-bit Python to match your VLC.\n\n"
        f"VLC download: https://www.videolan.org/vlc/\n\n"
        f"Error: {exc}"
    )


def load_vlc():
    """Return the python-vlc module, or raise RuntimeError(VLC_ERROR)."""
    if vlc is None:
        raise RuntimeError(VLC_ERROR)
    return vlc
