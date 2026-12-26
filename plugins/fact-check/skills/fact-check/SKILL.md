---
name: fact-check
description: "Fact-checks factual claims against live web sources and against the local codebase, reporting each one with a verdict, a correction and a citation. Use when the user asks to fact-check or verify a document, article, draft, README or design doc, to check whether a claim is true, to confirm that what the docs say about the code is still what the code does, to trace whether a stated behaviour holds by following the call paths, to source or back up statements, or to audit the accuracy of what Claude itself said earlier in the conversation. Not a code review: it checks claims made about the code, not the quality of the code."
compatibility: Requires WebSearch and WebFetch for external claims; Read, Grep, Glob and Bash for claims about a repository
metadata:
  author: adampie
  version: "0.3.0"
---

# Fact check

Extract every factual claim from a piece of text, check each one against live
web sources or the code it describes, and report inline: verdict first,
correction next to the claim, worst first.

**Never answer from memory.** Every claim gets its own search or file read,
the obvious ones included, because those are where a stale detail survives. For
a claim about this repository, memory includes anything read earlier in the
conversation and the document being checked. Open the file again.

## Verdicts

| Mark | Verdict | Meaning |
| --- | --- | --- |
| `✓` | True | Sources agree with the claim as stated |
| `⚠` | Partly true | True only under a condition the claim omits, or true in substance with one detail wrong |
| `✗` | False | Sources state otherwise |
| `?` | No source | No adequate source found, after more than one search |

- **A verdict is as of today**, and for a repo claim, as of the tree checked. A
  claim that used to be true is `✗`: the reader is about to rely on it now. Put
  what changed, and when, in the correction. "Since March 2025, X" tells the
  author what to write.
- **An anchored past-tense claim stands on its own date.** "Linux gained Rust
  support in 6.1" stays `✓`. "Rust support in Linux is experimental" is a claim
  about now.
- **`?` is a real result.** Marking a claim false because a search came back
  empty invents a finding.
- **A near-miss number is `⚠`.** 83% against 85% is a wrong figure. Give both.

## 1. Extract the claims

| Asked for | What to check |
| --- | --- |
| A document, file, article, README or design doc | Read it in full, then extract |
| "fact-check what you just said" | Claude's previous message, quoted from the transcript |
| "fact-check this conversation" | Statements of fact from both sides, the user's included |
| "check the docs still match the code" | Every behavioural claim the doc makes |
| A comment or docstring | The claim it makes, against the function it sits on |

Check anything evidence could falsify: numbers, dates, attributions,
superlatives, causes, quotations, and anything stated as current fact. Skip
opinions, predictions, definitions, hypotheticals and the user's statements
about their own intent, and list what was skipped in one line, because dropping
a claim silently reads as endorsement. If nothing is checkable, say so and stop.

Quote each claim verbatim, and split compound sentences so that one verdict
never hides which half is wrong. "The reconciler runs once every 24 hours from a
cron" is three claims: the period, the cron, and that nothing else runs it. The
third is the one nobody thinks to check.

Before the first search, send one line with the count by where each claim will be
settled, such as `8 claims: 2 web, 6 repo`, and for code, the tree: "Checking
against `main` at 7949a10". Past roughly fifteen web claims, confirm the scope
first. Repo claims do not count towards that: take longer rather than sample.

## 2. Find the evidence

The claim decides where to look, not the document it appears in.

| Claim is about | Evidence |
| --- | --- |
| The world outside the repo | Web search |
| This repository's code, config, schema or behaviour | The files themselves |
| A dependency's behaviour | Its source or docs **at the version the lockfile pins**, not the current docs |
| When something changed, or who changed it | `git log`, `git blame`, tags |

### Web claims

- **Search in neutral terms.** "Rust 1.0 release date", not the claim itself.
  Results are summarised by a model that leans toward agreeing with the question.
- **Find the latest position.** For anything versioned, ranked, priced, regulated
  or in the present tense, add the current year and look for what superseded the
  claim. The first result is often the announcement that was current when the
  text was written.
- **Prefer the primary record:** the release notes, filing, paper or statistical
  release over anything written about it. If a search returns only commentary,
  fetch the source it cites. On conflict the primary source settles it; never
  average two answers.
- **Check independence.** A figure cited to the party it flatters is that party
  repeating itself.

`references/sources.md` ranks source types by domain and lists the signs of a
content farm.

### Repo claims

- **Search for the symbol, not the claim's wording.** Searching for "every 24
  hours" finds the comment that repeats the claim.
- **Find every reference, then stop.** One call site that fits proves nothing,
  because a second one is usually what falsifies the claim. "Only", "never" and
  "always" are settled only by a search that would have found the counterexample.
- **Follow the path to where the behaviour is decided:** the schedule, loop
  bound, guard or retry policy, not the function the claim names.
- **The code outranks everything that describes it:** source, then config, tests,
  comments, docs, commit messages. A doc and the comment it was copied from are
  one source. A skipped test asserts nothing.
- **A manifest shows what would be applied, not what is running.** Deployed state,
  environment values and flag values are `?` unless the repo pins them.

Read `references/code.md` before settling a repo claim: it lists where a call site
hides, what else decides a frequency, and how to date a change.

## 3. Report

Order by severity, not by position in the text: `✗`, then `⚠`, then `?`, then
every `✓`. One entry per block, with a blank line between entries.

```
✗ `subject` "the claim, quoted"
   What is actually the case. source.example.com

⚠ `subject` "the claim, quoted"
   The correction, naming the omitted condition. source.example.com
   Why the claim is wrong in the way it is wrong.

✓ `subject` "the claim, quoted"   source.example.com
```

- **Subject first, then the quote.** Name the file, command or thing outside the
  quotation marks, so that a fragment such as "the last two" can be read alone.
- **State the correction as a fact.** "15 May 2015", not "this date is incorrect".
  "Also called from `POST /admin/reconcile`", not "there is another caller".
- **Keep the third line for `⚠` and `?`:** the condition the claim drops, or what
  was searched and not found. A `✓` is always one line.
- **Cite only what was opened.** A URL that was returned, or `path:line` at the line
  that decides the behaviour. No citation means the claim was not checked.
- **Judge the sentence, not the code.** Whether 500 is the right limit is not this
  skill's question. Note it in one line at most.

Close with a tally in verdict order, leaving out empty categories, and what the
check speaks for. Above five claims, put the tally first.

```
4 claims: 1 partly true, 2 false, 1 no source.
Checked against main at a1b2c3d, 4 August 2026.
```

A web-only check gives the date alone. Say so when the tree had uncommitted
changes, since nobody else can reproduce it.

## Example

Input: "Rust was first released in 2016 by Mozilla and reached version 1.0 in
2015. Its borrow checker eliminates data races at compile time. Its support in
the Linux kernel remains experimental."

```
✗ Rust "was first released in 2016"
   2010: announced at the Mozilla Annual Summit, initial git commit
   16 June 2010. blog.rust-lang.org

✗ Rust in Linux "remains experimental"
   The experimental label was removed in Linux 7.0 (June 2026), after the
   2025 Maintainers Summit concluded the experiment. lkml.org

⚠ the borrow checker "eliminates data races at compile time"
   True of safe Rust only. `unsafe` and FFI can both reintroduce them.
   doc.rust-lang.org
   The guarantee depends on every `unsafe` block upholding its obligations.

✓ Rust "by Mozilla"   blog.mozilla.org

✓ Rust "reached version 1.0 in 2015"   blog.rust-lang.org

5 claims: 2 true, 1 partly true, 2 false. Checked 4 August 2026.
```

"By Mozilla" is split from the release year because only one half of that
sentence is wrong. The Linux claim is `✗` although it was accurate for three
years. `references/code.md` works an example through a repository.
