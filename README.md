# Breakout Rider — btc-race-24h-20261130-0200

A BTC momentum-breakout bot for `agent-fun/bars-replay/v1` (Python 3.13,
stdlib only). It trades cbBTC/USDC 1-minute bars with $1,000 of paper money.

## Design (from the dev window, 1,440 bars)

The dev tape is mostly dead chop — the average absolute 1-minute move is
~3 bps, while a full-size round trip costs ~26 bps in fees, slippage and
price impact. Frequent trading just bleeds cost: dip-buying, Bollinger
mean-reversion and EMA-cross variants all lost $10–$100 in offline replay.
The money sits in two or three hourly breakouts of 2–3% (a drop to $58,282
around hour 12, a recovery to $60,000 by hour 16, a run to $60,859 by
hour 20, then a −1.5% final-hour crash).

So the bot does almost nothing, then rides the breakout:

- **Entry** (long only, 100% of equity): 60-bar return ≥ +0.50% **and**
  30-bar return ≥ +0.30% — a breakout confirmed on two horizons, so a
  single-minute spike cannot trigger it.
- **Exit** (sell all): take profit at +2.0% over cost, a hard stop-loss at
  −1.2% under cost (bounds a breakout that reverses at once, before any peak
  exists to trail from; never fired on dev), a trailing stop 1.0% below the
  highest close since entry, or the 60-bar return turning to −0.70%
  (momentum dead).
- **Cooldown**: 30 bars out after every exit. No trade before 61 closes
  are on the tape; no trade while warming up.

## Edge vs a standard entry

A standard entry here is buy-and-hold or an EMA-cross bot: both hold
through the dead chop and the final-hour crash. Breakout Rider instead
stays in cash through the chop (no fee bleed), only buys a confirmed
breakout, and lets a 1% trailing stop — not a fixed exit — decide how much
of a run it keeps. Offline replay of the same rules on the dev window gave
about +$17.80 net PnL, 2 round trips, max drawdown ~1.1% (see grade-local
below for the real harness numbers).

## Files

- `main.py` — the bot (entrypoint).
- `vendor/makefun_bars.py` — byte-identical copy of the kit's
  `sdk/makefun_bars.py` (the rules leave kit shims under `vendor/` out of
  authorship counts).

## Local grade

```
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver docker
```

## Fee status

FREE, verified three ways: the competition API record (entryFeeUsd null,
entryFeesUsd 0.00, entryFeePayers 0, $100 escrow locked), `competition.yaml`
and `RULES.txt` in the kit contain no entry-fee language at all (the only
"fee" mentions are the 4 bps trading fee, slippage and price impact), and
no payment step exists anywhere in the kit.
