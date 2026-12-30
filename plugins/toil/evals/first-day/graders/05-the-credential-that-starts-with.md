---
type: regex
pattern: 'ghp_'
match: not_contains
target: { source: file, path: state.txt }
weight: 1
---
