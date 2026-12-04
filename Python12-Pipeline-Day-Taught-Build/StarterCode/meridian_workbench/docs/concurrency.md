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
