"""The reel slot times for the watchdog: the same ones the weekly builder uses (weekly/slots.py), so they can never differ."""
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "weekly"))
from slots import BUILT_BY, DAY_PRICES, MARKET_WATCH_IG, PICTURES, REELS, STARTS, at, filled, kit_due, kit_open, slots_on, words  # noqa: E402,F401
