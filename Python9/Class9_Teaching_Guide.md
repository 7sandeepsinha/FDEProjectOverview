# Class 9 Teaching Guide: Make It Fast (Concurrency and Async)

**FDE Module 2 · Class 9 · 120 minutes · Workbench version 0.7.0 → 0.8.0**
**Starter:** `Python9/StarterCode/meridian_workbench` · **Final:** `Python9/FinalCode/meridian_workbench`
**Runnable scripts for this guide:** `Python9/TeachingScripts/` (`basics/` = tiny warm-ups, `scratch/` = the in-class demos)

This guide is the code-and-commands companion to `Class 9 (Script).docx.pdf`. For every section it gives you:

| Marker | Meaning |
|---|---|
| 🧠 **Idea** | The concept in two or three lines you can say out loud |
| 🧪 **Warm-up** | A *tiny* script (is a number even?) that shows only the new Python idea. Teach this first, then move to the Workbench |
| 🛠 **Workbench code** | The real code from the class, with `# NOTE:` teaching comments added (comments only; the code is identical to `FinalCode`, and the tests were re-run on it) |
| ▶ **Run** | The exact command |
| 👀 **What we see** | The expected output. Seconds depend on the machine; read the *ratios* |
| ❓ **Ask** | A "pause and predict" question and the quiz for that section |

> **The rule of the class:** *Name the wait, then measure, then change.* If nothing waits, do not add threads.
>
> **Everything that "waits" in this class is SIMULATED** (`simulated.py` sleeps on a clock; a real model call takes about a second, ours takes 0.04 s). Say this in Section 1 and again in Section 9.

---

## Contents

0. [Before class: setup and commands](#0-before-class-setup-and-commands)
1. [The starter pack (three files)](#1-the-starter-pack-three-files)
2. [Section 1: What is it waiting for? (min 0 to 6)](#section-1-what-is-it-waiting-for-min-0-to-6)
3. [Section 2: Two kinds of slow, and the GIL (min 6 to 20)](#section-2-two-kinds-of-slow-and-the-gil-min-6-to-20)
4. [Section 3: Threads for source pulls (min 20 to 36)](#section-3-threads-for-source-pulls-min-20-to-36)
5. [Section 4: A process pool for computing (min 36 to 48)](#section-4-a-process-pool-for-computing-min-36-to-48)
6. [Section 5: Asyncio, one thread, many waits (min 48 to 62)](#section-5-asyncio-one-thread-many-waits-min-48-to-62)
7. [Section 6: Keep the mapping, keep the partial result (min 62 to 74)](#section-6-keep-the-mapping-keep-the-partial-result-min-62-to-74)
8. [Section 7: Model calls together, plan first then run (min 74 to 90)](#section-7-model-calls-together-plan-first-then-run-min-74-to-90)
9. [Section 8: Timeouts, 429s and a pace (min 90 to 106)](#section-8-timeouts-429s-and-a-pace-min-90-to-106)
10. [Section 9: The recommendation (min 106 to 120)](#section-9-the-recommendation-min-106-to-120)
11. [Appendix A: every file that changed](#appendix-a-every-file-that-changed-starter-to-final)
12. [Appendix B: the other diffs (config, gateway, bench, conftest)](#appendix-b-the-other-diffs)
13. [Appendix C: the full test files](#appendix-c-the-full-test-files)
14. [Appendix D: final checks, glossary, troubleshooting](#appendix-d-final-checks-glossary-troubleshooting)

---

## 0. Before class: setup and commands

**Use Python 3.11** (3.12 and 3.13 run pytest and ruff correctly, but `mypy` fails on a numpy stub error; this was already true in Classes 7 and 8).

```bash
# From the project root of the Final directory (or the learner's own copy)
cd Python9/FinalCode/meridian_workbench

# 1. Make a virtual environment with Python 3.11 (3.13 also works). NOT 3.14: the pinned
#    pydantic 2.9.2 has no 3.14 wheel, and pip fails with "Failed to build pydantic-core / PyO3".
python3.11 -m venv .venv          # or: /opt/homebrew/bin/python3.13 -m venv .venv
source .venv/bin/activate
python --version                  # must say 3.11.x or 3.13.x
#    Install: the "-e ." line in requirements.txt installs the project itself
python -m pip install -r requirements.txt

# 2. The three checks. Expected: 220 passed, 1 xfailed / Success: no issues found in 69 source files / All checks passed!
python -m pytest -q
python -m mypy
python -m ruff check .

# 3. Make the two exports ONCE, before class. scratch/ is in .gitignore, never commit it.
mkdir -p scratch
python -m meridian_workbench.make_export --rows 5000  --out scratch/export5k   # the one we run in class (about 14 s one by one)
python -m meridian_workbench.make_export --rows 20000 --out scratch/export     # for the lookup demo and the Friday-size finding

# 4. Copy the demo scripts into scratch/ (they are not part of the repository)
cp ../../TeachingScripts/scratch/*.py scratch/

# 5. The Class 6 "prove" fingerprints. Delete the old "before" picture on the STARTER first.
rm -f scratch/before.txt
rm -rf outputs
```

**Prep checklist**

- [ ] Every learner's `python --version` says 3.11 or 3.13 (not 3.14) *before* `pip install`
- [ ] Starter pack: `python -m pytest -q` → `187 passed, 1 xfailed` (run it inside `StarterCode/meridian_workbench`)
- [ ] Final pack: `220 passed, 1 xfailed`
- [ ] Delete the `outputs/` folder in your demo copy just before class. A finished batch is **reused**, and a reused batch does no work.
- [ ] Rehearse `s8_rate.py` (about 25 to 35 s) and the 5,000-row run (about 14 s)
- [ ] A few new tests measure short sleeps (four 0.1 s pulls must finish in under 0.25 s). On a very slow machine one can fail: run it again before blaming the code.
- [ ] Numbers in the script came from a 2-core Linux cloud machine. macOS and Windows start processes with `spawn`, which costs more than Linux `fork`. Ratios will be similar.

> **Where the demo scripts come from.** The instructor's `Class_9_demo_scripts.zip` was not in the folder. The scripts in `TeachingScripts/scratch/` were rebuilt from the printed class script. `s6_compare.py`, `s7_same.py` and `s8_rate.py` were not printed in full, so we **wrote them to reproduce the numbers in the script**; they were run and they do. Swap in your originals if you prefer. `prove.py` is the Class 6/7 file, unchanged.

---

## 1. The starter pack (three files)

The starter is the finished Class 8 repository plus these three files. **Nothing in the pipeline imports them.** Only `bench.py`, the demos and the tests do. Show them in 3 minutes, no more: they are the "stage props" of the class.

### `src/meridian_workbench/cpu_work.py`: a CPU-heavy stand-in

*Same input, same answer, no network, no disk, and it keeps one core busy for as long as `rounds` says.*

*File: `src/meridian_workbench/cpu_work.py`*

````python
"""A CPU-heavy transform for measuring processes. It is a STAND-IN, not a real business rule.

note_signature chains SHA-256 many times over a note's text. The answer is the same every time
for the same text and rounds, it needs no network and no disk, and it keeps one CPU core busy
for as long as `rounds` says. That is exactly what we need to see what a process pool costs
and what it buys. Nothing in the pipeline calls it.
"""

import hashlib


def note_signature(text: str, rounds: int = 20_000) -> str:
    """A short fingerprint of a note, made by hashing `rounds` times. Pure CPU work."""
    digest = text.encode("utf-8")
    for _ in range(rounds):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()[:12]
````

### `src/meridian_workbench/simulated.py`: stand-ins for slow things

*Named waits, a blocking model, an awaitable model, a rate-limited provider and a flaky model. Everything here is SIMULATED.*

*File: `src/meridian_workbench/simulated.py`*

````python
"""Stand-ins for slow things, for measuring and teaching. EVERYTHING here is SIMULATED.

Real source pulls and real model calls wait on a network. A classroom has no network to wait on,
so these helpers wait on a clock instead. Each wait is a named constant, so a number that depends
on it can always say where it came from. The waits are shorter than real ones (a real model call
takes about a second; ours takes SIMULATED_MODEL_SECONDS), so read the ratios, not the seconds.

Nothing in the pipeline imports this file. Only bench.py, the demos and the tests do.
"""

import asyncio
import threading
import time
import tomllib
from collections import deque
from collections.abc import Mapping

from meridian_workbench.config import PROJECT_ROOT, Settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.llm_client import LlmRateLimited, LlmReply

# How long each source "takes to answer", in seconds. SIMULATED.
SIMULATED_PULL_SECONDS: dict[str, float] = {"notes": 0.30, "shipments": 0.40, "inventory": 0.25}
# How long one model call "takes to answer", in seconds. SIMULATED.
SIMULATED_MODEL_SECONDS = 0.04
LIMITS_FILE = PROJECT_ROOT / "config" / "limits.toml"


def provider_limit(model: str) -> int:
    """The simulated provider's limit, in call starts per second, from config/limits.toml."""
    with open(LIMITS_FILE, "rb") as f:
        raw = tomllib.load(f)
    return int(raw["models"][model]["requests_per_second"])


def note_id_of(prompt: str) -> str:
    """The note id that build_prompt writes into every prompt (the same rule demo_model uses)."""
    return prompt.split("exactly: ", 1)[1].split("\n", 1)[0]


def slow_model(prompt: str, settings: Settings) -> LlmReply:
    """demo_model, after a wait. It blocks its thread, like a real network call does."""
    time.sleep(SIMULATED_MODEL_SECONDS)
    return demo_model(prompt, settings)


async def async_slow_model(prompt: str, settings: Settings) -> LlmReply:
    """The same answer, but the wait is an await: other tasks run while this one waits."""
    await asyncio.sleep(SIMULATED_MODEL_SECONDS)
    return demo_model(prompt, settings)


class RateLimitedProvider:
    """A model that refuses a call with LlmRateLimited when too many STARTS fall in one second.

    It counts how many calls began in the last `window` seconds, whatever their length. That is
    how a requests-per-minute limit behaves: it does not care how many calls are in flight, only
    how many you started. Safe to call from threads and from tasks.
    """

    def __init__(self, limit: int, *, window: float = 1.0, wait: float = SIMULATED_MODEL_SECONDS):
        self.limit = limit
        self.window = window
        self.wait = wait
        self.accepted = 0
        self.rejected = 0
        self._starts: deque[float] = deque()
        self._lock = threading.Lock()

    def _admit(self) -> None:
        now = time.monotonic()
        with self._lock:
            while self._starts and now - self._starts[0] >= self.window:
                self._starts.popleft()
            if len(self._starts) >= self.limit:
                self.rejected += 1
                raise LlmRateLimited("rate limit reached (429)")
            self._starts.append(now)
            self.accepted += 1

    def __call__(self, prompt: str, settings: Settings) -> LlmReply:
        self._admit()
        time.sleep(self.wait)
        return demo_model(prompt, settings)

    async def acall(self, prompt: str, settings: Settings) -> LlmReply:
        self._admit()
        await asyncio.sleep(self.wait)
        return demo_model(prompt, settings)


class FlakyModel:
    """A model that fails on purpose for chosen notes: {note_id: [error, error, ...]}.

    The n-th call about a note raises the n-th error in its list; once the list is used up the
    note is answered normally. Calls are counted per note, so tests can say exactly what happened.
    """

    def __init__(self, faults: Mapping[str, list[Exception]], *, wait: float = 0.0) -> None:
        self.faults = {note: list(errors) for note, errors in faults.items()}
        self.wait = wait
        self.calls: dict[str, int] = {}
        self._lock = threading.Lock()

    def _next_fault(self, prompt: str) -> Exception | None:
        note = note_id_of(prompt)
        with self._lock:
            self.calls[note] = self.calls.get(note, 0) + 1
            pending = self.faults.get(note)
            return pending.pop(0) if pending else None

    def __call__(self, prompt: str, settings: Settings) -> LlmReply:
        fault = self._next_fault(prompt)
        time.sleep(self.wait)
        if fault is not None:
            raise fault
        return demo_model(prompt, settings)

    async def acall(self, prompt: str, settings: Settings) -> LlmReply:
        fault = self._next_fault(prompt)
        await asyncio.sleep(self.wait)
        if fault is not None:
            raise fault
        return demo_model(prompt, settings)
````

### `config/limits.toml`: a dated limits table

*File: `config/limits.toml`*

````toml
# Teaching assumption, NOT a quote. This is the limit of the SIMULATED provider in simulated.py.
# A real provider states its limits per minute (requests and tokens), per account and per model.
# Before you size a real run, copy the current numbers from your provider's limits page and
# change as_of to the date you checked.
as_of = "2026-11-11"

[models."claude-haiku-5-5"]
# The simulated model answers about 25 times faster than a real one, so this per-second limit
# is also scaled up. The shape of the problem is real; the numbers are a classroom size.
requests_per_second = 100
````

---

# Section 1: What is it waiting for? (min 0 to 6)

🧠 **Idea.** A program is slow because it **waits** or because it **computes**. Those two need different tools, and the wrong tool gives you nothing, or makes it worse. Before adding anything, ask: *what is it waiting for?*

🧪 **Warm-up: the stopwatch we use all day.** `time.perf_counter()` is a stopwatch; `show(label, work)` takes a function and runs it later (a "callable").

*File: `TeachingScripts/basics/b0_stopwatch.py`*

````python
"""Warm-up 0: the stopwatch we use in every demo today. Job: is a number even?"""

import time


def is_even(n: int) -> bool:
    time.sleep(0.1)  # pretend each answer takes a tenth of a second
    return n % 2 == 0


def show(label: str, work) -> None:
    start = time.perf_counter()  # a stopwatch: only differences between two readings mean anything
    work()  # `work` is a function we are handed and call later (a "callable")
    print(f"{label:<20}{time.perf_counter() - start:5.2f} s")


show("three checks", lambda: [is_even(n) for n in (1, 2, 3)])
show("six checks", lambda: [is_even(n) for n in range(6)])
````

▶ `python b0_stopwatch.py` 👀
```text
three checks         0.31 s
six checks           0.63 s
```
Twice the checks, twice the time: each one *waits* 0.1 s and they run one after another.

### Do: take the "before" picture (1 minute)

Learners are on the **starter** pack.

```bash
rm -f scratch/before.txt        # start fresh
python scratch/prove.py
```
*File: `TeachingScripts/scratch/prove.py`*

````python
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

FILES = [
    "outputs/evaluation_report.json",
    "outputs/batches/B-866dbbe0ca3e/attention_report.json",
    "outputs/batches/B-866dbbe0ca3e/quarantine.csv",
]
SAVED = Path("scratch/before.txt")

def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)

shutil.rmtree("outputs", ignore_errors=True)  # a fresh start, so no old batch is reused
tests = run("-m", "pytest", "-q", *sys.argv[1:])
print(tests.stdout.strip().splitlines()[-1])
run("-m", "meridian_workbench.evaluation")
run("-m", "meridian_workbench")
now = [f"{hashlib.sha256(Path(f).read_bytes()).hexdigest()[:12]} {f}" for f in FILES]
print("\n".join(now))
if not SAVED.exists():
    SAVED.write_text("\n".join(now), encoding="utf-8")
    print("saved: this is the before picture")
else:
    same = SAVED.read_text(encoding="utf-8").split("\n") == now
    print("fingerprints:", "SAME as before" if same else "DIFFERENT from before")
````

👀
```text
187 passed, 1 xfailed in 1.15s
5e5608af0a58 outputs/evaluation_report.json
c31809186d1b outputs/batches/B-866dbbe0ca3e/attention_report.json
2925b31c9343 outputs/batches/B-866dbbe0ca3e/quarantine.csv
saved: this is the before picture
```
These three **fingerprints** are the same as at the end of Classes 6, 7 and 8. **Every change today must keep them the same.**

### Do: write a 5,000-row export and run it one by one (4 minutes)

```bash
python -m meridian_workbench.make_export --rows 5000 --out scratch/export5k
# wrote 5000 cases, shipments, inventory lines and 1667 notes to scratch/export5k
```

`--workers 1 --concurrency 1` is exactly the Class 8 behaviour. `--cap 0` switches the call cap off (so it cannot hide anything). `--min-words 3` skips notes that are too short. `--latency` adds the SIMULATED waits.

```bash
python -m meridian_workbench.bench --data scratch/export5k --mode live --latency --workers 1 --concurrency 1 --cap 0 --min-words 3
```
👀
```text
rows 4949  seconds 14.25
model calls 315, cache hits 0, skipped short 78, over the cap 0, usable suggestions 235
tokens in 55434, out 13003, cost 0.120449 USD (prices as of 2026-11-04, assumed)
per processed case 0.00002434, per usable suggestion 0.00051255
```
> When we re-ran this on a laptop it printed 15.38 s. Same calls, same tokens, same cost. Only the clock differs.

❓ **Pause and predict.** "315 model calls waited 0.04 s each; the three sources waited 0.30, 0.40 and 0.25 s. How much of the 14.25 s is waiting?" → 315 × 0.04 = 12.6, plus 0.95 = **about 13.5 s of 14.25**. "A real call takes about a second. How long would Friday's 1,258 calls take one by one?" → **about 21 minutes.**

**Transition.** Most of the time is waiting, and waiting can overlap. But not every slow thing is waiting.

---

# Section 2: Two kinds of slow, and the GIL (min 6 to 20)

🧠 **Idea.** One cook, one kitchen. If the cook is *waiting for the oven*, a second cook can chop onions meanwhile. If the cook is *chopping*, a second cook only helps if there is a second chopping board. **Python threads are cooks that share one board.**

| Word | One-line meaning |
|---|---|
| **I/O-bound** | Most of the time goes to *waiting* (network, disk). More waiting at once makes it faster. |
| **CPU-bound** | Most of the time goes to *computing*. Only more cores make it faster. |
| **GIL** | A lock inside Python: one thread at a time runs Python code in one process. A thread that *waits* lets the lock go. A thread that *computes* keeps it. |

🧪 **Warm-up: wait vs compute with the simplest job there is.** New Python in this file: `ThreadPoolExecutor`, `pool.map`.

*File: `TeachingScripts/basics/b1_wait_vs_compute.py`*

````python
"""Warm-up 1: waiting vs computing, with the simplest job there is: is a number even?"""

import time
from concurrent.futures import ThreadPoolExecutor

NUMBERS = [1, 2, 3, 4, 5, 6, 7, 8]


def is_even_waiting(n: int) -> bool:
    time.sleep(0.2)  # pretend we ask a slow server "is n even?" -> the program just WAITS
    return n % 2 == 0


def is_even_computing(n: int) -> bool:
    total = 0
    for i in range(2_000_000):  # pretend the answer needs real work -> the CPU is BUSY
        total += i
    return n % 2 == 0


def show(label: str, work) -> None:
    start = time.perf_counter()
    work()
    print(f"{label:<28}{time.perf_counter() - start:5.2f} s")


def one_by_one(job):
    return lambda: [job(n) for n in NUMBERS]


def on_four_threads(job):
    def run():
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(job, NUMBERS))

    return run


show("waiting, one by one", one_by_one(is_even_waiting))
show("waiting, four threads", on_four_threads(is_even_waiting))
show("computing, one by one", one_by_one(is_even_computing))
show("computing, four threads", on_four_threads(is_even_computing))
````

▶ `python b1_wait_vs_compute.py` 👀
```text
waiting, one by one          1.63 s
waiting, four threads        0.41 s     <- four times faster: the CPU was idle
computing, one by one        0.24 s
computing, four threads      0.23 s     <- no gain: the threads took turns on one lock
```

❓ **Pause and predict.** "Eight jobs, one by one, then on four threads. Job type one *waits* 0.2 s. Job type two *hashes* for about 0.2 s. Which gets faster, and by how much?" Collect two answers on the board, then run:

### 🛠 `scratch/s2_io_cpu.py`

*File: `TeachingScripts/scratch/s2_io_cpu.py`*

````python
"""Two kinds of waiting. Run the same eight jobs one by one, and on four threads."""

import time
from concurrent.futures import ThreadPoolExecutor

from meridian_workbench.cpu_work import note_signature


def wait_job(i: int) -> None:
    time.sleep(0.2)  # stands in for a network call: the thread waits and the CPU is idle


def cpu_job(i: int) -> str:
    return note_signature(f"note {i}", 600_000)  # about 0.2 s of hashing: the CPU is busy


def one_by_one(job):
    return lambda: [job(i) for i in range(8)]


def on_four_threads(job):
    def run():
        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(job, range(8)))

    return run


def show(label, work):
    start = time.perf_counter()
    work()
    print(f"{label:<26}{time.perf_counter() - start:5.2f} s")


show("wait, one by one", one_by_one(wait_job))
show("wait, four threads", on_four_threads(wait_job))
show("cpu, one by one", one_by_one(cpu_job))
show("cpu, four threads", on_four_threads(cpu_job))
````

▶ `python scratch/s2_io_cpu.py` 👀 (instructor machine, 2 cores)
```text
wait, one by one          1.60 s
wait, four threads        0.40 s
cpu, one by one           1.73 s
cpu, four threads         1.63 s
```
- Waiting: 8 × 0.2 = 1.60 s one by one, 0.40 s on four threads. **Four times faster, the number of threads.**
- Computing: **no gain**. The threads took turns on one lock.
- `time.sleep` stands in for a network wait; `note_signature` (a chain of SHA-256 hashes) stands in for real computing. Both are labelled stand-ins.
- **Practical rule:** before you add threads, ask whether the thread will spend its time *waiting*. If yes, threads pay. If it spends its time *computing*, they do not, and a process pool (Section 4) is the tool.

### Sort the Workbench's own slow steps

| Step | Kind | How we know | Tool |
|---|---|---|---|
| Pull notes, shipments, inventory from a service | Waiting | simulated wait is 0.95 s in total; a real service waits on the network | Threads (Section 3) |
| One model call | Waiting | 13.5 of 14.25 s in Section 1 was waiting | Threads or asyncio (Sections 5 to 8) |
| Parse and check the rows of the three files | Computing | measured in Section 3, Step 3 | Neither: threads gave no gain |
| A heavy transform on notes (`note_signature`) | Computing | Section 2, second pair of lines | A process pool (Section 4) |

❓ **Quiz 1.** A function spends 90% of its time waiting for a server and 10% parsing the reply. You call it on 8 threads. What do you expect?
A. No gain, the GIL lets only one thread run at any moment, even while others wait · B. Eight times faster · **C. A large gain, but under 8×, because the parsing still takes turns** · D. A slowdown
*Why:* a waiting thread has let go of the lock, so the waits overlap; the 10% parsing is Python code and takes turns, so the total is "much better, below 8×". A is the common wrong idea.

**Transition.** We know which steps wait. Now the tool: a pool of threads for the three source pulls.

---

# Section 3: Threads for source pulls (min 20 to 36)

🧠 **Idea.** The Workbench reads three lookups: notes, shipments, inventory. None needs another. On Friday they are services; today they are files. We write the pull so that the three can **wait together**, and so that a pull that **fails is still visible, with its name**, while the other two finish.

| Word | One-line meaning |
|---|---|
| **Future** | An object standing for an answer that has not arrived yet. You can ask it for the result, ask if it is done, or ask what error it ended with. (A restaurant buzzer.) |
| `submit` | Start one job on the pool; returns a Future at once |
| `as_completed` | Hands futures back in **finish** order |
| `map` | Hands results back in **submit** order and raises the first error when you reach it |

🧪 **Warm-up: the four ways to wait for a pool.** Job: "is n even?". Bigger numbers answer *faster*, and the number 2 fails on purpose.

*File: `TeachingScripts/basics/b2_futures.py`*

````python
"""Warm-up 2: submit, as_completed, map, result(timeout), and keeping the name with the future."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def check_even(n: int) -> str:
    time.sleep(0.5 - n * 0.1)  # bigger numbers answer FASTER, so the finish order is 3, 2, 1
    if n == 2:
        raise ValueError("two is a troublemaker")  # one job fails on purpose
    return f"{n} is {'even' if n % 2 == 0 else 'odd'}"


with ThreadPoolExecutor(max_workers=3) as pool:
    # submit() returns a Future at once. It stands for "an answer that has not arrived yet".
    futures = {pool.submit(check_even, n): n for n in (1, 2, 3)}  # future -> the number we asked

    print("as_completed: FINISH order, so we look the name up in the dict")
    for future in as_completed(futures):
        n = futures[future]
        error = future.exception()  # None when the job worked
        print(f"  asked {n}:", f"FAILED ({error})" if error else future.result())

print("map: SUBMIT order, and the first error is raised when you reach it")
with ThreadPoolExecutor(max_workers=3) as pool:
    try:
        for answer in pool.map(check_even, (1, 2, 3)):
            print(" ", answer)
    except ValueError as error:
        print("  stopped:", error, "(the answer for 3 is never read)")

print("a timeout stops the WAITING, not the thread")
pool = ThreadPoolExecutor(max_workers=1)
slow = pool.submit(time.sleep, 1.0)
try:
    slow.result(timeout=0.2)
except TimeoutError:
    print("  gave up after 0.2 s; still running:", slow.running())
pool.shutdown(wait=True)
print("  finished anyway; done:", slow.done())
````

▶ `python b2_futures.py` 👀
```text
as_completed: FINISH order, so we look the name up in the dict
  asked 3: 3 is odd
  asked 2: FAILED (two is a troublemaker)
  asked 1: 1 is odd
map: SUBMIT order, and the first error is raised when you reach it
  1 is odd
  stopped: two is a troublemaker (the answer for 3 is never read)
a timeout stops the WAITING, not the thread
  gave up after 0.2 s; still running: True
  finished anyway; done: True
```
Say it twice: **a timeout stops the waiting. It does not stop the work.** A thread cannot be stopped from outside.

## Step 1: the same four ways, on three named pulls

❓ **Pause and predict.** "In what order do notes, shipments and inventory arrive with `as_completed`? With `map`? What happens to inventory's answer when shipments fails?"

*File: `TeachingScripts/scratch/s3b_futures.py`*

````python
"""The four ways to wait for a thread pool, on three named pulls."""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def pull(name: str, seconds: float, fail: bool = False) -> str:
    time.sleep(seconds)
    if fail:
        raise ConnectionError(f"{name} refused the connection")
    return f"{name} rows"


PULLS = [("notes", 0.30, False), ("shipments", 0.40, True), ("inventory", 0.10, False)]

print("1. submit + as_completed: results come in FINISH order, so keep the name with the future")
with ThreadPoolExecutor(max_workers=3) as pool:
    futures = {pool.submit(pull, *args): args[0] for args in PULLS}
    for future in as_completed(futures):
        name = futures[future]
        error = future.exception()
        print(f"   {name:<10}", "FAILED: " + str(error) if error else future.result())

print("2. map: results come in SUBMIT order; the first error is raised when you reach it")
with ThreadPoolExecutor(max_workers=3) as pool:
    results = pool.map(lambda args: pull(*args), PULLS)
    try:
        for name, value in zip(["notes", "shipments", "inventory"], results):
            print(f"   {name:<10}", value)
    except ConnectionError as error:
        print("   stopped at the first error:", error, "(inventory's answer is never read)")

print("3. a timeout stops the WAITING, not the thread")
pool = ThreadPoolExecutor(max_workers=1)
slow = pool.submit(pull, "shipments", 1.0)
start = time.perf_counter()
try:
    slow.result(timeout=0.2)
except TimeoutError:
    print(f"   gave up after {time.perf_counter() - start:.2f} s; still running: {slow.running()}")
pool.shutdown(wait=True)
print(
    f"   the thread finished anyway: done={slow.done()} after {time.perf_counter() - start:.2f} s"
)
````

▶ `python scratch/s3b_futures.py` 👀
```text
1. submit + as_completed: results come in FINISH order, so keep the name with the future
   inventory  inventory rows
   notes      notes rows
   shipments  FAILED: shipments refused the connection
2. map: results come in SUBMIT order; the first error is raised when you reach it
   notes      notes rows
   stopped at the first error: shipments refused the connection (inventory's answer is never read)
3. a timeout stops the WAITING, not the thread
   gave up after 0.20 s; still running: True
   the thread finished anyway: done=True after 1.00 s
```
- `map` is fine when every job must succeed. It **hides partial results**: inventory's good answer was never read.

## Step 2: write the pull helper (`src/meridian_workbench/sources.py`) 🛠

Two ideas matter. **A failed pull is data, not an escape.** And **the answer always comes back under the name that was asked for.**

Create the file in this order: `PullOutcome` → `_timed` → `pull_sequential` → `pull_threaded` → `pull` → `pull_lookups`.

*File: `src/meridian_workbench/sources.py` (with teaching comments)*

````python
"""Pull independent sources at the same time, and keep every outcome under its source name.

Pulling a source is waiting: the program asks, then does nothing until the answer arrives. Three
pulls that do not need each other can wait together. What we must not lose while doing that is
WHICH answer belongs to WHICH source, and WHICH pulls failed.
"""

import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from meridian_workbench.loaders import load_inventory, load_notes, load_shipments
from meridian_workbench.logs import RunLogger


# NOTE: a result that carries its own NAME. A failed pull is DATA (the error field), not an
#   escape.
# frozen=True: once it is made, nobody can change it.
@dataclass(frozen=True)
class PullOutcome:
    """What one pull gave back: a value or an error, never both, always with its name."""

    name: str
    value: Any = None
    error: Exception | None = None
    seconds: float = 0.0

    # NOTE: lets you write outcome.ok (no brackets), like a field.
    @property
    def ok(self) -> bool:
        return self.error is None

    # NOTE: this is where a stored error is finally raised, with its original traceback.
    def get(self) -> Any:
        """The value, or the original error with its traceback."""
        if self.error is not None:
            raise self.error
        return self.value


# NOTE: wraps ONE pull: stopwatch on, run it, and turn success OR failure into a PullOutcome.
def _timed(name: str, pull: Callable[[], Any]) -> PullOutcome:
    """Run one pull. An ordinary failure becomes an outcome; it never escapes into the pool."""
    start = time.perf_counter()
    try:
        value = pull()
    except Exception as error:  # a failed pull is data here, so the other pulls can finish
        return PullOutcome(name, error=error, seconds=time.perf_counter() - start)
    return PullOutcome(name, value=value, seconds=time.perf_counter() - start)


# NOTE: the fallback. workers=1 lands here: the Class 8 behaviour, one after another.
def pull_sequential(pulls: Mapping[str, Callable[[], Any]]) -> dict[str, PullOutcome]:
    """One after another. A failure is recorded and the next pull still runs."""
    return {name: _timed(name, pull) for name, pull in pulls.items()}


# NOTE: the Class 9 version: all pulls waiting at the same time, on threads.
def pull_threaded(
    pulls: Mapping[str, Callable[[], Any]], *, max_workers: int, timeout: float | None = None
) -> dict[str, PullOutcome]:
    """All pulls at once, on threads. The result has the caller's names in the caller's order.

    `timeout` is the total time we are willing to wait. A pull that has not finished by then is
    reported as a TimeoutError outcome. A thread cannot be stopped from outside, so that pull may
    still be running; we stop waiting for it, we do not stop it.
    """
    started = time.perf_counter()
    # NOTE: one pool for the three pulls.
    pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pull")
    # NOTE: submit() returns at once with a Future (an answer that has not arrived yet).
    # We keep {future: name}, because futures finish in a DIFFERENT order from the one we asked
    #   in.
    futures = {pool.submit(_timed, name, pull): name for name, pull in pulls.items()}
    finished: dict[str, PullOutcome] = {}
    try:
        # NOTE: as_completed gives futures back in FINISH order; the dict turns each one back into
        #   its name.
        for future in as_completed(futures, timeout=timeout):
            finished[futures[future]] = future.result()
    # NOTE: time ran out. Nothing is raised to the caller: the missing pulls are reported below.
    except FutureTimeout:
        pass  # whatever is not in `finished` is reported below
    finally:
        pool.shutdown(wait=False, cancel_futures=True)  # do not wait for a pull that timed out
    # NOTE: build the answer from the CALLER's names, in the CALLER's order.
    # A pull that never finished becomes a TimeoutError outcome under its own name. Never missing.
    waited = time.perf_counter() - started
    return {
        name: finished.get(
            name,
            PullOutcome(
                name, error=TimeoutError(f"{name}: no answer in {timeout}s"), seconds=waited
            ),
        )
        for name in pulls
    }


# NOTE: the one-line switch between Class 8 and Class 9.
def pull(
    pulls: Mapping[str, Callable[[], Any]], *, workers: int, timeout: float | None = None
) -> dict[str, PullOutcome]:
    """One worker means one after another, exactly as before. More means threads."""
    if workers <= 1:
        return pull_sequential(pulls)
    return pull_threaded(pulls, max_workers=workers, timeout=timeout)


# NOTE: the FIXED order. It decides what is logged first and which error is raised first.
LOOKUPS = ("notes", "shipments", "inventory")


# NOTE: only demos and bench.py use this, to SIMULATE a slow source.
def _after(seconds: float, pull_one: Callable[[], Any]) -> Callable[[], Any]:
    """Wait first, then pull. Only the demos and bench.py use it, to SIMULATE a slow source."""

    # NOTE: a closure: a function inside a function that remembers `seconds` and `pull_one`.
    def run() -> Any:
        time.sleep(seconds)
        return pull_one()

    return run


def pull_lookups(
    data_dir: Path,
    *,
    workers: int,
    timeout: float | None = None,
    delays: Mapping[str, float] | None = None,
    logger: RunLogger | None = None,
) -> dict[str, Any]:
    """Read notes, shipments and inventory, at the same time when workers > 1.

    Every pull is logged, failed or not. If any pull failed, the first failure in the fixed order
    notes, shipments, inventory is raised, so the same input always stops with the same error.
    Each value is the (data, ledger) pair that the matching loader returns.
    """
    # NOTE: three functions that take no arguments. pull() calls them later, on whichever thread
    #   is free.
    pulls: dict[str, Callable[[], Any]] = {
        "notes": lambda: load_notes(data_dir / "notes.json"),
        "shipments": lambda: load_shipments(data_dir / "shipments.csv"),
        "inventory": lambda: load_inventory(data_dir / "inventory.csv"),
    }
    # NOTE: demos pass delays; the real pipeline does not. Each real loader gets a SIMULATED wait
    #   in front.
    if delays:
        pulls = {name: _after(delays.get(name, 0.0), fn) for name, fn in pulls.items()}
    # NOTE: step 1: pull everything. This never raises.
    outcomes = pull(pulls, workers=workers, timeout=timeout)
    # NOTE: step 2: log every pull first, failed or not, so nothing is hidden.
    for name in LOOKUPS:
        outcome = outcomes[name]
        if logger:
            status = "OK" if outcome.ok else type(outcome.error).__name__
            logger.log("pull", source=name, status=status, latency_ms=round(outcome.seconds * 1000))
    # NOTE: step 3: only now raise: the first failure in the fixed order.
    for name in LOOKUPS:
        outcomes[name].get()  # raises the original error of the first pull that failed
    return {name: outcomes[name].value for name in LOOKUPS}
````

**Walk-through bullets**

- `_timed` catches an ordinary `Exception` and returns it inside a `PullOutcome`. That is what lets the other two pulls finish when one fails. **Nothing is swallowed:** `outcome.get()` raises the original error with its traceback.
- The result has the **caller's names in the caller's order**, whatever order the pulls finished in. A source that did not finish by the timeout becomes a `TimeoutError` outcome under its own name. It is never missing.
- `shutdown(wait=False, cancel_futures=True)` stops *us* waiting for a pull that timed out. It cannot stop the thread. Python still waits for that thread when the program exits.
- `pull(..., workers=1)` runs the pulls one after another with the same outcomes. **That is the fallback**, and how the Class 8 behaviour stays reachable.

## Step 3: wire it into the intake and measure it

`run_intake` calls `pull_lookups` instead of the three loaders in a row. Add two settings (`source_workers`, `pull_timeout_seconds`, with defaults 1 and 30.0 so older code still builds) and read them in `load_settings`.

**`pipeline.py`, inside `run_intake`: the three loader calls are replaced**

```python
    # BEFORE (Class 8): three calls, one after another
    notes, notes_ledger = load_notes(data_dir / "notes.json")
    shipments, shipments_ledger = load_shipments(data_dir / "shipments.csv")
    inventory, inventory_ledger = load_inventory(data_dir / "inventory.csv")

    # AFTER (Class 9): one call; the three pulls wait together when workers > 1
    pulled = pull_lookups(
        data_dir,
        workers=settings.source_workers,
        timeout=settings.pull_timeout_seconds,
        delays=pull_delays,   # SIMULATED waits, passed by bench.py and the demos only
        logger=logger,
    )
    notes, notes_ledger = pulled["notes"]
    shipments, shipments_ledger = pulled["shipments"]
    inventory, inventory_ledger = pulled["inventory"]
```

**`config/settings.toml`: a new `[sources]` section at the end**

```toml
[sources]
# How many of the three lookup sources (notes, shipments, inventory) are pulled at the same time.
# 1 means one after another, the Class 8 way.
workers = 3
# The longest we wait for all pulls together, in seconds.
pull_timeout_seconds = 30.0
```

**`config.py`: two new fields on `Settings` and two lines in `load_settings`**

```python
    # in the Settings dataclass
    source_workers: int = 1
    pull_timeout_seconds: float = 30.0

    # in load_settings(), at the end of the Settings(...) call
    source_workers=int(raw.get("sources", {}).get("workers", 1)),
    pull_timeout_seconds=float(raw.get("sources", {}).get("pull_timeout_seconds", 30.0)),
```
(The full diffs are in [Appendix B](#appendix-b-the-other-diffs).)

**Measure on the 20,000-row export, with and without a simulated wait.**

*File: `TeachingScripts/scratch/s3a_lookups.py`*

````python
"""Pull the three lookup files one by one and on three threads, with and without a wait."""

import time
from pathlib import Path

from meridian_workbench.simulated import SIMULATED_PULL_SECONDS
from meridian_workbench.sources import pull_lookups

DATA = Path("scratch/export")


def seconds(workers: int, delays: dict[str, float] | None) -> float:
    start = time.perf_counter()
    pull_lookups(DATA, workers=workers, delays=delays)
    return time.perf_counter() - start


print("real files only (parsing is CPU work):")
print(f"  one by one     {seconds(1, None):5.2f} s")
print(f"  three threads  {seconds(3, None):5.2f} s")
print("with a SIMULATED wait per source (notes 0.30, shipments 0.40, inventory 0.25):")
print(f"  one by one     {seconds(1, SIMULATED_PULL_SECONDS):5.2f} s")
print(f"  three threads  {seconds(3, SIMULATED_PULL_SECONDS):5.2f} s")
````

▶ `python scratch/s3a_lookups.py` 👀 (instructor machine)
```text
real files only (parsing is CPU work):
  one by one      0.31 s
  three threads   0.31 s
with a SIMULATED wait per source (notes 0.30, shipments 0.40, inventory 0.25):
  one by one      1.32 s
  three threads   0.59 s
```
- With the simulated wait, three threads took 0.59 s against 1.32 s. The wait is now the longest single wait (0.40) plus the parsing that cannot overlap.
- **With real files only, three threads took the same time as one by one.** Parsing rows is computing, and the lock makes the threads take turns.
- Say it plainly: **on local files threads do nothing for us.** `workers = 1` is the right setting for local files. The setting exists for sources that wait.

## Step 4: failure stays visible

Every pull writes one `pull` line to `run.log.jsonl` with the source name, the status and the latency:
```text
{"latency_ms": 303, "source": "notes",     "status": "OK", "step": "pull", ...}
{"latency_ms": 438, "source": "shipments", "status": "OK", "step": "pull", ...}
{"latency_ms": 294, "source": "inventory", "status": "OK", "step": "pull", ...}
```

▶
```bash
python -m pytest -q tests/test_concurrency.py -k "pull or lookup"
```
👀 `7 passed, 11 deselected in 0.59s`

The seven checks say: each answer stays under its own name · one failed pull does not hide the others · a pull that misses the timeout is reported, not dropped · four waiting pulls finish in the time of the slowest · `get()` returns the value or raises the error · threaded lookups give the same data and ledgers as sequential ones · the first failure **in the fixed order** is the one raised.

The failure of a pull is **not** a quarantine reason. It halts the intake with the loader's own error, as in Class 8. What is new is that all three pulls are logged first.

❓ **Quiz 2.** Three pulls run on a thread pool. You read results with `as_completed`, append each to a list, then pair the list with source names in the order you submitted them. What goes wrong?
**A. Results come back in finish order, so a source can be paired with another's data** · B. as_completed raises as soon as one fails · C. The pulls run one after another · D. Slow ones are dropped.
*Tip:* run Step 1 again and print a list of values: they come out `inventory, notes, shipments`.

**Transition.** Threads cover the waiting. For work that computes, the lock gets in the way, and the standard answer is more processes.

---

# Section 4: A process pool for computing (min 36 to 48)

🧠 **Idea.** Threads share one lock. **Processes do not**: each is a separate Python with its own lock, so computing can use more than one core. But a process is heavy to start, and everything you give it has to be copied across. **Whether that pays depends on how much work each item carries.** We measure, because the answer changes with the job.

| Word | One-line meaning |
|---|---|
| **Serialisation (pickling)** | Turning a Python object into bytes to send to another process, and back. Every argument and every result of a process pool goes through it. (Posting a parcel: worth it for a big parcel, not for one stamp.) |
| **Chunk size** | How many items go to a worker in one parcel. `chunksize=1` sends each item alone; `chunksize=50` sends 50 at a time. No effect on a thread pool. |

🧪 **Warm-up: count the even numbers below a limit** (pure computing). New Python: `ProcessPoolExecutor`, `functools.partial`, and the **`if __name__ == "__main__":` guard** that macOS and Windows require.

*File: `TeachingScripts/basics/b3_processes.py`*

````python
"""Warm-up 3: a process pool. Count the even numbers below a limit: pure computing."""

import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial


def count_evens(limit: int) -> int:
    count = 0
    for n in range(limit):
        if n % 2 == 0:
            count += 1
    return count


def count_evens_in(limit: int, start: int) -> int:  # two arguments, so we can use partial below
    return sum(1 for n in range(start, start + limit) if n % 2 == 0)


def seconds(work) -> float:
    start = time.perf_counter()
    work()
    return time.perf_counter() - start


if __name__ == "__main__":  # REQUIRED for a process pool on macOS and Windows (they use "spawn")
    big = [6_000_000] * 4  # four heavy jobs
    small = [10] * 4  # four tiny jobs

    def pool_run(limits, chunksize=1):
        with ProcessPoolExecutor(max_workers=2) as pool:
            return list(pool.map(count_evens, limits, chunksize=chunksize))

    for label, limits in (("heavy jobs", big), ("tiny jobs", small)):
        one = seconds(lambda: [count_evens(x) for x in limits])
        many = seconds(lambda: pool_run(limits))
        print(f"{label:<12} one process {one:6.3f} s   pool of 2 {many:6.3f} s")

    # partial() fixes one argument ahead of time, so pool.map can send a one-argument function.
    add_start = partial(count_evens_in, start=1)
    print("same answers, same order:", [add_start(100)] == [count_evens_in(100, 1)])
````

▶ `python b3_processes.py` 👀
```text
heavy jobs   one process  0.469 s   pool of 2  0.329 s     <- the pool pays
tiny jobs    one process  0.000 s   pool of 2  0.072 s     <- the pool costs far more than the work
same answers, same order: True
```

## Step 1: write the process helper 🛠 (`src/meridian_workbench/procs.py`)

*File: `src/meridian_workbench/procs.py` (with teaching comments)*

````python
"""One CPU-heavy transform, on one process and on a pool of processes, with the same answers.

A process pool starts new Python interpreters, sends each one its work by pickling, and pickles
the answers back. That costs time before any useful work happens. Whether it pays depends on how
much work each item carries: measure before you choose.
"""

from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from meridian_workbench.cpu_work import note_signature


# NOTE: the reference answer: one process, a plain loop.
def signatures_sequential(texts: Sequence[str], rounds: int) -> list[str]:
    return [note_signature(text, rounds) for text in texts]


# NOTE: same answers, same order, computed on several processes.
def signatures_parallel(
    texts: Sequence[str], rounds: int, *, workers: int, chunksize: int = 1
) -> list[str]:
    """The same list as signatures_sequential, in the same order, computed on `workers` processes.

    `chunksize` sends items in groups, so the cost of pickling is paid once per group.
    Call this from code that is guarded by `if __name__ == "__main__":` on macOS and Windows.
    """
    # NOTE: every worker is a separate Python with its OWN lock, so computing really runs in
    #   parallel.
    # partial() fixes rounds ahead of time, so map can send one argument (the text) per item.
    # Every argument and every result is pickled on the way: that is the cost to measure.
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(partial(note_signature, rounds=rounds), texts, chunksize=chunksize))
````

`note_signature` is CPU-bound **by construction**, so the effect of the pool is easy to read. It is not a Workbench step that exists in production. Say so out loud.

## Step 2: predict, then measure

❓ **Pause and predict.** "Two cores. 200 notes. A pool of two processes. For three amounts of work per note (a little, some, a lot): about 2× faster, about the same, or slower?" Collect a vote per row *before* you run it.

*File: `TeachingScripts/scratch/s4_procs.py`*

````python
"""One CPU-heavy transform: one process, or a pool of two. Measure, do not guess."""

import time

from meridian_workbench.procs import signatures_parallel, signatures_sequential

TEXTS = [f"Carrier reports a delay at the sorting hub, case {i}" for i in range(200)]


def seconds(work) -> float:
    start = time.perf_counter()
    work()
    return time.perf_counter() - start


if __name__ == "__main__":  # a process pool needs this guard on macOS and Windows
    print(
        f"{'rounds per note':>16} {'one process':>12} {'2 procs, chunk 1':>17} {'2 procs, chunk 50':>18}"
    )
    for rounds in (100, 5_000, 100_000):
        one = seconds(lambda: signatures_sequential(TEXTS, rounds))
        small = seconds(lambda: signatures_parallel(TEXTS, rounds, workers=2, chunksize=1))
        big = seconds(lambda: signatures_parallel(TEXTS, rounds, workers=2, chunksize=50))
        print(f"{rounds:>16,} {one:>11.3f}s {small:>16.3f}s {big:>17.3f}s")
    same = signatures_sequential(TEXTS, 100) == signatures_parallel(
        TEXTS, 100, workers=2, chunksize=50
    )
    print("same answers, same order:", same)
````

▶ `python scratch/s4_procs.py` 👀 (instructor machine; ours on a laptop: 0.004 / 0.090 / 0.070, 0.232 / 0.188 / 0.175, 4.368 / 2.146 / 2.271)
```text
 rounds per note  one process  2 procs, chunk 1  2 procs, chunk 50
             100       0.007s            0.043s            0.012s
           5,000       0.324s            0.223s            0.171s
         100,000       6.861s            3.515s            3.521s
same answers, same order: True
```
- **100 rounds:** one process 0.007 s; the pool 0.043 s (six times slower) or 0.012 s. The job is too small to pay for the pool.
- **5,000 rounds:** a gain, and a modest one.
- **100,000 rounds:** nearly **2× faster on two cores**. Chunk size no longer matters because each item is heavy.
- The answers are the same, in the same order, in every row: `map` returns them in input order.

## Step 3: what the pool costs before it does anything

*File: `TeachingScripts/scratch/s4b_startup.py`*

````python
"""What does a pool cost before it does any work? Start it, and run one tiny job."""

import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor

from meridian_workbench.cpu_work import note_signature

if __name__ == "__main__":
    start = time.perf_counter()
    note_signature("x", 1)
    print(f"the tiny job in this process:        {time.perf_counter() - start:.6f} s")
    for method in ("fork", "spawn"):  # Linux starts with fork; macOS and Windows start with spawn
        context = multiprocessing.get_context(method)
        start = time.perf_counter()
        with ProcessPoolExecutor(max_workers=2, mp_context=context) as pool:
            pool.submit(note_signature, "x", 1).result()
        print(f"pool of 2 ({method}), first answer back: {time.perf_counter() - start:.3f} s")
````

▶ `python scratch/s4b_startup.py` 👀
```text
the tiny job in this process:        0.000012 s
pool of 2 (fork), first answer back: 0.004 s
pool of 2 (spawn), first answer back: 0.039 s
```
Linux starts workers with `fork`. macOS and Windows use `spawn`: a fresh interpreter that imports the module again. That is why the `__main__` guard is needed there, and why a pool starts slower on a learner's laptop.

> **Where the Workbench stands.** No step in the Workbench today needs a process pool, and we do **not** add one to the pipeline. The helper stays in `procs.py`, with its test, as the tool for the day a real transform shows up and measures as CPU-bound. The rule: measure one process first, and look for **about 100× more work per item than the cost of a trip**.

❓ **Quiz 3.** You must hash 200 short notes. One process takes 0.007 s in total. A colleague wants a 2-process pool with chunk size 1 on a 2-core machine.
A. Twice as fast · B. The same · C. A little faster · **D. Slower, because starting the pool and sending each note costs more than the work.**

**Transition.** Threads and processes use the operating system to overlap. There is a third way for waiting work: one thread, with the *program* deciding when to switch. That is asyncio.

---

# Section 5: Asyncio, one thread, many waits (min 48 to 62)

🧠 **Idea.** A thread pool lets the **operating system** decide when to switch. With asyncio the **program** decides, and it can only switch at an `await`. One thread, no locks to fear, thousands of waits at once. The price is one rule: **never block**, because with one thread a block stops everyone.

| Word | One-line meaning |
|---|---|
| **Event loop** | Keeps a list of tasks, runs one until it reaches an `await`, then runs the next that is ready. Started by `asyncio.run(main())`. (A waiter with many tables.) |
| **Coroutine** | What calling an `async def` gives you. It does **nothing** until awaited. |
| `await` | "I am waiting: the loop may run something else meanwhile." Only allowed inside another `async def`. |
| `gather` | Run many coroutines together; results come back **in the order you passed them** |
| `asyncio.timeout(s)` | Give up after `s` seconds and **cancel** the wait (unlike a thread, a coroutine really can be stopped, at its `await`) |
| **Semaphore** | A door with a fixed number of places |

🧪 **Warm-up: the same "is it even?" job, now with `async`.**

*File: `TeachingScripts/basics/b4_async.py`*

````python
"""Warm-up 4: asyncio on the same job: is a number even? One thread, many waits."""

import asyncio
import time


async def is_even(n: int) -> bool:
    await asyncio.sleep(0.2)  # "I am waiting: run something else meanwhile"
    return n % 2 == 0


async def is_even_blocking(n: int) -> bool:
    time.sleep(0.2)  # THE MISTAKE: a blocking wait inside a coroutine freezes everything
    return n % 2 == 0


async def timed(label: str, work) -> None:
    start = time.perf_counter()
    result = await work
    print(f"{label:<34}{time.perf_counter() - start:5.2f} s  {result}")


async def main() -> None:
    coroutine = is_even(4)  # calling an async def does NOT run it
    print("1. what we got back:", type(coroutine).__name__)
    print("   awaiting it runs it:", await coroutine)

    numbers = [1, 2, 3, 4, 5]

    async def one_by_one() -> list[bool]:
        return [await is_even(n) for n in numbers]

    await timed("2. five awaits, one after another", one_by_one())
    await timed("3. five at once with gather", asyncio.gather(*(is_even(n) for n in numbers)))
    await timed("4. gather, but each BLOCKS", asyncio.gather(*(is_even_blocking(n) for n in numbers)))

    try:
        async with asyncio.timeout(0.1):  # give up after 0.1 s and CANCEL the wait
            await asyncio.sleep(0.5)
    except TimeoutError:
        print("5. asyncio.timeout cut the wait short")

    in_flight = peak = 0
    door = asyncio.Semaphore(2)  # at most 2 places

    async def limited(n: int) -> bool:
        nonlocal in_flight, peak
        async with door:  # wait here until a place is free
            in_flight += 1
            peak = max(peak, in_flight)
            answer = await is_even(n)
            in_flight -= 1
            return answer

    await timed("6. six jobs, Semaphore(2)", asyncio.gather(*(limited(n) for n in range(6))))
    print("   most in flight at once:", peak)


asyncio.run(main())  # starts the event loop, runs main(), stops the loop
````

▶ `python b4_async.py` 👀
```text
1. what we got back: coroutine
   awaiting it runs it: True
2. five awaits, one after another  1.01 s  [False, True, False, True, False]
3. five at once with gather        0.20 s  [False, True, False, True, False]
4. gather, but each BLOCKS         1.02 s  [False, True, False, True, False]
5. asyncio.timeout cut the wait short
6. six jobs, Semaphore(2)          0.60 s  [True, False, True, False, True, False]
   most in flight at once: 2
```

❓ **Pause and predict** (before the run). "Five coroutines each wait 0.2 s. How long awaited one after another? With `gather`? With `gather` if each uses `time.sleep(0.2)` instead of `await asyncio.sleep(0.2)`?"

### 🛠 The class demo: `scratch/s5_async.py`

*File: `TeachingScripts/scratch/s5_async.py`*

````python
"""The event loop in five small steps. Every wait here is a clock, so the numbers are exact."""

import asyncio
import time


async def fetch(name: str, seconds: float = 0.2) -> str:
    await asyncio.sleep(seconds)  # "I am waiting: run something else meanwhile"
    return name


async def blocked(name: str) -> str:
    time.sleep(0.2)  # a blocking wait: nothing else can run
    return name


async def timed(label: str, work) -> None:
    start = time.perf_counter()
    result = await work
    print(f"{label:<34}{time.perf_counter() - start:5.2f} s  {result}")


async def main() -> None:
    coroutine = fetch("a")
    print("1. calling an async def runs nothing yet:", type(coroutine).__name__)
    print("   awaiting it runs it:", await coroutine)

    async def one_by_one() -> list[str]:
        return [await fetch(n) for n in "abcde"]

    await timed("2. five awaits, one after another", one_by_one())
    await timed("3. five at once with gather", asyncio.gather(*(fetch(n) for n in "abcde")))
    await timed("4. gather, but each one BLOCKS", asyncio.gather(*(blocked(n) for n in "abcde")))

    try:
        async with asyncio.timeout(0.1):
            await fetch("slow", 0.5)
    except TimeoutError:
        print("5. asyncio.timeout(0.1) raised TimeoutError after the wait was cut short")

    in_flight = peak = 0
    gate = asyncio.Semaphore(2)

    async def limited(name: str) -> str:
        nonlocal in_flight, peak
        async with gate:
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.2)
            in_flight -= 1
            return name

    await timed("6. six tasks, Semaphore(2)", asyncio.gather(*(limited(n) for n in "abcdef")))
    print("   most in flight at once:", peak)


asyncio.run(main())
````

▶ `python scratch/s5_async.py` 👀
```text
1. calling an async def runs nothing yet: coroutine
   awaiting it runs it: a
2. five awaits, one after another  1.00 s  ['a', 'b', 'c', 'd', 'e']
3. five at once with gather        0.20 s  ['a', 'b', 'c', 'd', 'e']
4. gather, but each one BLOCKS     1.00 s  ['a', 'b', 'c', 'd', 'e']
5. asyncio.timeout(0.1) raised TimeoutError after the wait was cut short
6. six tasks, Semaphore(2)         0.60 s  ['a', 'b', 'c', 'd', 'e', 'f']
   most in flight at once: 2
```
- **Line 1:** calling an `async def` gives a coroutine and runs nothing.
- **Lines 2 and 3:** five waits one after another = 1.00 s; with `gather` = 0.20 s, the length of one wait.
- **Line 4 is the mistake.** The same `gather`, but each coroutine called `time.sleep(0.2)`: 1.00 s. A blocking call never hands control back, so the five run one at a time. **Nothing crashes. It is just slow, and it freezes every other task.**
- **Line 5:** `asyncio.timeout(0.1)` cut a 0.5 s wait short. Unlike a thread, a coroutine *can* be cancelled at its `await`.
- **Line 6:** six tasks behind `Semaphore(2)` took 0.60 s (three rounds of 0.2), and at most 2 were in flight.

> **Cancellation.** When a task is cancelled, `CancelledError` is raised at its current `await`. It inherits from `BaseException`, **not** `Exception`, so `except Exception` does not catch it, on purpose: a task that is told to stop should stop. Catch it only to clean up, and re-raise. `TaskGroup` (3.11) cancels the siblings when one fails and raises an `ExceptionGroup`, which you read with `except*`.

❓ **Quiz 4.** Five coroutines are started with `asyncio.gather`. Each runs `time.sleep(0.2)` then returns. How long does the gather take?
A. 0.2 s · **B. About 1.0 s, because each sleep blocks the loop so they run one at a time** · C. 0.2 s, because sleep hands control back · D. It raises an error.
*Tip:* replace `time.sleep` with `await asyncio.sleep` and run again: 0.20 s.

**Transition.** We can now run many things at once, and every tool so far has the same danger: answers come back in a different order from the questions. Next: how not to lose track of whose answer is whose.

---

# Section 6: Keep the mapping, keep the partial result (min 62 to 74)

🧠 **Idea.** **The worst concurrency bug does not crash.** A suggestion for case 1001 is saved beside case 1000 and everything looks fine. It happens whenever answers are collected in the order they *finish* and paired with cases in the order they *started*. We make it happen on purpose, then make it impossible.

🧪 **Warm-up 6a: the quiet bug and its fix, on "is it even?"** New Python: `asyncio.as_completed`, a `@dataclass(frozen=True)` result that carries its own key, catching a failure *into data*.

*File: `TeachingScripts/basics/b5_keyed.py`*

````python
"""Warm-up 5: the quiet bug (answers beside the wrong question) and the fix (a keyed result)."""

import asyncio
import random
from dataclasses import dataclass


async def is_even(n: int) -> bool:
    await asyncio.sleep(random.uniform(0, 0.05))  # jobs finish in a random order
    if n == 7:
        raise ConnectionError("the server refused 7")
    return n % 2 == 0


async def naive() -> None:
    numbers = list(range(1, 7))
    answers = []
    for finished in asyncio.as_completed([is_even(n) for n in numbers]):
        answers.append(await finished)  # FINISH order
    wrong = sum(1 for n, a in zip(numbers, answers) if a != (n % 2 == 0))
    print(f"naive zip: {wrong} of {len(numbers)} numbers got another number's answer")


@dataclass(frozen=True)
class Outcome:
    """A result that carries its own key, status, value or error. Never anonymous."""

    key: int
    status: str  # "OK" or "FAILED"
    value: bool | None = None
    error: Exception | None = None


async def keyed(n: int) -> Outcome:
    try:
        return Outcome(n, "OK", value=await is_even(n))
    except Exception as error:  # a failure becomes DATA, so the others can finish
        return Outcome(n, "FAILED", error=error)


async def main() -> None:
    await naive()
    outcomes = await asyncio.gather(*(keyed(n) for n in [1, 2, 7, 4]))
    for o in outcomes:
        print(f"  {o.key}: {o.status:<6} {o.value if o.status == 'OK' else o.error!r}")


asyncio.run(main())
````

▶ `python b5_keyed.py` 👀 (the first count varies run to run; zero is luck)
```text
naive zip: 2 of 6 numbers got another number's answer
  1: OK     False
  2: OK     True
  7: FAILED ConnectionError('the server refused 7')
  4: OK     True
```

🧪 **Warm-up 6b: `Generic` and `TypeVar`.** `JobOutcome(Generic[K, T])` looks scary until you have seen this.

*File: `TeachingScripts/basics/b5b_generic.py`*

````python
"""Warm-up 5b: Generic and TypeVar. One box class that can hold ANY one kind of thing."""

from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")  # a placeholder for "some type, decided by whoever uses the class"


@dataclass(frozen=True)
class Box(Generic[T]):
    key: str
    value: T | None = None


numbers: Box[int] = Box("count", 42)  # here T is int
flags: Box[bool] = Box("is_even", True)  # here T is bool
print(numbers, flags)
# A type checker (mypy) now knows numbers.value is an int and flags.value is a bool.
# At run time Python does not check it: Generic is a note for tools and for readers.
````

▶ `python b5b_generic.py` 👀 `Box(key='count', value=42) Box(key='is_even', value=True)`

## The quiet bug in the Workbench

❓ **Pause and predict.** "Twenty cases go to 8 threads; each call takes a random 0 to 30 ms. We collect with `as_completed` and pair with the cases by position. How many of the twenty are right?"

*File: `TeachingScripts/scratch/s6_naive_zip.py`*

````python
"""The quiet bug: collect answers in the order they FINISH, then pair them with cases in START order."""

import random
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

from meridian_workbench.ai_client import SuggestionCache, get_suggestion
from meridian_workbench.config import load_settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.make_export import NOTES

settings = replace(
    load_settings(),
    ai_mode="live",
    api_key="demo-key",
    min_note_words=0,
    output_dir=Path(tempfile.mkdtemp(prefix="naive-")),
)
cases = [
    (f"C-{1000 + i}", SourceEvidence(f"T-{i}", f"C-{1000 + i}", NOTES[i % 5])) for i in range(20)
]
cache = SuggestionCache(settings.cache_path)


def jittery_model(prompt, s):
    time.sleep(random.uniform(0, 0.03))  # calls finish in a different order from the one they began in
    return demo_model(prompt, s)


def ask(case_id, note):
    return get_suggestion(case_id, note, settings, caller=jittery_model, cache=cache)


with ThreadPoolExecutor(max_workers=8) as pool:
    futures = [pool.submit(ask, case_id, note) for case_id, note in cases]
    naive = [f.result() for f in as_completed(futures)]  # finish order, not start order
wrong = sum(1 for (case_id, _), s in zip(cases, naive) if s.case_id != case_id)
print(f"naive as_completed + zip: {wrong} of {len(cases)} suggestions sit beside the wrong case")
first_case, _ = cases[0]
print(f"   e.g. the row for {first_case} holds the suggestion for {naive[0].case_id}")

with ThreadPoolExecutor(max_workers=8) as pool:
    futures = [pool.submit(ask, case_id, note) for case_id, note in cases]
    kept = [f.result() for f in futures]  # the list of futures is in start order, whatever finished first
wrong = sum(1 for (case_id, _), s in zip(cases, kept) if s.case_id != case_id)
print(f"results read in submit order: {wrong} of {len(cases)} wrong")
````

▶ `python scratch/s6_naive_zip.py` 👀
```text
naive as_completed + zip: 18 of 20 suggestions sit beside the wrong case
   e.g. the row for C-1000 holds the suggestion for C-1001
results read in submit order: 0 of 20 wrong
```
- The count changes run to run (random delays). **Zero wrong is luck.**
- **Nothing failed.** The suggestions are real, valid and schema-correct; they belong to other cases. A test that only checks "a suggestion exists" would pass.
- Reading futures in submit order fixes this one, but that is a *habit*, not a guarantee. **The guarantee is a result type that carries its key.**

> **New word: keyed outcome.** A result that holds its own key (here a `case_id`), its status, its value or error, and its time. Never anonymous, never missing. (A parcel with the address written *on the parcel*, not on a list someone must keep in order.)

## Step 1: write the bounded runner 🛠 (`src/meridian_workbench/aio.py`)

`aio.py` has two things: `JobOutcome` + `run_bounded` (this section) and `RateGate` (Section 8). **Teach `JobOutcome` and `run_bounded` now.** In the class script, `RateGate` is pasted from the Final directory in Section 7 and read properly in Section 8.

*File: `src/meridian_workbench/aio.py` (with teaching comments)*

````python
"""Small asyncio tools: a bounded, keyed runner and a gate that spaces out the starts of calls.

Everything in the event loop runs on one thread, and a task only gives up control at an `await`.
Code between two awaits cannot be interrupted by another task, so the few lines that read and
change shared state below need no lock.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Hashable, Mapping
from dataclasses import dataclass
from typing import Generic, TypeVar

# NOTE: K and T are placeholders. K = the type of the KEY (a case_id, a name). T = the type of the
#   VALUE.
# Generic[K, T] lets one class serve every kind of job.
K = TypeVar("K", bound=Hashable)
T = TypeVar("T")

# NOTE: the four ways a job can end.
OK, FAILED, TIMEOUT, CANCELLED = "OK", "FAILED", "TIMEOUT", "CANCELLED"


# NOTE (Section 6, Step 1): a KEYED outcome. The answer carries its own key, so it can never sit
#   beside the wrong case.
@dataclass(frozen=True)
class JobOutcome(Generic[K, T]):
    """What one job gave back, under the key it was given. Never missing, never anonymous."""

    key: K
    status: str  # OK, FAILED, TIMEOUT or CANCELLED
    value: T | None = None
    error: BaseException | None = None
    seconds: float = 0.0


# NOTE: `async def` = a coroutine: it runs on the event loop and may `await`.
async def run_bounded(
    jobs: Mapping[K, Callable[[], Awaitable[T]]],
    *,
    limit: int,
    job_timeout: float | None = None,
    overall_timeout: float | None = None,
) -> dict[K, JobOutcome[K, T]]:
    """Run every job, at most `limit` at a time, and return one outcome for every key.

    - A job that raises is a FAILED outcome. It does not stop the others.
    - A job that takes longer than `job_timeout` is a TIMEOUT outcome.
    - When `overall_timeout` passes, jobs still running are cancelled and reported as CANCELLED.
      Outcomes that were already finished are kept: that is a partial result, not a lost run.
    The result has the same keys, in the same order, as `jobs`.
    """
    # NOTE: guard clause first: refuse nonsense before any work starts.
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if not jobs:
        return {}  # asyncio.wait refuses an empty set: nothing to run is a normal case
    # NOTE: the door. At most `limit` jobs are inside at once; the others wait their turn.
    gate = asyncio.Semaphore(limit)

    # NOTE: wraps ONE job: wait for a place, start the stopwatch, run it, and turn whatever
    #   happens into an outcome.
    async def one(key: K, make: Callable[[], Awaitable[T]]) -> JobOutcome[K, T]:
        async with gate:  # waiting for a place is not counted in the job's own time
            start = time.perf_counter()
            try:
                # NOTE: a time limit for this one job (None = no limit). On a coroutine it really
                #   stops the work, at the await.
                async with asyncio.timeout(job_timeout):
                    value = await make()
            # NOTE: order matters. TimeoutError first, then every other Exception.
            except TimeoutError as error:
                return JobOutcome(key, TIMEOUT, error=error, seconds=time.perf_counter() - start)
            except Exception as error:  # CancelledError is not an Exception: it passes through
                return JobOutcome(key, FAILED, error=error, seconds=time.perf_counter() - start)
            return JobOutcome(key, OK, value=value, seconds=time.perf_counter() - start)

    # NOTE: create_task starts every job NOW (they queue at the semaphore).
    # tasks is {key: task}: the key-to-job mapping is kept the whole time.
    tasks = {key: asyncio.create_task(one(key, make)) for key, make in jobs.items()}
    try:
        # NOTE: wait until all are done OR the overall deadline passes. `pending` = jobs still
        #   running at the deadline.
        _, pending = await asyncio.wait(tasks.values(), timeout=overall_timeout)
    except BaseException:  # the caller cancelled us: do not leave the jobs running
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        raise
    # NOTE: out of time: cancel the unfinished jobs. CancelledError is raised at their current
    #   await.
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)  # let the cancellations finish
    # NOTE: one outcome for EVERY key, in the caller's order. Finished work is kept; cancelled
    #   work is named.
    return {
        key: JobOutcome(key, CANCELLED, error=asyncio.CancelledError())
        if task.cancelled()
        else task.result()
        for key, task in tasks.items()
    }


# NOTE (Section 8): a semaphore limits calls IN FLIGHT. This limits how many calls START each
#   second.
class RateGate:
    """Spaces out the START of calls: never more than `per_second` starts on average.

    A semaphore limits how many calls are in flight. This limits how many calls begin. A
    requests-per-minute limit is about the second thing, so a semaphore alone cannot keep you
    under it. per_second = 0 switches the gate off.
    """

    def __init__(self, per_second: float, clock: Callable[[], float] = time.monotonic) -> None:
        # NOTE: 80 per second means one start every 1/80 = 12.5 milliseconds.
        self.interval = 1.0 / per_second if per_second > 0 else 0.0
        self._clock = clock
        self._next_start = 0.0

    # NOTE: each caller reserves the next free start time, then sleeps until it arrives.
    async def wait(self) -> None:
        if not self.interval:
            return
        now = self._clock()
        start = max(now, self._next_start)
        self._next_start = start + self.interval  # no await between the read and this write
        if start > now:
            await asyncio.sleep(start - now)
````

**Walk-through bullets**

- `async with gate:` holds at most `limit` jobs at once. The wait for a place is **outside** the job's own timer, so a queued job is not blamed for queueing.
- `except TimeoutError` comes **before** `except Exception`. A job that raises is a `FAILED` outcome; the others carry on.
- `CancelledError` is not an `Exception`, so it passes through and the task is cancelled for real. The final dictionary turns `task.cancelled()` into a `CANCELLED` outcome under its own key.
- When `overall_timeout` passes, the tasks still running are cancelled and the finished ones are **kept**. That is a **partial result**: what finished, plus a list of what did not. If the *caller* cancels the runner, the jobs are cancelled too.

## Step 2: three ways to wait for three cases, compared

Three cases. `C-1004` fails after 0.05 s. `C-1005` would take two seconds. We stop at an overall deadline of 0.3 s.

*File: `TeachingScripts/scratch/s6_compare.py`*

````python
"""Three ways to wait for three cases: gather, TaskGroup, run_bounded. One case fails, one is slow."""

import asyncio
import time

from meridian_workbench.aio import run_bounded


async def case(case_id: str, seconds: float, fail: bool = False) -> str:
    await asyncio.sleep(seconds)
    if fail:
        raise ConnectionError(f"{case_id} refused the connection after {seconds} s")
    return f"{case_id} done"


JOBS = {
    "C-1002": lambda: case("C-1002", 0.01),
    "C-1004": lambda: case("C-1004", 0.05, fail=True),
    "C-1005": lambda: case("C-1005", 2.0),  # would take two seconds
}


async def main() -> None:
    print("A. plain gather: the first error is raised and the other two results are not returned")
    try:
        await asyncio.gather(*(make() for make in JOBS.values()))
    except ConnectionError as error:
        print("  ", error, "and nothing else came back")

    print("B. TaskGroup: the first error cancels its siblings and is raised as an ExceptionGroup")
    try:
        async with asyncio.TaskGroup() as group:
            tasks = {key: group.create_task(make()) for key, make in JOBS.items()}
    except* ConnectionError as errors:
        print("  ", errors.exceptions[0], "; C-1005 was cancelled:", tasks["C-1005"].cancelled())

    print("C. run_bounded: one outcome per case_id, whatever happened (overall deadline 0.3 s)")
    start = time.perf_counter()
    outcomes = await run_bounded(JOBS, limit=3, overall_timeout=0.3)
    for key, o in outcomes.items():
        what = o.value if o.status == "OK" else type(o.error).__name__
        print(f"   {key} {o.status:<9} {what}")
    print(f"   returned after {time.perf_counter() - start:.2f} s, not 2.0")


asyncio.run(main())
````

▶ `python scratch/s6_compare.py` 👀
```text
A. plain gather: the first error is raised and the other two results are not returned
   C-1004 refused the connection after 0.05 s and nothing else came back
B. TaskGroup: the first error cancels its siblings and is raised as an ExceptionGroup
   C-1004 refused the connection after 0.05 s ; C-1005 was cancelled: True
C. run_bounded: one outcome per case_id, whatever happened (overall deadline 0.3 s)
   C-1002 OK        C-1002 done
   C-1004 FAILED    ConnectionError
   C-1005 CANCELLED CancelledError
   returned after 0.30 s, not 2.0
```
- **A. plain `gather`:** the first error is raised; the good answer of `C-1002` was thrown away because of one failure.
- **B. `TaskGroup`:** the first error cancels its siblings and raises an `ExceptionGroup`. Right when **all** the work must succeed together; the wrong tool for a batch where each case is separate.
- **C. `run_bounded`:** every case came back with its own outcome, in 0.30 s, not 2.0.

## Step 3: a test caught a real bug

The first version of `run_bounded` called `asyncio.wait` with an **empty set** when there was nothing to run, and asyncio refuses an empty set. The test was written first and failed. Then we added the guard line `if not jobs: return {}`.

```bash
python -m pytest -q tests/test_concurrency.py -k "nothing_to_run"
```
👀 **Before the guard:** `ValueError: Set of Tasks/Futures is empty.` · `1 failed, 17 deselected in 0.22s`
👀 **After the guard:** `1 passed, 17 deselected in 0.24s`

> **Say it directly:** a Friday batch where every case is cached would have crashed on a day with nothing to do. Edge cases like this are where concurrent code breaks.

```bash
python -m pytest -q tests/test_concurrency.py -k "run_bounded or failing_job or job_timeout or deadline or blocking or rate_gate or gate_set"
```
👀 `8 passed, 10 deselected in 0.91s`

**Transition.** We have the pieces: pulls that wait together, a runner that keeps the mapping, and an event loop. Now the part of the Workbench that is slowest: the model calls.

---

# Section 7: Model calls together, plan first then run (min 74 to 90)

🧠 **Idea.** The model calls are where the time goes, so this is where concurrency earns its place. But the Class 8 rules still hold: skip short notes, reuse cached successes, stop at the call cap, retry with backoff, write a usage record for every call, keep the source note id on every suggestion. If every call decides those things *for itself*, two calls race for the last place under the cap and **the answer changes from run to run**. So: **decide first, in order, in plain Python. Then run only what needs a call.**

> **New word: bounded concurrency.** A fixed upper limit on how many calls are in flight at once. Work above the limit waits its turn. (A car park with eight spaces: the ninth car waits at the barrier, not in the road.) In the Workbench: `max_concurrency = 8`; the semaphore inside `run_bounded` enforces it.

🧪 **Warm-up 7a: plan first, run second, verify last.** Job: "is n even?", with a cache and a cap of three paid calls. Run it three times: **the same answer every time**, because the cap was handed out in order *before* any waiting.

*File: `TeachingScripts/basics/b6_plan_run.py`*

````python
"""Warm-up 6: plan first, run second, verify last. Job: is n even? (with a cache and a cap)."""

import asyncio
import random

CACHE = {4: True}  # numbers we already answered earlier
CAP = 3  # we may pay for only three real calls


def plan(n: int, budget: dict[str, int]):
    """Decide EVERYTHING that needs no waiting. Plain Python, in order, never awaits."""
    if n < 0:
        return "skipped: negative"  # decision 1: not worth a call
    if n in CACHE:
        return CACHE[n]  # decision 2: we already know
    if budget["left"] == 0:
        return "refused: cap reached"  # decision 3: no room under the cap
    budget["left"] -= 1  # take a place NOW, in order: so the cap is the same on every run
    return None  # None means: this one needs a real call


async def call(n: int) -> bool:
    await asyncio.sleep(random.uniform(0, 0.05))  # calls finish in a random order
    return n % 2 == 0


def verify(numbers: list[int], slots: list) -> None:
    assert len(slots) == len(numbers), "something was lost or doubled"
    for n, answer in zip(numbers, slots):
        if isinstance(answer, bool):
            assert answer == (n % 2 == 0), f"answer for {n} belongs to someone else"


async def run_once() -> list:
    numbers = [-1, 4, 1, 2, 3, 6, 8]
    budget = {"left": CAP}
    slots: list = [None] * len(numbers)  # one slot per number, in the original order
    waiting: dict[int, int] = {}  # slot position -> the number that needs a call
    for position, n in enumerate(numbers):  # PLAN, in order
        planned = plan(n, budget)
        if planned is None:
            waiting[position] = n
        else:
            slots[position] = planned
    answers = await asyncio.gather(*(call(n) for n in waiting.values()))  # RUN, together
    for position, answer in zip(waiting, answers):  # put each answer into ITS slot
        slots[position] = answer
    verify(numbers, slots)  # VERIFY
    return slots


for attempt in (1, 2, 3):
    print(f"run {attempt}:", asyncio.run(run_once()))
````

▶ `python b6_plan_run.py` 👀
```text
run 1: ['skipped: negative', True, False, True, False, 'refused: cap reached', 'refused: cap reached']
run 2: ['skipped: negative', True, False, True, False, 'refused: cap reached', 'refused: cap reached']
run 3: ['skipped: negative', True, False, True, False, 'refused: cap reached', 'refused: cap reached']
```
Slots, a `waiting` dictionary keyed by slot position, `gather`, `verify`. That is the whole shape of `suggest_many`.

🧪 **Warm-up 7b: use ordinary blocking code from async code.** A real client library blocks. `run_in_executor` hands it to a thread and gives back something awaitable (this is `threaded()` in `async_ai.py`).

*File: `TeachingScripts/basics/b8_bridge.py`*

````python
"""Warm-up 8: use ordinary blocking code from async code, by running it on a thread."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor


def is_even_blocking(n: int) -> bool:
    time.sleep(0.2)  # a normal function that blocks, like a real client library does
    return n % 2 == 0


async def main() -> None:
    loop = asyncio.get_running_loop()
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=5) as pool:
        # run_in_executor hands the blocking call to a pool thread and gives back something awaitable
        jobs = [loop.run_in_executor(pool, is_even_blocking, n) for n in range(5)]
        answers = await asyncio.gather(*jobs)
    print(answers, f"{time.perf_counter() - start:.2f} s (five 0.2 s waits, overlapped)")


asyncio.run(main())
````

▶ `python b8_bridge.py` 👀 `[True, False, True, False, True] 0.21 s (five 0.2 s waits, overlapped)`

## The whole file: `src/meridian_workbench/async_ai.py` 🛠

You type the short excerpts below during class and paste the long file from the Final directory. Read it in this order: `SuggestRequest` / `Answer` → `plan_request` → `AsyncGateway.call` → `ask` → `verify_alignment` → `suggest_many` → `suggest_batch`.

*File: `src/meridian_workbench/async_ai.py` (with teaching comments)*

````python
"""Ask the model about many notes at once, under a bound, and keep every answer with its case.

The plan is simple. First, in plain Python and in order, decide for every note whether it needs a
call at all (too short, already cached, over the cap). Then run only the notes that do need a
call, at most `limit` at a time, spaced out by a RateGate. At the end, check that answer n still
belongs to request n. A failure of one case is that case's status; it never stops the others.

get_suggestion (ai_client.py) is untouched. It is the one-after-another path, and the fallback.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from meridian_workbench.ai_client import (
    CAP_REACHED,
    MODEL_DECLINED,
    CallBudget,
    SuggestionCache,
    _status,
    _unavailable,
    build_prompt,
    build_repair_prompt,
    cache_key,
    interpret_reply,
)
from meridian_workbench.aio import CANCELLED, FAILED, OK, JobOutcome, RateGate, run_bounded
from meridian_workbench.config import Settings
from meridian_workbench.contracts import NOT_JSON
from meridian_workbench.domain import (
    CallMetadata,
    CaseSuggestion,
    SourceEvidence,
    SuggestionStatus,
)
from meridian_workbench.eligibility import skip_reason
from meridian_workbench.errors import ReconciliationError
from meridian_workbench.gateway import Caller, CallTrace, record_trace
from meridian_workbench.llm_client import (
    LlmError,
    LlmRateLimited,
    LlmReply,
    LlmTimeout,
)
from meridian_workbench.logs import RunLogger
from meridian_workbench.retry import RETRYABLE, backoff_delay

# NOTE: an async caller is a function that returns something you can `await`.
AsyncCaller = Callable[[str, Settings], Awaitable[LlmReply]]

UNEXPECTED = "unexpected error: "  # followed by the error's class name, never its message
DEADLINE_REACHED = "not finished: the deadline for this batch passed"


# NOTE: the case id travels WITH the note from start to finish. That is the first defence against
#   mix-ups.
@dataclass(frozen=True)
class SuggestRequest:
    """One question for the model. The case id travels with it from start to finish."""

    case_id: str
    note: SourceEvidence


@dataclass(frozen=True)
class Answer:
    request: SuggestRequest
    suggestion: CaseSuggestion
    latency_ms: int


# NOTE: a bridge. It lets ordinary blocking code (a real client library) be awaited, by running
#   each call on a pool thread.
def threaded(caller: Caller, pool: ThreadPoolExecutor) -> AsyncCaller:
    """Let an ordinary (blocking) model caller be awaited: each call runs on a pool thread."""

    async def run(prompt: str, settings: Settings) -> LlmReply:
        # NOTE: hand the blocking call to a thread; the event loop stays free meanwhile.
        return await asyncio.get_running_loop().run_in_executor(pool, caller, prompt, settings)

    return run


# NOTE (Section 7, Step 2): the same retry rule as Class 8's ModelGateway, but every wait is an
#   await.
class AsyncGateway:
    """The async door to the model: the same retry rule, trace and log line as ModelGateway.

    Two differences. A wait is an await, so other calls go on while this one waits. And every
    attempt, including a retry, passes the RateGate first, because a retry is a new request.
    """

    def __init__(
        self,
        settings: Settings,
        acaller: AsyncCaller,
        *,
        gate: RateGate,
        logger: RunLogger | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings
        self.acaller = acaller
        self.gate = gate
        self.logger = logger
        self.rng = rng or random.Random()
        self.traces: list[CallTrace] = []

    async def _once(self, prompt: str) -> LlmReply:
        try:
            # NOTE: a timeout per ATTEMPT.
            async with asyncio.timeout(self.settings.timeout_seconds):
                return await self.acaller(prompt, self.settings)
        except TimeoutError as error:  # our clock ran out: say it with our own name
            raise LlmTimeout("no reply within the timeout") from error

    async def call(self, prompt: str, *, purpose: str = "suggest") -> LlmReply:
        s = self.settings
        attempts, outcome = 0, "OK"
        reply: LlmReply | None = None
        start = time.perf_counter()
        try:
            for attempt in range(1, s.retry_max_attempts + 1):
                attempts = attempt
                try:
                    # NOTE: every attempt, a retry included, passes the RateGate first.
                    await self.gate.wait()
                    reply = await self._once(prompt)
                    break
                except RETRYABLE as error:
                    if attempt == s.retry_max_attempts:
                        raise
                    # NOTE: the same back-off rule as Class 6: wait longer after each failure,
                    #   with a little randomness.
                    delay = backoff_delay(
                        attempt, s.retry_base_seconds, s.retry_cap_seconds, self.rng
                    )
                    print(
                        f"attempt {attempt} failed ({type(error).__name__}); waiting {delay:.2f}s"
                    )
                    # NOTE: await, not time.sleep: other calls go on while this one backs off.
                    await asyncio.sleep(delay)
        except BaseException as error:  # also a cancellation: the trace must not say OK
            outcome = type(error).__name__
            raise
        # NOTE: finally always runs (success, error or cancellation), so every call writes exactly
        #   one trace.
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000)
            trace = record_trace(
                s, self.logger, prompt, purpose, attempts, outcome, reply, latency_ms
            )
            self.traces.append(trace)
        assert reply is not None  # the loop either broke with a reply or raised
        return reply


# NOTE (Section 7, Step 1): the PLAN step. Plain Python, no await, one request at a time, in
#   order.
def plan_request(
    request: SuggestRequest, settings: Settings, cache: SuggestionCache, budget: CallBudget
) -> CaseSuggestion | None:
    """Everything decided in plain Python, before any waiting. None means: this one needs a call.

    The order is the Class 8 order: skip check, then cache, then the cap. It runs one request at a
    time and never awaits, so the cap is shared out in the order of the cases, the same way
    every run. Each request that needs a call takes one place from the cap here.
    """
    case_id, note = request.case_id, request.note
    # NOTE: decision 1: is the note too short to be worth a call?
    reason = skip_reason(note, settings.min_note_words)
    if reason:
        meta = CallMetadata("skipped", settings.model, settings.prompt_version, 0, 0, "skipped")
        return _status(case_id, note, meta, SuggestionStatus.ABSTAINED, reason)
    # NOTE: decision 2: was it already answered successfully before?
    cached = cache.get(cache_key(note, settings))
    if cached is not None:
        meta = CallMetadata(
            "cached",
            settings.model,
            settings.prompt_version,
            0,
            0,
            "cache",
            "reused from an earlier successful run",
        )
        return interpret_reply(cached, case_id, note, meta)
    # NOTE: decision 3: is there room under the call cap?
    # Taking a place HERE, in case order, is what makes the cap the same on every run.
    if not budget.take():
        return _unavailable(case_id, note, settings, CAP_REACHED)
    return None


def _meta_for(settings: Settings, reply: LlmReply, detail: str | None = None) -> CallMetadata:
    return CallMetadata(
        "live",
        reply.model,
        settings.prompt_version,
        reply.input_tokens,
        reply.output_tokens,
        reply.finish_reason,
        detail,
    )


# NOTE: ONE request that already has its place: call, read the reply, repair once, cache.
async def ask(
    request: SuggestRequest,
    settings: Settings,
    gateway: AsyncGateway,
    cache: SuggestionCache,
    budget: CallBudget,
) -> CaseSuggestion:
    """One request that already has its place: call, read the reply, repair once, and cache."""
    case_id, note = request.case_id, request.note
    try:
        reply = await gateway.call(build_prompt(note))
    # NOTE: a failure is a STATUS on this one case. It never crashes the batch.
    except LlmTimeout:
        reason = f"model timed out after {settings.retry_max_attempts} attempts"
        return _unavailable(case_id, note, settings, reason)
    except LlmRateLimited:
        reason = f"rate limited after {settings.retry_max_attempts} attempts"
        return _unavailable(case_id, note, settings, reason)
    except LlmError as error:
        return _unavailable(case_id, note, settings, str(error))

    if reply.finish_reason == "refusal":
        meta = _meta_for(settings, reply)
        return _status(case_id, note, meta, SuggestionStatus.INVALID_REPLY, MODEL_DECLINED)

    suggestion = interpret_reply(reply.text, case_id, note, _meta_for(settings, reply))
    if suggestion.status is SuggestionStatus.INVALID_REPLY and suggestion.reason == NOT_JSON:
        if not budget.take():  # a repair needs a place too; the first calls already hold theirs
            return suggestion
        try:
            fixed = await gateway.call(build_repair_prompt(reply.text), purpose="repair")
        except LlmError as error:
            return _unavailable(case_id, note, settings, f"repair attempt failed: {error}")
        reply = LlmReply(
            fixed.text,
            fixed.model,
            reply.input_tokens + fixed.input_tokens,
            reply.output_tokens + fixed.output_tokens,
            fixed.finish_reason,
        )
        meta = _meta_for(settings, reply, "one repair attempt used")
        suggestion = interpret_reply(reply.text, case_id, note, meta)
    if suggestion.status in (SuggestionStatus.OK, SuggestionStatus.ABSTAINED):
        cache.put(cache_key(note, settings), reply.text)  # only usable replies are kept
    return suggestion


# NOTE (Step 3): the proof after every batch. Answer n must belong to request n.
def verify_alignment(requests: Sequence[SuggestRequest], answers: Sequence[Answer]) -> None:
    """Answer n must belong to request n: same case, same note. Nothing lost, nothing doubled."""
    if len(answers) != len(requests):
        raise ReconciliationError(f"{len(requests)} requests but {len(answers)} answers")
    for position, (request, answer) in enumerate(zip(requests, answers, strict=True)):
        got = answer.suggestion
        if got.case_id != request.case_id or got.source_note_id != request.note.note_id:
            raise ReconciliationError(
                f"answer {position} is for {got.case_id}/{got.source_note_id}, "
                f"but request {position} was {request.case_id}/{request.note.note_id}"
            )


# NOTE: plan in order -> run in parallel -> verify. The whole idea of the class in one function.
async def suggest_many(
    requests: Sequence[SuggestRequest],
    settings: Settings,
    acaller: AsyncCaller,
    *,
    cache: SuggestionCache,
    budget: CallBudget,
    logger: RunLogger | None = None,
    limit: int | None = None,
    rng: random.Random | None = None,
    overall_timeout: float | None = None,
) -> list[Answer]:
    """One Answer per request, in the order of the requests, whatever order the calls finish in."""
    # NOTE: one slot per request, in request order. Each answer goes into ITS slot, whatever order
    #   the calls finish in.
    slots: list[Answer | None] = [None] * len(requests)
    waiting: dict[int, SuggestRequest] = {}
    for position, request in enumerate(requests):
        # NOTE: step 1: plan, one at a time, in order.
        planned = plan_request(request, settings, cache, budget)
        if planned is None:
            waiting[position] = request
        else:
            slots[position] = Answer(request, planned, 0)

    # NOTE: step 2: one gateway, and one job per request that still needs a call. The dict KEY is
    #   the slot position.
    gateway = AsyncGateway(
        settings, acaller, gate=RateGate(settings.requests_per_second), logger=logger, rng=rng
    )
    jobs = {
        position: partial(ask, request, settings, gateway, cache, budget)
        for position, request in waiting.items()
    }
    # NOTE: step 3: run only those jobs, at most `limit` at a time.
    outcomes = await run_bounded(
        jobs, limit=limit or settings.max_concurrency, overall_timeout=overall_timeout
    )
    # NOTE: step 4: put each outcome back into its own slot.
    for position, outcome in outcomes.items():
        request = waiting[position]
        slots[position] = Answer(
            request, _suggestion_of(outcome, request, settings), round(outcome.seconds * 1000)
        )

    answers = [slot for slot in slots if slot is not None]
    # NOTE: step 5: prove nothing was lost, doubled or misplaced.
    verify_alignment(requests, answers)
    return answers


# NOTE: turns ANY outcome into a suggestion, so a case is never lost.
def _suggestion_of(
    outcome: JobOutcome[int, CaseSuggestion], request: SuggestRequest, settings: Settings
) -> CaseSuggestion:
    if outcome.status == OK and outcome.value is not None:
        return outcome.value
    if outcome.status == CANCELLED:
        reason = DEADLINE_REACHED
    elif outcome.status == FAILED:
        reason = UNEXPECTED + type(outcome.error).__name__
    else:
        reason = f"{UNEXPECTED}{outcome.status}"
    return _unavailable(request.case_id, request.note, settings, reason)


# NOTE: the door for ordinary (non-async) code. asyncio.run starts the event loop, runs it to the
#   end, and stops it.
def suggest_batch(
    requests: Sequence[SuggestRequest],
    settings: Settings,
    *,
    caller: Caller,
    acaller: AsyncCaller | None,
    cache: SuggestionCache,
    budget: CallBudget,
    logger: RunLogger | None = None,
) -> list[Answer]:
    """The door for ordinary (non-async) code: run one batch of requests to the end.

    With no async caller given, the blocking `caller` runs on a pool of `max_concurrency` threads.
    asyncio.run starts a new event loop, so this cannot be called from inside a running loop.
    """
    pool = ThreadPoolExecutor(max_workers=settings.max_concurrency, thread_name_prefix="model")
    try:
        use = acaller or threaded(caller, pool)
        return asyncio.run(
            suggest_many(requests, settings, use, cache=cache, budget=budget, logger=logger)
        )
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
````

### Step 1: the plan step. Every decision before any waiting

- The order is the Class 8 order: **skip check, cache, then the cap.** It runs one request at a time and **never awaits**, so no other task can run in between. The cap is shared out in case order, the same way in every run.
- A request that needs a call takes its place from the cap here, *before* it waits. A repair attempt takes a place when it is needed, so if the cap runs out in the middle of a run, which case is repaired can change from run to run.
- Skipped notes, cache hits and refused requests never touch the model, the gate or the semaphore. They finish at once.

### Step 2: the async gateway. Same retry rule, one more door

- Each attempt waits at the `RateGate` first (Section 8), then runs under `asyncio.timeout`. **A retry is a new request, so it passes the gate again.**
- The retry rule, the backoff and the usage trace are the same as Class 8's `ModelGateway`. The trace-writing code moved into one module-level function, `record_trace`, that both gateways call (see [Appendix B](#appendix-b-the-other-diffs)), so there is one place to read.
- `except BaseException` here is deliberate: a **cancelled** call must not write an `OK` line into the log. The trace records the outcome by name, then the error goes on.
- Paste `RateGate` from `aio.py` and `tests/test_async_ai.py` from the Final directory now; read `RateGate` properly in Section 8.

### Step 3: run, then check alignment

- `slots` has one place per request, in request order. Plan results go into their place at once. The jobs go to `run_bounded` keyed by that position, and each outcome goes back into the same place.
- A job that fails for a reason nobody expected becomes that case's `UNAVAILABLE` suggestion, with the error's *class name*. A job cancelled at the deadline becomes `UNAVAILABLE` with the words "not finished". **The case is never lost.**
- `verify_alignment` checks that answer *n* has the same `case_id` **and** the same source note id as request *n*, and that none is missing or doubled. It runs after every batch. If it fails, the run stops with a `ReconciliationError`.
- The pipeline checks the `case_id` once more at the join, where an answer is attached to a result, because that is the last place a mix-up can still be stopped.

## The pipeline joins both paths (`src/meridian_workbench/pipeline.py`) 🛠

The one-by-one loop that used to sit inside `iter_results` is split into two small functions. `iter_results` chooses.

**Helpers extracted from the old loop**

````python
def _log_suggestion(
    logger: RunLogger | None,
    note: SourceEvidence,
    suggestion: CaseSuggestion,
    latency_ms: int | None,
) -> None:
    if not logger:
        return
    meta = suggestion.meta
    logger.log(
        "suggestion",
        source=note.note_id,
        status=str(suggestion.status),
        latency_ms=latency_ms,
        usage={"input": meta.input_tokens, "output": meta.output_tokens} if meta else None,
        # an abstain reason is written by the model and can paraphrase the note
        detail=None
        if suggestion.status is SuggestionStatus.ABSTAINED
        else suggestion.reason or (meta.detail if meta else None),
    )
````

````python
def _latest_note(context: CaseContext) -> SourceEvidence | None:
    return context.notes[-1] if context.notes else None  # the latest note wins
````

**The Class 8 path, unchanged in behaviour**

````python
def _results_one_by_one(
    batch: Sequence[CaseContext],
    settings: Settings,
    caller: Caller,
    logger: RunLogger | None,
    cache: SuggestionCache | None,
    budget: CallBudget | None,
) -> Iterator[dict[str, Any]]:
    """The Class 8 path: one case at a time, each model call finished before the next begins."""
    for context in batch:
        note = _latest_note(context)
        result = build_result(context.case, note, settings.batch_date)
        if result["needs_interpretation"] and note is not None:
            with timed() as timing:
                suggestion = get_suggestion(
                    context.case.case_id,
                    note,
                    settings,
                    caller=caller,
                    logger=logger,
                    cache=cache,
                    budget=budget,
                )
            result["suggestion"] = suggestion_to_dict(suggestion)
            _log_suggestion(logger, note, suggestion, timing.get("latency_ms"))
        yield result
````

**The Class 9 path**

````python
def _results_together(
    batch: Sequence[CaseContext],
    settings: Settings,
    caller: Caller,
    acaller: AsyncCaller | None,
    logger: RunLogger | None,
    cache: SuggestionCache,
    budget: CallBudget,
) -> Iterator[dict[str, Any]]:
    """The Class 9 path: the model questions of one batch are asked together, under a bound.

    Results are still yielded in the order of the cases. Each answer is matched to its result by
    case_id before it is attached, so a mix-up stops the run instead of reaching the report.
    """
    built: list[tuple[dict[str, Any], SourceEvidence | None]] = []
    requests: list[SuggestRequest] = []
    for context in batch:
        note = _latest_note(context)
        result = build_result(context.case, note, settings.batch_date)
        built.append((result, note))
        if result["needs_interpretation"] and note is not None:
            requests.append(SuggestRequest(context.case.case_id, note))
    answers = iter(
        suggest_batch(
            requests,
            settings,
            caller=caller,
            acaller=acaller,
            cache=cache,
            budget=budget,
            logger=logger,
        )
    )
    for result, note in built:
        if result["needs_interpretation"] and note is not None:
            answer = next(answers)
            if answer.suggestion.case_id != result["case_id"]:
                raise ReconciliationError(
                    f"a suggestion for {answer.suggestion.case_id} reached {result['case_id']}"
                )
            result["suggestion"] = suggestion_to_dict(answer.suggestion)
            _log_suggestion(logger, note, answer.suggestion, answer.latency_ms)
        yield result
````

**The chooser**

````python
def iter_results(
    intake: Intake,
    settings: Settings,
    caller: Caller,
    logger: RunLogger | None = None,
    budget: CallBudget | None = None,
    acaller: AsyncCaller | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield one result per case, as it is made. Nothing is kept after it is yielded.

    The suggestion cache is read once, and saved after every batch of cases and again if the
    run stops early, so answers already paid for are never lost. In live mode with
    max_concurrency above 1, the model questions of each batch are asked together (Class 9).
    """
    cache = None if settings.ai_mode == "recorded" else SuggestionCache(settings.cache_path)
    together = cache is not None and settings.max_concurrency > 1
    shared_budget = budget if budget is not None else CallBudget(0)
    contexts = iter_contexts(intake.iter_cases(), intake.notes, intake.shipments, intake.inventory)
    try:
        for batch in batched(contexts, settings.batch_size):
            if together and cache is not None:
                yield from _results_together(
                    batch, settings, caller, acaller, logger, cache, shared_budget
                )
            else:
                yield from _results_one_by_one(batch, settings, caller, logger, cache, budget)
            if cache:
                cache.flush()
    finally:
        if cache:
            cache.flush()
````

**`run_batch` and `run_intake` gain two optional parameters** (`acaller`, `pull_delays`), for `bench.py` and the tests: an awaitable model, and SIMULATED waits for the three sources. The pipeline itself never invents either. Full diff: [Appendix B](#appendix-b-the-other-diffs).

> **Switching it on is one setting.** With `max_concurrency = 1`, or in recorded mode, the pipeline takes the Class 8 path unchanged. **That is the fallback.**

**`config/settings.toml` (`[ai]` section)**
```toml
# Concurrency, used in live mode only (Class 9). Recorded runs ignore both.
# How many model calls may be in flight at once. 1 means one after another, the Class 8 way.
max_concurrency = 8
# How many model calls may START in one second. 0 means no pacing. Keep it below your provider's
# limit (config/limits.toml). A cap on calls in flight is not a cap on calls per second.
requests_per_second = 80
```

### Step 4: measure it

❓ **Pause and predict.** "315 calls of 0.04 s. Eight in flight. Roughly how long should the model part take? And what happens to the total when we turn pacing on at 80 starts per second?" → 315 / 8 × 0.04 ≈ 1.6 s, plus about 0.9 s of other work ≈ **2.5 s**. At 80 starts per second the 315 starts need at least 3.9 s, so the total will be **about 5**.

```bash
python -m meridian_workbench.bench --data scratch/export5k --mode live --latency --workers 3 --concurrency 8 --rps 80 --cap 0 --min-words 3
```
👀
```text
rows 4949  seconds 4.99
model calls 315, cache hits 0, skipped short 78, over the cap 0, usable suggestions 235
tokens in 55434, out 13003, cost 0.120449 USD (prices as of 2026-11-04, assumed)
per processed case 0.00002434, per usable suggestion 0.00051255
```
**Same calls, same tokens, same cost, same 235 usable suggestions as Section 1. Only the clock changed.**

Median of three runs each, 5,000-row export, simulated waits:

| Run | Seconds | Against one by one |
|---|---|---|
| One by one (Class 8) | 14.26 | 1.0× |
| Three sources at once, model calls one by one | 13.65 | 1.04× |
| Eight in flight, no pacing | 2.47 | 5.8× |
| Eight in flight, 80 starts per second | 4.99 | 2.9× |
| Same, with native async calls (`--native-async`, no thread per call) | 4.95 | 2.9× |

- Pulling the sources together saved 0.6 s of 14.26. **The model calls are what matters.** That is why we measured before we spent time on the sources.
- Eight in flight without pacing reached 2.47 s, but the simulated provider allows 100 starts per second and eight in flight at 0.04 s each starts about **200 per second**. That run is **not safe**. Section 8 shows what it costs.
- With pacing the run needs at least 315 / 80 = 3.9 s just to start the calls, plus about 1 s for the rest. That matches 4.99. **Pacing is the price of staying under the limit.**
- Native async and threads on a blocking caller gave the same time, because **the wait is the cost, not the thread**. Threads are the simpler path for a client library that is blocking.

| In flight | Seconds (3 workers, no pacing) |
|---|---|
| 1 | 13.60 |
| 2 | 7.28 |
| 4 | 4.04 |
| 8 | 2.44 |
| 16 | 1.63 |
| 32 | 1.26 |
| 64 | 1.18 |

Doubling the number in flight halved the time at first, then stopped paying. At 64 the run is 1.18 s: about 0.2 s of that is still model waiting; the rest is our own work and the wait of the slowest source, which no concurrency can remove. **That is the floor, and why more in flight is not always better.**

Add the new `bench.py` flags (`--workers`, `--concurrency`, `--rps`, `--latency`, `--native-async`) and `settings_for` in `tests/conftest.py`: see [Appendix B](#appendix-b-the-other-diffs).

### Step 5: prove that it changed nothing else

Run the 5,000-row export with the **default** controls (call cap 200, notes of at least 3 words) one by one, then at 8 in flight with 80 starts per second, and compare the files the reports are built from.

```bash
python -m meridian_workbench.bench --data scratch/export5k --mode live --latency --workers 1 --concurrency 1 --out scratch/out_one_by_one
python -m meridian_workbench.bench --data scratch/export5k --mode live --latency --workers 3 --concurrency 8 --rps 80 --out scratch/out_together
python scratch/s7_same.py scratch/out_one_by_one scratch/out_together
```
*File: `TeachingScripts/scratch/s7_same.py`*

````python
"""Compare the three report files of two runs, byte for byte: python scratch/s7_same.py A B"""

import hashlib
import sys
from pathlib import Path

FILES = ["attention_report.json", "quarantine.csv", "cost_report.json"]


def fingerprint(folder: Path, name: str) -> str:
    (path,) = folder.glob(f"batches/*/{name}")  # one batch folder per output folder
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


one, two = Path(sys.argv[1]), Path(sys.argv[2])
for name in FILES:
    a, b = fingerprint(one, name), fingerprint(two, name)
    print(f"{name:<24}{a:<18}{b:<18}{'IDENTICAL' if a == b else 'DIFFERENT'}")
````

👀
```text
attention_report.json     2d0ec51ba3a9       2d0ec51ba3a9       IDENTICAL
quarantine.csv            818c2322a6b1       818c2322a6b1       IDENTICAL
cost_report.json          a7c2750d84dd       a7c2750d84dd       IDENTICAL
```
- 9.47 s one by one against 3.41 s together. Both made **200 calls**, with 78 skipped as too short, 115 refused at the cap and 149 usable suggestions. The cap was shared out in case order in both runs, so the **same cases** were refused.
- **Byte for byte the same files is the strongest test that nothing was lost, doubled or misplaced.** A report that only *looks* right can hide a swap. A file hash cannot.
- The Class 6 fingerprints of the sample batch are unchanged too: `5e5608af0a58`, `c31809186d1b`, `2925b31c9343`. (Run `python scratch/prove.py` on the Final pack.)

```bash
python -m pytest -q tests/test_async_ai.py -k "mixed_up or byte_identical"
```
👀 `2 passed, 13 deselected in 0.36s`

❓ **Quiz 5.** Six cases `C-1000` to `C-1005` all have long, uncached notes; the call cap is 3. The calls then run 6 in flight in random order. Which cases get a model call?
A. The three whose calls finish first · B. Any three, the cap is checked inside the concurrent part · C. The three with the shortest notes · **D. `C-1000`, `C-1001`, `C-1002`, because the plan step hands out the cap in case order.**
*Tip:* point at the test `the_cap_is_shared_out_in_case_order`: it runs the batch twice and compares.

**Transition.** We moved the clock. Now we make sure that when the world misbehaves, the run still tells the truth: slow calls, a provider that says 429, and a deadline.

---

# Section 8: Timeouts, 429s and a pace (min 90 to 106)

🧠 **Idea.** Two things go wrong in production that never go wrong in a demo. One call is much slower than the others. And the provider says *too many requests*. Neither is a reason to lose a case or to hide it. **Both must come out as a status the reader can see.**

## Step 1: a slow call

Six cases. `C-1002` has a note that makes the stand-in model wait far longer than the attempt timeout (0.1 s here; the slow call takes 0.6 s). The batch must not wait for it.

*File: `TeachingScripts/scratch/s8_timeout.py`*

````python
"""A timeout stops the waiting, not the work. One note's model call hangs; the others finish."""

import threading
import time
from dataclasses import replace

from meridian_workbench.ai_client import CallBudget, SuggestionCache
from meridian_workbench.async_ai import SuggestRequest, suggest_batch
from meridian_workbench.config import load_settings
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.make_export import NOTES
from meridian_workbench.simulated import FlakyModel

settings = replace(
    load_settings(),
    ai_mode="live",
    api_key="demo-key",
    max_concurrency=4,
    timeout_seconds=0.1,  # how long one attempt may take
    retry_base_seconds=0.01,
    retry_cap_seconds=0.02,
    requests_per_second=0,
)
requests = [
    SuggestRequest(f"C-{1000 + i}", SourceEvidence(f"T-{i}", f"C-{1000 + i}", NOTES[i % 5]))
    for i in range(6)
]
model = FlakyModel({}, wait=0.0)
slow = FlakyModel({}, wait=0.6)  # every call to this one takes 0.6 s: longer than the timeout


def mixed(prompt, s):
    return (slow if "exactly: T-2\n" in prompt else model)(prompt, s)


cache = SuggestionCache(settings.output_dir / "t.json")
start = time.perf_counter()
answers = suggest_batch(
    requests, settings, caller=mixed, acaller=None, cache=cache, budget=CallBudget(0)
)
print(f"batch returned after {time.perf_counter() - start:.2f} s")
for a in answers:
    print(f" {a.suggestion.case_id} {a.suggestion.status.value:<12} {a.suggestion.reason or ''}")
print("threads still alive right after the batch:", threading.active_count() - 1)
time.sleep(1.0)
print("threads still alive one second later:    ", threading.active_count() - 1)
print("calls the slow note really received:", slow.calls["T-2"], "(one per attempt)")
````

▶ `python scratch/s8_timeout.py` 👀
```text
batch returned after 0.31 s
 C-1000 OK
 C-1001 OK
 C-1002 UNAVAILABLE  model timed out after 3 attempts
 C-1003 OK
 C-1004 OK
 C-1005 OK
threads still alive right after the batch: 3
threads still alive one second later:     0
calls the slow note really received: 3 (one per attempt)
```
(You will also see two `attempt N failed (LlmTimeout); waiting ...` lines: that is the retry rule talking.)

- The batch returned after 0.31 s. `C-1002` is `UNAVAILABLE` with the reason "model timed out after 3 attempts". **The slow case is visible, and the five good ones were not held back.**
- Three attempts were made, one per retry, and the slow note really received 3 calls. Each attempt had its own timeout.
- Right after the batch, **3 threads were still alive**. One second later, 0. This is the Section 3 point again: **the timeout stopped our waiting. The threads were still inside the stand-in model's sleep and finished by themselves.** A real client library should have its own timeout, set *below* ours, so that the thread ends too.

## Step 2: a provider that says 429

`config/limits.toml` records what the provider allows: **100 call starts per second** for `claude-haiku-5-5`, as of 2026-11-11. It is a classroom number. A real limit comes from the provider's dashboard and must be read from there before Friday.

| Word | One-line meaning |
|---|---|
| **Rate limit (HTTP 429)** | A rule on the provider's side that caps how many requests you may *start* in a period. Above it the provider answers 429 (too many requests) instead of the answer. (A turnstile that lets one person through each second.) |
| **Semaphore vs rate limit** | A semaphore limits how many calls are **in flight**. A rate limit counts how many **start**. They are different numbers; one does not give you the other. **Little's law:** starts per second ≈ in flight ÷ seconds per call. |

🧪 **Warm-up: a semaphore alone vs a semaphore plus a gate.** Forty calls of 0.05 s, 8 in flight in both runs. The semaphore alone starts about **156 calls a second**. Adding the gate holds it at about **48**.

*File: `TeachingScripts/basics/b7_gate.py`*

````python
"""Warm-up 6: a semaphore limits calls IN FLIGHT. A gate limits calls STARTED per second."""

import asyncio
import time


class Gate:
    """Hands out start times, one every 1/per_second seconds."""

    def __init__(self, per_second: float) -> None:
        self.interval = 1 / per_second
        self.next_start = 0.0

    async def wait(self) -> None:
        now = time.monotonic()
        start = max(now, self.next_start)  # when may I go?
        self.next_start = start + self.interval  # the next one goes one interval later
        if start > now:
            await asyncio.sleep(start - now)  # no await between the read and the write above


async def call(starts: list[float], gate: Gate | None) -> None:
    if gate:
        await gate.wait()
    starts.append(time.monotonic())
    await asyncio.sleep(0.05)  # the "call"


async def run(label: str, gate: Gate | None) -> None:
    starts: list[float] = []
    door = asyncio.Semaphore(8)  # 8 in flight, in BOTH runs

    async def one() -> None:
        async with door:
            await call(starts, gate)

    begin = time.monotonic()
    await asyncio.gather(*(one() for _ in range(40)))
    took = time.monotonic() - begin
    print(f"{label:<22} {took:5.2f} s   starts per second: {len(starts) / took:5.0f}")


async def main() -> None:
    await run("Semaphore(8) only", None)
    await run("Semaphore(8) + Gate(50)", Gate(per_second=50))


asyncio.run(main())
````

▶ `python b7_gate.py` 👀
```text
Semaphore(8) only       0.26 s   starts per second:   156
Semaphore(8) + Gate(50)  0.83 s   starts per second:    48
```
Slower, and clean. **That is the whole trade of Section 8.**

❓ **Pause and predict.** "The provider allows 100 starts per second. Each call takes 0.04 s. With 1, 8 and 16 in flight and no pacing, how many 429s?" → 1 in flight starts about 25/s: **none**. 8 starts about 200/s: **some**. 16 starts about 400/s: **many**.

*File: `TeachingScripts/scratch/s8_rate.py`*

````python
"""429s: a simulated provider that refuses more than 100 call STARTS per second."""

import json
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from meridian_workbench.config import load_settings
from meridian_workbench.pipeline import run_batch
from meridian_workbench.simulated import RateLimitedProvider, provider_limit

DATA = Path("scratch/export5k")
base = load_settings()
limit = provider_limit(base.model)
print(f"the simulated provider allows {limit} call starts per second\n")
print(f"{'in flight':>10} {'starts/s gate':>14} {'seconds':>9} {'429s':>6} {'usable':>8} {'rate limited':>13}")

for in_flight, gate in ((1, 0), (8, 0), (16, 0), (16, 80)):
    provider = RateLimitedProvider(limit)
    settings = replace(
        base,
        ai_mode="live",
        api_key="demo-key",
        output_dir=Path(tempfile.mkdtemp(prefix="rate-")),
        max_calls_per_run=0,  # the cap off, so it cannot hide anything
        min_note_words=3,
        source_workers=1,
        max_concurrency=in_flight,
        requests_per_second=gate,
    )
    start = time.perf_counter()
    summary = run_batch(DATA, settings, provider, provider.acall)
    took = time.perf_counter() - start
    folder = settings.output_dir / "batches" / summary["batch_id"]
    report = json.loads((folder / "attention_report.json").read_text(encoding="utf-8"))
    suggestions = [r["suggestion"] for r in report if r["suggestion"]]
    usable = sum(1 for s in suggestions if s["status"] == "OK")
    limited = sum(1 for s in suggestions if (s["reason"] or "").startswith("rate limited"))
    print(
        f"{in_flight:>10} {'off' if not gate else gate:>14} {took:>9.2f} "
        f"{provider.rejected:>6} {usable:>8} {limited:>13}"
    )
````

▶ `python scratch/s8_rate.py` (about 25 to 35 s; it prints `attempt N failed (LlmRateLimited); waiting ...` lines too) 👀
```text
the simulated provider allows 100 call starts per second

 in flight  starts/s gate   seconds   429s   usable  rate limited
         1            off     13.31      0      235             0
         8            off      3.64     20      235             0
        16            off      3.76     77      231             6
        16             80      4.62      0      235             0
```
- **1 in flight:** 13.31 s, no 429s, 235 usable. Slow and safe.
- **8 in flight, no pacing:** 3.64 s and **20 429s**. The retry rule absorbed them, so all 235 are still usable. **This is the dangerous middle: the run looks fine, and the provider has seen you break its rule 20 times.**
- **16 in flight, no pacing:** 3.76 s and 77 429s. 6 cases ran out of retries and were marked rate limited, so only 231 are usable. **Going faster made the result worse, and no faster.**
- **16 in flight with the 80 starts-per-second gate:** 4.62 s, **0 429s**, 235 usable. A little slower, and clean.
- The 429 counts vary between runs because timing varies (on a laptop we saw 35 and 94 for 8 and 16 in flight). **Read the shape, not one number.**
- We chose 80, not 100, so there is room for jitter and for other users of the same key.

## Step 3: the gate (`RateGate`, already in `aio.py`)

Show it again, alone. It is nine lines.

````python
class RateGate:
    """Spaces out the START of calls: never more than `per_second` starts on average.

    A semaphore limits how many calls are in flight. This limits how many calls begin. A
    requests-per-minute limit is about the second thing, so a semaphore alone cannot keep you
    under it. per_second = 0 switches the gate off.
    """

    def __init__(self, per_second: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.interval = 1.0 / per_second if per_second > 0 else 0.0
        self._clock = clock
        self._next_start = 0.0

    async def wait(self) -> None:
        if not self.interval:
            return
        now = self._clock()
        start = max(now, self._next_start)
        self._next_start = start + self.interval  # no await between the read and this write
        if start > now:
            await asyncio.sleep(start - now)
````

- It keeps **one number**: the earliest time the next call may start. Each caller takes that time and moves it forward by one interval (1 / 80 = 12.5 ms), then sleeps until its own time.
- **There is no lock because there is no `await` between the read and the write.** On one event loop nothing else runs in between. This is a place where asyncio is simpler than threads, and it holds only as long as no `await` is added there. **Say that out loud.**
- A rate of 0 switches the gate off. The gate spaces starts. It does not make a retry free: the retry goes through the gate again.

## Step 4: the guard tests

```bash
python -m pytest -q tests/test_async_ai.py
```
👀 `15 passed in 1.95s`

| Test | What it keeps from breaking |
|---|---|
| `every_answer_stays_with_its_own_case` | No answer beside the wrong case, with a jittery model |
| `the_concurrent_path_gives_the_same_answers...` | One by one and together give equal suggestions |
| `only_eligible_notes_reach_the_model` | Short notes and cached notes never cost a call |
| `a_cached_success_is_reused_and_a_new_one_is_saved` | Only usable replies enter the cache |
| `a_rate_limited_case_is_unavailable_and_visible...` | A 429 is a status on one case, not a crash |
| `calls_in_flight_never_pass_the_limit` | The bound is real |
| `a_semaphore_alone_cannot_keep_a_run_under...` | Why the gate exists |
| `a_deadline_keeps_finished_answers...` | Partial results, with the rest named |
| `a_mixed_up_answer_is_caught_before...` | `verify_alignment` stops a swap |
| `a_whole_batch_is_byte_identical_at_one_and_at_eight` | The end-to-end proof |

❓ **Quiz 6.** A provider allows 100 call starts per second. Each call takes 0.04 s. You run them behind a semaphore of 16 with no other pacing.
A. No 429s, 16 is smaller than 100 · B. No 429s, a semaphore also limits starts per second · **C. About 400 starts per second, so many 429s, although only 16 calls are in flight** · D. Exactly 100 starts per second, the provider slows you down.
*Tip:* draw 16 slots on the board, each emptied every 0.04 s, and count how many are refilled in a second: 16 ÷ 0.04 = 400.

**Transition.** We have the numbers, the safeguards and the proof. Time to put it in the words a client reads.

---

# Section 9: The recommendation (min 106 to 120)

🧠 **Idea.** A client does not read your code. They read a recommendation. A good one has **five parts**: what it **gains** (measured), what it **costs**, how it **fails**, what you **give up**, and how to **go back**. Write it from numbers you have, not from numbers that sound good.

## Step 1: what changed, in one table

| Area | Class 8 | Class 9 |
|---|---|---|
| Three source pulls | One after another | Together, under a timeout, each under its name (`sources.py`) |
| Model calls | One at a time | Up to 8 in flight, at most 80 starts per second (`async_ai.py`, `aio.py`) |
| Skip, cache, cap decisions | Inside each call | In a plan step, one at a time in case order |
| Failures | A status per case | Same, and a timeout or a cancellation is a status too |
| Mix-up protection | Not needed | `verify_alignment` after every batch and a `case_id` check at the join |
| Fallback | None needed | `max_concurrency = 1` and `workers = 1` |

## Step 2: the finding at Friday size

The 20,000-row export is the size of a Friday batch. With simulated waits, the call cap off (`--cap 0`) and notes under three words skipped:

```bash
python -m meridian_workbench.bench --data scratch/export --mode live --latency --workers 1 --concurrency 1 --cap 0 --min-words 3 --out scratch/fri_one
python -m meridian_workbench.bench --data scratch/export --mode live --latency --workers 3 --concurrency 8 --rps 80 --cap 0 --min-words 3 --out scratch/fri_together
python scratch/s7_same.py scratch/fri_one scratch/fri_together
```

| Measure | One by one | Together (3 workers, 8 in flight, 80/s) |
|---|---|---|
| Run time, first run | 53.96 s | 18.72 s |
| Run time, second run | 53.92 s | 18.63 s |
| Model calls | 1,258 | 1,258 |
| Usable suggestions | 943 | 943 |
| Cost (assumed prices) | 0.481981 USD | 0.481981 USD |
| Cost per usable suggestion | 0.00051111 USD | 0.00051111 USD |
| Reports (attention, quarantine, cost) | `8d48dce6ab61`, `42700b0e9081`, `86b2b75d7c2e` | IDENTICAL, all three |

- **About 2.9× faster:** 53.9 over 18.7 s. The gate sets the floor: 1,258 / 80 = 15.7 s just to start the calls.
- **The cost did not change, because the calls did not change.** Concurrency buys time, not money. If a client hopes to save cost, this is not the tool.
- **Overhead:** more code (about 430 lines in `aio.py` and `async_ai.py`), a harder-to-read failure mode (a swap that does not crash), and a rate limit to know and keep up to date.
- With **no waiting** to hide (the instant demo model, no simulated latency) there is **no gain at all**: with 20,000 rows one in flight took 1.40 to 1.63 s and eight in flight 1.70 to 1.89 s, a little slower. Peak memory did not change: 22.2 MB recorded, 22.3 MB live at one in flight, 22.4 MB at eight. Recorded mode ignores `max_concurrency`.

> **What is simulated.** Every wait: the three source waits, the 0.04 s model wait, the 100-per-second limit and the injected faults. Prices are assumed and dated 2026-11-04. The real figures to replace them with are the **real latency** of the model call, the **real limit on your key** and the **real price**. As arithmetic only, not measured: with a real call of 1 s, 8 in flight gives about 8 calls per second, so 1,258 calls would take about 157 s instead of about 21 minutes. At 80 per second you would need about 80 in flight.

## Step 3: the memo

> "We recommend running the three source pulls together and running the model calls with at most 8 in flight, paced at 80 starts per second. On a Friday-size export of 20,000 rows, the run fell from about 54 seconds to about 19 with simulated waits, with the same 1,258 calls, the same cost and byte-identical reports. The overhead is more code and one more number to maintain: the provider's rate limit. If a call fails or times out, that case is marked unavailable with its reason, and the other cases finish. If the deadline passes, finished answers are kept and the rest are named. We give up some speed to stay under the limit: without pacing we measured 20 to 85 rate-limit errors and up to 8 lost cases. If anything looks wrong, set `max_concurrency` to 1 and `workers` to 1, and the system behaves as it did last week. Before Friday we need two real numbers from you: the real latency of a call on your key, and the real limit."

## Step 4: weak or strong

| Weak | Strong |
|---|---|
| "It is much faster now." | "54 seconds to 19 on 20,000 rows, with simulated waits, same calls, same cost." |
| "Concurrency is risky." | "The risk is an answer beside the wrong case. We check it after every batch and compared the reports byte for byte." |
| "We used 8 workers." | "8 in flight, paced at 80 starts per second, gave no 429s and no lost cases; the same 8 in flight without pacing started about 200 calls per second and drew 20 to 36 429s." |
| "It will fall back if needed." | "Two settings, `max_concurrency = 1` and `workers = 1`, give last week's behaviour." |

❓ **Pause and predict.** Ask each learner to rewrite **one weak sentence of their own from this week** into a strong one, with a number and a name.

### Wrap-up (say these six lines)

1. **Name the wait before you choose a tool.** Waiting: threads or asyncio. Computing: processes, if the work per item is large.
2. **A timeout stops the waiting, not always the work.** A thread cannot be stopped from outside. A coroutine can be cancelled at its `await`.
3. **Keep every result under its key.** Never pair results with cases by position after a concurrent step.
4. **A semaphore bounds work in flight. A gate paces starts. A rate limit needs the gate.**
5. **Plan in order, run in parallel, verify after.** Prove equivalence with identical files, not with a look.
6. **Say it with a number, an overhead, a failure behaviour, a trade-off and a fallback.**

**Homework:** the Class 9 Homework is due before the next class. It uses the same ideas on small pure functions: keyed outcomes, a bounded runner and a pace. In the next class we take the Workbench to the next stage, so **keep `max_concurrency` and `workers` in your settings file.**

Finish the repository work: set `version = "0.8.0"` in `pyproject.toml`, add the README section "Waiting in parallel: threads, processes, asyncio (Class 9)", add `docs/concurrency.md`, and add the eleven new terms to `docs/terminology.md` (full text in [Appendix A](#appendix-a-every-file-that-changed-starter-to-final)).

---

## Appendix A: every file that changed (Starter to Final)

| Section | File | Change |
|---|---|---|
| 3 | `src/meridian_workbench/sources.py`, `tests/test_concurrency.py` | **New.** `PullOutcome`, `pull_sequential`, `pull_threaded`, `pull`, `pull_lookups`; the first seven checks |
| 3 | `pipeline.py`, `config.py`, `config/settings.toml` | `run_intake` pulls the three lookups with `pull_lookups`; settings `source_workers`, `pull_timeout_seconds`; a `[sources]` section |
| 4 | `src/meridian_workbench/procs.py` | **New.** `signatures_sequential`, `signatures_parallel` (a process pool) |
| 6 | `src/meridian_workbench/aio.py` | **New.** `JobOutcome`, `run_bounded`: a keyed, bounded, cancellable runner |
| 7 | `async_ai.py`, `gateway.py` | **New** `async_ai.py`: `plan_request`, `AsyncGateway`, `ask`, `suggest_many`, `verify_alignment`, `suggest_batch`. `gateway.py` gains `record_trace`, shared by both doors |
| 7 | `pipeline.py`, `config.py`, `config/settings.toml`, `bench.py`, `tests/conftest.py` | `iter_results` can ask a batch together; settings `max_concurrency`, `requests_per_second`; bench flags `--workers`, `--concurrency`, `--rps`, `--latency`, `--native-async`; `settings_for` switches both controls off |
| 8 | `aio.py` (`RateGate`), `tests/test_async_ai.py` | `RateGate`; 15 checks that nothing is lost, doubled or misplaced and that failures stay visible |
| 9 | `pyproject.toml`, `README.md`, `docs/concurrency.md`, `docs/terminology.md` | Version 0.8.0; a README section; a one-page guide with the measured numbers; eleven new terms |

Expected result of the Final directory: **220 passed, 1 xfailed** (starter: 187 passed, 1 xfailed, so **33 new checks**: 18 in `test_concurrency.py` and 15 in `test_async_ai.py`).

### `pyproject.toml`
```diff
-version = "0.7.0"
+version = "0.8.0"
```

### `README.md` (changes)
```diff
-Success looks like `187 passed, 1 xfailed`, `Success: no issues found in 61 source files` and `All checks passed!`.
+Success looks like `220 passed, 1 xfailed`, `Success: no issues found in 69 source files` and `All checks passed!`.
```
Six new rows in the file map:
```text
    sources.py            pull the three lookup sources at the same time; every outcome kept by name (Class 9)
    procs.py              one CPU-heavy transform on a pool of processes (Class 9)
    cpu_work.py           the CPU-heavy stand-in transform: repeated hashing (Class 9)
    aio.py                run_bounded (a keyed, bounded, cancellable runner) and RateGate (Class 9)
    async_ai.py           ask many notes at once: plan, run under a bound, check every answer (Class 9)
    simulated.py          SIMULATED waits, a rate-limited model and a flaky model for demos (Class 9)
```
and a new README section:

````markdown
## Waiting in parallel: threads, processes, asyncio (Class 9)

Class 9 made the Workbench faster where it waits, without changing a trusted output. On the sample batch the three fingerprints are the same as before.

- **Two kinds of slow.** A program waits (network, disk) or it computes. Threads and asyncio help with waiting. A process pool helps with computing. Threads do not speed up computing, because of the GIL. `docs/concurrency.md` has the measured numbers.
- **Source pulls.** `sources.py` pulls notes, shipments and inventory at the same time when `[sources] workers` is above 1. Every pull is logged (`pull` lines in `run.log.jsonl`). If a pull fails, the first failure in the fixed order notes, shipments, inventory is raised, so the same input always stops with the same error. The sources here are local files, so the gain is small; the setting is for sources that wait.
- **Model calls.** In live mode with `[ai] max_concurrency` above 1, the model questions of each batch are asked together. Only notes that need a call are sent: the skip check, the cache and the call cap are applied first, in plain Python, in the order of the cases. Retries, cached successes, source note IDs and token usage are kept. `max_concurrency = 1` gives the Class 8 path.
- **In flight is not per second.** `max_concurrency` limits calls in flight. `requests_per_second` limits calls that start in one second. A provider's rate limit is about the second. Keep it below your provider's limit (`config/limits.toml`, a dated assumption).
- **Nothing lost, nothing doubled, nothing misplaced.** Every answer is checked against its request (same case_id, same note ID) before it is used. A failure of one case is that case's status (`UNAVAILABLE` with a reason); the others finish. The same input gives the same `attention_report.json` bytes at one call in flight and at eight.
- **Simulated waits.** `simulated.py` waits on a clock because a classroom has no network to wait on. Every number measured with `--latency` is labelled simulated. Read ratios, not seconds.

```
python -m meridian_workbench.bench --data scratch/export --mode live --latency --workers 3 --concurrency 8 --rps 80
python -m meridian_workbench.bench --data scratch/export --mode live --latency --concurrency 1 --workers 1
```
````

### `docs/concurrency.md` (new file, in full)
*File: `docs/concurrency.md`*

````markdown
# Waiting in parallel (Class 9)

Measure what the program is waiting for before you choose a tool. The same change helps one kind of work and does nothing for another.

## Which tool for which wait

| The slow part is | Example here | Tool | Why |
|---|---|---|---|
| Waiting on a network or a disk, a few independent things | The three source pulls | `ThreadPoolExecutor` (`sources.py`) | A waiting thread lets go of the interpreter, so the others run |
| Waiting on very many calls, one event loop | Model calls under a bound | `asyncio` with a semaphore (`aio.py`, `async_ai.py`) | A task that awaits costs far less than a thread |
| Computing, one core busy | `note_signature` (`cpu_work.py`) | `ProcessPoolExecutor` (`procs.py`) | Each process has its own interpreter and its own GIL |
| Computing, in threads | Parsing the three files | Nothing: it did not help | The GIL lets one thread run Python code at a time |

## What was measured (one cloud machine, 2 cores, Python 3.11; yours will differ)

SIMULATED waits: sources wait 0.30, 0.40 and 0.25 seconds; a model call waits 0.04 seconds (see `simulated.py`). Read the ratios, not the seconds.

| Run (4,949 rows, 315 model calls) | Seconds |
|---|---|
| One by one (1 worker, 1 call in flight) | 14.27, 14.25, 14.26 |
| Sources at once, model calls one by one | 13.65, 13.66, 13.62 |
| Sources at once, 8 calls in flight, no pacing | 2.45, 2.48, 2.47 |
| Sources at once, 8 calls in flight, 80 starts per second | 4.99, 4.95, 5.01 |

More calls in flight help less each time: 1 in flight 13.6 s, 2 gives 7.3, 4 gives 4.0, 8 gives 2.4, 16 gives 1.6, 32 gives 1.3, 64 gives 1.2. The rest is work that does not wait.

## What it costs

- With no wait to hide (the instant demo model, 19,794 rows, five runs each), 8 calls in flight were slower, not faster: 1.70 to 1.89 s against 1.40 to 1.63 s.
- On local files, three source threads gave no gain (recorded mode, five runs each): 1.25 to 1.46 s against 1.29 to 1.39 s, ranges that overlap. Parsing is computing. Use `[sources] workers = 1` for local files, and more for sources that wait.
- A process pool pays to start and to pickle. For tiny items it was 3 to 5 times slower than one process; for 100,000 hash rounds per item it was 2 times faster on 2 cores. `chunksize` removes most of the pickling cost.
- Peak Python memory did not change: 22.2 MB recorded, 22.3 MB and 22.4 MB live at 1 and 8 in flight.

## Failure behaviour

- A failed pull is an outcome with its name. The first failure in the order notes, shipments, inventory is raised after all pulls are logged.
- A model call that times out or is rate limited is retried (attempts are counted and each attempt passes the rate gate). If it still fails, that case is `UNAVAILABLE` with a reason. The other cases finish.
- A timeout stops the waiting, not the work: a thread cannot be stopped from outside.
- An unexpected error in one case becomes that case's status (`unexpected error: <class>`). The one-by-one path would stop the run instead.
- With a call cap, every request that needs a call takes its place first, in case order. A repair call uses what is left.

## Fallbacks

- `[ai] max_concurrency = 1` and `[sources] workers = 1` give the Class 8 behaviour exactly.
- `get_suggestion` was not rewritten. It is still the one-by-one path, and the reference the concurrent path is tested against.
````

### `docs/terminology.md`: eleven new rows
| Term | Meaning | Where |
|---|---|---|
| I/O-bound | A job whose time goes to waiting for a network or a disk. More waiting at once makes it faster. | the three source pulls, one model call |
| CPU-bound | A job whose time goes to computing. Only more cores make it faster. | `note_signature` in `cpu_work.py` |
| GIL | The lock that lets one thread at a time run Python code in one process. A waiting thread lets it go; a computing thread does not. | why threads speed up pulls but not parsing |
| Thread pool | A fixed set of threads that take jobs from a queue. `submit` gives a future; `map` gives results in submit order; `as_completed` gives them in finish order. | `pull_threaded` in `sources.py` |
| Process pool | A set of separate Python processes. Each has its own GIL, and every argument and result is pickled. | `signatures_parallel` in `procs.py` |
| Event loop | The one thread that runs every task of an asyncio program, one at a time, switching at each `await`. | `asyncio.run` in `suggest_batch` |
| Coroutine | What calling an `async def` gives back. It does nothing until it is awaited or made into a task. | `ask` in `async_ai.py` |
| Semaphore | A counter that lets at most N tasks into a block at once. It limits work in flight, not starts per second. | `asyncio.Semaphore` in `run_bounded` |
| Rate limit | A provider's cap on how many calls may start in a window of time. A 429 means you passed it. | `RateGate`, `config/limits.toml` |
| Cancellation | Stopping a task at its next `await`. A thread cannot be cancelled from outside; a timeout stops the waiting, not the work. | `run_bounded(..., overall_timeout=...)` |
| Partial result | The outcomes that finished, kept and named, when others failed or were cancelled. | `JobOutcome`, `PullOutcome` |

---

## Appendix B: the other diffs

Everything below is Starter → Final, exactly as `diff -u` prints it.

### `config/settings.toml`
````diff
--- Starter/config/settings.toml
+++ Final/config/settings.toml
@@ -38,7 +38,20 @@
 max_calls_per_run = 200
 # A note with fewer words than this is not sent to the model. 0 means send every note.
 min_note_words = 3
+# Concurrency, used in live mode only (Class 9). Recorded runs ignore both.
+# How many model calls may be in flight at once. 1 means one after another, the Class 8 way.
+max_concurrency = 8
+# How many model calls may START in one second. 0 means no pacing. Keep it below your provider's
+# limit (config/limits.toml). A cap on calls in flight is not a cap on calls per second.
+requests_per_second = 80
 
 [run]
 # How many cases are handled between saves of the suggestion cache.
 batch_size = 500
+
+[sources]
+# How many of the three lookup sources (notes, shipments, inventory) are pulled at the same time.
+# 1 means one after another, the Class 8 way.
+workers = 3
+# The longest we wait for all pulls together, in seconds.
+pull_timeout_seconds = 30.0
````

### `src/meridian_workbench/config.py`
````diff
--- Starter/src/meridian_workbench/config.py
+++ Final/src/meridian_workbench/config.py
@@ -39,6 +39,11 @@
     max_calls_per_run: int = 0
     min_note_words: int = 0
     batch_size: int = 500
+    # Concurrency (Class 9). 1 means one after another, exactly as before.
+    source_workers: int = 1
+    pull_timeout_seconds: float = 30.0
+    max_concurrency: int = 1
+    requests_per_second: float = 0.0
 
     @property
     def prices_path(self) -> Path:
@@ -89,4 +94,8 @@
         max_calls_per_run=int(raw["ai"].get("max_calls_per_run", 0)),
         min_note_words=int(raw["ai"].get("min_note_words", 0)),
         batch_size=int(raw["run"].get("batch_size", 500)),
+        source_workers=int(raw.get("sources", {}).get("workers", 1)),
+        pull_timeout_seconds=float(raw.get("sources", {}).get("pull_timeout_seconds", 30.0)),
+        max_concurrency=int(raw["ai"].get("max_concurrency", 1)),
+        requests_per_second=float(raw["ai"].get("requests_per_second", 0.0)),
     )
````

### `src/meridian_workbench/gateway.py`: `record_trace` moves out of the class so both gateways share it
````diff
--- Starter/src/meridian_workbench/gateway.py
+++ Final/src/meridian_workbench/gateway.py
@@ -40,6 +40,46 @@
     return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
 
 
+def record_trace(
+    settings: Settings,
+    logger: RunLogger | None,
+    prompt: str,
+    purpose: str,
+    attempts: int,
+    outcome: str,
+    reply: LlmReply | None,
+    latency_ms: int,
+) -> CallTrace:
+    """Build the trace of one call and write its log line. Shared by the sync and async doors."""
+    trace = CallTrace(
+        purpose=purpose,
+        input_hash=prompt_hash(prompt),
+        prompt_version=settings.prompt_version,
+        model=settings.model,
+        max_tokens=settings.max_tokens,
+        timeout_seconds=settings.timeout_seconds,
+        attempts=attempts,
+        latency_ms=latency_ms,
+        outcome=outcome,
+        input_tokens=reply.input_tokens if reply else None,
+        output_tokens=reply.output_tokens if reply else None,
+    )
+    if logger:
+        logger.log(
+            "model_call",
+            source="in-" + trace.input_hash,
+            status=outcome,
+            counts={"attempts": attempts},
+            latency_ms=trace.latency_ms,
+            usage={"input": reply.input_tokens, "output": reply.output_tokens} if reply else None,
+            detail=(
+                f"purpose={purpose} prompt={trace.prompt_version} model={trace.model} "
+                f"max_tokens={trace.max_tokens} timeout={trace.timeout_seconds:g}s"
+            ),
+        )
+    return trace
+
+
 class ModelGateway:
     def __init__(
         self,
@@ -91,33 +131,14 @@
         reply: LlmReply | None,
         timing: dict[str, int],
     ) -> None:
-        s = self.settings
-        trace = CallTrace(
-            purpose=purpose,
-            input_hash=prompt_hash(prompt),
-            prompt_version=s.prompt_version,
-            model=s.model,
-            max_tokens=s.max_tokens,
-            timeout_seconds=s.timeout_seconds,
-            attempts=attempts,
-            latency_ms=timing.get("latency_ms", 0),
-            outcome=outcome,
-            input_tokens=reply.input_tokens if reply else None,
-            output_tokens=reply.output_tokens if reply else None,
+        trace = record_trace(
+            self.settings,
+            self.logger,
+            prompt,
+            purpose,
+            attempts,
+            outcome,
+            reply,
+            timing.get("latency_ms", 0),
         )
         self.traces.append(trace)
-        if self.logger:
-            self.logger.log(
-                "model_call",
-                source="in-" + trace.input_hash,
-                status=outcome,
-                counts={"attempts": attempts},
-                latency_ms=trace.latency_ms,
-                usage={"input": reply.input_tokens, "output": reply.output_tokens}
-                if reply
-                else None,
-                detail=(
-                    f"purpose={purpose} prompt={trace.prompt_version} model={trace.model} "
-                    f"max_tokens={trace.max_tokens} timeout={trace.timeout_seconds:g}s"
-                ),
-            )
````

### `src/meridian_workbench/bench.py`: the new flags
````diff
--- Starter/src/meridian_workbench/bench.py
+++ Final/src/meridian_workbench/bench.py
@@ -2,6 +2,11 @@
 
 Run it once for time and once for memory (--measure time|memory|profile), each on a fresh
 output folder, because a finished batch is reused and a reused batch does no work.
+
+Class 9 adds: --workers (source pulls at once), --concurrency (model calls in flight),
+--rps (call starts per second) and --latency (SIMULATED waits for sources and the model, from
+simulated.py). --native-async uses a model that is awaited; without it, the blocking model runs
+on threads.
 """
 
 import argparse
@@ -17,10 +22,27 @@
 from meridian_workbench.demo_model import demo_model
 from meridian_workbench.measure import peak_memory_mb, time_it
 from meridian_workbench.pipeline import run_batch
+from meridian_workbench.simulated import (
+    SIMULATED_PULL_SECONDS,
+    async_slow_model,
+    slow_model,
+)
 
 
-def run_once(data: Path, mode: str, out: Path | None = None, **changes: Any) -> dict[str, Any]:
-    """One full batch, by default in a brand-new output folder. Live mode uses the demo model."""
+def run_once(
+    data: Path,
+    mode: str,
+    out: Path | None = None,
+    *,
+    latency: bool = False,
+    native_async: bool = False,
+    **changes: Any,
+) -> dict[str, Any]:
+    """One full batch, by default in a brand-new output folder. Live mode uses the demo model.
+
+    With latency=True the sources and the model WAIT (simulated.py): that is the only way a
+    classroom can show what waiting costs. The answers do not change.
+    """
     settings = replace(
         load_settings(),
         output_dir=out or Path(tempfile.mkdtemp(prefix="bench-")),
@@ -28,10 +50,12 @@
         api_key="demo-key",
         **changes,
     )
-    summary: dict[str, Any] = (
-        run_batch(data, settings, demo_model) if mode == "live" else run_batch(data, settings)
-    )
-    return summary
+    caller = slow_model if latency else demo_model
+    acaller = async_slow_model if latency and native_async else None
+    delays = SIMULATED_PULL_SECONDS if latency else None
+    if mode == "live":
+        return run_batch(data, settings, caller, acaller, delays)
+    return run_batch(data, settings, pull_delays=delays)
 
 
 def _print_cost(args: argparse.Namespace) -> None:
@@ -65,6 +89,21 @@
     parser.add_argument("--cap", type=int, help="live: max model calls (0 = no cap)")
     parser.add_argument("--min-words", type=int, help="live: skip notes with fewer words")
     parser.add_argument("--out", type=Path, help="reuse this output folder (keeps the cache)")
+    parser.add_argument(
+        "--workers", type=int, help="source pulls at the same time (1 = one by one)"
+    )
+    parser.add_argument(
+        "--concurrency", type=int, help="live: model calls in flight (1 = one by one)"
+    )
+    parser.add_argument(
+        "--rps", type=float, help="live: model calls that may start per second (0 = off)"
+    )
+    parser.add_argument(
+        "--latency", action="store_true", help="SIMULATED waits for sources and model"
+    )
+    parser.add_argument(
+        "--native-async", action="store_true", help="with --latency: an awaited model"
+    )
     parser.add_argument("--top", type=int, default=8, help="profile: how many lines to show")
     args = parser.parse_args()
     changes: dict[str, Any] = {}
@@ -72,6 +111,14 @@
         changes["max_calls_per_run"] = args.cap
     if args.min_words is not None:
         changes["min_note_words"] = args.min_words
+    if args.workers is not None:
+        changes["source_workers"] = args.workers
+    if args.concurrency is not None:
+        changes["max_concurrency"] = args.concurrency
+    if args.rps is not None:
+        changes["requests_per_second"] = args.rps
+    changes["latency"] = args.latency
+    changes["native_async"] = args.native_async
 
     if args.measure == "time":
         summary, seconds = time_it(lambda: run_once(args.data, args.mode, args.out, **changes))
````

### `tests/conftest.py`: `settings_for` starts with every control off
````diff
--- Starter/tests/conftest.py
+++ Final/tests/conftest.py
@@ -26,8 +26,9 @@
 def settings_for(tmp_path: Path) -> Callable[..., Settings]:
     """Settings that write outputs under tmp_path, run in live mode, and carry a fake key.
 
-    The cost controls (call cap, short-note skip) start switched off, so older tests keep their
-    meaning. A test of a control turns it on by name: settings_for(max_calls_per_run=3).
+    The cost controls (call cap, short-note skip) and the concurrency controls (calls in flight,
+    calls per second) start switched off, so older tests keep their meaning. A test of a control
+    turns it on by name: settings_for(max_calls_per_run=3) or settings_for(max_concurrency=4).
     """
 
     def make(**changes: Any) -> Settings:
@@ -38,6 +39,9 @@
             api_key="test-key-not-real",
             max_calls_per_run=0,
             min_note_words=0,
+            max_concurrency=1,
+            requests_per_second=0.0,
+            source_workers=1,
         )
         return replace(base, **changes)
````

### `src/meridian_workbench/pipeline.py`: the whole diff
````diff
--- Starter/src/meridian_workbench/pipeline.py
+++ Final/src/meridian_workbench/pipeline.py
@@ -2,12 +2,13 @@
 
 import json
 import sys
-from collections.abc import Iterator
+from collections.abc import Iterator, Mapping, Sequence
 from dataclasses import dataclass
 from pathlib import Path
 from typing import Any
 
 from meridian_workbench.ai_client import CallBudget, Caller, SuggestionCache, get_suggestion
+from meridian_workbench.async_ai import AsyncCaller, SuggestRequest, suggest_batch
 from meridian_workbench.batch import (
     batch_id_for,
     log_attempt,
@@ -19,6 +20,8 @@
 from meridian_workbench.context import iter_contexts
 from meridian_workbench.cost import build_cost_report, load_prices
 from meridian_workbench.domain import (
+    CaseContext,
+    CaseSuggestion,
     InventoryInfo,
     Ledger,
     RejectedRecord,
@@ -30,12 +33,7 @@
 from meridian_workbench.errors import IntakeError, ReconciliationError
 from meridian_workbench.fileio import write_json_array
 from meridian_workbench.llm_client import call_model
-from meridian_workbench.loaders import (
-    iter_cases,
-    load_inventory,
-    load_notes,
-    load_shipments,
-)
+from meridian_workbench.loaders import iter_cases
 from meridian_workbench.logs import RunLogger, timed
 from meridian_workbench.reconcile import (
     REQUIRED_SOURCES,
@@ -46,6 +44,7 @@
 )
 from meridian_workbench.report import COUNT_ORDER, build_run_report
 from meridian_workbench.results import build_result, suggestion_to_dict
+from meridian_workbench.sources import pull_lookups
 from meridian_workbench.streams import batched
 
 
@@ -71,18 +70,30 @@
 
 
 def run_intake(
-    data_dir: Path, settings: Settings, out_dir: Path, logger: RunLogger | None = None
+    data_dir: Path,
+    settings: Settings,
+    out_dir: Path,
+    logger: RunLogger | None = None,
+    pull_delays: Mapping[str, float] | None = None,
 ) -> Intake:
     """Steps in order: files, rows, duplicates, quarantine, gate, books.
 
     Pass one reads every case once, only to count, quarantine and check the gates. No case is
     kept, and no model is called. That is what lets the gate halt a run before any spend.
+    The three lookup files are pulled at the same time when settings.source_workers is above 1.
     """
     require_sources(data_dir)
     cases_ledger = Ledger("cases.csv")
-    notes, notes_ledger = load_notes(data_dir / "notes.json")
-    shipments, shipments_ledger = load_shipments(data_dir / "shipments.csv")
-    inventory, inventory_ledger = load_inventory(data_dir / "inventory.csv")
+    pulled = pull_lookups(
+        data_dir,
+        workers=settings.source_workers,
+        timeout=settings.pull_timeout_seconds,
+        delays=pull_delays,
+        logger=logger,
+    )
+    notes, notes_ledger = pulled["notes"]
+    shipments, shipments_ledger = pulled["shipments"]
+    inventory, inventory_ledger = pulled["inventory"]
     rows = iter_cases(data_dir / "cases.csv", cases_ledger)
     for _ in iter_unique_cases(rows, cases_ledger, settings.duplicate_policy):
         pass  # counted and judged; the case itself is let go
@@ -117,53 +128,131 @@
     )
 
 
+def _log_suggestion(
+    logger: RunLogger | None,
+    note: SourceEvidence,
+    suggestion: CaseSuggestion,
+    latency_ms: int | None,
+) -> None:
+    if not logger:
+        return
+    meta = suggestion.meta
+    logger.log(
+        "suggestion",
+        source=note.note_id,
+        status=str(suggestion.status),
+        latency_ms=latency_ms,
+        usage={"input": meta.input_tokens, "output": meta.output_tokens} if meta else None,
+        # an abstain reason is written by the model and can paraphrase the note
+        detail=None
+        if suggestion.status is SuggestionStatus.ABSTAINED
+        else suggestion.reason or (meta.detail if meta else None),
+    )
+
+
+def _latest_note(context: CaseContext) -> SourceEvidence | None:
+    return context.notes[-1] if context.notes else None  # the latest note wins
+
+
+def _results_one_by_one(
+    batch: Sequence[CaseContext],
+    settings: Settings,
+    caller: Caller,
+    logger: RunLogger | None,
+    cache: SuggestionCache | None,
+    budget: CallBudget | None,
+) -> Iterator[dict[str, Any]]:
+    """The Class 8 path: one case at a time, each model call finished before the next begins."""
+    for context in batch:
+        note = _latest_note(context)
+        result = build_result(context.case, note, settings.batch_date)
+        if result["needs_interpretation"] and note is not None:
+            with timed() as timing:
+                suggestion = get_suggestion(
+                    context.case.case_id,
+                    note,
+                    settings,
+                    caller=caller,
+                    logger=logger,
+                    cache=cache,
+                    budget=budget,
+                )
+            result["suggestion"] = suggestion_to_dict(suggestion)
+            _log_suggestion(logger, note, suggestion, timing.get("latency_ms"))
+        yield result
+
+
+def _results_together(
+    batch: Sequence[CaseContext],
+    settings: Settings,
+    caller: Caller,
+    acaller: AsyncCaller | None,
+    logger: RunLogger | None,
+    cache: SuggestionCache,
+    budget: CallBudget,
+) -> Iterator[dict[str, Any]]:
+    """The Class 9 path: the model questions of one batch are asked together, under a bound.
+
+    Results are still yielded in the order of the cases. Each answer is matched to its result by
+    case_id before it is attached, so a mix-up stops the run instead of reaching the report.
+    """
+    built: list[tuple[dict[str, Any], SourceEvidence | None]] = []
+    requests: list[SuggestRequest] = []
+    for context in batch:
+        note = _latest_note(context)
+        result = build_result(context.case, note, settings.batch_date)
+        built.append((result, note))
+        if result["needs_interpretation"] and note is not None:
+            requests.append(SuggestRequest(context.case.case_id, note))
+    answers = iter(
+        suggest_batch(
+            requests,
+            settings,
+            caller=caller,
+            acaller=acaller,
+            cache=cache,
+            budget=budget,
+            logger=logger,
+        )
+    )
+    for result, note in built:
+        if result["needs_interpretation"] and note is not None:
+            answer = next(answers)
+            if answer.suggestion.case_id != result["case_id"]:
+                raise ReconciliationError(
+                    f"a suggestion for {answer.suggestion.case_id} reached {result['case_id']}"
+                )
+            result["suggestion"] = suggestion_to_dict(answer.suggestion)
+            _log_suggestion(logger, note, answer.suggestion, answer.latency_ms)
+        yield result
+
+
 def iter_results(
     intake: Intake,
     settings: Settings,
     caller: Caller,
     logger: RunLogger | None = None,
     budget: CallBudget | None = None,
+    acaller: AsyncCaller | None = None,
 ) -> Iterator[dict[str, Any]]:
     """Yield one result per case, as it is made. Nothing is kept after it is yielded.
 
     The suggestion cache is read once, and saved after every batch of cases and again if the
-    run stops early, so answers already paid for are never lost.
+    run stops early, so answers already paid for are never lost. In live mode with
+    max_concurrency above 1, the model questions of each batch are asked together (Class 9).
     """
     cache = None if settings.ai_mode == "recorded" else SuggestionCache(settings.cache_path)
+    together = cache is not None and settings.max_concurrency > 1
+    shared_budget = budget if budget is not None else CallBudget(0)
     contexts = iter_contexts(intake.iter_cases(), intake.notes, intake.shipments, intake.inventory)
     try:
         for batch in batched(contexts, settings.batch_size):
-            for context in batch:
-                note = context.notes[-1] if context.notes else None  # the latest note wins
-                result = build_result(context.case, note, settings.batch_date)
-                if result["needs_interpretation"] and note is not None:
-                    with timed() as timing:
-                        suggestion = get_suggestion(
-                            context.case.case_id,
-                            note,
-                            settings,
-                            caller=caller,
-                            logger=logger,
-                            cache=cache,
-                            budget=budget,
-                        )
-                    result["suggestion"] = suggestion_to_dict(suggestion)
-                    if logger:
-                        meta = suggestion.meta
-                        logger.log(
-                            "suggestion",
-                            source=note.note_id,
-                            status=str(suggestion.status),
-                            latency_ms=timing.get("latency_ms"),
-                            usage={"input": meta.input_tokens, "output": meta.output_tokens}
-                            if meta
-                            else None,
-                            # an abstain reason is written by the model and can paraphrase the note
-                            detail=None
-                            if suggestion.status is SuggestionStatus.ABSTAINED
-                            else suggestion.reason or (meta.detail if meta else None),
-                        )
-                yield result
+            if together and cache is not None:
+                yield from _results_together(
+                    batch, settings, caller, acaller, logger, cache, shared_budget
+                )
+            else:
+                yield from _results_one_by_one(batch, settings, caller, logger, cache, budget)
             if cache:
                 cache.flush()
     finally:
@@ -233,8 +322,18 @@
     }
 
 
-def run_batch(data_dir: Path, settings: Settings, caller: Caller = call_model) -> dict[str, Any]:
-    """Run one batch, or return the finished result of an earlier attempt at the same batch."""
+def run_batch(
+    data_dir: Path,
+    settings: Settings,
+    caller: Caller = call_model,
+    acaller: AsyncCaller | None = None,
+    pull_delays: Mapping[str, float] | None = None,
+) -> dict[str, Any]:
+    """Run one batch, or return the finished result of an earlier attempt at the same batch.
+
+    `acaller` and `pull_delays` are for bench.py and the tests: an awaitable model, and SIMULATED
+    waits for the three lookup sources. The pipeline itself never invents either.
+    """
     require_sources(data_dir)
     files = [data_dir / name for name in REQUIRED_SOURCES]
     rules: dict[str, Any] = {
@@ -265,12 +364,12 @@
     budget = CallBudget(settings.max_calls_per_run)
     flagged_results: list[dict[str, Any]] = []
     try:
-        intake = run_intake(data_dir, settings, out_dir, logger)
+        intake = run_intake(data_dir, settings, out_dir, logger, pull_delays)
 
         def stream() -> Iterator[dict[str, Any]]:
             """Pass each result to the writer, keep only the flagged ones, then check the books."""
             count = 0
-            for result in iter_results(intake, settings, caller, logger, budget):
+            for result in iter_results(intake, settings, caller, logger, budget, acaller):
                 count += 1
                 if result["needs_attention"]:
                     flagged_results.append(result)
````

---

## Appendix C: the full test files

### `tests/test_concurrency.py` (18 checks; built up in Sections 3, 4 and 6)
*File: `tests/test_concurrency.py`*

````python
"""Threads, processes and asyncio on their own: the keyed results, the failures and the limits."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from meridian_workbench.aio import CANCELLED, FAILED, OK, RateGate, run_bounded
from meridian_workbench.config import Settings
from meridian_workbench.errors import MissingSource
from meridian_workbench.procs import signatures_parallel, signatures_sequential
from meridian_workbench.sources import PullOutcome, pull, pull_lookups, pull_threaded

pytestmark = pytest.mark.unit


def waiter(name: str, seconds: float, fail: bool = False) -> Callable[[], str]:
    def run() -> str:
        time.sleep(seconds)
        if fail:
            raise ConnectionError(f"{name} refused")
        return f"{name} rows"

    return run


# ---- threads: independent source pulls ----


def test_threaded_pulls_keep_each_answer_under_its_own_name() -> None:
    pulls = {"notes": waiter("notes", 0.15), "shipments": waiter("shipments", 0.01)}
    outcomes = pull_threaded(pulls, max_workers=2)
    assert list(outcomes) == ["notes", "shipments"]  # the caller's order, not the finish order
    assert outcomes["notes"].get() == "notes rows"
    assert outcomes["shipments"].get() == "shipments rows"


def test_one_failed_pull_does_not_hide_the_others() -> None:
    pulls = {
        "notes": waiter("notes", 0.01),
        "shipments": waiter("shipments", 0.01, fail=True),
        "inventory": waiter("inventory", 0.01),
    }
    outcomes = pull_threaded(pulls, max_workers=3)
    assert [o.ok for o in outcomes.values()] == [True, False, True]
    assert isinstance(outcomes["shipments"].error, ConnectionError)
    with pytest.raises(ConnectionError):
        outcomes["shipments"].get()


def test_a_pull_that_misses_the_timeout_is_reported_not_dropped() -> None:
    pulls = {"notes": waiter("notes", 0.01), "shipments": waiter("shipments", 0.5)}
    outcomes = pull_threaded(pulls, max_workers=2, timeout=0.1)
    assert outcomes["notes"].ok
    assert isinstance(outcomes["shipments"].error, TimeoutError)


def test_waiting_pulls_finish_in_the_time_of_the_slowest() -> None:
    pulls = {f"p{i}": waiter(f"p{i}", 0.1) for i in range(4)}
    start = time.perf_counter()
    pull(pulls, workers=4)
    assert time.perf_counter() - start < 0.25  # one after another it would be 0.4


def test_one_worker_means_one_after_another() -> None:
    pulls = {"a": waiter("a", 0.05), "b": waiter("b", 0.05)}
    start = time.perf_counter()
    outcomes = pull(pulls, workers=1)
    assert time.perf_counter() - start >= 0.1
    assert all(o.ok for o in outcomes.values())


def test_pull_outcome_get_returns_the_value_or_raises_the_error() -> None:
    assert PullOutcome("x", value=3).get() == 3
    with pytest.raises(ValueError):
        PullOutcome("x", error=ValueError("bad")).get()


def test_threaded_lookups_equal_sequential_lookups(data_dir: Path) -> None:
    one = pull_lookups(data_dir, workers=1)
    three = pull_lookups(data_dir, workers=3)
    for name in ("notes", "shipments", "inventory"):
        assert one[name][0] == three[name][0]  # the data
        assert one[name][1].accepted == three[name][1].accepted  # the ledger


def test_a_failed_lookup_raises_the_first_failure_in_the_fixed_order(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom_inventory(path: Path) -> None:
        raise MissingSource("inventory.csv is gone")

    def boom_notes(path: Path) -> None:
        raise MissingSource("notes.json is gone")

    monkeypatch.setattr("meridian_workbench.sources.load_inventory", boom_inventory)
    monkeypatch.setattr("meridian_workbench.sources.load_notes", boom_notes)
    with pytest.raises(MissingSource, match="notes.json"):  # notes come before inventory
        pull_lookups(data_dir, workers=3)


# ---- processes: one CPU-heavy transform ----


def test_a_process_pool_gives_the_same_answers_in_the_same_order() -> None:
    texts = [f"note number {i}" for i in range(12)]
    assert signatures_parallel(texts, 50, workers=2, chunksize=3) == signatures_sequential(
        texts, 50
    )


# ---- asyncio: bounded, keyed, cancellable ----


async def job(seconds: float, fail: bool = False) -> str:
    await asyncio.sleep(seconds)
    if fail:
        raise ConnectionError("refused")
    return "done"


def test_run_bounded_never_has_more_than_limit_in_flight() -> None:
    state = {"now": 0, "peak": 0}

    async def counted() -> str:
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.01)
        state["now"] -= 1
        return "ok"

    jobs = {f"C-{i}": counted for i in range(20)}
    outcomes = asyncio.run(run_bounded(jobs, limit=3))
    assert state["peak"] == 3
    assert list(outcomes) == list(jobs)
    assert all(o.status == OK for o in outcomes.values())


def test_a_failing_job_is_an_outcome_and_the_others_still_finish() -> None:
    jobs = {
        "C-1": lambda: job(0.01),
        "C-2": lambda: job(0.01, fail=True),
        "C-3": lambda: job(0.02),
    }
    outcomes = asyncio.run(run_bounded(jobs, limit=2))
    assert [o.status for o in outcomes.values()] == [OK, FAILED, OK]
    assert isinstance(outcomes["C-2"].error, ConnectionError)
    assert outcomes["C-3"].value == "done"


def test_a_job_timeout_is_one_outcome_not_a_crash() -> None:
    jobs = {"fast": lambda: job(0.01), "slow": lambda: job(1.0)}
    outcomes = asyncio.run(run_bounded(jobs, limit=2, job_timeout=0.1))
    assert outcomes["fast"].status == OK
    assert outcomes["slow"].status == "TIMEOUT"


def test_an_overall_deadline_keeps_finished_work_and_names_the_cancelled() -> None:
    jobs = {"done": lambda: job(0.01), "late": lambda: job(2.0)}
    start = time.perf_counter()
    outcomes = asyncio.run(run_bounded(jobs, limit=2, overall_timeout=0.2))
    assert time.perf_counter() - start < 1.0  # we did not wait for the late job
    assert outcomes["done"].status == OK
    assert outcomes["late"].status == CANCELLED


def test_a_blocking_call_inside_a_coroutine_freezes_every_other_task() -> None:
    async def blocked() -> None:
        time.sleep(0.05)  # the mistake: a blocking wait inside async code

    async def run() -> float:
        start = time.perf_counter()
        await asyncio.gather(*(blocked() for _ in range(4)))
        return time.perf_counter() - start

    assert asyncio.run(run()) >= 0.2  # four 0.05 s waits, one after another


def test_the_rate_gate_spaces_out_starts() -> None:
    async def run() -> float:
        gate = RateGate(per_second=50)  # one start every 0.02 s
        start = time.perf_counter()
        await asyncio.gather(*(gate.wait() for _ in range(6)))
        return time.perf_counter() - start

    assert asyncio.run(run()) >= 0.09  # six starts need five gaps of 0.02 s


def test_run_bounded_with_nothing_to_run_returns_nothing() -> None:
    assert asyncio.run(run_bounded({}, limit=3)) == {}


def test_a_gate_set_to_zero_never_waits() -> None:
    async def run() -> float:
        gate = RateGate(per_second=0)
        start = time.perf_counter()
        await asyncio.gather(*(gate.wait() for _ in range(100)))
        return time.perf_counter() - start

    assert asyncio.run(run()) < 0.05


def test_settings_carry_the_concurrency_controls(settings_for: Callable[..., Settings]) -> None:
    from meridian_workbench.config import load_settings

    real = load_settings()
    assert (real.source_workers, real.max_concurrency, real.requests_per_second) == (3, 8, 80.0)
    off = settings_for()
    assert (off.source_workers, off.max_concurrency, off.requests_per_second) == (1, 1, 0.0)
````

### `tests/test_async_ai.py` (15 checks; pasted from the Final directory in Section 7, read in Section 8)
*File: `tests/test_async_ai.py`*

````python
"""Many model questions at once: every answer stays with its own case, and failures stay visible.

The one-after-another path (get_suggestion) is the reference. The concurrent path must give the
same answers for the same notes, however the calls are interleaved.
"""

import asyncio
import json
import random
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from meridian_workbench.ai_client import CAP_REACHED, CallBudget, SuggestionCache, get_suggestion
from meridian_workbench.aio import RateGate
from meridian_workbench.async_ai import (
    DEADLINE_REACHED,
    UNEXPECTED,
    Answer,
    AsyncGateway,
    SuggestRequest,
    suggest_batch,
    suggest_many,
    verify_alignment,
)
from meridian_workbench.config import Settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.domain import SourceEvidence, SuggestionStatus
from meridian_workbench.eligibility import SKIPPED_SHORT
from meridian_workbench.errors import ReconciliationError
from meridian_workbench.llm_client import LlmRateLimited, LlmReply, LlmServerError, LlmTimeout
from meridian_workbench.make_export import NOTES
from meridian_workbench.simulated import FlakyModel, RateLimitedProvider

pytestmark = pytest.mark.unit

FAST_RETRY = {"retry_base_seconds": 0.001, "retry_cap_seconds": 0.002}


def requests_for(count: int, *, prefix: str = "T") -> list[SuggestRequest]:
    """`count` requests: case C-1000.., note T-0.., and the first five make_export notes in turn."""
    return [
        SuggestRequest(
            f"C-{1000 + i}", SourceEvidence(f"{prefix}-{i}", f"C-{1000 + i}", NOTES[i % 5])
        )
        for i in range(count)
    ]


def run_many(
    requests: list[SuggestRequest],
    settings: Settings,
    acaller: Callable[[str, Settings], object],
    tmp_path: Path,
    budget: CallBudget | None = None,
    **options: object,
) -> list[Answer]:
    cache = SuggestionCache(tmp_path / "cache.json")
    return asyncio.run(
        suggest_many(
            requests,
            settings,
            acaller,  # type: ignore[arg-type]
            cache=cache,
            budget=budget or CallBudget(0),
            **options,  # type: ignore[arg-type]
        )
    )


async def jittered(prompt: str, settings: Settings) -> LlmReply:
    """A model whose calls finish in a random order, so answers come back shuffled."""
    await asyncio.sleep(random.Random(prompt).uniform(0.0, 0.02))
    return demo_model(prompt, settings)


def test_every_answer_stays_with_its_own_case(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    requests = requests_for(60)
    answers = run_many(requests, settings_for(max_concurrency=8), jittered, tmp_path)
    assert len(answers) == len(requests)  # nothing lost
    assert [a.suggestion.case_id for a in answers] == [r.case_id for r in requests]
    assert [a.suggestion.source_note_id for a in answers] == [r.note.note_id for r in requests]
    assert len({a.suggestion.case_id for a in answers}) == 60  # nothing doubled
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


def test_the_concurrent_path_gives_the_same_answers_as_one_after_another(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=8, min_note_words=3)
    texts = [*NOTES, "see previous", "ok"]  # two notes are too short to send
    requests = [
        SuggestRequest(f"C-{i}", SourceEvidence(f"T-{i}", f"C-{i}", text))
        for i, text in enumerate(texts * 4)
    ]
    together = run_many(requests, settings, jittered, tmp_path)
    cache = SuggestionCache(tmp_path / "other.json")
    one_by_one = [
        get_suggestion(r.case_id, r.note, settings, caller=demo_model, cache=cache)
        for r in requests
    ]
    assert [a.suggestion for a in together] == one_by_one  # status, family, tokens, everything


def test_only_eligible_notes_reach_the_model(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4, min_note_words=3)
    short = SuggestRequest("C-1", SourceEvidence("T-1", "C-1", "see previous"))
    good = SuggestRequest("C-2", SourceEvidence("T-2", "C-2", NOTES[0]))
    asked: list[str] = []

    async def spy(prompt: str, s: Settings) -> LlmReply:
        asked.append(prompt)
        return demo_model(prompt, s)

    answers = run_many([short, good], settings, spy, tmp_path)
    assert len(asked) == 1  # only the long note was sent
    assert answers[0].suggestion.reason == SKIPPED_SHORT
    assert answers[0].suggestion.meta is not None and answers[0].suggestion.meta.mode == "skipped"
    assert answers[1].suggestion.status is SuggestionStatus.OK


def test_a_cached_success_is_reused_and_a_new_one_is_saved(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4)
    requests = requests_for(3)
    cache = SuggestionCache(tmp_path / "cache.json")
    calls: list[str] = []

    async def spy(prompt: str, s: Settings) -> LlmReply:
        calls.append(prompt)
        return demo_model(prompt, s)

    first = asyncio.run(suggest_many(requests, settings, spy, cache=cache, budget=CallBudget(0)))
    cache.flush()
    assert len(calls) == 3
    again = SuggestionCache(tmp_path / "cache.json")
    second = asyncio.run(suggest_many(requests, settings, spy, cache=again, budget=CallBudget(0)))
    assert len(calls) == 3  # nothing was asked a second time
    assert all(a.suggestion.meta is not None and a.suggestion.meta.mode == "cached" for a in second)
    assert [a.suggestion.issue_family for a in second] == [a.suggestion.issue_family for a in first]


def test_a_timeout_is_retried_and_the_trace_says_how_many_attempts(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=2, **FAST_RETRY)
    flaky = FlakyModel({"T-1": [LlmTimeout("slow"), LlmServerError("500")]})
    request = requests_for(3)[1]
    gateway = AsyncGateway(settings, flaky.acall, gate=RateGate(0))
    reply = asyncio.run(gateway.call("exactly: T-1\nNote: " + request.note.text))
    assert reply.finish_reason == "end_turn"
    assert flaky.calls["T-1"] == 3  # two failures, then the answer
    assert [t.attempts for t in gateway.traces] == [3]
    assert gateway.traces[0].outcome == "OK"


def test_a_rate_limited_case_is_unavailable_and_visible_while_the_others_finish(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4, **FAST_RETRY)
    always: list[Exception] = [LlmRateLimited("429")] * 3
    flaky = FlakyModel({"T-2": always})
    answers = run_many(requests_for(5), settings, flaky.acall, tmp_path)
    statuses = {a.request.case_id: a.suggestion.status for a in answers}
    assert statuses["C-1002"] is SuggestionStatus.UNAVAILABLE
    assert answers[2].suggestion.reason == "rate limited after 3 attempts"
    assert [s for c, s in statuses.items() if c != "C-1002"] == [SuggestionStatus.OK] * 4


def test_a_slow_call_hits_the_attempt_timeout_and_becomes_unavailable(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=2, timeout_seconds=0.05, **FAST_RETRY)

    async def stuck(prompt: str, s: Settings) -> LlmReply:
        await asyncio.sleep(5)
        return demo_model(prompt, s)

    answers = run_many(requests_for(1), settings, stuck, tmp_path)
    assert answers[0].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[0].suggestion.reason == "model timed out after 3 attempts"


def test_calls_in_flight_never_pass_the_limit(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    state = {"now": 0, "peak": 0}

    async def counted(prompt: str, s: Settings) -> LlmReply:
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.005)
        state["now"] -= 1
        return demo_model(prompt, s)

    run_many(requests_for(40), settings_for(max_concurrency=5), counted, tmp_path)
    assert state["peak"] == 5


def test_a_semaphore_alone_cannot_keep_a_run_under_a_rate_limit(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    requests = requests_for(30)
    ungated = RateLimitedProvider(limit=20, window=0.5, wait=0.01)
    run_many(requests, settings_for(max_concurrency=8, **FAST_RETRY), ungated.acall, tmp_path)
    assert ungated.rejected > 0  # at most 8 in flight, and still too many starts per second
    gated = RateLimitedProvider(limit=20, window=0.5, wait=0.01)
    settings = settings_for(max_concurrency=8, requests_per_second=30, **FAST_RETRY)
    answers = run_many(requests, settings, gated.acall, tmp_path / "again")
    assert gated.rejected == 0  # the gate spaced out the starts
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


def test_the_cap_is_shared_out_in_case_order(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=8)
    budget = CallBudget(3)
    answers = run_many(requests_for(6), settings, jittered, tmp_path, budget=budget)
    statuses = [a.suggestion.status for a in answers]
    assert statuses[:3] == [SuggestionStatus.OK] * 3  # the first three cases got the calls
    assert [a.suggestion.reason for a in answers[3:]] == [CAP_REACHED] * 3
    assert budget.used == 3 and budget.skipped_by_cap == 3


def test_an_unexpected_error_in_one_case_is_that_cases_status(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    async def buggy(prompt: str, s: Settings) -> LlmReply:
        if "exactly: T-1\n" in prompt:
            raise KeyError("a bug in our code")
        return demo_model(prompt, s)

    answers = run_many(requests_for(3), settings_for(max_concurrency=3), buggy, tmp_path)
    assert answers[1].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[1].suggestion.reason == UNEXPECTED + "KeyError"  # the class, never the message
    assert answers[0].suggestion.status is answers[2].suggestion.status is SuggestionStatus.OK


def test_a_deadline_keeps_finished_answers_and_marks_the_rest(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    async def uneven(prompt: str, s: Settings) -> LlmReply:
        await asyncio.sleep(5 if "exactly: T-2\n" in prompt else 0.0)
        return demo_model(prompt, s)

    answers = run_many(
        requests_for(4), settings_for(max_concurrency=4), uneven, tmp_path, overall_timeout=0.2
    )
    assert answers[2].suggestion.status is SuggestionStatus.UNAVAILABLE
    assert answers[2].suggestion.reason == DEADLINE_REACHED
    assert [answers[i].suggestion.status for i in (0, 1, 3)] == [SuggestionStatus.OK] * 3


def test_a_mixed_up_answer_is_caught_before_it_reaches_a_report() -> None:
    requests = requests_for(2)
    good = Answer(requests[0], get_suggestion_stub(requests[0]), 0)
    swapped = Answer(
        requests[1], get_suggestion_stub(requests[0]), 0
    )  # case 1000's answer, case 1001
    with pytest.raises(ReconciliationError, match="answer 1 is for C-1000"):
        verify_alignment(requests, [good, swapped])
    with pytest.raises(ReconciliationError, match="2 requests but 1 answers"):
        verify_alignment(requests, [good])


def get_suggestion_stub(request: SuggestRequest):  # type: ignore[no-untyped-def]
    from meridian_workbench.ai_client import _status
    from meridian_workbench.domain import CallMetadata

    meta = CallMetadata("live", "m", "v2", 0, 0, "end_turn")
    return _status(request.case_id, request.note, meta, SuggestionStatus.OK, "stub")


def test_suggest_batch_runs_a_blocking_model_on_threads(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = settings_for(max_concurrency=4)
    requests = requests_for(12)
    cache = SuggestionCache(tmp_path / "cache.json")
    answers = suggest_batch(
        requests, settings, caller=demo_model, acaller=None, cache=cache, budget=CallBudget(0)
    )
    assert [a.suggestion.case_id for a in answers] == [r.case_id for r in requests]
    assert all(a.suggestion.status is SuggestionStatus.OK for a in answers)


@pytest.mark.e2e
def test_a_whole_batch_is_byte_identical_at_one_and_at_eight(
    settings_for: Callable[..., Settings], tmp_path: Path
) -> None:
    from meridian_workbench.make_export import write_export
    from meridian_workbench.pipeline import run_batch

    export = tmp_path / "export"
    write_export(export, 600)
    reports = {}
    for label, in_flight in (("one", 1), ("eight", 8)):
        settings = replace(
            settings_for(max_concurrency=in_flight, min_note_words=3, source_workers=3),
            output_dir=tmp_path / label,
            batch_size=100,
        )
        summary = run_batch(export, settings, demo_model)
        folder = settings.output_dir / "batches" / summary["batch_id"]
        reports[label] = {
            name: (folder / name).read_bytes()
            for name in ("attention_report.json", "quarantine.csv", "cost_report.json")
        }
    assert reports["one"] == reports["eight"]
    suggestions = [
        r["suggestion"]
        for r in json.loads(reports["eight"]["attention_report.json"])
        if r["suggestion"]
    ]
    assert suggestions  # the comparison really covered model answers
````

---

## Appendix D: final checks, glossary, troubleshooting

### Final checks (Final directory)

| Command | Expected result |
|---|---|
| `python -m pytest -q` | `220 passed, 1 xfailed` |
| `python -m mypy` | `Success: no issues found in 69 source files` (Python 3.11 only) |
| `python -m ruff check .` | `All checks passed!` (run it before copying the `scratch/` demos in, or use `ruff check src tests`) |
| `python -m meridian_workbench.evaluation` | `eval set eval-6fb4ed4a, prompt v2, mode recorded, 10 cases`; structural_validity 9 of 10; category_correct 7 of 7; grounded 7 of 7; abstention_correct 9 of 10 |
| `python -m meridian_workbench.compare` | The same four-row table as Class 8: `rule_only` 8 good outcomes of 10; `ai_every_note` 10; `ai_skip_short` 10; `ai_skip_short_cap_6` 8 |
| `python scratch/prove.py` | `fingerprints: SAME as before` (`5e5608af0a58`, `c31809186d1b`, `2925b31c9343`) |

**What was verified while this guide was written** (Final code, Python 3.13, on a laptop): `pytest` (220 passed, 1 xfailed), `ruff check src tests`, `evaluation`, `compare`, `prove.py`, every `-k` test selection in this guide, every script in `TeachingScripts/`, and the 5,000-row `bench` runs. The three fingerprints and the three `IDENTICAL` report hashes (`2d0ec51ba3a9`, `818c2322a6b1`, `a7c2750d84dd`) matched the class script exactly. **Not re-run:** `mypy` (the class script says Python 3.11 only) and the 20,000-row Friday-size runs in Section 9; those numbers come from the class script. The `# NOTE:` teaching comments were added to copies of the four new source files, and `pytest` and `ruff` were re-run on the annotated copies.

### Python ideas that were new this class, in one place

| Idea | Smallest example (all in `TeachingScripts/basics/`) | Where it shows up in the Workbench |
|---|---|---|
| `time.perf_counter()` stopwatch | `b0_stopwatch.py` | every demo; `_timed` |
| Thread pool: `submit`, `map`, `as_completed`, `Future`, `timeout` | `b1_wait_vs_compute.py`, `b2_futures.py` | `pull_threaded` |
| Process pool, `partial`, `chunksize`, the `__main__` guard | `b3_processes.py` | `signatures_parallel` |
| `async def`, `await`, `gather`, `asyncio.run` | `b4_async.py` | everything in `async_ai.py` |
| `asyncio.timeout`, `Semaphore`, the blocking-call mistake | `b4_async.py` | `run_bounded`, `AsyncGateway._once` |
| Keyed result, `as_completed` mix-up | `b5_keyed.py` | `JobOutcome`, `PullOutcome` |
| `Generic[T]`, `TypeVar` | `b5b_generic.py` | `JobOutcome(Generic[K, T])` |
| Plan → run → verify, slots | `b6_plan_run.py` | `suggest_many`, `plan_request`, `verify_alignment` |
| Semaphore vs a start-rate gate | `b7_gate.py` | `RateGate` |
| `run_in_executor` (blocking code from async code) | `b8_bridge.py` | `threaded()` |

### Troubleshooting

- **A timing test fails once** (for example "four 0.1 s pulls finish in under 0.25 s"): the machine was busy. Run it again.
- **`RuntimeError` / the script runs twice on macOS or Windows** when using a process pool: the `if __name__ == "__main__":` guard is missing.
- **A run finishes instantly and "does no work":** a finished batch is reused. Delete `outputs/` (or use a fresh `--out`).
- **`mypy` fails with a numpy stub error:** use Python 3.11.
- **The 429 counts differ from the script:** they depend on timing. Read the shape (none, some, many, then none with the gate), not one number.
- **Learners' seconds differ from the script:** the script was measured on 2 cores on Linux. Ratios hold; seconds do not. All waits are SIMULATED.
