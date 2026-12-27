# Security policy

## Report a vulnerability

**Do not open a public issue for a vulnerability.**
Use GitHub's private form instead: [Report a vulnerability](https://github.com/no42-org/flowsignia/security/advisories/new).

Please include:

- the release you use,
- what an attacker gains, and what access they need to start,
- the steps to reproduce it, without customer data or real client addresses,
- a suggested fix, if you have one.

You can expect an acknowledgement within 5 working days and a first assessment within 10 working days.
This is a small project maintained in spare time, so these are targets and not guarantees.
Fixes ship as a normal release.
You are credited in the advisory unless you ask otherwise.

## Supported versions

Only the most recent release gets security fixes.
The `preview` build is not a supported release.

## What counts

- The build tool: for example, a provider's answer that makes it write outside its output file, use an unencrypted connection, or hang despite its limits.
- The refusal rules: a changed provider list that passes them although they should refuse it.
- An entry that was added on purpose to hide traffic or to give it a wrong name.
- The release pipeline: the workflows, the published files and their signature.

A wrong or outdated name without bad intent is a normal bug.
Please open an [issue](https://github.com/no42-org/flowsignia/issues) or a pull request for it.

The names are for visibility and not for blocking or billing.
Traffic that avoids recognition is therefore not a vulnerability.
