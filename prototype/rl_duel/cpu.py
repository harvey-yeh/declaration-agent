"""Training CPU budget: half the machine on weekday evenings (18:00 to 02:00 next day), otherwise all of it."""
from datetime import datetime,timedelta
import os

LIMITED_SHARE=.5


def share(now=None):
    now=now or datetime.now()
    evening=now.weekday()<5 and now.hour>=18
    # Friday evening runs into Saturday 02:00; Sunday evening is not a weekday evening.
    after_midnight=now.hour<2 and (now-timedelta(days=1)).weekday()<5
    return LIMITED_SHARE if evening or after_midnight else 1.


WORKER_GB=1.5  # commit charge of one spawned worker (CUDA torch build loaded, CPU inference)
RESERVE_GB=8.  # left for trainers, the GPU driver and the desktop


def commit_free_gb():
    """Windows commit headroom (RAM + page file not yet promised); None elsewhere."""
    if os.name!='nt':return None
    import ctypes
    class Status(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in
                  ('total_phys','avail_phys','total_page','avail_page','total_virtual','avail_virtual','avail_extended')]
    status=Status();status.length=ctypes.sizeof(Status)
    return status.avail_page/2**30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None


def affordable_workers():
    """How many more workers fit before the machine runs out of commit (2026-11-05: 20 workers + trainers exhausted 78 GB)."""
    free=commit_free_gb()
    return 10**6 if free is None else max(0,int((free-RESERVE_GB)//WORKER_GB))


def raise_priority():
    """Process-pool initializer for formal-evaluation workers (2026-11-07): above-normal priority, so the old Hell's
    time-limited 4-second search keeps its full CPU when training threads fill the machine. No-op off Windows."""
    if os.name!='nt':return
    import ctypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.SetPriorityClass.restype=ctypes.c_int
    kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x8000)  # ABOVE_NORMAL_PRIORITY_CLASS


def workers(running=1,now=None,cores=None):
    """Worker processes for one run when `running` training runs share the budget."""
    cores=cores or os.cpu_count() or 1
    return max(1,int(cores*share(now)/max(1,running)))
