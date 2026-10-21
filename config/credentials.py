"""Environment credentials with a persistent Windows Credential Manager fallback."""
import ctypes
import logging
import os
import re
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
_PREFIX = "LiveTranslate/API/"


class APIKeyConfigurationError(ValueError):
    """Credential error whose message is safe to display or log."""


def validate_api_key_env(name):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name):
        raise APIKeyConfigurationError(
            "API 密钥环境变量名填写有误：请填写 DEEPSEEK_API_KEY 等变量名，密钥本身请填写到 API 密钥栏。")
    return name


def _windows_api():
    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [("Flags",wintypes.DWORD),("Type",wintypes.DWORD),
                    ("TargetName",wintypes.LPWSTR),("Comment",wintypes.LPWSTR),
                    ("LastWritten",wintypes.FILETIME),("CredentialBlobSize",wintypes.DWORD),
                    ("CredentialBlob",ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist",wintypes.DWORD),("AttributeCount",wintypes.DWORD),
                    ("Attributes",ctypes.c_void_p),("TargetAlias",wintypes.LPWSTR),
                    ("UserName",wintypes.LPWSTR)]

    api = ctypes.WinDLL("Advapi32.dll",use_last_error=True)
    api.CredReadW.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
                             ctypes.POINTER(ctypes.POINTER(Credential))]
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = [ctypes.POINTER(Credential),wintypes.DWORD]
    api.CredWriteW.restype = wintypes.BOOL
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    return api,Credential


def read_saved_api_key(env_name):
    validate_api_key_env(env_name)
    if os.name != "nt":
        return None
    api,credential_type = _windows_api()
    pointer = ctypes.POINTER(credential_type)()
    if not api.CredReadW(_PREFIX+env_name,1,0,ctypes.byref(pointer)):
        code = ctypes.get_last_error()
        if code != 1168:  # ERROR_NOT_FOUND is normal before the first save.
            log.warning("credential_read_failed code=%d",code)
        return None
    try:
        return ctypes.string_at(pointer.contents.CredentialBlob,
                                pointer.contents.CredentialBlobSize).decode("utf-8")
    finally:
        api.CredFree(pointer)


def save_api_key(env_name,key):
    validate_api_key_env(env_name)
    key = key.strip()
    if not key or key == "local" or len(key.encode("utf-8"))>2560:
        raise APIKeyConfigurationError("请输入有效的 API 密钥。")
    if os.name != "nt":
        raise APIKeyConfigurationError("此系统请通过环境变量配置 API 密钥。")
    api,credential_type = _windows_api()
    data = key.encode("utf-8")
    blob = (ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    credential = credential_type()
    credential.Type = 1  # CRED_TYPE_GENERIC
    credential.TargetName = _PREFIX+env_name
    credential.UserName = env_name
    credential.CredentialBlobSize = len(data)
    credential.CredentialBlob = blob
    credential.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE, restricted to this user.
    if not api.CredWriteW(ctypes.byref(credential),0):
        raise APIKeyConfigurationError("无法保存到 Windows 凭据管理器，请检查当前用户权限。")


def resolve_api_key(env_name):
    validate_api_key_env(env_name)
    value = os.environ.get(env_name,"").strip()
    if value and value != "local":
        return value
    return read_saved_api_key(env_name)


def is_local_api(url):
    return urlsplit(url).hostname in ("localhost","127.0.0.1","::1")


def missing_api_key_message(env_name=None):
    return ("未读取到 API 密钥：请在主页面“设置”的“API 密钥”栏填写并保存，"
            "或设置环境变量 "+(env_name or "对应变量")+" 后重启程序。")
