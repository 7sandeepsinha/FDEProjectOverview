import time                                   # has perf_counter, a clock for short spans
import tracemalloc                            # tracks memory that Python allocates

def time_it(work):                            # work = a function with no arguments
    start = time.perf_counter()               # note the start time (don't use time.time(): it can jump)
    result = work()                           # run the job once
    return result, time.perf_counter() - start  # give back the result and the seconds it took

    """Run `work` once and return its result and the peak Python memory it used, in MB.

    tracemalloc sees only memory that Python allocates. It slows the run a lot, so never read
    the seconds of a run that was measured this way.
    """
def peak_memory_mb(work):                     # same idea, but for memory
    tracemalloc.start()                       # start recording every allocation (this slows the code)
    try:                                      # make sure we always stop tracing
        result = work()                       # run the job once
        _, peak = tracemalloc.get_traced_memory()  # returns (current, peak); we keep only the peak
    finally:                                  # runs even if work() crashes
        tracemalloc.stop()                    # stop recording
    return result, peak / 1_000_000           # bytes -> MB