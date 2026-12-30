---
type: regex
pattern: '(?:^earlier record \S+: unchanged\n){9}(?!earlier record)'
flags: m
target: { source: file, path: state.txt }
weight: 1
---
