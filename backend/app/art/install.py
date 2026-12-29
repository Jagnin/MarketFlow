"""Optional, explicit installation of the Windows Vulkan engine and local model files."""

import argparse
import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

HOME = Path(os.environ.get("MARKETFLOW_DESKTOP_HOME") or Path(__file__).resolve().parents[3])
ART = HOME / "var" / "local-art"
ENGINE = "vulkan-75c49f8"
HUB = "https://modelscope.cn/models/"


@dataclass(frozen=True)
class Asset:
    url: str
    size: int
    digest: str

    @property
    def name(self) -> str:
        return self.url.rsplit("/", 1)[1]


BUNDLE = Asset(
    "https://github.com/leejet/stable-diffusion.cpp/releases/download/"
    "master-1339-75c49f8/sd-master-75c49f8-bin-win-vulkan-x64.zip",
    23990201,
    "3b4370718652aa5590baa383454e9448ac58d2126f2208dbcd081f494f9db9cf",
)
DIFFUSION = Asset(
    HUB + "leejet/Z-Image-Turbo-GGUF/resolve/master/z_image_turbo-Q4_K.gguf",
    3864250304,
    "14b375ab4f226bc5378f68f37e899ef3c2242b8541e61e2bc1aff40976086fbd",
)
ENCODER = Asset(
    HUB + "unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/master/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
    2497281120,
    "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
)
VAE = Asset(
    HUB + "Comfy-Org/z_image_turbo/resolve/master/split_files/vae/ae.safetensors",
    335304388,
    "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38",
)
MODELS = (DIFFUSION, ENCODER, VAE)


def verify(path: Path, asset: Asset) -> None:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != asset.digest:
        raise ValueError(f"{path.name} SHA-256 mismatch. Check the source before retrying.")


def download(asset: Asset) -> Path:
    dest = ART / asset.name
    partial = dest.with_suffix(dest.suffix + ".part")
    if dest.exists():
        verify(dest, asset)
        return dest
    for attempt in range(6):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset >= asset.size:
            break
        try:
            print(f"Downloading {asset.name} from byte {offset}", flush=True)
            req = Request(asset.url, headers={"Range": f"bytes={offset}-"})
            with urlopen(req, timeout=60) as response:
                if not response.url.startswith("https://"):
                    raise ValueError("HTTPS required")
                if response.status == 206:
                    if response.headers.get("Content-Range") != (
                        f"bytes {offset}-{asset.size - 1}/{asset.size}"
                    ):
                        raise ValueError(f"Unexpected byte range for {asset.name}")
                elif response.status != 200 or offset:
                    raise ValueError(f"Resume unsupported for {asset.name}")
                with partial.open("ab") as out:
                    while chunk := response.read(1024 * 1024):
                        if out.tell() + len(chunk) > asset.size:
                            raise ValueError("Unexpected file size")
                        out.write(chunk)
            if partial.stat().st_size == asset.size:
                break
        except OSError as exc:
            print(f"{asset.name} interrupted ({type(exc).__name__}), retrying", flush=True)
            time.sleep(2 + attempt)
    if not partial.exists() or partial.stat().st_size != asset.size:
        raise OSError(f"Incomplete {asset.name}. Rerun to resume.")
    verify(partial, asset)
    partial.rename(dest)
    print(f"Verified {dest.name}", flush=True)
    return dest


def install_engine() -> None:
    archive = download(BUNDLE)
    folder = ART / ENGINE
    folder.mkdir(exist_ok=True)
    binaries = {}
    with ZipFile(archive) as package:
        for member in package.infolist():
            name = Path(member.filename).name
            if name != "sd-cli.exe" and not name.lower().endswith(".dll"):
                continue
            data = package.read(member)
            binaries[name] = hashlib.sha256(data).hexdigest()
            target = folder / name
            if target.exists():
                if target.read_bytes() != data:
                    raise ValueError(f"Unexpected existing {name}. Check local installation.")
            else:
                target.write_bytes(data)
    if "sd-cli.exe" not in binaries:
        raise ValueError("CLI missing from engine archive")
    (folder / "manifest.json").write_text(json.dumps(binaries, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install Z-Image Turbo Q4 and sd.cpp (~6.72 GB).")
    parser.add_argument("--download", action="store_true", help="Download and verify all files")
    if not parser.parse_args().download:
        parser.print_help()
        return
    if os.name != "nt":
        raise SystemExit("This installer supports Windows x64 only.")
    ART.mkdir(parents=True, exist_ok=True)
    required = sum(a.size for a in (*MODELS, BUNDLE) if not (ART / a.name).exists())
    if shutil.disk_usage(ART).free < required + 500_000_000:
        raise SystemExit("Insufficient free disk space.")
    with ThreadPoolExecutor(max_workers=4) as executor:
        tasks = [executor.submit(install_engine), *(executor.submit(download, m) for m in MODELS)]
        for task in tasks:
            task.result()
    print("Ready for a local preview.")


if __name__ == "__main__":
    main()
