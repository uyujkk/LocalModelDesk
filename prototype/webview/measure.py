"""Sample the host and its dedicated WebView2 browser tree on Windows."""
import argparse
import json
from pathlib import Path
import subprocess
import time

import psutil


def sample(exe, output):
    start = time.perf_counter_ns()
    with subprocess.Popen([str(exe), "--measure", str(output)]) as host:
        while not output.exists() or not output.stat().st_size:
            if host.poll() is not None or time.perf_counter_ns() - start > 30000000000:
                raise RuntimeError("Lab could not start. Check the adjacent .error.txt file.")
            time.sleep(.01)
        ticks, freq, browser_pid = map(int, output.read_text().split())
        startup = (ticks * 1000000000 // freq - start) / 1e6
        if not 0 < startup < 30000:
            raise ValueError("Timing sources are not comparable")
        time.sleep(1.5)
        browser = psutil.Process(browser_pid)
        processes = [psutil.Process(host.pid), browser, *browser.children(recursive=True)]
        memory = [p.memory_info() for p in processes]
        if host.wait(timeout=15):
            raise RuntimeError("Preview failed")
    return dict(startup_ms=startup, host_private=memory[0].private,
                private=sum(m.private for m in memory), processes=len(memory))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("folder", type=Path, help="New test directory for samples and isolated WebView2 data")
    args = parser.parse_args()
    args.folder.mkdir()
    samples = []
    for n in range(6):
        result = sample(args.exe.resolve(), (args.folder / f"{n}.txt").resolve())
        print(n, result, flush=True)
        if n:
            samples.append(result)
    (args.folder / "results.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
