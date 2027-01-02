# Sources

This page lists each outside source the code can read, the terms it is read under, and the rulings that quote
those terms. It is built from Issue #1122, the risk log, and nothing else (ARCHITECT 2026-11-24, addendum 521
item 4(b)); DEV 3's list of outside hosts on #1122 (comment 7151636911) is its base (ARCHITECT 2026-11-25,
addendum 533 item 4).

**This repository ships no data but the trimmed provider answers under tests/fixtures, which its tests read; each
folder's README names the ruling that ordered it. Whoever builds from it brings their own access and their own
reading of each source's terms.** (The sentence is the architect's, ARCHITECT 2026-11-29, addendum 593 item 4(b).)
The folders, each with its source and its ruling as its README names them (#1122, comment 7257127557):

- tests/fixtures/kalshi_history: Kalshi's public market data, scripts/kalshi_history_probe.py's kept payloads of
  2026-10-14, trimmed. Addendum 67 item 1 and addendum 68 item 5.
- tests/fixtures/kalshi_476: Kalshi's KXMLBGAME markets of #476, written from the operator's relay of the 2026-10-18
  console lines ("No raw payload was kept"). Addendum 127 item 3(b).
- tests/fixtures/lineups_history: API-Football's /fixtures/lineups answers of 2026-10-16, kept as whole files.
  Addendum 83 item 5(c).
- tests/fixtures/odds_payloads: API-Football's /odds answer for one fixture (scripts/odds_payload_probe.py --sport
  soccer, 2026-10-20), trimmed to one bookmaker and one bet. Addendum 147 item 1.
- tests/fixtures/value_shadow: no README.

How to read it:

- "Host" is the project's own server; "laptop" is the operator's machine. "By hand" means no unit, chain or routine
  step runs it.
- Keys are named by their variable only. No value of any key is in this repository.
- Paths are repo-relative. Line numbers are not repeated here: #1122 carries them at the commits it read (9fcd5e8
  and 3b63269).
- A quotation is copied from the addendum or the #1122 entry it cites. "None found" means #1122 found no terms read
  in the repo for that source.
- The operator's statement of purpose (521 item 1) is quoted whole on #1122 as the ground he accepted these terms
  on: "It is his ground and not a finding of mine about what any terms page means." (ARCHITECT 2026-11-24,
  addendum 521 item 3)

## The NHL league's host (api-web.nhle.com)

- **What reads it:** nhl-goalie-sync (src/ingestion/nhl_goalies.py), nhl-shot-sync (src/ingestion/nhl_shots.py)
  and availability-nhl-observe (src/availability/nhl_landing.py). No key is sent.
- **Host:** nhl-daily steps 7 and 8, on the sp-nhl-daily timer (deploy/hosting/chains.py); the unit
  sp-availability-observe, year-round.
- **Laptop:** nhl-goalie-sync, as a step of the morning routine (deploy/hosting/laptop_routine.py). It has no timer
  and no launchd job; it runs when the architect's block runs the routine.
- **By hand:** nhl-goalie-sync and nhl-shot-sync with their defaults, --start 2023-10-01 or --refresh;
  availability-nhl-observe --dry-run, which keeps nothing and is run by hand on the host in the enablement recipe
  (docs/specs/hosting-h1.md); nhl-goalie-audit; scripts/nhl_api_probe.py; scripts/nhl_pbp_probe.py;
  scripts/nhl_starter_timing_probe.py.
- **Terms:** the league's terms page, its own date 2025-10-29, as the architect read it (ARCHITECT 2026-11-24,
  addendum 515 item 2):
  - It covers "the digital platforms, websites and online services that display or provide an authorized link to
    these Terms".
  - It says: "You may access, use, and display the Services, but only for non-commercial, informational, personal
    use".
  - It forbids "unauthorized spidering, scraping, or harvesting of content or information, or use any other
    unauthorized automated means to compile information".
  - "It names no API, no data feed, no statistics and no betting."
- **Read under:** a risk the operator accepted. His words: "we can continue. Just log it as a risk. The day we sell
  anything is when I'm going to have to rethink it" (addendum 516 item 1). Ruled: "IT IS LOGGED AS A RISK, NOT
  CLOSED AS A QUESTION." (ARCHITECT 2026-11-24, addendum 516 item 2(b))

## MoneyPuck (moneypuck.com)

- **What reads it:** scripts/nhl_api_probe.py, part M1, by hand. No unit reads it.
- **Laptop:** the files its data page lists, fetched by the architect's block only. They sit in
  logs/sources/moneypuck/, none tracked by git (addendum 538 item 1). That folder is on the laptop and gitignored
  (logs/ in .gitignore); it is not a path in this repository.
- **Terms:** the data page's own words, read by the architect (ARCHITECT 2026-11-25, addendum 537 item 2(a)):
  - "The data below is free to use for non-commercial purposes and by journalists for ad-hoc use."
  - "Please clearly credit MoneyPuck.com in all cases where you are showing anything using our data as an input."
  - "Non-approved scraping of the MoneyPuck website will be blocked."
  - "Please message us for approval before scraping any data not listed on this page."
- **The files' own words** (addendum 538 item 2): the player and team dictionary repeats the page; the shot
  dictionary says "You are welcome to use this data in any work. Just please cite MoneyPuck.com". Ruled: "Nothing
  loosens: 517's conditions hold for every file as written, the narrower sentence governs, and the trigger of 516 is
  unchanged." (ARCHITECT 2026-11-25, addendum 538 item 2(c))
- **Read under:** a risk the operator accepted. His words: "reopen Moneypuck" (addendum 517 item 1). Its conditions
  (ARCHITECT 2026-11-24, addendum 517 item 2):
  - (b) "ONLY THE FILES ITS DATA PAGE LISTS, fetched by my block. No page of the site is scraped; the page says it
    blocks that and asks for approval first."
  - (c) Credit by name: "a page, an export, a README line or a record that shows something built on these files
    says so by name."
  - (d) "THE FILES STAY ON THE LAPTOP, in a gitignored folder. Nothing of them goes into the repo, an Issue, a PR,
    the mirror or the channel; counts and my sentences only."
  - (e) "RAW FIELDS ONLY AS INPUTS until I rule a derived column in."

## api-sports (one shared account)

Each product's key falls back to `API_FOOTBALL_KEY`. For every product below, two hand runs of
deploy/hosting/bootstrap.py plan syncs, and those syncs write to that machine's database: its run on the host, and
its catch-up with --apply on the laptop.

- **Football, v3.football.api-sports.io** (src/adapters/api_football.py; the RapidAPI host instead when
  `API_FOOTBALL_HOST` names it). Host: the soccer chains, weekly-fullseason for each soccer line of its list, the
  window, freshen:SOCCER, the soccer closing and sp-cup-observe; soccer-refresh and sp-web's admin jobs and match
  refresh by hand. Laptop: the routine's `--weekly` pass. By hand: scripts/lineup_history_probe.py,
  scripts/intl_source_probe.py, scripts/lineup_timing_probe.py (to run on the laptop), scripts/odds_payload_probe.py,
  and scripts/second_wave_read.py's `status` mode (one GET /status, on the host; `API_FOOTBALL_KEY`, the host by
  `API_FOOTBALL_HOST`; #1122, comment 7257127412).
- **American football, v1.american-football.api-sports.io** (src/adapters/api_american_football.py;
  `API_AMERICAN_FOOTBALL_KEY`). NFL and NCAA. Host: the NFL and NCAA chains, weekly-fullseason if its list has NFL
  or NCAA lines, the window, freshen:NFL and the NFL closing. Laptop: routine steps 8 to 10 and the `--weekly`
  pass. By hand: scripts/ncaa_rekey_receipt.py (to run on the laptop),
  scripts/ncaa_hawaii_receipt.py, scripts/ncaa_listing_probe.py, scripts/kickoff_receipt.py,
  scripts/nfl_injury_position_probe.py, scripts/nfl_qb_probe.py, scripts/nfl_qb_coverage.py,
  scripts/odds_payload_probe.py, and scripts/nfl_neutral_site_receipt.py (one GET /games for each season with no kept
  answer, through nfl_qb_probe.py's client; `API_AMERICAN_FOOTBALL_KEY`, else `API_FOOTBALL_KEY`; its file names no
  machine; #1122, comment 7257127412). One by-hand probe of this list left the tree by addendum 768
  (docs/RETIRED.md; #1122, comment 7999474606).
- **Hockey, v1.hockey.api-sports.io** (src/adapters/api_hockey.py; `API_HOCKEY_KEY`). Host: nhl-daily's
  sync-matches and sync-odds, the window, and weekly-fullseason if its list has an NHL line. Laptop: routine step 11
  and the `--weekly` pass. By hand: scripts/h2_goalie_probe.py, scripts/odds_payload_probe.py. The first reads
  `API_HOCKEY_KEY`, then `API_AMERICAN_FOOTBALL_KEY`, then `API_FOOTBALL_KEY` (#1122, comment 7258796121).
  Two by-hand probes of this list left the tree by addendum 768 (docs/RETIRED.md; #1122, comment
  7999474606).
- **Basketball, v1.basketball.api-sports.io** (src/adapters/api_basketball.py; `API_BASKETBALL_KEY`, then
  `API_FOOTBALL_KEY`, the same order in scripts/basketball_source_probe.py; #1122, comment 7258796121). Host:
  nba-daily (enabled), ncaamb-daily (enabled 2026-12-04, addendum 648 item 1(e)), the window when their rows are in it, and weekly-fullseason
  if its list has NBA or NCAAMB lines. Laptop: routine steps 6 and 7 and the `--weekly` pass. By hand:
  scripts/basketball_source_probe.py, section (i); scripts/nba_certification_receipt.py, to run on the laptop.
- **Baseball, v1.baseball.api-sports.io** (src/adapters/api_baseball.py, src/ingestion/mlb_apisports.py;
  `API_BASEBALL_KEY`). Host: mlb-history, enabled, daily, and weekly-fullseason if its list has an MLB line. In
  sync-teams and sync-matches MLB, the sync-hold check comes before the fallback; #1122 knows the host's settings
  from the template only, where `SP_SYNC_HOLD` is empty, so it does not say whether a hold on the host stops
  mlb-history's read today (the window's sync-odds, below, is ruled outside the sync hold). Laptop: the four
  capture-odds launchd jobs (scripts/setup_clv_capture.sh) and mlb-closing's sync-odds. By hand:
  scripts/mlb_apisports_probe.py and scripts/mlb_phase_b_probe.py, on the laptop; scripts/odds_payload_probe.py,
  whose machine is not recorded.
  - **The window's MLB sync-odds** on the host is outside `SP_SKIP_FAMILIES` and the sync hold: "quiet only while no
    unfinished MLB game is stored on the host." (ARCHITECT 2026-11-25, addendum 533 item 4(d))
  - **The laptop's capture-odds jobs:** "THEY ARE UNLOADED FOR THE OFF-SEASON." "the four plist files stay, and
    nothing is deleted. They are loaded again by my block before the season." (ARCHITECT 2026-11-25, addendum 547
    item 2)
- **Terms:** none found, for all five products and RapidAPI. The nearest line, "api-sports products are licensed
  separately" (docs/CLI.md), is about plan coverage.

## MLB's league feed (statsapi.mlb.com)

- **What reads it:** src/adapters/mlb_stats_api.py (the MLB syncs, sync-pitchers, sync-umpires and the rest #1122
  lists) and the closing watch's feed probe (deploy/hosting/closing.py). No key.
- **Host:** no unit reads it. sp-web's MLB routes on the host (src/web/routes/admin.py, src/web/routes/matches.py):
  "by hand only, and that source refuses the host." (ARCHITECT 2026-11-25, addendum 533 item 4(c))
- **Laptop:** routine step 1; the closing-watch launchd job (scripts/setup_closing_watch.sh), loaded for the family
  MLB alone (addendum 547 item 1(a)). Off-season: "with no game stored to close or to slate, a tick starts nothing;
  the feed probe and the day's unit are reached only on a day a slate or a closing is due. So in the off-season it
  reads no outside host." (ARCHITECT 2026-11-25, addendum 547 item 3)
- **By hand:** scripts/mlb_pitcher_probe.py.
- **Terms:** none found.

## Kalshi's public market data (external-api.kalshi.com/trade-api/v2)

- **What reads it:** src/adapters/kalshi.py and src/adapters/kalshi_tennis.py, through sync-kalshi and its sport
  variants, sync-matches ATP and WTA, kalshi-probe, kalshi-replay and kalshi-history
  (src/ingestion/kalshi_sync.py, src/ingestion/kalshi_history.py). No key.
- **Host:** the soccer, NFL, NHL, NBA and NCAA chains, the window, the freshen chains and the closings;
  ncaamb-daily from 2026-12-04 (addendum 648 item 1(e)); tennis-daily from 2026-12-31 (addendum 838); the bootstrap's run (deploy/hosting/bootstrap.py) by hand.
- **Laptop:** routine steps 5 and 14.1 to 15.2; mlb-closing's sync-kalshi.
- **By hand:** scripts/kalshi_event_probe.py, scripts/kalshi_history_probe.py, scripts/basketball_source_probe.py
  (section iii), scripts/tennis_source_probe.py, scripts/tennis_certification_receipt.py, and
  scripts/second_wave_read.py's `kalshi` mode (unsigned GETs of /series, /events and /markets, paged, on the laptop;
  no key; #1122, comment 7257127412).
- **Terms:** none found for the API or the site. What the code reads is each tennis series' contract_terms_url and
  its rules fields, which are market rules.

## Kalshi's trading API (api.elections.kalshi.com/trade-api/v2; demo-api.kalshi.co beside it)

GETs only. src/walters/kalshi_pool.py reads /portfolio/positions and /portfolio/balance, signed. The by-hand
probe, scripts/kalshi_trade_api_probe.py, sends per environment (production, then demo; `--demo-only` for demo alone)
an unsigned GET /exchange/status, then signed GETs of /portfolio/balance, /portfolio/orders and /portfolio/fills
(#1122, comment 7257127412). Keys: `KALSHI_API_KEY_ID` and `KALSHI_PRIVATE_KEY_PATH`; for demo,
`KALSHI_DEMO_API_KEY_ID` and `KALSHI_DEMO_PRIVATE_KEY_PATH`. The two hosts in the heading are the defaults:
`KALSHI_TRADE_BASE` and `KALSHI_DEMO_BASE` override them. The bases are in scripts/kalshi_trade_api_probe.py;
src/walters/kalshi_pool.py loads the production one from it. desk-unit
(src/walters/desk_unit.py) reads the pool when the day has no unit file, and the Desk's annotate / parlays document
does the same (src/walters/desk_policy.py). It writes the day's unit file and no table.

The ruling on the read (ARCHITECT 2026-11-25, addendum 547 item 4): "closing.py's SENTENCE IS THE TRUE ONE. A slate
or a closing run reads the day's unit, and that read opens Kalshi's trading API when the day has no unit file. The
laptop's watch runs both for MLB in season, so its job does open that API, for that one read."

The machines that make that read:

- **Host:** sp-closing-watch (enabled). Its closing run and its slate run each call desk-unit
  (deploy/hosting/closing.py), which reads the pool once per ET day. scripts/kalshi_trade_api_probe.py is to run on
  the host, by hand.
- **Laptop:** the closing-watch launchd job, for MLB alone (addendum 547 item 1(a)). In MLB's season it runs slates
  and closings, so it makes the day's unit read; in the off-season a tick starts nothing (addendum 547 item 3). cli.py
  also says "the laptop's morning block runs it for the record".
- **Terms:** none found. docs.kalshi.com is cited only for field meanings.

## CFBD (api.collegefootballdata.com)

- **What reads it:** ncaa-cfbd-labels (src/ingestion/ncaa_cfbd.py; `CFBD_API_KEY`); scripts/ncaa_source_probe.py by
  hand. The probe sends its requests to `--base`, whose default is the host in this heading, with the key that
  `--key-env` names, by default `CFBD_API_KEY` (#1122, comment 7258796121).
- **Host:** weekly-fullseason's last step, metered. **Laptop:** no unit and no routine step; ncaa-cfbd-labels is run
  there by hand, by the operator, as docs/CLI.md says (#1122, comment 7258796121).
- **Terms:** a ruling and code comments, no quoted text of the terms page. The #176 probe-read ruling, item (5):
  "payloads stay under exports/ (their terms allow private storage and forbid republishing the data; this repo is
  public)". The code: "CFBD's terms allow private storage and forbid republishing".

## nflverse (github.com release file)

- **What reads it:** availability-nflverse (src/availability/nflverse.py). The redirect is followed to
  release-assets.githubusercontent.com. No key.
- **Host:** availability-daily, daily; the 2025 read by hand.
- **Terms:** the licence is recorded as CC BY 4.0, with an attribution line (src/availability/nflverse.py,
  src/availability/record.py, docs/specs/availability-record.md).

## football-data.co.uk (www.football-data.co.uk)

- **What reads it:** soccer-odds-history (src/ingestion/soccer_odds_history.py), by hand only. Its `--url` can name
  any host. No unit and no routine step reads it; the machine is not recorded. No key.
- **Terms:** none found.

## Open-Meteo (api.open-meteo.com, archive-api.open-meteo.com)

- **What reads it:** capture-weather, capture-weather-nfl, backfill-weather and sp-web's match page
  (src/web/weather.py). No key.
- **Host:** nfl-prematch's capture-weather-nfl; sp-web. **Laptop:** mlb-closing's capture-weather.
- **Terms:** none found.

## The NBA

### The league's statistics

- **What reads them:** no command, chain step or unit. The league's hosts are named only by hand probes.
- **Terms,** as the architect read them, the page's own date 2026-07-13 (ARCHITECT 2026-11-24, addendum 520 item
  2(a)): they "may only be used, displayed, or published for legitimate news reporting or private, non-commercial
  purposes"; they "may not be used in connection with any gambling activity (including legal gambling activity)";
  and not "in connection with any website, product, or service that features a database" of comprehensive,
  regularly updated statistics without consent.
- **Read under:** a risk the operator accepted, for the host only. "THE OPERATOR HAS SAID YES" on this source
  (addendum 518 item 3). Asked where the entry should be logged, he answered "let's keep it public", and "He did not
  say otherwise on the source." (addendum 520 item 1). His reading of the clause, in his words: "we're not betting.
  We do future and commodities" (addendum 518 item 3). The architect: "I record it as his. It is not a finding of
  mine" (ARCHITECT 2026-11-24, addendum 520 item 2(b)).
- **Conditions:** "one machine, the host; nothing of it on the laptop, the repo, the mirror, a bulletin, the Cockpit,
  an Issue or a PR; one fetch per published document; the timer stops the same day on any objection and everything
  obtained is destroyed; the terms phase is re-run before any feed is enabled and at each season's start."
  (ARCHITECT 2026-11-24, addendum 520 item 2(c)). No read is ordered: "No read of the league's statistics is ordered
  (520), and I order none while its pages answer our client with a refusal." (ARCHITECT 2026-11-25, addendum 533
  item 2(b) Q4)

### cdn.nba.com

- **What reads it:** scripts/basketball_source_probe.py, section (ii), by hand. Its defaults are marked
  "UNVERIFIED". No unit reads it.
- **Terms:** "CLOSED: not needed, terms not read" (BACKLOG.md).

### The injury report (nba.com)

- **What reads it:** scripts/nba_injury_report_probe.py, by hand. The file holds no URL default. Its TERMS phase
  reads the page and robots.txt; its REPORT phase is host only. No unit reads it.
- **Terms:** 368 item 3's conditions are the terms read on record (BACKLOG.md), and the terms console is on #839.
  No repo file holds the terms text that 520 item 2(a) quotes.
- **The first door, closed by access:** "THE INDEX IS CLOSED BY ACCESS"; "The operator's accepted risks (368, 520)
  are about terms; none of them is about a door that is shut." (ARCHITECT 2026-11-25, addendum 531 item 2(c))
- **Route 3, by the operator's decision:** "go route 3 for now" (addendum 553 item 1). Its conditions (ARCHITECT
  2026-11-25, addendum 553 item 2):
  - (a) The index, the terms page and the schedule "are closed by access and are not asked again."
  - (b) "ONE PUBLISHED REPORT DOCUMENT, ASKED FOR DIRECTLY from the host that serves the documents"; "the probe's own
    plain client name; one request; no redirect followed."
  - (c) "NOTHING IS DISGUISED: no other client name, no other address, no header that is not ours."
  - (d) "A REFUSAL THERE ENDS IT."
  - (e) "368 AND 520 ARE UNCHANGED: the host alone; nothing of a report or of the league's statistics on the
    laptop, the repo, the mirror, a bulletin, the Cockpit, an Issue or a PR; the console is structure only; the
    receipt stays on the host, mode 600."
  - (f) "THIS IS A PROBE OF ONE DOCUMENT, NOT A FEED."

## SportsDataIO (api.sportsdata.io)

- **What reads it:** scripts/nhl_source_probe.py, by hand, to run on the laptop. No unit reads it. Keys:
  `SPORTSDATAIO_NHL_KEY`, then `SPORTSDATAIO_API_KEY` when the first is unset or blank (#1122, comment 7257127412).
  The host in this heading is the default: `--base-url` sends the keyed requests elsewhere (#1122, comment 7258796121).
- **Terms:** none found. The probe takes `--terms-url`, which has no default.

## tennis-data.co.uk (www.tennis-data.co.uk)

- **What reads it:** scripts/tennis_source_probe.py, by hand, recorded as run from the laptop. No unit reads it.
- **Closed by access:** a read failed with HTTP 403, "by ACCESS, not by terms" (BACKLOG.md). "tennis-data.co.uk
  STAYS CLOSED: that was access, not terms (270 item 1)." (ARCHITECT 2026-11-24, addendum 518 item 2(d))

## The tennis archive (GitHub tennis_atp and tennis_wta)

- **What reads it:** no code reads it from GitHub. It is fetched by the architect's block alone, onto the laptop.
  "THE CERTIFICATION is my addendum on the structure receipt's console over the fetched files" (ARCHITECT
  2026-11-25, addendum 533 item 3 Q1).
- **Terms:** the licence, as read from a fork's copy of its README (addendum 270 item 3): "is licensed under a
  Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License … In other words: Attribution is
  required. Non-commercial use only."
- **Read under:** a risk the operator accepted. His words: "let's do both" (addendum 518 item 1). Its conditions
  (ARCHITECT 2026-11-24, addendum 518 item 2):
  - (b) "Fetched by my block alone, onto the laptop, into a gitignored folder. Nothing of it and no table made from
    it goes into the repo, an Issue, a PR, the mirror or the channel."
  - (c) "Credit by name wherever something built on it is shown."
  - (e) "a tennis candidate may now name the archive as history."
  - And: "The map and any rating state are files beside the archive in the laptop's ignored folder, each with its
    sha256. Nothing made from the archive sits in sports.db." (ARCHITECT 2026-11-25, addendum 533 item 3 Q2)

## Hosts the code writes to or runs on

These are in #1122's list but are not data sources.

- **ntfy.sh, the default server:** written to, not read (deploy/hosting/sp_notify.py); `NTFY_SERVER` names another
  server in its place. The host's failure, window and closing pages; on the laptop, the closing-watch job's pages and
  the one test page its setup sends. Terms: none found.
- **github.com, the private exports mirror,** over git and SSH (deploy/hosting/exports_mirror.py): pushed by the
  host's chains, its closings and sp-exports-squash, and by the laptop's block and closing watch. The mirror repo's
  own runner runs compare.yml on push (deploy/exports-mirror/compare.yml). The Cockpit (tools/cockpit.html) reads
  it in the viewer's browser: from api.github.com with a token kept in the browser, a call the published artifact's
  CSP blocks (docs/specs/exports-mirror.md), and through the viewer's own claude.ai GitHub connector, read only.
  Terms: none found (api.github.com, claude.ai).
- **github.com, this repository's own origin:** the registry's fetch of its laptop branches before a cohort freeze,
  run record or reservation (src/walters/registry.py). "our own origin. Listed, nothing owed." (ARCHITECT
  2026-11-25, addendum 533 item 4(e))
- **api.github.com and the package index, from this repository's Actions:** scripts/ledger.py and CI's pip install
  (.github/workflows/ledger.yml, .github/workflows/ci.yml). Terms: none found.
- **Deploy and provisioning, by hand on the host:** the deploy script's tag fetch from origin and its pip install of
  requirements.txt, which names no index host (deploy/hosting/sp_deploy.py); apt, the tailscale.com install
  script, and unattended-upgrades. Terms: none found.

## Named in the code, but no host is read

- The Odds API: its key is loaded (config.py) and nothing else reads it.
- FlashScore: a stub that raises (src/adapters/flashscore.py). It says "scraping it violates their ToS".
- The Anthropic API: src/private/provider_claude.py names it, for the inferred layer's timed reader and its bench
  (cli.py inferred-read and inferred-bench). No news domain is listed (src/private/domains.json; ARCHITECT 2026-12-22,
  addendum 753 item 6), so every run of either is refused before anything is sent.

## The laptop's launchd jobs

As the architect's read-only block found them (ARCHITECT 2026-11-25, addendum 547 item 1, for 533 item 4(a)): six
are loaded, each with its plist file, and no plist carries an environment key.

- The closing watch, every 60 seconds, for the family MLB alone. Its feed probe reads MLB's league feed, and its
  slate and closing runs make the day's unit read of Kalshi's trading API. Through mlb-closing's steps it also reads
  api-sports baseball (sync-odds), Kalshi's public market data (sync-kalshi) and Open-Meteo (capture-weather), and
  it writes to ntfy.sh and the exports mirror. Each is above.
- Four capture-odds jobs, at 08:00, 12:00, 16:00 and 20:00 local, each for MLB 2026 (api-sports baseball, above),
  ruled unloaded for the off-season (547 item 2).
- The backup pull, from the project's own host (deploy/hosting/pull_backup.py). That is not an outside host.

The export pull (deploy/hosting/pull_exports.py, which reads the project's own host) is not installed on the laptop.

## Kept elsewhere

- **#1122 is the Issue of record.** "It stays open; it is a standing limitation, never a finished one." (ARCHITECT
  2026-11-24, addendum 516 item 2(b))
- **Its trigger, for the five accepted risks** (the league's host, MoneyPuck, the tennis archive, the NBA's
  statistics, the NBA's report documents by route 3): "BEFORE ANYTHING OF THIS PROJECT IS SOLD, THIS RISK IS READ
  AGAIN AND RULED AGAIN." (ARCHITECT 2026-11-24, addendum 516 item 2(b)). Those words are 516's. The other four carry
  the same trigger by their own wording, each pointing back to 516: 517 item 2(a), 518 item 2(a), 520 item 3 and
  553 item 2(g). The NBA's statistics are also read again each time the terms phase is re-run (520 item 3).
- **A change to a source's terms or route is a ruling, not an edit of this page.** The page follows #1122 and the
  rulings placed on it.
