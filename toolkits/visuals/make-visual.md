---
name: make-visual
toolkit: visuals
description: "Show it, don't paste it: save a page, 3D view, diagram or SVG image you wrote whole; the chat shows it as a file with Preview (no tokens)"
inputs:
  name:    { kind: text, check: "the file's name with its ending: sauna-shell.html, layers.svg, plan.md; the same name again is its next version" }
  kind:    { kind: pick-one, options: [page, 3d, diagram, image, other], check: "what it is: page (HTML), 3d (a three.js page), diagram, image (SVG), other" }
  content: { kind: long-text, check: "the whole file, ready to open: a full HTML page (scripts from a CDN are fine), an SVG, Markdown" }
  note:    { kind: text, optional: true, check: "one line on what it shows: 3D view of the shell: walls, roof, stove spot" }
steps: script
outputs: The file, shown in the chat as a block with Preview and Download; kept in the domain's made/<run>/
skills: []
---
When the person asks for something to look at (a 3D view, a web page, a diagram, a drawing), make it a file instead of
pasting its code in the chat (owner, 2026-11-27: a three.js page of the sauna shell came back as code). Write the whole
file yourself, ready to open in a browser, then run this skill with it: HQ saves it in the domain's `made/` and the chat
shows it as a file block with **Preview** (a new window, fenced off from HQ) and **Download**. Don't paste the code too;
say in a line or two what it shows. A diagram or an image is an SVG (or an HTML page drawing one); a 3D view is an HTML
page with three.js from a CDN. HQ shows .html, .svg, .md, .txt, .json, .csv, .js and .css, up to 2 MB.
A list, a table, numbers or steps are never a file, however pretty they should look (*make this a pretty list,
grouped by store*): write them in your reply as the chat's blocks (a list block per group, a table block), which
the chat draws nicely. A file is for what blocks can't show: a page, a 3D view, a diagram, a drawing (owner, 2026-12-11).
To change a file you made in this chat (*add the lights*), make it again with the **same name**, whole, with
the change in: HQ keeps it as that file's next version (v2, v3) and the chat shows the newest, the older ones
still there to open (owner, 2026-11-29). Say in `note` what changed (*Added: 2x2 lights on the back panel*).
A new name only for a different thing.
