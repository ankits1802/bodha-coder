from __future__ import annotations

import ctypes
import gc
import platform
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = Path("/proc/self/status")
MEGABYTE = 1024 * 1024
KILOBYTE = 1024


class _MemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def resident_and_peak() -> tuple[int, int]:
    gc.collect()
    if STATUS.is_file():
        fields = dict(line.split(":", 1) for line in STATUS.read_text().splitlines() if ":" in line)
        return int(fields["VmRSS"].split()[0]) * KILOBYTE, int(fields["VmHWM"].split()[0]) * KILOBYTE
    counters = _MemoryCounters()
    counters.cb = ctypes.sizeof(_MemoryCounters)
    process = ctypes.windll.kernel32.GetCurrentProcess
    process.restype = ctypes.c_void_p
    memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
    memory_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MemoryCounters), ctypes.c_uint32]
    if not memory_info(process(), ctypes.byref(counters), counters.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return counters.WorkingSetSize, counters.PeakWorkingSetSize


def megabytes(value: int) -> str:
    return f"{value / MEGABYTE:7.1f} MB"


def loading_steps() -> list[tuple[str, Callable[[], object]]]:
    from app.codes import fees, hcc, icd, icd_conventions, ncci

    conventions = icd_conventions.conventions_for
    steps: list[tuple[str, Callable[[], object]]] = []
    steps += [(f"ICD-10-CM {release}", lambda r=release: icd.load_release(r)) for release in icd.RELEASES]
    steps += [(f"conventions {release}", lambda r=release: conventions(r)) for release in icd.RELEASES]
    steps += [(f"fee schedule {year}", lambda y=year: fees.load_fee_schedule(y)) for year in fees.CALENDAR_YEARS]
    steps += [("NCCI tables", ncci.ncci_tables)]
    steps += [(f"HCC model {year}", lambda y=year: hcc.load_hcc_model(y)) for year in hcc.PAYMENT_YEARS]
    return steps


def main() -> int:
    sys.path.insert(0, str(ROOT / "backend"))
    steps = loading_steps()
    import app

    write = sys.stdout.write
    write(f"{platform.system()} {platform.release()}, Python {platform.python_version()}, app from {app.__file__}\n")
    start, _ = resident_and_peak()
    write(f"{'before loading':<24}{megabytes(start)}\n")
    kept, previous = [], start
    for name, load in steps:
        kept.append(load())
        current, _ = resident_and_peak()
        write(f"{name:<24}{megabytes(current)}  +{megabytes(current - previous).strip()}\n")
        previous = current
    end, peak = resident_and_peak()
    total, highest = megabytes(end - start).strip(), megabytes(peak).strip()
    write(f"{'after loading':<24}{megabytes(end)}  +{total} in all, peak {highest}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
