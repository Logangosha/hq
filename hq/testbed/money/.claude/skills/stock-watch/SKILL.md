---
name: stock-watch
description: "A share's price today, and whether it moved enough or crossed a line (no tokens)"
use: >-
  *How's NVIDIA doing?* → run it with `symbol` NVDA: its price and today's move. A watch on it (part-manager adds
  one: `{ watch: { source: nvda-quote, every: 15 minutes, check: script, show: ready, name: "NVIDIA price",
  input: { symbol: NVDA, name: NVIDIA, move: 5, below: 150 } } }`) shows each match once in Ready for you.
domain: gauchat-finances
inputs:
  symbol: { kind: text, check: "the share's ticker, like NVDA" }
  name:   { kind: text, optional: true, check: "what we call it, like NVIDIA" }
  move:   { kind: number, optional: true, check: "a match when it moves this many % in a day, either way, like 5" }
  below:  { kind: number, optional: true, check: "a match while it's under this price, like 150" }
  above:  { kind: number, optional: true, check: "a match while it's over this price" }
steps: script
outputs: "The price, today's move, and any match"
data:
  gauchat-finances/nvda-quote: [read]
skills: []
started_by: [human, { agent: financial-adviser }, { watch: { source: nvda-quote, every: 15 minutes, check: script, on_match: keep, show: ready, name: "NVIDIA price", input: { symbol: NVDA, name: NVIDIA, move: 5, below: 150 } } }]
---
A share's price (step 12c-6), from a web source of its quote (Yahoo's public chart data, read only). Run by hand it
says the price and today's move; as a watch it also answers which rules match now (a move of `move` % today, under
`below`, over `above`), each with a key, so HQ shows each one once: a move once a day, a line again only after the
price has been back on the other side.
