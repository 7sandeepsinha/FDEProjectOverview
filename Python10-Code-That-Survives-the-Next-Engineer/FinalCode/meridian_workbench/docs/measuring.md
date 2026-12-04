# Measuring a run (Class 8)

Measure before you change the code. A guess about what is slow is often wrong.

## How to measure

1. Write a repeatable export: `python -m meridian_workbench.make_export --rows 20000 --out scratch/export`.
2. Measure time: `python -m meridian_workbench.bench --data scratch/export --measure time`.
3. Measure memory: the same command with `--measure memory`. Do not read the seconds of this run; `tracemalloc` slows the code.
4. Find where time goes: `--measure profile`. Read `cumtime` (a function and everything it calls) and `tottime` (only the function itself).
5. Add `--mode live` to use the demo model. Its token counts are estimates from text length.

Each run writes to a brand-new output folder. A finished batch is reused, and a reused batch does no work, so a second run in the same folder measures nothing.

## What to write down

- rows, seconds, peak memory (MB), model calls, cost, and whether the trusted outputs are unchanged
- the machine and the date: numbers from one laptop are not numbers from another

## What changed in Class 8, and what it cost

- Peak memory no longer grows with the number of cases. It still grows with the lookup tables (shipments, inventory, notes) and with the flagged cases.
- Pass one and pass two both read `cases.csv`. A recorded run reads and checks the cases twice, which is a small cost in seconds that buys the memory and the early halt.
- `indent=2` makes `json.dumps` use its slow pure-Python encoder. We kept it, because the bytes of the report are trusted.
- The price table is an assumption with a date. Check it before you quote a cost.
