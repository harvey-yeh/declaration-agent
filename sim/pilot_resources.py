"""Resource circuit breaker for the isolated pilot only; never controls the main trainer."""
from datetime import datetime,timezone,timedelta
import json
import os
from pathlib import Path
import threading
import time

MIN_RAM_GIB=8.
CHECK_SECONDS=10.
GPU_FRACTION=.35


def stamp():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')


def available_ram_bytes():
    if os.name=='nt':
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in
                ('total_physical','available_physical','total_page','available_page','total_virtual','available_virtual','extended')]
        memory=MemoryStatus();memory.length=ctypes.sizeof(memory)
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GlobalMemoryStatusEx.argtypes=[ctypes.POINTER(MemoryStatus)]
        kernel.GlobalMemoryStatusEx.restype=ctypes.c_int
        if not kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):raise ctypes.WinError(ctypes.get_last_error())
        return memory.available_physical
    import psutil
    return psutil.virtual_memory().available


class ResourceGuard:
    def __init__(self,folder,cuda=None,measure=None,interval=CHECK_SECONDS):
        self.folder=Path(folder);self.cuda=cuda;self.measure=measure or available_ram_bytes
        self.interval=interval;self.arm=None;self.phase='idle';self.lock=threading.Lock();self.exit=threading.Event();self.pause=threading.Event();self.thread=None

    def set_arm(self,arm,phase):
        with self.lock:self.arm=arm;self.phase=phase
        return self.sample()

    def sample(self):
        with self.lock:
            available=self.measure()
            row=dict(time=stamp(),available_ram_gib=round(available/2**30,3),min_ram_gib=MIN_RAM_GIB,
                interval_seconds=self.interval,gpu_allocator_fraction=GPU_FRACTION,resident_arm=self.arm,phase=self.phase,
                serial_arms=True,cuda_allocated_mib=0.,cuda_reserved_mib=0.)
            if self.cuda is not None and self.cuda.is_initialized():
                row.update(cuda_allocated_mib=round(self.cuda.memory_allocated()/2**20,2),
                           cuda_reserved_mib=round(self.cuda.memory_reserved()/2**20,2))
            self._write('resources.json',row)
            with (self.folder/'resource-history.jsonl').open('a',encoding='utf-8') as out:out.write(json.dumps(row)+'\n')
            if available<MIN_RAM_GIB*2**30:
                self.pause.set()
                self._request(dict(row,reason='low_ram'))
            return row

    def request(self,reason,error=None):
        self.pause.set()
        with self.lock:self._request(dict(time=stamp(),reason=reason,error=error,main_training_affected=False))

    def _request(self,data):
        if not (self.folder/'resource-pause.json').exists():self._write('resource-pause.json',data)

    def _write(self,name,data):
        path=self.folder/name;temporary=path.with_suffix(path.suffix+'.resource.tmp')
        temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)

    def start(self):
        self.sample()
        def loop():
            while not self.exit.wait(self.interval):
                try:self.sample()
                except Exception as error:
                    self.pause.set()
                    try:self.request('monitor_error',repr(error))
                    finally:return  # fail closed, no unmonitored pilot
        self.thread=threading.Thread(target=loop,name='pilot-resource-guard',daemon=True);self.thread.start()
        return self

    def stop(self):
        self.exit.set()
        if self.thread:self.thread.join(timeout=5)
