"""Small safe file write for the companion: hidden temp with O_EXCL/O_NOFOLLOW, fsync, rename, fsync folder."""
import os, secrets

def write(path, data, mode=0o600):
    """Replaces path with data, never following a symlink at the temp name, and syncs the folder."""
    path = os.fspath(path)
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    if isinstance(data, str): data = data.encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    for _ in range(100):
        tmp = os.path.join(folder, "." + os.path.basename(path) + "." + secrets.token_hex(8) + ".tmp")
        try: fd = os.open(tmp, flags, mode); break
        except FileExistsError: continue
    else: raise OSError("no free temp name")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        tmp = None
        dfd = os.open(folder, os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        if tmp:
            try: os.unlink(tmp)
            except OSError: pass
