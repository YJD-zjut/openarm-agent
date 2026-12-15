"""Check the assigned physical PCI address, CUDA ordinal and EGL display."""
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


def pci(s):
    return tuple(int(x, 16) for x in s.replace(".", ":").split(":"))


def validate(card, index, mapping, count, physical, logical):
    require(card in ("0","1","2","3") and int(card) == index, "robosuite requires matching numeric selector")
    require(count == 1 and mapping.get(index) == 0 and list(mapping.values()).count(0) == 1,
            "selected EGL device must map uniquely to visible CUDA ordinal 0")
    require(pci(physical) == pci(logical), "physical allocation and CUDA PCI differ")


def check():
    card = os.environ["CUDA_VISIBLE_DEVICES"]
    index = int(os.environ["MUJOCO_EGL_DEVICE_ID"])
    require(card in ("0","1","2","3") and str(index) == card, "one matching numeric selector required")
    row = subprocess.check_output(["nvidia-smi","-i",card,"--query-gpu=index,uuid,pci.bus_id",
                                  "--format=csv,noheader"],text=True).strip()
    idx, uuid, bus = map(str.strip, row.split(","))
    require(idx == card and uuid.startswith("GPU-"), "allocation identity")
    cu = c.CDLL("libcuda.so.1")
    n, dev, addr = c.c_int(), c.c_int(), c.create_string_buffer(64)
    require(cu.cuInit(0)==0 and cu.cuDeviceGetCount(c.byref(n))==0 and n.value==1,
            "single CUDA device required")
    require(cu.cuDeviceGet(c.byref(dev),0)==0 and cu.cuDeviceGetPCIBusId(addr,64,dev)==0,"PCI unavailable")
    mapping = devices()
    print(row, "EGL -> CUDA", mapping, "CUDA0 PCI", addr.value, flush=True)
    validate(card,index,mapping,n.value,bus,addr.value.decode())


def check_display():
    lib = c.CDLL("libEGL.so.1")
    p = c.c_void_p
    lib.eglGetCurrentDisplay.restype = p
    lib.eglGetProcAddress.restype = p
    d = lib.eglGetCurrentDisplay()
    q = lib.eglGetProcAddress(b"eglQueryDisplayAttribEXT")
    a = lib.eglGetProcAddress(b"eglQueryDevicesEXT")
    require(d and q and a, "cannot identify active EGL display")
    value, buf, n = p(), (p*64)(), c.c_int()
    require(c.CFUNCTYPE(c.c_int,p,c.c_int,c.POINTER(p))(q)(d,0x322C,c.byref(value)), "EGL_DEVICE_EXT")
    i = int(os.environ["MUJOCO_EGL_DEVICE_ID"])
    require(c.CFUNCTYPE(c.c_int,c.c_int,c.POINTER(p),c.POINTER(c.c_int))(a)(64,buf,c.byref(n))
            and i < n.value and value.value == buf[i], "wrong actual EGL display")


if __name__ == "__main__":
    print(devices()) if sys.argv[1:] == ["list"] else check()
