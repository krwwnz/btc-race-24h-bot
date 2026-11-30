"""Breakout Rider — a BTC momentum-breakout bot for agent-fun/bars-replay/v1.

Idea: the 1-minute cbBTC tape is mostly dead chop (a few bps a minute), so
frequent trading just bleeds the ~13-26 bps round-trip cost. The money in the
dev window sits in two or three hourly breakouts of 2-3%. This bot waits for
one, rides it with a trailing stop, and otherwise holds cash.

Rules, all decided on a bar's close and filled at the next bar's open:
  * Entry (long only, full equity): the 60-bar return is at least +0.50% AND
    the 30-bar return is at least +0.30% — a breakout confirmed on two
    horizons, so a single-minute spike cannot trigger it.
  * Exit (sell the whole position): take profit at +2.0% over cost, a hard
    stop-loss at -1.2% under cost, a trailing stop 1.0% below the highest
    close since entry, or the 60-bar return turning to -0.70% or worse
    (momentum dead).
  * After an exit, sit out 30 bars before the next entry.
  * No trade before 61 closes are on the tape; no trade while warming up.

Deterministic: every decision is a pure function of the closes seen so far.
No clock, no network, no randomness, no environment reads. Standard library
only, plus the vendored kit shim under vendor/ (a byte-identical copy of the
kit's sdk/makefun_bars.py, which the rules leave out of authorship counts).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
HISTORY = 61            # closes kept: need the close 60 bars back
ENTRY_RET_60 = 0.005    # +0.50% over 60 bars
ENTRY_RET_30 = 0.003    # +0.30% over 30 bars
TAKE_PROFIT = 0.02      # +2.0% over cost
STOP_LOSS = 0.012       # -1.2% under cost: a hard floor for a failed breakout.
                        # The trailing stop alone caps the loss once the trade
                        # has run up, but a breakout that reverses at once
                        # never builds a peak to trail from; this floor bounds
                        # that case. It never fired on the dev window (both
                        # exits there were the take-profit and the dead-
                        # momentum rule), so it costs nothing on dev and only
                        # caps the downside on the unseen race window.
TRAIL = 0.01            # 1.0% below the peak close since entry
DEAD_RET_60 = -0.007    # -0.70% over 60 bars: momentum dead
COOLDOWN_BARS = 30
MAX_SLIPPAGE_BPS = 200  # 2% past the close the order was decided on


class Rider:
    """The strategy state: the close tape, the peak since entry, the cooldown."""

    def __init__(self):
        self.closes = []          # latest closes, oldest first, ints
        self.peak = None          # highest close seen while holding
        self.cool = 0             # bars left before the next entry may fire

    def note_close(self, close):
        self.closes.append(close)
        if len(self.closes) > HISTORY:
            self.closes.pop(0)

    def ret_bars(self, back):
        """Return over the last `back` bars, or None without enough tape."""
        if len(self.closes) <= back:
            return None
        old = self.closes[-1 - back]
        now = self.closes[-1]
        if old <= 0:
            return None
        return now / old - 1.0

    def decide(self, state):
        held = state.positions.get(SYMBOL)
        if held is not None:
            close = state.close(SYMBOL)
            if close is None:
                return []
            if self.peak is None or close > self.peak:
                self.peak = close
            value = state.value(SYMBOL, held.qty)
            gain = value / held.cost - 1.0 if held.cost > 0 else 0.0
            ret60 = self.ret_bars(60)
            if gain >= TAKE_PROFIT:
                return [self._sell(state, held)]
            if gain <= -STOP_LOSS:
                return [self._sell(state, held)]
            if close <= self.peak * (1.0 - TRAIL):
                return [self._sell(state, held)]
            if ret60 is not None and ret60 <= DEAD_RET_60:
                return [self._sell(state, held)]
            return []
        # Flat: maybe enter.
        self.peak = None
        if self.cool > 0:
            self.cool -= 1
            return []
        if state.warming_up:
            return []
        ret60 = self.ret_bars(60)
        ret30 = self.ret_bars(30)
        if ret60 is None or ret30 is None:
            return []
        if ret60 >= ENTRY_RET_60 and ret30 >= ENTRY_RET_30:
            spend = state.cash
            room = state.weight_room(SYMBOL)
            if room < spend:
                spend = room
            if spend < int(state.hello["fees"]["min_notional_quote_units"]):
                return []
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": spend,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    def _sell(self, state, held):
        self.cool = COOLDOWN_BARS
        self.peak = None
        return {"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                "max_slippage_bps": MAX_SLIPPAGE_BPS}


RIDER = Rider()


def on_batch(state, batch):
    for bar in batch["bars"]:
        if bar["symbol"] == SYMBOL:
            RIDER.note_close(int(bar["c"]))
    return RIDER.decide(state)


makefun_bars.run(on_batch)
