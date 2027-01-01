"""Versioned, locally stored JSON contracts; no network or external services."""
from __future__ import annotations

from collections.abc import Callable
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ._files import check_regular, open_regular
from ._locking import exclusive_catalog
from .records import ContractRecord, validate_registry

MAX_BYTES = 1_000_000
SCHEMA = 1


def default_path() -> Path:
    return Path(
        os.environ.get("GX_CONTRACTS_FILE", str(Path.home() / ".gx-contratos" / "contratos.json"))
    ).expanduser()


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous JSON objects instead of silently keeping the last value."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("chave JSON duplicada")
        result[key] = value
    return result


def _reject_nonfinite_number(value: str) -> None:
    """Reject non-standard JSON tokens NaN, Infinity and -Infinity."""
    raise ValueError(f"número JSON não finito: {value}")


def _read_identity(info: os.stat_result) -> tuple:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _same_path_version(path_info: os.stat_result, descriptor: os.stat_result, *, windows: bool) -> bool:
    if not windows:
        return _read_identity(path_info) == _read_identity(descriptor)

    # CPython 3.12 on Windows exposes creation time as path st_ctime, but
    # fstat may report metadata change time. Compare the common creation
    # timestamp (older Python exposed it as ctime in both observations).
    # The executable bits can also be inferred from the pathname extension.
    # Compare full metadata separately within each observation type.
    def common(info: os.stat_result) -> tuple:
        return (info.st_dev, info.st_ino, info.st_mode & ~0o111,
                info.st_nlink, info.st_size, info.st_mtime_ns,
                getattr(info, "st_birthtime_ns", info.st_ctime_ns))

    return common(path_info) == common(descriptor)


def _read_catalog_bytes(target: Path, *, require_single_link: bool = False) -> bytes:
    # An absent catalog can mean an empty registry, but disappearance after
    # the first inspection means the source changed, not an empty registry.
    initial = check_regular(target, require_single_link=require_single_link)
    changed = "catálogo alterado durante a leitura; confira os dados e tente novamente"
    try:
        with os.fdopen(open_regular(target, os.O_RDONLY, require_single_link=require_single_link), "rb") as stream:
            before = os.fstat(stream.fileno())
            if before.st_size > MAX_BYTES:
                raise ValueError("arquivo de contratos muito grande")
            if not _same_path_version(initial, before, windows=os.name == "nt"):
                raise ValueError(changed)
            raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("arquivo de contratos muito grande")
            after = os.fstat(stream.fileno())
            current = check_regular(target, require_single_link=require_single_link)
            if (len(raw) != before.st_size or _read_identity(before) != _read_identity(after)
                    or _read_identity(initial) != _read_identity(current)
                    or not _same_path_version(current, after, windows=os.name == "nt")):
                raise ValueError(changed)
    except FileNotFoundError:
        raise ValueError(changed) from None
    return raw


def _decode_contracts(raw: bytes) -> list[ContractRecord]:
    try:
        payload = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite_number,
        )
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
        raise ValueError("arquivo JSON inválido; use codificação UTF-8") from error
    if (
        not isinstance(payload, dict)
        or type(payload.get("version")) is not int
        or payload["version"] != SCHEMA
        or not isinstance(payload.get("contracts"), list)
    ):
        raise ValueError("estrutura de armazenamento inválida")
    if set(payload) != {"version", "contracts"}:
        raise ValueError("campos desconhecidos no catálogo; confira a versão do arquivo")
    return validate_registry([
        ContractRecord.from_dict(item) for item in payload["contracts"]
    ])


def _load_contracts(target: Path, *, require_single_link: bool = False) -> list[ContractRecord]:
    try:
        raw = _read_catalog_bytes(target, require_single_link=require_single_link)
    except FileNotFoundError:
        return []
    return _decode_contracts(raw)


def load_contracts(path: Path | None = None) -> list[ContractRecord]:
    return _load_contracts(path if path is not None else default_path())


def _check_catalog_destination(target: Path) -> None:
    # Before resolving a parent or creating new directories, inspect the
    # original prefixes that would otherwise disappear behind "..".
    # A missing directory or regular file is not a traversable directory.
    parent = target.parent
    parts = parent.parts[1:] if parent.anchor else parent.parts
    if ".." in parts:
        prefix = Path(parent.anchor) if parent.anchor else Path(".")
        last_parent = max(index for index, part in enumerate(parts) if part == "..")
        for part in parts[:last_parent + 1]:
            prefix /= part
            if not prefix.is_dir():
                raise ValueError("componente intermediário deve ser um diretório existente")

    # These names belong exclusively to the local writer-lock protocol. A
    # replacement or backup at this destination could invalidate the lock.
    name = target.name.rstrip(" .") if os.name == "nt" else target.name
    if name.startswith(".") and name.lower().endswith(".lock"):
        raise ValueError("nome reservado ao arquivo de trava; use outro destino")


def validate_catalog_file(path: Path | None = None) -> int:
    """Validate an existing catalog without writing, returning its record count."""
    source = path if path is not None else default_path()
    return len(_decode_contracts(_read_catalog_bytes(source)))


def backup_contracts(destination: Path, path: Path | None = None) -> int:
    """Publish an exact, validated copy without replacing an existing file."""
    _check_catalog_destination(destination)
    source = path if path is not None else default_path()
    raw = _read_catalog_bytes(source)
    catalog = _decode_contracts(raw)
    _write_atomic(destination, raw, replace=False)
    return len(catalog)


def save_contracts(records: list[ContractRecord], path: Path | None = None) -> int:
    target = path if path is not None else default_path()
    return _save_contracts(records, target)


def encode_catalog(records: list[ContractRecord]) -> bytes:
    """Validate and serialize the canonical representation without writing."""
    catalog = validate_registry(records)
    document = {
        "version": SCHEMA,
        "contracts": [item.to_dict() for item in catalog],
    }
    encoded = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("catálogo excede 1 MB")
    return encoded


def _save_contracts(
    records: list[ContractRecord], target: Path, *,
    before_replace: Callable[[], None] | None = None,
) -> int:
    encoded = encode_catalog(records)
    _check_catalog_destination(target)
    check_regular(target, allow_missing=True, require_single_link=True)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    _write_atomic(target, encoded, replace=True, before_replace=before_replace)
    return len(records)


def _write_atomic(
    target: Path, encoded: bytes, *, replace: bool,
    before_replace: Callable[[], None] | None = None,
) -> None:
    temporary: str | None = None
    try:
        with NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix=".contratos-", suffix=".tmp",
            delete=False,
        ) as output:
            temporary = output.name
            os.chmod(temporary, 0o600)
            output.write(encoded)
            output.flush()
            os.fsync(output.fileno())
        if replace:
            check_regular(target, allow_missing=True, require_single_link=True)
            if before_replace is not None:
                before_replace()
            os.replace(temporary, target)
        else:
            # The temporary file is on the same filesystem and fully written.
            # Linking publishes it without overwriting any existing name.
            try:
                os.link(temporary, target)
            except FileExistsError as error:
                raise ValueError("destino do backup já existe") from error
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


def update_contracts(
    transform: Callable[[list[ContractRecord]], list[ContractRecord]],
    path: Path | None = None,
) -> list[ContractRecord]:
    """Read, modify and replace a catalog under one local writer lock."""
    requested = path if path is not None else default_path()
    _check_catalog_destination(requested)
    target = requested.parent.resolve() / requested.name
    _check_catalog_destination(target)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    check_regular(target, allow_missing=True, require_single_link=True)
    with exclusive_catalog(target):
        original = _snapshot(target)
        updated = transform(_decode_contracts(original) if original is not None else [])

        def verify_snapshot() -> None:
            if _snapshot(target) != original:
                raise ValueError("catálogo alterado durante a gravação; confira os dados e tente novamente")

        _save_contracts(updated, target, before_replace=verify_snapshot)
        return updated


def _snapshot(target: Path) -> bytes | None:
    # Compare exact, bounded bytes, distinguishing an absent file from an empty
    # valid catalog. This detects external edits already visible before replace;
    # it cannot make the check-and-replace atomic against noncooperating writers.
    try:
        return _read_catalog_bytes(target, require_single_link=True)
    except FileNotFoundError:
        return None
