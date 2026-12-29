"""Windows DPAPI storage for the VK community key. No plaintext file."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import getpass
import os
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
TOKEN_FILE=ROOT/"private"/"vk_token.dpapi"
ENTROPY=b"MGTU-RAG-VK-community-v1"
FLAGS=1  # CRYPTPROTECT_UI_FORBIDDEN, current Windows user, not LOCAL_MACHINE.

class BLOB(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]

def make_blob(data):
    buf=ctypes.create_string_buffer(data)
    return BLOB(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte))),buf

def transform(data,decrypt=False):
    if os.name!="nt":raise RuntimeError("DPAPI requires Windows")
    src,srcbuf=make_blob(data);salt,saltbuf=make_blob(ENTROPY);out=BLOB()
    crypt=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if decrypt:
        f=crypt.CryptUnprotectData
        f.argtypes=[ctypes.POINTER(BLOB),ctypes.c_void_p,ctypes.POINTER(BLOB),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(BLOB)]
        arg=None
    else:
        f=crypt.CryptProtectData
        f.argtypes=[ctypes.POINTER(BLOB),wintypes.LPCWSTR,ctypes.POINTER(BLOB),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(BLOB)]
        arg="MGTU community bot"
    f.restype=wintypes.BOOL
    try:
        if not f(ctypes.byref(src),arg,ctypes.byref(salt),None,None,FLAGS,ctypes.byref(out)):
            raise OSError("Windows DPAPI failed: "+str(ctypes.get_last_error()))
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        if out.pbData:
            if decrypt:ctypes.memset(out.pbData,0,out.cbData)
            kernel.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))
        ctypes.memset(srcbuf,0,ctypes.sizeof(srcbuf))

def validate(token):
    token=token.strip()
    if not re.fullmatch(r"vk1\.a\.[A-Za-z0-9._-]{70,600}",token):
        raise ValueError("Invalid VK community token format")
    return token

def configure():
    token=validate(getpass.getpass("VK community token (hidden input): "))
    data=transform(token.encode("ascii"))
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    tmp=TOKEN_FILE.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp,TOKEN_FILE)
    print("VK token stored with Windows DPAPI; no plaintext file.",flush=True)

def load():
    # Pop inherited token before the RAG code may use a child process.
    env_token=os.environ.pop("VK_TOKEN",None)
    if env_token:return validate(env_token)
    if TOKEN_FILE.is_file():
        return validate(transform(TOKEN_FILE.read_bytes(),decrypt=True).decode("ascii"))
    return validate(getpass.getpass("VK community token (hidden input): "))

def selftest():
    fixture=b"synthetic-dpapi-check"
    enc=transform(fixture)
    assert enc!=fixture and transform(enc,True)==fixture
    print("VK_DPAPI_SELFTEST_OK",flush=True)
