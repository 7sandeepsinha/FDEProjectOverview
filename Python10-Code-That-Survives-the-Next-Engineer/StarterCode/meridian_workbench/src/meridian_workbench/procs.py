"""One CPU-heavy transform, on one process and on a pool of processes, with the same answers.

A process pool starts new Python interpreters, sends each one its work by pickling, and pickles
the answers back. That costs time before any useful work happens. Whether it pays depends on how
much work each item carries: measure before you choose.
"""

from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from meridian_workbench.cpu_work import note_signature


def signatures_sequential(texts: Sequence[str], rounds: int) -> list[str]:
    return [note_signature(text, rounds) for text in texts]


def signatures_parallel(
    texts: Sequence[str], rounds: int, *, workers: int, chunksize: int = 1
) -> list[str]:
    """The same list as signatures_sequential, in the same order, computed on `workers` processes.

    `chunksize` sends items in groups, so the cost of pickling is paid once per group.
    Call this from code that is guarded by `if __name__ == "__main__":` on macOS and Windows.
    """
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(partial(note_signature, rounds=rounds), texts, chunksize=chunksize))
