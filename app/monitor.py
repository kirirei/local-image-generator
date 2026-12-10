"""GPU, VRAM, CPU and RAM usage, for this app's own processes and for the whole PC.

Per-process GPU figures come from the Windows performance counters that Task Manager
uses; whole-GPU figures come from NVIDIA's NVML library. A value is None if unavailable.
"""
import ctypes
import os
from ctypes import byref, c_double, c_ulong, c_ulonglong, c_void_p, c_wchar_p

import psutil

PDH_FMT_DOUBLE = 0x200
PDH_MORE_DATA = 0x800007D2


class _CounterItem(ctypes.Structure):
    _fields_ = [("name", c_wchar_p), ("status", c_ulong), ("value", c_double)]


class _Utilization(ctypes.Structure):
    _fields_ = [("gpu", c_ulong), ("memory", c_ulong)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", c_ulonglong), ("free", c_ulonglong), ("used", c_ulonglong)]


class _Counters:
    """Windows 'GPU Engine' and 'GPU Process Memory' performance counters."""

    def __init__(self):
        self.pdh = ctypes.WinDLL("pdh")
        self.pdh.PdhOpenQueryW.argtypes = [c_wchar_p, c_void_p, c_void_p]
        self.pdh.PdhAddEnglishCounterW.argtypes = [c_void_p, c_wchar_p, c_void_p, c_void_p]
        self.pdh.PdhCollectQueryData.argtypes = [c_void_p]
        self.pdh.PdhGetFormattedCounterArrayW.argtypes = [
            c_void_p, c_ulong, c_void_p, c_void_p, c_void_p]
        self.query = c_void_p()
        if self.pdh.PdhOpenQueryW(None, None, byref(self.query)):
            raise OSError("Performance counters are unavailable")
        self.load = self._add(r"\GPU Engine(*)\Utilization Percentage")
        self.memory = self._add(r"\GPU Process Memory(*)\Dedicated Usage")
        self.pdh.PdhCollectQueryData(self.query)

    def _add(self, path):
        counter = c_void_p()
        if self.pdh.PdhAddEnglishCounterW(self.query, path, None, byref(counter)):
            raise OSError("Missing performance counter " + path)
        return counter

    def _read(self, counter):
        size, count = c_ulong(0), c_ulong(0)
        status = self.pdh.PdhGetFormattedCounterArrayW(
            counter, PDH_FMT_DOUBLE, byref(size), byref(count), None)
        if status & 0xFFFFFFFF != PDH_MORE_DATA:
            return []
        buffer = ctypes.create_string_buffer(size.value)
        if self.pdh.PdhGetFormattedCounterArrayW(
                counter, PDH_FMT_DOUBLE, byref(size), byref(count), buffer):
            return []
        items = ctypes.cast(buffer, ctypes.POINTER(_CounterItem))
        return [(items[i].name, items[i].value)
                for i in range(count.value) if items[i].status in (0, 1)]

    def sample(self, pids):
        """Return (GPU load %, dedicated VRAM bytes) used by the given processes."""
        self.pdh.PdhCollectQueryData(self.query)
        prefixes = tuple(f"pid_{pid}_" for pid in pids)
        engines = {}
        for name, value in self._read(self.load):
            if name.startswith(prefixes):
                kind = name.rpartition("engtype_")[2]
                engines[kind] = engines.get(kind, 0.0) + value
        vram = sum(value for name, value in self._read(self.memory) if name.startswith(prefixes))
        # Like Task Manager: the busiest engine type is the load figure.
        return min(max(engines.values(), default=0.0), 100.0), vram


class _Nvml:
    """Whole-GPU load and memory from the NVIDIA driver."""

    def __init__(self):
        self.library = ctypes.WinDLL("nvml")
        if self.library.nvmlInit_v2():
            raise OSError("NVML did not start")
        self.device = c_void_p()
        if self.library.nvmlDeviceGetHandleByIndex_v2(0, byref(self.device)):
            raise OSError("No NVIDIA GPU")

    def sample(self):
        use, memory = _Utilization(), _Memory()
        self.library.nvmlDeviceGetUtilizationRates(self.device, byref(use))
        self.library.nvmlDeviceGetMemoryInfo(self.device, byref(memory))
        return use.gpu, memory.used, memory.total


def _optional(factory):
    try:
        return factory()
    except (OSError, AttributeError):
        return None


class Monitor:
    def __init__(self):
        self.counters = _optional(_Counters)
        self.nvml = _optional(_Nvml)
        self.processes = {}
        self.cores = psutil.cpu_count() or 1
        psutil.cpu_percent()  # the first call only sets the starting point

    def sample(self, engine_pid=None):
        """Usage right now. "app" covers this window plus the engine while it runs."""
        pids = [os.getpid()] + ([engine_pid] if engine_pid else [])
        cpu, ram, processes = 0.0, 0, {}
        for pid in pids:
            try:
                process = self.processes.get(pid) or psutil.Process(pid)
                cpu += process.cpu_percent() / self.cores
                ram += process.memory_info().rss
                processes[pid] = process
            except psutil.Error:
                pass
        self.processes = processes

        memory = psutil.virtual_memory()
        result = {
            "app_cpu": cpu, "pc_cpu": psutil.cpu_percent(),
            "app_ram": ram, "pc_ram": memory.total - memory.available, "ram_total": memory.total,
            "app_gpu": None, "pc_gpu": None,
            "app_vram": None, "pc_vram": None, "vram_total": None,
        }
        if self.counters:
            result["app_gpu"], result["app_vram"] = self.counters.sample(pids)
        if self.nvml:
            result["pc_gpu"], result["pc_vram"], result["vram_total"] = self.nvml.sample()
        return result
