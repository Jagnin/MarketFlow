"""Run exactly one local text-to-image process, with no shell or cloud fallback."""

import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException

from .install import ART, BUNDLE, DIFFUSION, ENCODER, ENGINE, MODELS, VAE, verify

CLI = ART / ENGINE / "sd-cli.exe"
SIZES = {
    "square": (768, 768),
    "portrait": (768, 1024),
    "wide": (1024, 576),
    "vertical": (576, 1024),
}
_slot = Lock()


def installed() -> bool:
    try:
        return (
            os.name == "nt"
            and CLI.is_file()
            and all((ART / a.name).stat().st_size == a.size for a in (*MODELS, BUNDLE))
        )
    except OSError:
        return False


@lru_cache(maxsize=1)
def _verified_models(_timestamps: tuple[int, ...]) -> bool:
    for asset in MODELS:
        verify(ART / asset.name, asset)
    return True


def _verify_installation() -> None:
    # Compare the executable and loadable plugins to the pinned release archive.
    archive = ART / BUNDLE.name
    verify(archive, BUNDLE)
    with ZipFile(archive) as package:
        members = {Path(f.filename).name: f for f in package.infolist()}
        for path in [CLI, *CLI.parent.glob("*.dll")]:
            if path.name not in members or path.read_bytes() != package.read(members[path.name]):
                raise ValueError("Unexpected engine files")
    _verified_models(tuple((ART / a.name).stat().st_mtime_ns for a in MODELS))


def _run(args: list[str], folder: Path, timeout: int) -> bytes:
    # No model API keys, auth environment, shell scripts or user-supplied arguments.
    env = {
        k: os.environ[k]
        for k in ("SYSTEMROOT", "WINDIR", "USERPROFILE", "LOCALAPPDATA", "APPDATA")
        if k in os.environ
    }
    env.update({"TEMP": str(folder), "TMP": str(folder)})
    result = subprocess.run(
        [str(CLI), *args],
        cwd=folder,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=timeout,
        check=True,
    )
    return result.stdout


def _device(devices: bytes) -> str:
    names = re.findall(rb"^(Vulkan\d+)\t([^\r\n]+)", devices, re.MULTILINE | re.IGNORECASE)
    if not names:
        raise HTTPException(503, "没有检测到 Vulkan 显卡，请检查本机显卡驱动。")
    selected = next((dev for dev, name in names if b"NVIDIA" in name.upper()), names[0][0])
    return selected.decode("ascii").lower()


def _generate(prompt: str, shape: str, folder: Path) -> bytes:
    device = _device(_run(["--list-devices"], folder, timeout=20))
    width, height = SIZES[shape]
    (folder / "prompt.txt").write_text(" ".join(prompt.split()), encoding="utf-8")
    args = [
        "--diffusion-model",
        str(ART / DIFFUSION.name),
        "--llm",
        str(ART / ENCODER.name),
        "--vae",
        str(ART / VAE.name),
        "--backend",
        device,
        "--max-vram",
        "6",
        "--offload-to-cpu",
        "--mmap",
        "--vae-tiling",
        "--cfg-scale",
        "1",
        "--steps",
        "8",
        "--width",
        str(width),
        "--height",
        str(height),
        "--seed",
        "-1",
        "--disable-image-metadata",
        "--prompt-file",
        "prompt.txt",
        "--output",
        "preview.png",
    ]
    _run(args, folder, timeout=300)
    with (folder / "preview.png").open("rb") as result:
        return result.read(10 * 1024 * 1024 + 1)


def generate(prompt: str, shape: str) -> bytes:
    if not installed():
        raise HTTPException(503, "本地绘图组件不完整，请先完成安装。")
    if not _slot.acquire(blocking=False):
        raise HTTPException(409, "显卡正在生成另一张图，请稍后再试。")
    try:
        _verify_installation()
        with TemporaryDirectory(dir=ART, prefix="preview-") as directory:
            return _generate(prompt, shape, Path(directory))
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "本地绘图超时，已停止进程。请释放显存后重试。") from None
    except ValueError, BadZipFile:
        raise HTTPException(503, "本地绘图文件校验未通过，请检查安装文件。") from None
    except OSError, subprocess.CalledProcessError:
        raise HTTPException(503, "本地绘图失败，请检查模型、磁盘空间及显存。") from None
    finally:
        _slot.release()
