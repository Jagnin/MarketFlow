"""Build the Windows x64 installer from a clean staging area and pinned inputs."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from PIL import Image, ImageDraw

from notices import PROJECT_DOCUMENTS, check_documents, write_notices
from release import check_source, check_tracked, read_template, record_build, validate_project
from release import digest as sha

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = ROOT / "build/win-cache"
OUT = ROOT / "dist/windows"
VERSION = json.loads((ROOT / "frontend/package.json").read_bytes())["version"]
NAME = f"MarketFlow-{VERSION}-windows-x64-setup.exe"
PYTHON = "https://www.python.org/ftp/python/3.15.3/python-3.15.3-embed-amd64.zip"
PYTHON_SHA = "7a81e95e5d28752c0a22b3eb6511738ce22749c78d58785bcd41678477b1be50"
NSIS = "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip"
NSIS_SHA = "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8"


def unpack(url: str, digest: str, target: Path) -> None:
    archive = CACHE / url.rsplit("/", 1)[1]
    if not archive.exists():
        print(f"Downloading {archive.name} ...", flush=True)
        partial = archive.with_suffix(".part")
        with urlopen(url, timeout=90) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out)
        if sha(partial) != digest:
            raise ValueError(f"Unexpected download for {archive.name}")
        partial.replace(archive)
    if sha(archive) != digest:
        raise ValueError(f"Invalid cache entry: {archive.name}")
    with ZipFile(archive) as bundle:
        bundle.extractall(target)


def icon(path: Path) -> None:
    """Rasterize the three paths of frontend/public/mark.svg for Windows shell sizes."""
    canvas = Image.new("RGBA", (576, 576))
    draw = ImageDraw.Draw(canvas)
    draw.polygon(
        [
            16 * i
            for i in (
                3,
                29,
                3,
                7,
                10,
                4,
                18,
                15,
                26,
                4,
                33,
                7,
                33,
                29,
                26,
                32,
                26,
                16,
                18,
                26,
                10,
                16,
                10,
                32,
            )
        ],
        "#176be3",
    )
    mask = Image.new("L", canvas.size)
    ImageDraw.Draw(mask).polygon([16 * i for i in (3, 7, 10, 4, 18, 15, 26, 4, 33, 7, 18, 26)], 255)
    for y in range(canvas.height):
        t = min(1, max(0, (y / 16 - 4) / 22))
        color = tuple(
            round(a + (b - a) * t) for a, b in ((116, 30), (229, 133), (255, 255), (255, 255))
        )
        canvas.paste(color, (0, y, 576, y + 1), mask.crop((0, y, 576, y + 1)))
    draw.polygon([16 * i for i in (3, 7, 10, 16, 10, 32, 3, 29)], "#4ecbff")
    sizes = [(n, n) for n in (16, 24, 32, 48, 64, 128, 256)]
    canvas.save(path, format="ICO", sizes=sizes, bitmap_format="bmp")


def copy_sources(src: Path, app: Path) -> None:
    # Deliberate allowlist: private project folders, env files and built bundles
    # in the developer's checkout must never be traversed for release payloads.
    listing = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    tracked = listing.decode("utf-8").split("\0")
    check_tracked(tracked)
    missing = set(PROJECT_DOCUMENTS).difference(tracked)
    if missing:
        raise ValueError(f"Missing tracked release documents: {sorted(missing)}")
    for item in tracked:
        if not item:
            continue
        if item.startswith(("backend/app/", "backend/migrations/")) and item.endswith(".py"):
            target = app / item
        elif item in PROJECT_DOCUMENTS or (item.startswith("examples/") and item.endswith(".md")):
            target = app / item
        elif (
            item.startswith("frontend/src/") and item.endswith((".tsx", ".ts", ".css"))
        ) or item in {
            "frontend/index.html",
            "frontend/package.json",
            "frontend/package-lock.json",
            "frontend/tsconfig.json",
            "frontend/vite.config.ts",
            "frontend/public/mark.svg",
        }:
            target = src / item
        else:
            continue
        source = ROOT / item
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"Missing or redirected release input: {item}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    sample = read_template(ROOT)
    (app / ".env.example").write_text(sample, encoding="utf-8")
    shutil.copyfile(HERE / "desktop.py", app / "desktop.py")
    if f'__version__ = "{VERSION}"' not in (app / "backend/app/__init__.py").read_text("utf-8"):
        raise ValueError("Release versions differ")


def runtime(src: Path, app: Path) -> tuple[Path, set[str]]:
    embedded = app / "runtime"
    unpack(PYTHON, PYTHON_SHA, embedded)
    (embedded / "python315._pth").write_text("python315.zip\n.\npackages\n..\\backend\n", "ascii")
    lock = HERE / "runtime.lock"
    pins = {
        row.split()[0].lower()
        for row in lock.read_text("ascii").splitlines()
        if row and not row.startswith("#")
    }
    dev = {"pytest", "ruff", "pluggy", "iniconfig", "pygments"}
    expected = {
        row.split()[0].lower()
        for row in (ROOT / "backend/requirements.lock").read_text("ascii").splitlines()
        if row and not row.startswith("#") and row.split("==")[0].lower() not in dev
    }
    if pins != expected:
        raise ValueError(f"Update windows/runtime.lock for {sorted(pins ^ expected)}")
    wheels = CACHE / "wheels"
    wheels.mkdir(exist_ok=True)
    pip = [sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check"]
    args = ["--only-binary=:all:", "--require-hashes", "-r", str(lock)]
    hashes = {row.split("sha256:")[1] for row in lock.read_text().splitlines() if "sha256:" in row}
    if not hashes.issubset({sha(wheel) for wheel in wheels.glob("*.whl")}):
        subprocess.run([*pip, "download", "-q", "--dest", wheels, *args], check=True)
    site = src / "site"
    subprocess.run(
        [
            *pip,
            "install",
            "-q",
            "--no-index",
            "--find-links",
            wheels,
            "--no-compile",
            "--target",
            site,
            *args,
        ],
        check=True,
    )
    packages = embedded / "packages"
    packages.mkdir()
    for child in site.iterdir():
        if child.name.lower() not in {"bin", "scripts", "__pycache__"}:
            child.rename(packages / child.name)
    return packages, pins


def compile_ui(frontend: Path, app: Path) -> None:
    npm = shutil.which("npm.cmd")
    if not npm:
        raise RuntimeError("Node.js 24 and npm are required to build the installer")
    env = {
        k: v for k, v in os.environ.items() if not k.upper().startswith(("VITE_", "MARKETFLOW_"))
    }
    subprocess.run(
        [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--include=dev"],
        cwd=frontend,
        env=env,
        check=True,
    )
    subprocess.run([npm, "run", "build"], cwd=frontend, env=env, check=True)
    shutil.copytree(frontend / "dist", app / "frontend/dist")


def build_native(src: Path, app: Path) -> None:
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    icon(src / "MarketFlow.ico")
    numeric = VERSION.split("-")[0] + ".0"
    version = src / "version.cs"
    version.write_text(
        'using System.Reflection;\n[assembly:AssemblyProduct("MarketFlow")]\n'
        f'[assembly:AssemblyVersion("{numeric}")]\n'
        f'[assembly:AssemblyInformationalVersion("{VERSION}")]\n',
        encoding="utf-8",
    )
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/warnaserror+",
            "/codepage:65001",
            "/langversion:5",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/r:System.Windows.Forms.dll",
            "/r:System.Drawing.dll",
            f"/win32icon:{src / 'MarketFlow.ico'}",
            f"/out:{app / 'MarketFlow.exe'}",
            HERE / "MarketFlow.cs",
            version,
        ],
        check=True,
    )


def locked_extension(app: Path, path: Path, content: bytes) -> bool:
    """A compiled wheel may contain the upstream runner's own profile path."""
    packages = app / "runtime/packages"
    if path.suffix.lower() != ".pyd" or not path.is_relative_to(packages):
        return False
    member = path.relative_to(packages).as_posix()
    hashes = {
        line.split("--hash=sha256:")[1].strip()
        for line in (HERE / "runtime.lock").read_text("ascii").splitlines()
        if "--hash=sha256:" in line and not line.startswith("#")
    }
    for wheel in (CACHE / "wheels").glob("*.whl"):
        if sha(wheel) in hashes:
            with ZipFile(wheel) as archive:
                if member in archive.namelist() and archive.read(member) == content:
                    return True
    return False


def audit(app: Path) -> None:
    check_documents(ROOT, app)
    banned = {".env", ".git", ".venv", "var", "node_modules", "backups", ".npmrc", "__pycache__"}
    home, checkout = (p.as_posix().lower().encode("utf-8") for p in (Path.home(), ROOT))
    for path in app.rglob("*"):
        if path.name.lower() in banned or path.suffix.lower() in {
            ".sqlite",
            ".sqlite3",
            ".db",
            ".gguf",
            ".log",
            ".pyc",
            ".key",
            ".pfx",
            ".safetensors",
        }:
            raise ValueError(f"Private or generated input: {path.relative_to(app)}")
        if path.is_file():
            content = path.read_bytes()
            data = content.lower().replace(b"\\", b"/")
            if checkout in data or (home in data and not locked_extension(app, path, content)):
                raise ValueError(f"Build machine path in {path.relative_to(app)}")


def package(src: Path) -> None:
    app = src / "payload"
    app.mkdir()
    copy_sources(src, app)
    compile_ui(src / "frontend", app)
    packages, pins = runtime(src, app)
    write_notices(src / "frontend", packages, app / "THIRD-PARTY-NOTICES.txt", pins)
    build_native(src, app)
    unpack(NSIS, NSIS_SHA, src)
    nsis = src / "nsis-3.13"
    shutil.copyfile(nsis / "COPYING", app / "NSIS-COPYING.txt")
    (app / "marketflow.package").write_text(VERSION + "\n", encoding="ascii")
    audit(app)
    shutil.copyfile(HERE / "setup.nsi", src / "setup.nsi")
    subprocess.run(
        [
            nsis / "makensis.exe",
            "/V2",
            "/WX",
            "/INPUTCHARSET",
            "UTF8",
            f"/DVERSION={VERSION}",
            f"/DNUMERIC={VERSION.split('-')[0]}.0",
            f"/DOUTPUT={NAME}",
            "setup.nsi",
        ],
        cwd=src,
        check=True,
    )
    OUT.mkdir(exist_ok=True, parents=True)
    installer = OUT / NAME
    (src / NAME).replace(installer)
    digest = sha(installer)
    (OUT / (NAME + ".sha256")).write_text(digest + "  " + NAME + "\n", "ascii", newline="\n")
    print(f"Built {installer} ({installer.stat().st_size:,} bytes)\nSHA256 {digest}")


if __name__ == "__main__":
    if sys.platform != "win32" or sys.version_info[:2] != (3, 15) or sys.maxsize < 2**32:
        sys.exit("Build using CPython 3.15 x64 on Windows.")
    validate_project(ROOT)
    commit = check_source(ROOT)
    CACHE.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=CACHE.parent, prefix="package-") as folder:
        package(Path(folder))
    if check_source(ROOT) != commit:
        raise ValueError("Source changed during the build")
    record_build(ROOT, commit, OUT / NAME)
