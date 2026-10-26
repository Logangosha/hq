"""Windows Credential Manager (decisions › Connector: a login is a key in Credential Manager, never in git). Only a
connector's own program reads or writes these (hq/plaid.py); HQ's pages never do. Generic credentials, as Credential
Manager's "Add a generic credential" makes them: an address (target), a user name and a password (the secret)."""
import ctypes
from ctypes import wintypes

GENERIC, LOCAL_MACHINE = 1, 2  # CRED_TYPE_GENERIC; CRED_PERSIST_LOCAL_MACHINE (stays after sign-out, this PC only)


class CREDENTIAL(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


api = ctypes.WinDLL("advapi32", use_last_error=True)
api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
api.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
api.CredEnumerateW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                               ctypes.POINTER(ctypes.POINTER(ctypes.POINTER(CREDENTIAL)))]
api.CredFree.argtypes = [ctypes.c_void_p]
api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]


def secret_of(c: CREDENTIAL) -> str:
    """The GUI saves the password as UTF-16; a blob of plain bytes (another tool's) is read as UTF-8."""
    raw = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
    try:
        text = raw.decode("utf-16-le")
        return text if text.isprintable() else raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8")


def read(target: str) -> tuple[str, str] | None:
    """(user name, secret) for a generic credential, or None if there isn't one."""
    p = ctypes.POINTER(CREDENTIAL)()
    if not api.CredReadW(target, GENERIC, 0, ctypes.byref(p)):
        return None
    try:
        return p.contents.UserName or "", secret_of(p.contents)
    finally:
        api.CredFree(p)


def write(target: str, user: str, secret: str) -> None:
    blob = secret.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    c = CREDENTIAL(Type=GENERIC, TargetName=target, UserName=user, CredentialBlobSize=len(blob),
                   CredentialBlob=ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), Persist=LOCAL_MACHINE)
    if not api.CredWriteW(ctypes.byref(c), 0):
        raise OSError(ctypes.get_last_error(), f"Credential Manager wouldn't save {target}")



def delete(target: str) -> None:
    """Remove a generic credential (a bank no longer linked)."""
    if not api.CredDeleteW(target, GENERIC, 0):
        raise OSError(ctypes.get_last_error(), f"Credential Manager wouldn't remove {target}")

def every(prefix: str) -> list[tuple[str, str, str]]:
    """(target, user name, secret) for each generic credential whose address starts with prefix."""
    n, pp = wintypes.DWORD(), ctypes.POINTER(ctypes.POINTER(CREDENTIAL))()
    if not api.CredEnumerateW(prefix + "*", 0, ctypes.byref(n), ctypes.byref(pp)):
        return []
    try:
        return [(pp[i].contents.TargetName, pp[i].contents.UserName or "", secret_of(pp[i].contents))
                for i in range(n.value) if pp[i].contents.Type == GENERIC]
    finally:
        api.CredFree(pp)
