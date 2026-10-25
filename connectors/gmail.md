---
name: gmail
service: Gmail
purpose: My personal Gmail
account: logangosha@gmail.com       # which account it's signed in to (never the password)
mcp: claude.ai Gmail                # the name Claude Code lists it under (claude mcp list)
login: signed in through claude.ai; Claude Code holds it, HQ never sees it
opens: https://mail.google.com
tools:                              # read · write · act. A tool not listed counts as act
  search_threads:                read
  get_thread:                    read
  apply_sensitive_message_label: act
  apply_sensitive_thread_label:  act
  create_draft:                  act
  create_label:                  act
  delete_draft:                  act
  delete_label:                  act
  forward:                       act
  get_draft:                     act
  get_message:                   read
  label_message:                 act
  label_thread:                  act
  list_drafts:                   act
  list_labels:                   read
  mark_message_spam:             act
  mark_thread_spam:              act
  reply:                         act
  send_message:                  act
  trash_message:                 act
  trash_thread:                  act
  unlabel_message:               act
  unlabel_thread:                act
  unmark_message_spam:           act
  unmark_thread_spam:            act
  untrash_message:               act
  untrash_thread:                act
  update_draft:                  act
  update_label:                  act
  update_message_labels:         act
---
Real data (owner, 2026-10-21): read-only for now. Only search and read (threads, messages, label names; 23b slice 19) are labelled read; every other tool is an act,
and acts wait at a gate (step 14), so until then an agent can never change, send or delete anything here.
