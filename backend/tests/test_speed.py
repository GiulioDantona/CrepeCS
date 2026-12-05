"""Speed budget (design §8): evaluating all 8 vaccines with probing takes < 50 ms of server time.
Median of several runs, worst case with every follow-up question still open."""
import statistics
import time

from navigator.booklet.demo import DEMO_IDS

from .conftest import run_demo


def test_evaluate_under_50_ms(kb):
    for cid in DEMO_IDS:
        run_demo(kb, cid)                                     # warm caches
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            run_demo(kb, cid)
            times.append((time.perf_counter() - t0) * 1000)
        assert statistics.median(times) < 50, (cid, times)
