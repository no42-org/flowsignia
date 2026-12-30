# Contributing

The README shows how to [add an application](README.md#add-an-application).
These rules apply to every change.
Report a vulnerability in private, as described in [SECURITY.md](SECURITY.md).

## Evidence

- Every piece of evidence has a public reference that shows it.
- Evidence belongs to one application alone. An address or AS number that also serves something else must not be listed.
  Listings are the exception, because they may overlap everything.
- A new listing needs a list that is maintained and that says how an address gets on it.
  Its publisher must allow every user to fetch it.
- Vendor IDs are added one at a time, each with a link to public vendor documentation or to a real export. Do not import a vendor's list.
- An nDPI number is listed only when it means the same application in every stable nDPI release from 4.2 on and in the development branch of the day.
  nDPI reuses numbers, such as 125, which changed from Skype and Teams to Mozilla.
  A new name for the same application is fine, and so is a number that older releases did not use.
  A number that no release has yet is not listed.
- Do not copy anything from the signature packages of Juniper, Cisco or any other vendor.
- Do not copy a provider's address list into this repository. Reference it as a [source](docs/format.md#sources).
- No name is better than a wrong name.

## Test cases

- Every entry has at least one case. A shared hostname that people could expect in an entry gets a case without an answer in `cases/catalogue/shared.yaml`.
- A case that depends on a provider's list names the source in `requires`. `make check` skips it, and `make check-sources` runs it against the live lists.
  When the address leaves its list, give the case another one.
- Never put customer data, real client addresses or flow exports into a file, an issue or a pull request. Use the documentation addresses 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24 and 2001:db8::/32.

## IDs

An ID is never changed, removed or reused, because others store it.
To retire an entry, set `retired: true` and, when there is a successor, `replaced_by`.

## Pull requests

- `make check` passes.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/) and are signed off with `git commit -s`. The sign-off certifies the [Developer Certificate of Origin](https://developercertificate.org/).
- One maintainer approves. The reviewer opens the references and checks that the evidence belongs to the application alone.
- The squash merge keeps the proposed commit message. Without its `Signed-off-by` line, `commitlint` fails on `main` and no preview is published.
