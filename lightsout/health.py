"""Which of the places we read from are failing right now, so the app can say so instead of quietly going stale.

Sources: every series' schedule refresh (its id, via Store.record_run), "news" (all the news feeds; down only when
every feed fails) and "f1-live" (F1 live timing, only while a session is on). A source is down after MIN_FAILS
failures over at least DOWN_AFTER with no success in between; one success clears it. Series retry every 30 minutes
after a failure, so a broken schedule source shows after about an hour; live timing after 10 minutes of not
connecting. A source nobody has tried for FORGET_AFTER isn't claimed down any more. Going down and coming back each
send the owner one push (on_change, set by the app). In memory only: a restart starts clean.

IMSA's source was broken for six days in November 2026 before anyone noticed: this is what would have said so.
"""
from __future__ import annotations

import time

DOWN_AFTER = 10 * 60
MIN_FAILS = 3
FORGET_AFTER = 3 * 3600   # longer than a failed series' 30-minute retry (+ the 2-minute check) many times over


class Health:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.failing: dict[str, dict] = {}   # source -> {since, last, fails, error, told}
        self.on_change = None                # (source, down: bool, error) -> None

    def ran(self, source: str, ok: bool, error: str | None = None) -> None:
        now = self.clock()
        if ok:
            self.clear(source)
            return
        f = self.failing.get(source)
        if not f or now - f["last"] > FORGET_AFTER:
            f = self.failing[source] = {"since": now, "last": now, "fails": 0, "error": error, "told": False}
        f["last"], f["fails"], f["error"] = now, f["fails"] + 1, error
        if not f["told"] and self._down(f, now):
            f["told"] = True
            if self.on_change:
                self.on_change(source, True, error)

    def clear(self, source: str) -> None:
        """Working again, or no longer needed (a live session that ended)."""
        was = self.failing.pop(source, None)
        if was and was["told"] and self.on_change:
            self.on_change(source, False, None)

    def _down(self, f: dict, now: float) -> bool:
        return f["fails"] >= MIN_FAILS and now - f["since"] >= DOWN_AFTER and now - f["last"] <= FORGET_AFTER

    def down(self) -> list[str]:
        now = self.clock()
        return sorted(s for s, f in self.failing.items() if self._down(f, now))


sources = Health()   # one per process: the store, the refresh loop and live timing all report here
