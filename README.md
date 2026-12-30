# Flowsignia

Open application signatures for network flows.

Flowsignia is a public collection of definitions that tell which application a network flow belongs to, such as GitHub, Netflix or Microsoft Teams, and whose network it goes to, such as Azure or Cloudflare.
Every application has one ID, whichever vendor or tool reports it.
The definitions are plain data that any flow collector, firewall or proxy can read.

- **Applications** are recognised by hostname, vendor application ID, address or AS number.
- **Networks** are recognised by address or AS number.
- **Listings** tell that an address is on a public list, such as Spamhaus DROP or the Tor exits.
- The answers are independent. A flow can be GitHub on Azure, or an unknown application on Azure.

## What the names are good for

The names are for visibility: who uses what, and how much.
They are not strict enough for blocking or billing.

A flow without a hostname can only be named by its addresses, and many applications share theirs.
YouTube, Facebook, Instagram and WhatsApp are recognised by hostname only.
Without one, such a flow shows Google or Meta as the network and no application.
No name means that the evidence is not enough. Flowsignia does not guess.

A listing is a reason to look closer.
It is not proof, and it is not meant for blocking.
Spamhaus DROP lists whole networks that criminals run.
It does not name single botnet servers.
Tor has many legitimate users.

## Use a release

Each [release](https://github.com/no42-org/flowsignia/releases) contains:

| File | Content |
| :--- | :--- |
| `catalogue.json` | All definitions |
| `test-cases.json` | Flows with their expected answers, to check your own matcher |
| `catalogue.schema.json` | The JSON Schema of the catalogue |
| `flowsignia-build.py` | Adds the address ranges of the providers |

[docs/format.md](docs/format.md) describes every field and the matching rules.

`catalogue.json` works on its own for hostnames, vendor IDs and AS numbers.
The address ranges of GitHub, AWS, Azure, Google and Cloudflare are not in it, and neither are those of the listings.
The build tool downloads them from the providers and writes a complete catalogue.
It needs Python 3.11 or later and nothing else:

```sh
python3 flowsignia-build.py catalogue.json -o complete.json
```

Run it again whenever you want fresh ranges, for example once a day.
Spamhaus asks for at least one hour between two downloads.
When a provider's list cannot be used or looks wrong, the ranges of the last run stay in use and the exit status is 1.
To take a list that looks wrong but is right, add `--accept` with the name of the source.
A site without internet access can bring in a `complete.json` that was built elsewhere.

[Why the ranges are fetched and not included](docs/why-ranges-are-fetched.md)

## Add an application

You need [mise](https://mise.run) and [uv](https://docs.astral.sh/uv/). Run `make setup` once.
This example adds a fictional application called Example Chat.

1. Create `applications/example-chat.yaml`.
   The file name is the ID: lower-case words joined by hyphens.
   Choose it well, because an ID never changes.
   Name the product, not the company. A single server of federated software, such as one Mastodon server, is its own application.

   ```yaml
   # Copyright 2027 Your Name <you@example.org>
   # SPDX-License-Identifier: Apache-2.0
   id: example-chat
   name: Example Chat
   category: messaging
   match:
     hostnames:
       - names:
           - chat.example.org
         reference: https://example.org/firewall-settings
   ```

   - `category` is one of the lines in [categories.yaml](categories.yaml).
   - A hostname stands for itself and everything below it. A status page or similar below it that someone else runs does not matter.
   - List a hostname only when it serves this application alone. Leave out shared ones, such as a CDN that serves other products too.
   - `reference` is a public page that shows the hostname. The provider's own firewall or allow-list page is best. Without one, use other documentation of the provider, then a public list such as v2fly's.
2. Create `cases/catalogue/example-chat.yaml` with at least one flow and the answer you expect.

   ```yaml
   # Copyright 2027 Your Name <you@example.org>
   # SPDX-License-Identifier: Apache-2.0
   - name: Example Chat by hostname
     flow: {src_addr: 192.0.2.10, dst_addr: 198.51.100.2, src_port: 50000, dst_port: 443, protocol: 6, hostname: www.chat.example.org}
     expect: {application: {id: example-chat, evidence: hostname}}
   ```

   Use the addresses above. A real client address must not appear here.
   Both files start with your name and the current year.
3. Run `make check`. It names the file and the mistake when something is wrong.
4. Open a pull request. [CONTRIBUTING.md](CONTRIBUTING.md) has the rules.

Vendor IDs, addresses and AS numbers work the same way and are described in [docs/format.md](docs/format.md).

## Licence and names

Flowsignia is licensed under [Apache 2.0](LICENSE).
Some hostnames come from v2fly's domain list, see [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).

Flowsignia is not affiliated with, or endorsed by, any company it names.
All names belong to their owners and are used only to identify the applications and networks.
