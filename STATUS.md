# Status: done

- Tests: `37 passed` (`uv run pytest`, from a clean copy)
- Demo: `uv run plancliff demo`, about 10 seconds, offline, writes `demo/index.html`

| Criterion | Evidence |
|---|---|
| 1 Full report per query | `test_text_report_has_every_part`, `test_json_output` |
| 2 Source untouched, reads only | `test_source_is_not_changed`, `test_only_single_reads_are_run` (12 statements refused) |
| 3 Lookup, scan, loop | `test_lookup_scan_and_loop`, `test_shapes` |
| 4 Range, and saying it is unsure | `test_forecast_sits_in_its_range_*`, `test_wild_growth_*`, `test_two_sizes_*` |
| 5 Runaway queries | `test_runaway_query_is_stopped`, `test_forecast_after_a_stop_*`, `test_nothing_finished` |
| 6 Checked far past the fit | `study/final-128000.json`: 16 of 16 right, 7 cliffs within 16% |

## Known gaps

- Simple guesses do nearly as well: 15 of 16 right, and equally close on cliff position.
- The first version did no better than a simple guess on 14 queries. It was fixed and then scored on 16 fresh ones. Both results are kept.
- After the final scoring, `VACUUM` was added to what is refused. Forecasts are not affected (`study/method.sha256`).
- One computer, warm cache, one user, SQLite only.
