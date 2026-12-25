"""Open regular local files without following leaf symlinks."""
from __future__ import annotations

import errno
import os
from pathlib import Path
import stat


def check_regular(
    path: Path, *, allow_missing: bool = False, require_single_link: bool = False,
) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        if allow_missing:
            return
        raise
    reparse = getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if not stat.S_ISREG(info.st_mode) or reparse:
        raise ValueError("caminho deve indicar um arquivo regular, sem link simbólico")
    if require_single_link and info.st_nlink != 1:
        raise ValueError("arquivo com links físicos não pode ser usado para gravação")
    return info


def open_regular(
    path: Path, flags: int, mode: int = 0o600, *, require_single_link: bool = False,
) -> int:
    check_regular(path, allow_missing=bool(flags & os.O_CREAT), require_single_link=require_single_link)
    # O_NONBLOCK prevents waiting on a FIFO swapped into place after lstat.
    # O_NOFOLLOW prevents following a leaf symlink on platforms that supply it.
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags, mode)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise ValueError("caminho deve indicar um arquivo regular, sem link simbólico") from None
        raise
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("caminho deve indicar um arquivo regular, sem link simbólico")
        if require_single_link and info.st_nlink != 1:
            raise ValueError("arquivo com links físicos não pode ser usado para gravação")
        # Do not rely solely on a flag unavailable on some platforms. Check
        # that the name still refers to the opened regular file.
        try:
            current = check_regular(path, require_single_link=require_single_link)
        except FileNotFoundError:
            raise ValueError("arquivo alterado durante a abertura") from None
        if current is None or not os.path.samestat(info, current):
            raise ValueError("arquivo alterado durante a abertura")
        return fd
    except BaseException:
        os.close(fd)
        raise
