"""Build a self-contained Velopack installer plus the release feed and packages."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import re
import subprocess
import sys
import tempfile


from icon import make_icon


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lens.catalog import create_catalog


APP = "Ritual Lens"
APP_ID = "RitualLens"
VERSION = (ROOT / "VERSION").read_text("ascii").strip()
RELEASE = ROOT / "release"
INSTALLER = "Ritual-Lens-Setup.exe"
PORTABLE = "Ritual-Lens.exe"


def copy_notices(bundle):
    notices = bundle / "Licenses"
    notices.mkdir(exist_ok=True)
    python = Path(sys.base_prefix)
    for src, name in [(python / "LICENSE.txt", "Python.txt"),
                      (python / "tcl/tk8.6/license.terms", "Tk.txt"),
                      (ROOT / "packaging/Third-party notices.txt", "Third-party notices.txt")]:
        shutil.copy2(src, notices / name)
    for name in ("opencv-python-headless", "mss", "pillow", "numpy", "pyinstaller", "velopack"):
        package = importlib.metadata.distribution(name)
        for file in package.files:
            if ".dist-info" in str(file) and file.name.lower().startswith(("license", "copying")):
                dst = notices / name / Path(*file.parts[1:])
                dst.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(package.locate_file(file), dst)


def catalog_bytes():
    files = ("lens/items.json", "lens/seed.json")
    if subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, capture_output=True).returncode:
        return create_catalog(ROOT / "lens", 1)
    revision = subprocess.check_output(["git", "rev-list", "--count", "HEAD", "--", *files], cwd=ROOT)
    return create_catalog(ROOT / "lens", max(1, int(revision)))


def compile_app(work, bundle, version, portable=False):
    icon = work / "lens.ico"
    make_icon(icon)
    (work / "VERSION").write_text(version, encoding="ascii")
    (work / "catalog-v1.json").write_bytes(catalog_bytes())
    template = (ROOT / "packaging/version.txt").read_text("utf-8")
    tup = tuple(map(int, version.split("."))) + (0,)
    (work / "version.txt").write_text(template.replace("VERSION_TUPLE", str(tup))
                                      .replace("VERSION_TEXT", version), encoding="utf-8")
    options = [
        sys.executable, "-m", "PyInstaller", "--name", Path(PORTABLE).stem if portable else APP,
        "--windowed", "--onefile" if portable else "--onedir",
        "--noconfirm", "--clean", "--noupx", "--log-level", "WARN",
        "--distpath", bundle.parent, "--workpath", work / "work", "--specpath", work,
        "--version-file", work / "version.txt", "--icon", icon,
        "--add-data", f"{work / 'catalog-v1.json'}:lens",
        "--add-data", f"{work / 'VERSION'}:lens",
        "--add-data", f"{icon}:lens",
    ]
    options += ["--add-data", f"{ROOT / 'lens/anchor.png'}:lens"]
    if portable:
        options += ["--add-data", f"{bundle / 'Licenses'}:Licenses"]
    subprocess.run([*options, ROOT / "launcher.py"], cwd=ROOT, check=True)


def check_app(binary, work):
    environment = dict(os.environ)
    environment["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
    environment["LOCALAPPDATA"] = str(work / "empty-profile")
    for key in ("PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
        environment.pop(key, None)
    subprocess.run([binary, "--self-test"], env=environment, cwd=work,
                   timeout=90, check=True)


def make_setup(work, bundle, compiler, version, output):
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        compiler, "pack", "--packId", APP_ID, "--packVersion", version, "--packTitle", APP,
        "--packAuthors", "Baluditor", "--mainExe", f"{APP}.exe", "--packDir", bundle,
        "--icon", work / "lens.ico", "--runtime", "win-x64", "--noPortable", "--outputDir", output,
    ], check=True, cwd=ROOT)
    setup = output / INSTALLER
    (output / f"{APP_ID}-win-Setup.exe").replace(setup)
    write_digest(setup)


def write_digest(setup):
    with setup.open("rb") as binary:
        digest = hashlib.file_digest(binary, "sha256").hexdigest()
    setup.with_suffix(".exe.sha256").write_text(f"{digest}  {setup.name}\n", encoding="ascii")
    print(f"{setup}  {setup.stat().st_size/1_000_000:.1f} MB\nSHA256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vpk", default=shutil.which("vpk.exe"))
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--output", type=Path, default=RELEASE)
    args = parser.parse_args()
    if not args.vpk:
        parser.error("Provide the Velopack CLI with --vpk.")
    if not re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", args.version):
        parser.error("Use a three-part release version.")
    if sys.platform != "win32" or sys.maxsize < 2**32 or sys.version_info[:2] != (3, 12):
        parser.error("Use 64-bit Python 3.12 for Windows.")
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-q", "-s", "tests"],
                   cwd=ROOT, check=True)
    with tempfile.TemporaryDirectory(prefix="RitualBuild-") as directory:
        work = Path(directory)
        bundle = work / "dist" / APP
        compile_app(work, bundle, args.version)
        copy_notices(bundle)
        check_app(bundle / (APP + ".exe"), work)
        make_setup(work, bundle, args.vpk, args.version, args.output.resolve())
        compile_app(work, bundle, args.version, portable=True)
        binary = bundle.parent / PORTABLE
        check_app(binary, work)
        shutil.copyfile(binary, args.output / PORTABLE)
        write_digest(args.output / PORTABLE)
