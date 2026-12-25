"""User-initiated small desktop upgrades from the official HexFlow release.

Never download the 4.7GB model with a program update. Never modify a live
installation from the old executable. Retain a rollback backup beside it.
Transport trust is the GitHub HTTPS API and its asset SHA-256 digest, not a
separate publisher signature.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import posixpath
import re
import shutil
import stat
import ssl
import subprocess
import sys
import tempfile
import urllib.request
from urllib.parse import urlsplit
import uuid
import zipfile

VERSION = "0.2.0-beta.3"
REPOSITORY = "Feiyuuu-design/HexFlow"
RELEASES = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=20"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases"
ASSET_NAMES = {
    "windows": "HexFlow-Windows-x64-system-runtime.zip",
    "macos": "HexFlow-macOS-arm64-lightweight.zip",
}
MAX_ARCHIVE = 160 * 1024**2
MAX_EXPANDED = 600 * 1024**2
MAX_METADATA = 2 * 1024**2
MAX_RELEASE_NOTES = 12_000
WINDOWS_MANAGED = ("HexFlow.exe", "_internal", "Start HexFlow.cmd",
                   "WINDOWS-FIRST-START.txt", "WINDOWS-SYSTEM-RUNTIME.json")
WIN_REQUIRED = WINDOWS_MANAGED[:2]


@dataclass(frozen=True)
class Update:
    version: str
    url: str
    size: int
    sha256: str
    platform: str
    release_notes: str = ""


def announcement_text(body, language):
    """Display only bounded plain text from official release metadata.

    Bilingual release notes may contain HEXFLOW_NOTES_EN/ZH blocks. A release
    without those blocks still shows its original text; no HTML, scripts,
    images or external links are loaded by the announcement widget.
    """
    if not isinstance(body, str):
        return ""
    language = "ZH" if language == "zh" else "EN"
    match = re.search(
        rf"<!--\s*HEXFLOW_NOTES_{language}\s*-->(.*?)<!--\s*/HEXFLOW_NOTES_{language}\s*-->",
        body, flags=re.DOTALL,
    )
    text = match.group(1) if match else body
    # Remove invisible control/bidi overrides; keep newlines and tabs.
    text = "".join(c for c in text if c in "\n\t" or (ord(c) >= 32 and not 0x202A <= ord(c) <= 0x202E and not 0x2066 <= ord(c) <= 0x2069))
    if len(text) > MAX_RELEASE_NOTES:
        text = text[:MAX_RELEASE_NOTES] + "\n…"
    return text.strip()


def version_key(tag):
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-beta\.(\d{1,4}))?", tag)
    if not m:
        return None
    major, minor, patch, beta = m.groups()
    return (int(major), int(minor), int(patch), beta is None, int(beta or 0))


def current_platform():
    if sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64"):
        return "windows"
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "macos"
    raise ValueError("Updates are available for Windows x64 and Apple silicon macOS.")


def select_update(releases, target, current=VERSION):
    if not isinstance(releases, list):
        raise ValueError("Invalid release metadata.")
    name = ASSET_NAMES[target]
    current_key = version_key(current)
    if current_key is None:
        raise ValueError("Invalid installed version.")
    updates = []
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is not False:
            continue
        tag = release.get("tag_name")
        key = version_key(tag) if isinstance(tag, str) and tag.startswith("v") else None
        if key is None or key <= current_key:
            continue
        assets = release.get("assets")
        if not isinstance(assets, list):
            continue
        for asset in assets:
            if not isinstance(asset, dict) or asset.get("name") != name:
                continue
            # Never follow a URL supplied by arbitrary release text or the model.
            url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"
            digest = asset.get("digest")
            size = asset.get("size")
            if (asset.get("browser_download_url") != url or asset.get("state") != "uploaded"
                    or type(size) is not int or not 0 < size <= MAX_ARCHIVE
                    or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
                continue
            body = release.get("body")
            body = body if isinstance(body, str) else ""
            # Keep only bounded announcement content; the download is still
            # determined exclusively from the allowlisted asset metadata.
            updates.append((key, Update(tag.removeprefix("v"), url, size, digest[7:], target, body[:MAX_METADATA])))
    if not updates:
        return None
    return max(updates, key=lambda item: item[0])[1]


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed):
        super().__init__()
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        if (u.scheme != "https" or u.hostname not in self.allowed or u.username or u.password
                or u.port not in (None, 443)):
            raise ValueError("Update server attempted an unexpected redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, allowed):
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname not in allowed or u.username or u.password or u.port not in (None,443):
        raise ValueError("Update URL is not an approved HTTPS origin.")
    req = urllib.request.Request(url, headers={"User-Agent": f"HexFlow/{VERSION}",
                                                "Accept": "application/vnd.github+json" if u.hostname == "api.github.com" else "application/octet-stream"})
    # Bundled conda/OpenSSL on Mac may have a build-machine-only default CA
    # path; use the OS-provided PEM bundle rather than turning TLS checks off.
    context=ssl.create_default_context(cafile="/etc/ssl/cert.pem" if sys.platform=="darwin" else None)
    return urllib.request.build_opener(SafeRedirect(allowed),urllib.request.HTTPSHandler(context=context)).open(req, timeout=30)


def check_update():
    with _open(RELEASES, {"api.github.com"}) as response:
        data = response.read(MAX_METADATA+1)
    if len(data) > MAX_METADATA:
        raise ValueError("Release metadata too large.")
    return select_update(json.loads(data), current_platform())


def download_update(update, destination, progress=lambda n, total: None):
    """Exclusive temporary output; reject truncation, extra bytes and bad SHA."""
    if update.platform not in ASSET_NAMES or not 0 < update.size <= MAX_ARCHIVE:
        raise ValueError("Unexpected update package.")
    expected = f"https://github.com/{REPOSITORY}/releases/download/v{update.version}/{ASSET_NAMES[update.platform]}"
    if update.url != expected or not re.fullmatch(r"[0-9a-f]{64}", update.sha256):
        raise ValueError("Unexpected update URL or digest.")
    allowed={"github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}
    destination=Path(destination)
    count=0
    digest=hashlib.sha256()
    created = False
    try:
        with destination.open("xb") as out:
            created = True
            with _open(update.url, allowed) as response:
                while data := response.read(1024*1024):
                    count += len(data)
                    if count > update.size:
                        raise ValueError("Update size does not match release metadata.")
                    digest.update(data)
                    out.write(data)
                    progress(count,update.size)
        if count != update.size or digest.hexdigest() != update.sha256:
            raise ValueError("Update SHA-256 or size verification failed.")
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise
    return destination


def _safe_members(z, target):
    """Bound extraction, reject path traversal, Windows reparse names and links.
    macOS framework symlinks are necessary, but must stay inside the app root.
    """
    root="HexFlow" if target=="windows" else "HexFlow.app"
    seen=set()
    total=0
    infos=z.infolist()
    if not infos or len(infos) > 20000:
        raise ValueError("Update ZIP has an unexpected file count.")
    for member in infos:
        name=member.filename
        raw=name.rstrip("/")
        parts=raw.split("/")
        if (not parts or parts[0]!=root or any(p in ("",".","..") for p in parts) or "\\" in name or ":" in name
                or any(p.endswith((" ",".")) for p in parts) or "\x00" in name):
            raise ValueError("Unsafe path in update ZIP.")
        # macOS resource forks in the original ZIP may be retained.
        key=raw.casefold()
        if key in seen:
            raise ValueError("Duplicate update ZIP entry.")
        seen.add(key)
        mode=member.external_attr>>16
        filetype=stat.S_IFMT(mode)
        if filetype not in (0,stat.S_IFREG,stat.S_IFDIR,stat.S_IFLNK):
            raise ValueError("Unsupported update ZIP entry.")
        if stat.S_ISLNK(mode):
            if target!="macos" or member.file_size>4096:
                raise ValueError("Unexpected update symlink.")
            link=z.read(member).decode("utf-8")
            resolved=posixpath.normpath(posixpath.join(posixpath.dirname(raw),link))
            if not resolved.startswith(root+"/") or link.startswith("/") or "\\" in link:
                raise ValueError("Unsafe update symlink.")
        total+=member.file_size
        if total>MAX_EXPANDED:
            raise ValueError("Program update is too large; refusing to download a model.")
        if "ai_runtime" in (p.casefold() for p in parts):
            raise ValueError("A program update must not include the AI model.")
        if target=="windows":
            if len(parts)>1 and parts[1] not in WINDOWS_MANAGED:
                raise ValueError("Unexpected top-level update file.")
            reserved={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
            if any(p.split(".")[0].upper() in reserved or re.search(r'[<>|?*"\x00-\x1f]',p) for p in parts):
                raise ValueError("Unsafe Windows filename.")
    return root


def extract_update(archive, destination, target):
    destination=Path(destination)
    destination.mkdir()
    with zipfile.ZipFile(archive) as z:
        root=_safe_members(z,target)
        if target=="windows":
            z.extractall(destination)
        else:
            # Preserve symlinks, permissions, resource forks and code signature.
            subprocess.run(["/usr/bin/ditto","-x","-k",str(archive),str(destination)],check=True)
    result=destination/root
    validate_install(result,target,source=True)
    if target=="macos":
        verify_mac(result)
    return result


def _is_link(path):
    try:
        st=path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(getattr(st,"st_file_attributes",0)&0x400)


def _no_links(root):
    for path in root.rglob("*"):
        if _is_link(path):
            raise ValueError("Unexpected link inside a Windows program or AI runtime.")


def executable(root,target):
    return Path(root)/("HexFlow.exe" if target=="windows" else "Contents/MacOS/HexFlow")


def validate_install(root,target,source=False):
    root=Path(root)
    if not root.is_dir() or _is_link(root) or not executable(root,target).is_file() or _is_link(executable(root,target)):
        raise ValueError("Select a valid HexFlow installation folder/app.")
    if target=="windows":
        for name in WIN_REQUIRED:
            p=root/name
            if not p.exists() or _is_link(p):
                raise ValueError("Incomplete Windows program.")
        if not (root/"_internal"/"base_library.zip").is_file():
            raise ValueError("This is not a packaged HexFlow folder.")
        if source:
            _no_links(root)
    else:
        import plistlib
        with (root/"Contents/Info.plist").open("rb") as stream:
            if plistlib.load(stream).get("CFBundleIdentifier")!="studio.feiyuuu.hexflow":
                raise ValueError("This is not a Feiyuuu Studio HexFlow app.")
    return root.resolve()


def install_root(target=None):
    if not getattr(sys,"frozen",False):
        raise ValueError("Install updates only from a packaged HexFlow build.")
    target=target or current_platform()
    exe=Path(sys.executable).resolve()
    return exe.parent if target=="windows" else exe.parents[2]


def verify_mac(app):
    subprocess.run(["/usr/bin/codesign","--verify","--deep","--strict",str(app)], check=True,
                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)


def apply_upgrade(source, target, system, replace=os.replace):
    """Update a closed installation from a different verified lightweight app.
    Return a retained backup path. No user data, model, or settings are deleted.
    """
    source=validate_install(source,system,source=True)
    target=validate_install(target,system)
    if source==target or source.is_relative_to(target) or target.is_relative_to(source):
        raise ValueError("Run the new lightweight app from a separate folder.")
    suffix=uuid.uuid4().hex[:10]
    backup=target.parent/(target.name+".backup-"+suffix+(".app" if system=="macos" else ""))
    staged=target.parent/(".hexflow-stage-"+suffix+(".app" if system=="macos" else ""))
    source_runtime=source/("ai_runtime" if system=="windows" else "Contents/Resources/ai_runtime")
    if source_runtime.exists():
        raise ValueError("Run the new lightweight program or use the in-app download.")
    if system=="windows":
        staged.mkdir()
        backup.mkdir()
        moved_old=[]
        moved_new=[]
        try:
            for name in WINDOWS_MANAGED:
                src=source/name
                if src.is_dir():
                    shutil.copytree(src,staged/name)
                elif src.is_file():
                    shutil.copy2(src,staged/name)
            validate_install(staged,system,source=True)
            # Rename the old executable first; Windows normally blocks this if
            # HexFlow is still running. Never move the model or arbitrary data.
            for name in WINDOWS_MANAGED:
                old=target/name
                if old.exists():
                    if _is_link(old):
                        raise ValueError("Unexpected link in existing program.")
                    replace(old,backup/name)
                    moved_old.append(name)
            for name in WINDOWS_MANAGED:
                if (staged/name).exists():
                    replace(staged/name,target/name)
                    moved_new.append(name)
        except Exception:
            # Restore each moved program object; keep backups if restoration
            # itself fails (power loss / disk or permission failure).
            for name in reversed(moved_new):
                replace(target/name,staged/name)
            for name in reversed(moved_old):
                replace(backup/name,target/name)
            raise
        return backup
    # Mac: retain a full rollback app; copy the already-installed offline
    # runtime locally and re-sign the existing ad-hoc build. No security
    # preferences are changed, and Apple notarization is not claimed.
    if system!="macos":
        raise ValueError("Unsupported upgrade platform.")
    verify_mac(source)
    verify_mac(target)
    subprocess.run(["/usr/bin/ditto",str(source),str(staged)],check=True)
    old_runtime=target/"Contents/Resources/ai_runtime"
    new_runtime=staged/"Contents/Resources/ai_runtime"
    if old_runtime.exists():
        if _is_link(old_runtime) or new_runtime.exists():
            raise ValueError("Unexpected AI runtime location.")
        _no_links(old_runtime)
        # Validate the model against the pinned distribution before migration.
        from hexflow.local_ai import MODEL_SHA256, MODEL_BYTES
        model=old_runtime/"model.gguf"
        if model.stat().st_size!=MODEL_BYTES:
            raise ValueError("Existing offline AI model is incomplete.")
        with model.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=MODEL_SHA256:
                raise ValueError("Existing offline AI model has incorrect SHA-256.")
        subprocess.run(["/usr/bin/ditto",str(old_runtime),str(new_runtime)],check=True)
        subprocess.run(["/usr/bin/codesign","--force","--deep","--sign","-",str(staged)],check=True)
    verify_mac(staged)
    replace(target,backup)
    try:
        replace(staged,target)
    except Exception:
        replace(backup,target)
        raise
    return backup


def stage_update(update, progress=lambda n,total:None):
    # Keep staging outside the installation, so Windows can swap the program.
    folder=Path(tempfile.mkdtemp(prefix="hexflow-update-"))
    try:
        archive=download_update(update,folder/"program.zip",progress)
        root=extract_update(archive,folder/"extracted",update.platform)
        archive.unlink()
        return root
    except Exception:
        shutil.rmtree(folder,ignore_errors=True)
        raise


def launch_program(root, system, *args):
    """Start a separate bundled executable without inheriting PyInstaller state."""
    env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    command=[str(executable(root,system)),*map(str,args)]
    if system=="windows":
        import ctypes
        setter=ctypes.windll.kernel32.SetDllDirectoryW
        setter.argtypes=[ctypes.c_wchar_p]
        setter.restype=ctypes.c_int
        internal=str(getattr(sys,"_MEIPASS",""))
        env["PATH"]=os.pathsep.join(p for p in env.get("PATH","").split(os.pathsep)
                                    if not internal or not (p and Path(p).resolve().is_relative_to(Path(internal).resolve())))
        if not setter(None):
            raise OSError("Unable to reset DLL search path for update.")
        try:
            return subprocess.Popen(command,cwd=str(root),env=env,
                                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        finally:
            setter(internal or None)
    return subprocess.Popen(command,cwd=str(root),env=env,start_new_session=True)


def wait_for_exit(pid):
    if pid<=0 or pid==os.getpid():
        raise ValueError("Invalid updating process.")
    import time
    if sys.platform=="win32":
        import ctypes
        from ctypes import wintypes
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        k.OpenProcess.restype=wintypes.HANDLE
        k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        k.WaitForSingleObject.restype=wintypes.DWORD
        k.CloseHandle.argtypes=[wintypes.HANDLE]
        h=k.OpenProcess(0x00100000,False,pid)
        if not h:
            # ERROR_INVALID_PARAMETER means the PID has already disappeared.
            if ctypes.get_last_error()==87:
                return
            raise OSError("Cannot wait for the old HexFlow process.")
        try:
            if k.WaitForSingleObject(h,30000)!=0:
                raise ValueError("Close the previous HexFlow before updating.")
        finally:
            k.CloseHandle(h)
    else:
        limit=time.monotonic()+30
        while time.monotonic()<limit:
            try: os.kill(pid,0)
            except ProcessLookupError: return
            time.sleep(.2)
        raise ValueError("Close the previous HexFlow before updating.")
