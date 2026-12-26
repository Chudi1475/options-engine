# Environment variables

Every variable the code reads, where it is read, and what happens when it is
unset. Set them in `.env` locally or in the Railway service variables.
`test_env_docs.py` fails if code starts reading a variable this page does not
list.

Booleans: "on" means `1`, `true`, `yes` or `on` (any case) unless a row says
otherwise.

## Credentials

| Variable | Read in | Unset |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | telegram.py | sending raises; the bot cannot run |
| `TELEGRAM_CHAT_IDS` | telegram.py | no owner chats. Comma separated owner chat IDs; members added later with /adduser live in state.json, not here |
| `ALPACA_API_KEY`, `ALPACA_API_SECRET` | data_feed.py | prices come from yfinance only |
| `ANTHROPIC_API_KEY` | assistant.py, risk_gate.py | the chat brain and the morning news check are off |
| `DATABENTO_API_KEY` | truth_check.py | the offline truth check cannot pull OPRA prices |

## What gets sent

| Variable | Read in | Default when unset |
|---|---|---|
| `NEWS_ALERTS_ENABLED` | config.py | off: no breaking-news, catalyst or headline pushes. Trade picking still reads news and the event calendar |
| `SNIPER_ALERTS_ENABLED` | config.py | off: no new sniper entries are texted; an open sniper is still stepped to its exit |
| `REQUIRE_LIVE_QUOTE` | config.py | on: an entry alert needs a real bid. Only `0`, `false`, `no`, `off` turn it off |
| `CATALYST_WATCH_ENABLED` | scanner.py | off. Only the exact value `true` (any case) turns it on |
| `CATALYST_WATCH_SYMBOLS` | catalyst_watch.py | the built-in list in catalyst_watch.py. Comma separated |
| `PAPER_MODE` | config.py | off: positions are live, not practice |
| `OWNER_CHAT_ID` | telegram.py, self_improve.py | the first `TELEGRAM_CHAT_IDS` entry gets owner-only heads-ups |

## Strategy and sizing knobs (owner decisions)

Read in config.py through `_f(name, default)`: unset, or a value that is not a
number, uses the default written on that line of config.py. These change what
the bot alerts on and how it sizes, so they are owner decisions (see
CLAUDE.md). The defaults are deliberately not copied here, so this page cannot
disagree with the code.

| Variable | What it sets |
|---|---|
| `TP_HALF_PCT` | sell half when the option is this far over the entry mid |
| `STOP_PCT` | sell everything at this loss from the entry mid. Outside -100 to 0 is rejected with a log line and the default is used |
| `RUNNER_GIVEBACK_PCT` | after the half is banked, how far the runner may give back from its peak |
| `RISK_PER_TRADE_PCT` | account share a full stop-out costs |
| `CORRELATED_RISK_PCT` | risk when a same-direction trade is already open |
| `SPREAD_COST_PCT` | estimated round-trip spread cost used in live stats |
| `MIN_WINRATE` | no alert below this backtested win rate |
| `MIN_PREMIUM` | no alert on a contract cheaper than this |
| `MAX_ALERTS_PER_DAY` | entry alerts per day |
| `GAP_UP_SKIP_PCT` | stand aside when SPX opens this far up |
| `LIVE_GATE_WINDOW` | how many recent live trades the live gate reads |

## Timing and account

| Variable | Read in | Default when unset |
|---|---|---|
| `POLL_SECONDS` | config.py (`_f`) | main loop cadence, default on its config.py line |
| `NEWS_POLL_SECONDS` | config.py (`_f`) | breaking-news scan cadence, default on its config.py line |
| `EXPIRY_WARN_MINUTES` | config.py (`_f`) | the "close before expiry" warning lead, default on its config.py line |
| `MONITOR_ALARM_AFTER` | config.py (`_f`) | consecutive failed monitor cycles on one position before the owner is texted, default on its config.py line |
| `ACCOUNT_VALUE`, `ACCOUNT_SIZE` | config.py | a value set with /setaccount (kept in state.json) wins. Otherwise these are checked in that order, ignoring `$` and `,`; with none, `account_value()` returns None |

## Paid API use

| Variable | Read in | Default when unset |
|---|---|---|
| `API_MODE` | config.py | `ask_only`. One of `off`, `ask_only`, `full`; anything else falls back to `ask_only` |
| `API_MAX_CALLS_PER_DAY` | config.py | 60 paid calls per ET day. `0` removes the ceiling |
| `LEARN_ENABLED` | config.py | on. Only `0`, `false`, `no`, `off` turn it off |
| `BOT_BRAIN_MODEL` | assistant.py | the everyday chat model named in `assistant.model()` |
| `BOT_BRAIN_EFFORT` | assistant.py | `high` |
| `BOT_DEEP_MODEL` | assistant.py | the escalation model named in `assistant.deep_model()` |
| `BOT_DEEP_EFFORT` | assistant.py | `xhigh` |
| `BILLING_PROBE_MODEL` | assistant.py | the small model named in the billing probe |
| `RISK_CHECK_MODEL` | risk_gate.py | the small model named in `anthropic_news_check` |
| `BOT_MAX_TEXT_FILE` | assistant.py | 20000 characters of an uploaded text file |

## Recorder

| Variable | Read in | Default when unset |
|---|---|---|
| `RECORDER_SAMPLE_SECONDS` | trade_recorder.py | 60: the sampler's cadence, separate from monitoring |
| `RECORDER_GAP_AFTER_S` | trade_recorder.py | 180: silence longer than this is written down as a gap |
| `RECORDER_QUEUE_MAX` | trade_recorder.py | 4000 queued writes |
| `RECORDER_POOL_WIDTH` | trade_recorder.py | 10 strikes either side of the chosen one are recorded as the selection pool |
| `RECORDER_RETENTION_DAYS` | trade_recorder.py | 90. Used by the capacity estimate only; nothing is deleted by it |

## Runtime and deploy

| Variable | Read in | Default when unset |
|---|---|---|
| `DATA_DIR` | config.py | the repository folder. On Railway, point it at the volume |
| `BOOTSTRAP_STATE` | config.py | nothing seeded. JSON written as `state.json` on a fresh volume's first read |
| `RAILWAY_DEPLOYMENT_ID` | scanner.py | set by Railway. Unset, recorder rows say the deployment identity is unavailable |
| `BOT_TEST_MODE` | telegram.py | unset in production. Any non-empty value stops every real send; every test sets it |
