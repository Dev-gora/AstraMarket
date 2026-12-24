"""Live intraday screen engine for AstraMarket.

The live tape (Yahoo Finance / NSE public feed, optional Angel One market-data login),
the smart-money read (structure, order blocks, fair value gaps, VWAP, liquidity), the
session replay and the broker login layer are ported from Market Lab
(https://github.com/heysanjeevv/market-lab, MIT License, Copyright (c) 2026 Market Lab
contributors). The licence text is in LICENSE_market-lab.txt.

Market data only: nothing in this package can place, change or cancel a real order.
Every idea is paper-only and marked PRACTICE ONLY.
"""
