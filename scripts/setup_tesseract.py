"""
Set up Tesseract OCR 5 (C3 image recognition) INSIDE the Irish folder, so nothing
is installed on the C: drive:

    python -m scripts.setup_tesseract

Result: tools/tesseract/tesseract.exe + tools/tesseract/tessdata/ (English).
configuration/settings.py finds it there by itself - no TESSERACT_CMD needed.
tools/ is git-ignored (the files are ~130 MB), so every team member runs this once.

How it gets the files (first that works):
  1. tools/_downloads/tesseract-5.4.0-win64-portable.zip  (copy it from a team member)
  2. the official UB-Mannheim Windows installer, unpacked with 7-Zip (if 7-Zip is installed)
  3. the same installer run silently with its install folder set to tools/tesseract
On Linux / macOS install it with the package manager instead
(sudo apt install tesseract-ocr  |  brew install tesseract).
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
TARGET = TOOLS / "tesseract"
DOWNLOADS = TOOLS / "_downloads"
PORTABLE_ZIP = DOWNLOADS / "tesseract-5.4.0-win64-portable.zip"

INSTALLER_NAME = "tesseract-ocr-w64-setup-5.4.0.20240606.exe"
INSTALLER_URL = f"https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/{INSTALLER_NAME}"
INSTALLER_SHA256 = "c885fff6998e0608ba4bb8ab51436e1c6775c2bafc2559a19b423e18678b60c9"

# What tesseract.exe needs at run time (the training tools are left out).
TESSDATA_KEEP = ("eng.traineddata", "osd.traineddata", "configs", "tessconfigs", "pdf.ttf",
                 "eng.user-patterns", "eng.user-words")


def exe_path() -> Path:
    return TARGET / ("tesseract.exe" if sys.platform == "win32" else "tesseract")


def check() -> bool:
    exe = exe_path()
    if not exe.is_file():
        return False
    try:
        out = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=30)
    except OSError as exc:
        print(f"Found {exe} but it does not run: {exc}")
        return False
    first = (out.stdout or out.stderr).splitlines()[:1]
    print(f"Tesseract is ready: {exe}  ({first[0] if first else 'version unknown'})")
    return out.returncode == 0


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def from_portable_zip() -> bool:
    if not PORTABLE_ZIP.is_file():
        return False
    print(f"Unpacking {PORTABLE_ZIP.name} into tools/ ...")
    with zipfile.ZipFile(PORTABLE_ZIP) as z:
        for name in z.namelist():
            if name.startswith("/") or ".." in Path(name).parts:
                raise SystemExit(f"Unsafe path in zip: {name}")
        z.extractall(TOOLS)
    return True


def download_installer() -> Path:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    installer = DOWNLOADS / INSTALLER_NAME
    if not installer.is_file() or sha256(installer) != INSTALLER_SHA256:
        print(f"Downloading {INSTALLER_URL} (~50 MB) ...")
        tmp = installer.with_suffix(".part")
        urllib.request.urlretrieve(INSTALLER_URL, tmp)
        tmp.replace(installer)
    if sha256(installer) != INSTALLER_SHA256:
        installer.unlink(missing_ok=True)
        raise SystemExit("The downloaded installer does not have the expected checksum - stopped.")
    return installer


def find_7zip() -> str | None:
    for candidate in (shutil.which("7z"), shutil.which("7za"),
                      r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def unpack_with_7zip(installer: Path, seven_zip: str) -> bool:
    extract = DOWNLOADS / "tesseract_extract"
    shutil.rmtree(extract, ignore_errors=True)
    print("Unpacking the installer with 7-Zip ...")
    subprocess.run([seven_zip, "x", "-y", f"-o{extract}", str(installer)], check=True,
                   stdout=subprocess.DEVNULL)
    TARGET.mkdir(parents=True, exist_ok=True)
    shutil.copy2(extract / "tesseract.exe", TARGET / "tesseract.exe")
    for dll in extract.glob("*.dll"):
        shutil.copy2(dll, TARGET / dll.name)
    (TARGET / "tessdata").mkdir(exist_ok=True)
    for name in TESSDATA_KEEP:
        src = extract / "tessdata" / name
        if src.is_dir():
            shutil.copytree(src, TARGET / "tessdata" / name, dirs_exist_ok=True)
        elif src.is_file():
            shutil.copy2(src, TARGET / "tessdata" / name)
    if (extract / "doc" / "LICENSE").is_file():
        shutil.copy2(extract / "doc" / "LICENSE", TARGET / "LICENSE")
    shutil.rmtree(extract, ignore_errors=True)
    return True


def run_installer_silently(installer: Path) -> bool:
    print("7-Zip was not found - running the installer silently into tools/tesseract ...")
    print("(Windows may ask for permission. The install folder is inside the Irish folder.)")
    # NSIS: /S = silent, /D=<folder> must be the last argument and must not be quoted.
    subprocess.run(f'"{installer}" /S /D={TARGET.resolve()}', shell=True, check=True)
    return True


def main() -> None:
    if check():
        return
    if sys.platform != "win32":
        if not from_portable_zip():
            print("On Linux / macOS install Tesseract with the package manager:")
            print("  sudo apt install tesseract-ocr     or     brew install tesseract")
            print("It is then found on PATH; nothing else to set.")
            return
    else:
        done = from_portable_zip()
        if not done:
            installer = download_installer()
            seven_zip = find_7zip()
            done = unpack_with_7zip(installer, seven_zip) if seven_zip else run_installer_silently(installer)
    if not check():
        raise SystemExit("Tesseract was set up but does not run. See README -> OCR setup (C3).")
    print("Restart the backend; GET /api/health shows \"ocr\": \"tesseract 5... (tools/tesseract)\".")


if __name__ == "__main__":
    main()
