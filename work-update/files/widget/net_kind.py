"""지금 인터넷이 랜선인지 와이파이인지 알려 준다: "wired" / "wifi" / "none".

프로그램을 따로 띄우지 않고 윈도우에 바로 물어봐서 아주 빠르다. EVPN(AXGATE)·가상 컴퓨터·블루투스·휴대폰 USB 테더링은 랜선으로 세지 않는다.
둘 다 꽂혀 있으면 랜선으로 본다.   확인:  python widget/net_kind.py
"""
import ctypes
import re
import sys
from ctypes import wintypes as wt

NOT_LAN = re.compile(r"TAP|AXGATE|VPN|Virtual|Hyper-V|VMware|VirtualBox|Wintun|WireGuard|Bluetooth|NDIS|Apple Mobile", re.I)


class _Row(ctypes.Structure):
    pass


_Row._fields_ = [("Length", wt.ULONG), ("IfIndex", wt.DWORD), ("Next", ctypes.POINTER(_Row)), ("AdapterName", ctypes.c_char_p),
                 ("Unicast", ctypes.c_void_p), ("Anycast", ctypes.c_void_p), ("Multicast", ctypes.c_void_p), ("Dns", ctypes.c_void_p),
                 ("DnsSuffix", ctypes.c_wchar_p), ("Description", ctypes.c_wchar_p), ("FriendlyName", ctypes.c_wchar_p),
                 ("Mac", ctypes.c_ubyte * 8), ("MacLen", wt.ULONG), ("Flags", wt.ULONG), ("Mtu", wt.ULONG), ("IfType", wt.ULONG),
                 ("OperStatus", ctypes.c_int), ("Ipv6IfIndex", wt.DWORD), ("ZoneIndices", wt.ULONG * 16), ("Prefix", ctypes.c_void_p),
                 ("TxSpeed", ctypes.c_uint64), ("RxSpeed", ctypes.c_uint64), ("Wins", ctypes.c_void_p), ("Gateway", ctypes.c_void_p)]


def adapters():
    """[(종류 번호, 켜짐, 인터넷 길 있음, 이름)] — 6 = 랜선, 71 = 와이파이"""
    f = ctypes.WinDLL("iphlpapi").GetAdaptersAddresses
    f.argtypes = [wt.ULONG, wt.ULONG, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(wt.ULONG)]
    f.restype = wt.ULONG
    size = wt.ULONG(16384)
    for _ in range(4):
        buf = ctypes.create_string_buffer(size.value)
        rc = f(0, 0x0080 | 0x000E, None, buf, ctypes.byref(size))      # 게이트웨이 포함 · 안 쓰는 목록 빼기
        if rc != 111:                                                  # 111 = 칸이 모자람 → 알려 준 크기로 다시
            break
    if rc != 0:
        return []
    out, p = [], ctypes.cast(buf, ctypes.POINTER(_Row))
    while p:
        a = p.contents
        out.append((a.IfType, a.OperStatus == 1, bool(a.Gateway), a.Description or ""))
        p = a.Next
    return out


def net_kind(rows=None):
    try:
        rows = adapters() if rows is None else rows
    except Exception:
        return "none"
    live = [(t, d) for t, up, gate, d in rows if up and gate]
    if any(t == 6 and not NOT_LAN.search(d) for t, d in live):
        return "wired"
    return "wifi" if any(t == 71 for t, d in live) else "none"


if __name__ == "__main__":
    sys.stdout.write({"wired": "랜선", "wifi": "와이파이", "none": "모름"}[net_kind()] + "\n")
