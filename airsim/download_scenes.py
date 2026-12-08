#!/usr/bin/env python3
"""Install compiled AirStack environments from the public Nucleus folder."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


REPOSITORY = Path(__file__).resolve().parents[1]
SCENES = (
    "AbandonedCity", "AbandonedFactory", "ConstructionSite", "DowntownWest",
    "FireAcademy", "MilitaryBase", "ModernCityDowntown", "Neighborhood",
    "Shipyard", "SnowyVillage",
)
PUBLIC_FOLDER = "omniverse://airlab-nucleus.andrew.cmu.edu:443/Public/AirStack/Stages/airsim"
NAVIGATOR = "https://airlab-nucleus.andrew.cmu.edu/omni/web3/"
CLIENT_VERSION = "2.72.1"
CLIENT_URL = (
    "https://d4i3qtqj3r0z5.cloudfront.net/"
    f"omni_client_library.manylinux_2_35_x86_64@{CLIENT_VERSION}.7z"
)
CLIENT_SHA256 = "f059d02862e0fd2f44e4548656d05030b09681520606124ceb9af74b627e81c8"
LAUNCHER = Path("AirStackScenes.sh")
BINARY = Path("AirStackScenes/Binaries/Linux/AirStackScenes")
PAKS = Path("AirStackScenes/Content/Paks")
REQUIRED = (
    LAUNCHER, BINARY, Path("iris-rig.json"), Path("iris.glb"),
    *(PAKS / f"AirStackScenes-Linux.{ext}" for ext in ("pak", "ucas", "utoc")),
    PAKS / "global.ucas", PAKS / "global.utoc",
)


def install_client(cache):
    extractor = next(
        (path for name in ("7z", "7zz", "7za") if (path := shutil.which(name))), None
    )
    if extractor is None:
        raise RuntimeError("Install p7zip-full to download scenes automatically")
    cache.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading NVIDIA Omniverse Client Library {CLIENT_VERSION}", flush=True)
    with TemporaryDirectory(dir=cache.parent) as work:
        archive = Path(work) / "client.7z"
        digest = sha256()
        with urlopen(CLIENT_URL, timeout=60) as response, archive.open("wb") as output:
            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                output.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != CLIENT_SHA256:
            raise RuntimeError("NVIDIA client archive checksum does not match")
        unpacked = Path(work) / "sdk"
        subprocess.run(
            [extractor, "x", "-y", f"-o{unpacked}", str(archive), "release/*", "PACKAGE-LICENSES/*"],
            check=True, stdout=subprocess.DEVNULL,
        )
        try:
            unpacked.rename(cache)
        except OSError:
            if not (cache / "release/libomniclient.so").is_file():
                raise


def load_client():
    if (
        platform.system() != "Linux" or platform.machine() != "x86_64"
        or not (3, 10) <= sys.version_info[:2] <= (3, 12)
    ):
        raise RuntimeError("Automatic download requires x86-64 Linux and Python 3.10–3.12")
    cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    cache = Path(os.environ.get(
        "RAVEN_NUCLEUS_CLIENT_DIR", cache_home / "raven/nucleus-client" / CLIENT_VERSION
    )).resolve()
    release = cache / "release"
    if not (release / "libomniclient.so").is_file():
        install_client(cache)
    os.environ.setdefault("OMNI_USER", "guest")
    os.environ.setdefault("OMNI_PASS", "guest")
    os.environ["OMNICLIENT_NO_BROWSER"] = "1"
    ctypes.CDLL(str(release / "libomniverse_connection.so"), mode=ctypes.RTLD_GLOBAL)
    ctypes.CDLL(str(release / "libomniclient.so"), mode=ctypes.RTLD_GLOBAL)
    sys.path.insert(0, str(release / "bindings-python"))
    client = import_module("omni.client")
    client.set_log_level(client.LogLevel.WARNING)
    return client


def scene_ready(path, name):
    try:
        if not all((path / item).is_file() and (path / item).stat().st_size for item in REQUIRED):
            return False
        return json.loads((path / "raven-scene.json").read_text())["name"] == name
    except (OSError, ValueError, TypeError, KeyError):
        return False


def list_entries(client, url):
    result, entries = client.list(url.rstrip("/") + "/")
    if result != client.Result.OK:
        raise RuntimeError(f"Could not list {url} ({result})")
    return entries


def entry_name(entry):
    name = unquote(entry.relative_path)
    if name in ("", ".", "..") or any(char in name for char in ("/", "\\", "\0")):
        raise RuntimeError(f"Invalid package entry {entry.relative_path!r}")
    return name


def child_url(parent, name):
    return f"{parent.rstrip('/')}/{quote(name, safe='')}"


def is_directory(client, entry):
    return bool(int(entry.flags) & int(client.ItemFlags.CAN_HAVE_CHILDREN))


def locate_scenes(client, root):
    entries = {entry_name(entry): entry for entry in list_entries(client, root)}
    wrapper = entries.get("AirStackScenes")
    if wrapper and is_directory(client, wrapper):
        wrapped = child_url(root, "AirStackScenes")
        return {**{entry_name(entry): (wrapped, entry) for entry in list_entries(client, wrapped)},
                **{name: (root, entry) for name, entry in entries.items()}}
    return {name: (root, entry) for name, entry in entries.items()}


def package_entry(catalog, name):
    names = ("Neighborhood", "RetroNeighborhood") if name == "Neighborhood" else (name,)
    for candidate in names:
        for entry in (candidate, f"{candidate}.zip", f"{candidate}-Linux.zip"):
            if entry in catalog:
                return entry, *catalog[entry]
    raise RuntimeError(f"{name} is unavailable in the published scene folder")


def transfer(client, src, target, size):
    target.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        status = client.copy(src, target.as_uri(), client.CopyBehavior.OVERWRITE)
        if status == client.Result.OK and target.is_file() and target.stat().st_size == size:
            return
    raise RuntimeError(f"Could not download {src} ({status}, expected {size} bytes)")


def scan_tree(client, url, output):
    for entry in list_entries(client, url):
        name = entry_name(entry)
        if name == ".thumbs":
            continue
        child = child_url(url, name)
        target = output / name
        if is_directory(client, entry):
            yield from scan_tree(client, child, target)
        else:
            yield child, target, entry.size


def extract_zip(archive, output):
    with ZipFile(archive) as package:
        for info in package.infolist():
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in info.filename:
                raise RuntimeError(f"Invalid package entry {info.filename!r}")
        package.extractall(output)


def install_scene(client, source, destination, name):
    entry, root, item = source
    url = child_url(root, entry)
    print(f"Downloading {name}", flush=True)
    with TemporaryDirectory(prefix=f".{name}-", dir=destination.parent) as work:
        staging = Path(work)
        content = staging / "content"
        content.mkdir()
        if is_directory(client, item):
            tasks = list(scan_tree(client, url, content))
            with ThreadPoolExecutor(max_workers=6) as workers:
                for _ in workers.map(lambda task: transfer(client, *task), tasks):
                    pass
        else:
            archive = staging / "scene.zip"
            transfer(client, url, archive, item.size)
            extract_zip(archive, content)
        packages = [p.parent for p in content.rglob(LAUNCHER.name) if scene_ready(p.parent, name)]
        if len(packages) != 1:
            raise RuntimeError(f"Expected one complete Linux package for {name}, found {len(packages)}")
        for target in (LAUNCHER, BINARY):
            (packages[0] / target).chmod(0o755)
        try:
            packages[0].rename(destination)
        except OSError:
            if not scene_ready(destination, name):
                raise
    print(f"Installed {name} in {destination}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenes", nargs="*", metavar="SCENE", help="Scene names (default: ConstructionSite)")
    parser.add_argument("--all-scenes", action="store_true", help="Install all ten annotated environments")
    args = parser.parse_args()
    if args.all_scenes and args.scenes:
        parser.error("--all-scenes cannot be combined with scene names")
    names = SCENES if args.all_scenes else (args.scenes or ["ConstructionSite"])
    names = dict.fromkeys("Neighborhood" if name == "RetroNeighborhood" else name for name in names)
    for name in names:
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name) is None:
            parser.error(f"invalid AirStack scene name {name!r}")
    airstack = Path(os.environ.get("RAVEN_AIRSTACK_DIR", REPOSITORY / "AirStack")).resolve()
    if not (airstack / ".env").is_file():
        raise RuntimeError(f"Initialize the AirStack submodule at {airstack}")
    store = airstack / "scenes/airsim"
    store.mkdir(parents=True, exist_ok=True)
    missing = []
    for name in names:
        target = store / name
        if scene_ready(target, name):
            print(f"{name} is already installed")
        elif target.exists() or target.is_symlink():
            raise RuntimeError(f"{target} exists but does not contain a complete {name} package")
        else:
            missing.append(name)
    if missing:
        source = os.environ.get("RAVEN_SCENES_SOURCE", PUBLIC_FOLDER)
        client = load_client()
        catalog = locate_scenes(client, source)
        if not catalog:
            raise RuntimeError(f"The public scene folder is empty ({source})")
        selected = {name: package_entry(catalog, name) for name in missing}
        for name, entry in selected.items():
            install_scene(client, entry, store / name, name)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError, ImportError, ValueError, BadZipFile) as error:
        print(f"Scene setup failed. {error}", file=sys.stderr)
        print(f"Browse the public scene folder through Nucleus Navigator at {NAVIGATOR}", file=sys.stderr)
        sys.exit(1)
