"""Advisory lock for cooperating writers on a local filesystem."""
from __future__ import annotations

from contextlib import contextmanager
import errno
import os
from pathlib import Path
from time import monotonic, sleep

from ._files import check_regular, open_regular

_WAIT_SECONDS = 3.0


def _try_lock(fd: int) -> bool:
    if os.name == "nt":
        import msvcrt

        # A lock may cover a byte beyond EOF. The sidecar stays empty.
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            return False
    else:
        import fcntl

        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def _check_lock_file(fd: int, path: Path) -> None:
    info = os.fstat(fd)
    if info.st_nlink != 1:
        raise ValueError("arquivo de trava com links físicos")
    if info.st_size != 0:
        raise ValueError("arquivo de trava deve estar vazio")
    current = check_regular(path, require_single_link=True)
    if current is None or not os.path.samestat(info, current):
        raise ValueError("arquivo de trava alterado durante a abertura")


@contextmanager
def exclusive_catalog(path: Path):
    lock_path = path.with_name(f".{path.name}.lock")
    # Do not unlink the sidecar: a waiter may hold the original inode open.
    fd = open_regular(lock_path, os.O_RDWR | os.O_CREAT, 0o600, require_single_link=True)
    try:
        _check_lock_file(fd, lock_path)
        deadline = monotonic() + _WAIT_SECONDS
        while not _try_lock(fd):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise ValueError("catálogo em uso por outra gravação; tente novamente")
            sleep(min(0.025, remaining))
        try:
            _check_lock_file(fd, lock_path)
            yield
        finally:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    finally:
        # Closing releases flock on POSIX; process exit also closes its handles.
        os.close(fd)
