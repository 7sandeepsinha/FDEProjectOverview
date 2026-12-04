# Ports and adapters

The Workbench core decides which cases need attention and how to read a note. It must not care
where records come from, where results go, or which company's model answers. Those three things
sit behind ports. A port is a small promise written in `src/meridian_workbench/ports.py`. An
adapter is code outside the core that keeps the promise with a real thing.

| Port | The promise, in one line | Adapters we have | Fakes |
| --- | --- | --- | --- |
| `RecordSource` | Give me raw records with their positions, and bytes that change when the content does. | `CsvFileSource`, `JsonListFileSource` (`file_adapters.py`) | `MemoryRecordSource` (`memory_adapters.py`) |
| `ReportSink` | Take the results, the quarantine and the documents of one batch. | `FolderStore` | `MemoryStore` |
| `RunJournal` | Remember the finished marker, the attempts and the log of one batch. | `FolderStore` | `MemoryStore` |
| `LlmClient` | Turn one `LlmRequest` into one `LlmReply`, or raise one of our `Llm` errors. | `AnthropicAdapter`, `NorthwindAdapter` (simulated vendor) (`providers.py`) | any class with `name` and `complete` |

## The rule

The core imports `ports.py`. It never imports an adapter. `tests/test_architecture.py` reads every
import in the core modules and fails with the file and line if that rule is broken.

## Where the choices are made

`pipeline.run_batch` is the composition root for files: it picks the folder adapters and the
default model caller. `pipeline.main` picks the provider from `settings.provider`.
`pipeline.run_batch_with` is the application core: it is given its sources, its store and its
caller, and knows no folder, no file name and no vendor.

## Add a new data source

1. Write a class with `name`, `exists()`, `records()` and `identity()`. Keep judging out of it.
2. Build a `SourceSet` from it, beside the file adapters or instead of them.
3. Run `tests/test_ports.py` against it. Nothing in the core changes.

## Add a new model provider

1. Subclass `ProviderAdapter` and write `_send`, `_translate` and `_to_reply`.
2. Add it to `build_client` in `providers.py`, and give it a price in `config/prices.toml` and a
   profile in `config/providers.toml`.
3. Add one line to the `FACTORIES` list in `tests/test_client_contract.py`. The adapter is ready
   when the contract checks pass.
4. Run `python -m meridian_workbench.provider_compare` and read the result against the
   requirements before anyone switches the setting.

## What is still not behind a port

Two file touches remain inside the core, and `tests/test_ports.py` names them: the price table
(`config/prices.toml`, read in `pipeline.run_batch_with`) and the suggestion cache
(`outputs/suggestion_cache.json`, written by `SuggestionCache`). The operator screen also reads
`MERIDIAN_OUTPUT_DIR` itself. They are next, in that order. See ADR 0001.
