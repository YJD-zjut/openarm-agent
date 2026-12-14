"""Require an explicit single GPU and verify EGL's CUDA ordinal before rendering."""
import ctypes as c
import os
import subprocess
import sys


def require(test, msg):
    if not test:
        raise RuntimeError(msg)


def devices():
    egl = c.CDLL("libEGL.so.1")
    get = egl.eglGetProcAddress
    get.argtypes = [c.c_char_p]
    get.restype = c.c_void_p
    ptr = c.c_void_p
    integer = c.c_int
    require(get(b"eglQueryDevicesEXT") and get(b"eglQueryDeviceAttribEXT"), "EGL extensions missing")
    query = c.CFUNCTYPE(integer, integer, c.POINTER(ptr), c.POINTER(integer))(get(b"eglQueryDevicesEXT"))
    attr = c.CFUNCTYPE(integer, ptr, integer, c.POINTER(c.c_ssize_t))(get(b"eglQueryDeviceAttribEXT"))
    buf, n = (ptr * 64)(), integer()
    require(query(64, buf, c.byref(n)), "EGL device enumeration failed")
    result = {}
    for i in range(n.value):
        value = c.c_ssize_t()
        if attr(buf[i], 0x323A, c.byref(value)):  # EGL_CUDA_DEVICE_NV
            result[i] = value.value
    return result


def check():
    card = os.environ["CUDA_VISIBLE_DEVICES"]
    require(card.isdigit(), "one numeric scheduler GPU required")
    index = int(os.environ["MUJOCO_EGL_DEVICE_ID"])
    mapping = devices()
    print("EGL -> CUDA", mapping, "selected", index, flush=True)
    require(index >= 0 and card == str(index), "require canonical GPU index")
    require(index == int(card) and mapping.get(index) == index,
            "ambiguous physical or remapped device, stop for manual review")
    print(subprocess.check_output(["nvidia-smi", "-i", card, "--query-gpu=index,uuid,name,pci.bus_id",
                                  "--format=csv"], text=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["list"]:
        print(devices())
    else:
        check()
