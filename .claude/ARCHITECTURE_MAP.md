# Architecture Map

Every module the live service (`scanner.py --daemon`) imports is listed here;
`test_architecture_map.py` fails when one is added without a line. Times and
thresholds are left out on purpose: they live in config.py and live_params.py.

**Service and transport**
- `scanner.py`: the live service. Entries, monitoring, Telegram commands, scheduled cards
- `telegram.py`: transport, never trades · `instance_lock.py`: the one process allowed to poll and send
- `cards.py`: every Telegram message · `charts.py`: chart images · `intake.py`: request queue and end-of-day digest

**Config and settings**
- `config.py`: every tunable plus state.json helpers · `live_params.py`: owner-tunable settings in live_params.json (entry window)
- `strategy_spec.py`: the one object every text surface reads its numbers from · `market_calendar.py`: holidays and half days

**Signals and gates** (do not change behavior without an explicit task)
- `strategy.py`: momentum entry signal · `fvg.py`: Fair Value Gap sniper engine · `backtest.py`: backtester the gates read
- `risk_gate.py`: morning GREEN/YELLOW/RED gate · `shadow_gate.py`: research-only gate, never changes live eligibility
- `news.py`: headlines, breaking news, earnings dates · `catalyst_watch.py`: separate catalyst ledger, off by default

**Prices**
- `quotes.py` / `data_feed.py`: Yahoo chains, yfinance, Alpaca upgrade · `feed_quality.py`: observation quality checks
- `market_tools.py`: market lookups the chat brain can call

**Positions, grading and records**
- `positions.py`: position lifecycle and positions.json · `sniper_book.py`: exit tracking for sniper alerts
- `scoreboard.py`: live stats and the weekly card · `exit_shadow.py`: other take-profit rules replayed for the weekly card · `recap.py`: the daily self-grading recap
- `forward_ledger.py`: sniper forward evidence · `trade_recorder.py`: what the bot saw (W06) · `fill_journal.py`: manual broker fills (W07)
- `event_journal.py`: what the bot decided and sent · `evidence_repair.py`: relinks evidence from saved intents · `storage_io.py`: the one file protocol

**Brain and learning** (paid API, governed by API_MODE)
- `assistant.py`: free-form chat · `learn.py`: nightly self-review and lessons · `coach.py`: the nightly coach learn calls · `charges.py`: /charges

**Offline, not imported by the service**
- `self_improve.py`, `release_manifest.py`, `gen_docs.py`, `analyze_history.py`, `bt_exp_*.py`, `backtest_*.py`

- Deep docs on demand: README.md, DEPLOY.md, DATA_VENDORS.md, BACKLOG.md, SELF_IMPROVE.md, docs/INDEX.md
