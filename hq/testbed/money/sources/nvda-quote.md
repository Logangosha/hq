---
name: nvda-quote
domain: gauchat-finances
purpose: "NVIDIA's share price (sample: the test's own quote file, in Yahoo's chart shape)"
where: { web: "http://localhost:8766/static/test-quote.json" }
kind: web
shape: "Yahoo chart data: chart.result[0].meta (price, previous close, time)"
history: none
used_by:
  stock-watch: [read]
---
