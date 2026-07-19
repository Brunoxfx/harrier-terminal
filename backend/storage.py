import errno
import json
import os
import shutil
from pathlib import Path
from typing import Iterable


MIN_FREE_BYTES = 64 * 1024 * 1024
RESERVE_BYTES = 256 * 1024 * 1024


class StorageFullError(RuntimeError):
    pass


def normalize_storage_roots(paths: Iterable[str] | None) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in paths or []:
        value = str(raw or "").strip().strip('"')
        if not value:
            continue
        path = Path(os.path.expandvars(value)).expanduser()
        key = os.path.normcase(os.path.abspath(str(path)))
        if key in seen:
            continue
        seen.add(key)
        result.append(str(path))
    return result


def parse_storage_roots(raw_value, fallback: str | None = None) -> list[str]:
    values = []
    if isinstance(raw_value, list):
        values = raw_value
    elif isinstance(raw_value, str) and raw_value.strip():
        text = raw_value.strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                values = parsed
            else:
                values = [text]
        except json.JSONDecodeError:
            values = []
            for line in text.replace(";", "\n").splitlines():
                item = line.strip()
                if item:
                    values.append(item)

    roots = normalize_storage_roots(values)
    if not roots and fallback:
        roots = normalize_storage_roots([fallback])
    return roots


def storage_roots_to_json(paths: Iterable[str] | None) -> str:
    return json.dumps(normalize_storage_roots(paths))


def media_expected_size(message) -> int:
    media = getattr(message, "media", None)
    document = getattr(media, "document", None)
    if document and getattr(document, "size", None):
        return int(document.size)

    message_file = getattr(message, "file", None)
    if message_file and getattr(message_file, "size", None):
        return int(message_file.size)

    photo = getattr(media, "photo", None)
    sizes = getattr(photo, "sizes", None) if photo else None
    candidates = []
    for item in sizes or []:
        size = getattr(item, "size", None)
        if size:
            candidates.append(int(size))
    return max(candidates) if candidates else 0


def is_no_space_error(exc: BaseException) -> bool:
    current: BaseException | None = exc
    while current:
        if isinstance(current, OSError):
            if getattr(current, "winerror", None) == 112:
                return True
            if current.errno in {
                errno.ENOSPC,
                getattr(errno, "EDQUOT", 122),
            }:
                return True
            message = str(current).lower()
            if "no space left" in message or "not enough space" in message:
                return True
            if "there is not enough space" in message:
                return True
        current = current.__cause__ or current.__context__
    return False


class StorageSelector:
    def __init__(self, roots: Iterable[str], channel_dir_name: str):
        self.roots = [Path(root) for root in normalize_storage_roots(roots)]
        self.channel_dir_name = channel_dir_name
        self.exhausted_roots: set[str] = set()

    def describe_roots(self) -> str:
        return ", ".join(str(root) for root in self.roots)

    def get_download_dir(self, topic_title: str | None, expected_size: int = 0) -> Path:
        if not self.roots:
            raise StorageFullError("No storage locations configured")

        errors = []
        required_free = max(int(expected_size or 0) + RESERVE_BYTES, MIN_FREE_BYTES)
        for root in self.roots:
            root_key = os.path.normcase(os.path.abspath(str(root)))
            if root_key in self.exhausted_roots:
                continue
            try:
                download_dir = root / self.channel_dir_name
                if topic_title:
                    download_dir = download_dir / topic_title
                download_dir.mkdir(parents=True, exist_ok=True)
                free = shutil.disk_usage(download_dir).free
                if free >= required_free:
                    return download_dir
                self.exhausted_roots.add(root_key)
                errors.append(
                    f"{root} has {format_bytes(free)} free, needs {format_bytes(required_free)}"
                )
            except OSError as exc:
                if is_no_space_error(exc):
                    self.exhausted_roots.add(root_key)
                errors.append(f"{root}: {exc}")

        detail = "; ".join(errors) if errors else "all configured locations are exhausted"
        raise StorageFullError(f"No storage location has enough free space ({detail})")

    def mark_full(self, download_dir: Path):
        root = self._matching_root(download_dir)
        if root:
            self.exhausted_roots.add(os.path.normcase(os.path.abspath(str(root))))

    def _matching_root(self, path: Path) -> Path | None:
        try:
            resolved_path = path.resolve()
        except OSError:
            resolved_path = path.absolute()

        for root in self.roots:
            try:
                resolved_root = root.resolve()
            except OSError:
                resolved_root = root.absolute()
            try:
                resolved_path.relative_to(resolved_root)
                return root
            except ValueError:
                continue
        return None


def format_bytes(value: int) -> str:
    amount = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(amount)} {unit}"
            return f"{amount:.1f} {unit}"
        amount /= 1024
