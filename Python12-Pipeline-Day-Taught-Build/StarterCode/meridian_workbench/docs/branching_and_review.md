# Branching and code review

## Trunk-based development, as we use it

- One branch, `main`, always passes the checks (`.github/workflows/ci.yml`).
- Work happens on a short branch from `main`, ideally merged within a day or two.
- A change that is not ready to show is hidden behind a setting, not kept on a long branch.
- `main` is released from; there is no `develop` branch.

## GitFlow, for comparison

GitFlow keeps `main` and `develop`, plus `feature/*`, `release/*` and `hotfix/*` branches that live
for as long as the release does. It suits software shipped in numbered versions to many customers
who stay on old versions. It costs long-lived branches, large merges and late conflicts. One client
and one Friday run is the opposite case, so we use trunk-based development.

## A merge conflict is a question, not a typo

Git shows both versions of the same lines and cannot choose. Before you delete a marker, find out
why each side changed the line. Resolve it, run the checks, and say in the commit message what you
chose and why.

## Review with evidence

A review comment that says "this looks wrong" starts an argument. One that says "this command
printed this" ends it. For each comment give four things: the file and line, the command you ran,
the line it printed, and what you ask for (a change, a test or a question). Praise what is good,
also with evidence. Mark a comment as blocking or as a nit.

Check in this order: do the checks pass; does the change keep the rule that the core knows no
adapter; does every new failure path have a test; could a key, a prompt or a note leak into a log
or an error; does the description say what was run.
