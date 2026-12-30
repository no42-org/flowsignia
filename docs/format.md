# Format and matching rules

This page describes format version 1.
A new minor version only adds fields. A new major version may change how existing ones work.

## The catalogue

| Field | Meaning |
| :--- | :--- |
| `format_version` | Version of this format, such as `1.1.0` |
| `release` | The release the definitions come from, such as `2027.1.5` |
| `complete` | `true` once the build tool has added the ranges of the sources |
| `applications` | List of applications, sorted by ID |
| `networks` | List of networks, sorted by ID |
| `listings` | List of listings, sorted by ID. Since 1.1.0. |
| `sources` | The address lists of the providers, by ID |

In the repository, each application, network, listing and source is a YAML file named after its ID.

## Applications and networks

| Field | Meaning |
| :--- | :--- |
| `id` | Lower-case words joined by hyphens. Never changed, removed or reused. An application and a network may have the same ID. |
| `name` | The name to show |
| `category` | Applications only. One of [categories.yaml](../categories.yaml). |
| `kind` | Networks only. `cloud` hosts other people's services, `cdn` delivers other people's content, `content` carries its owner's services. |
| `match` | The evidence, see below |
| `retired` | `true` for an entry that no longer matches. It has no `match` in the catalogue. |
| `replaced_by` | The ID of the successor of a retired entry |

## Listings

A listing is a public list of addresses that stand out.
It says something about an address and does not name an application or a network.
A listing may overlap applications, networks and other listings.

It has the fields of a network, and `match` has `addresses` only. `kind` is one of:

| `kind` | Meaning |
| :--- | :--- |
| `malicious` | The publisher of the list says that criminals run these addresses |
| `anonymizer` | The addresses hide who is behind a connection. Most of their users do nothing wrong. |

## Evidence

Networks use `addresses` and `asns` only.
Every item has a `reference`, a public page that shows the evidence. An item that uses a source has its reference there.

### `hostnames`

`names` is a list of hostnames in lower case. Each stands for itself and everything below it.
They describe the name that the client asked for.
A reverse DNS name is not evidence for an application.

### `vendor_ids`

An application ID that a router or firewall reports.
`vendor` is the vendor's ID, together with one of:

- `engine` and `selector`, the numbers of [RFC 6759](https://www.rfc-editor.org/rfc/rfc6759). Engine 20 also needs `pen`, the private enterprise number.
- `name`, the application name in the vendor's logs.

Engine 22 is nDPI, with `ndpi` as the vendor.
nDPI names a DNS query after the name inside it, so a query for `youtube.com` is reported as YouTube.
Do not pass an nDPI ID to the matcher for a flow with port 53 on either side.
nDPI also reports a visit to `torproject.org`, the website, as Tor.

### `addresses`

Either `prefixes`, written out, or `source` with the ID of a provider's list.
`select` names the parts of the list to use.
`except` names another source. Prefixes that this source has too are left out.
In a complete catalogue, an item with a `source` has `prefixes` too.

`ports` limits the item to some ports, each with `protocol` (`tcp` or `udp`) and `port`.
They are the ports on the side of the matching address.

### `asns`

`numbers` is a list of AS numbers.
They are origin AS numbers. Some exporters send the peer AS instead, which gives wrong names.

## Matching rules

A matcher takes these fields of a flow:

| Field | Meaning |
| :--- | :--- |
| `src_addr`, `dst_addr` | The addresses. An IPv4 address written as `::ffff:192.0.2.1` counts as IPv4. |
| `src_port`, `dst_port`, `protocol` | The ports and the IANA protocol number |
| `src_asn`, `dst_asn` | The origin AS numbers, where known |
| `hostname` | The name the client asked for, where known. Capitals and a trailing dot do not matter. |
| `vendor_id` | The application ID from the exporter, where known |

When several hostnames are known, use the TLS server name first, then the HTTP host, then a DNS answer that belongs to this flow.
A DNS query's own flow is resolver traffic. The name inside it is not the hostname of that flow.

The answer has five parts: `application`, `src_network`, `dst_network`, `src_listings` and `dst_listings`.
The first three are each empty, or an ID with the kind of evidence that decided.
The last two are lists of IDs and can be empty.

For the application, try these in order. The first that matches any application decides:

1. `hostname`: the longest matching name wins.
2. `vendor_id`: all numbers, or the name, are equal.
3. `address`: the narrowest matching prefix on either side of the flow wins.
4. `asn`: the AS number of either side.

If two applications match equally well, there is no application, and the later kinds are not tried.

For the network of each side, the narrowest prefix wins, then the AS number. A tie gives no network.

For the listings of each side, take every listing with a prefix that contains the address, sorted by ID.
A listing never changes the application or the network.

## Test cases

`test-cases.json` has two parts:

- `rules` has a small made-up catalogue and one case for each rule. A matcher that passes them follows this page.
- `catalogue` has cases for the real entries. A case with `requires` needs the ranges of these sources, so it works only with a complete catalogue.
  It can fail later without a mistake in your matcher, when the address in it leaves the list of the provider.

Each case has a `name`, a `flow` and what to `expect`.
In the repository, a part of the answer that is not mentioned must be empty.
[tests/matcher.py](../tests/matcher.py) is a small matcher that passes all of them.

## Sources

A source describes where a provider publishes its address ranges.
Flowsignia does not include them. See [why the ranges are fetched](why-ranges-are-fetched.md).

| Field | Meaning |
| :--- | :--- |
| `urls` | The documents of the list |
| `page` | In place of `urls`: a page that links to the list. Take the first link to a `.json` file on `download.microsoft.com`. |
| `format` | How to read the documents, see below |
| `terms` | The provider's terms |
| `credit` | The copyright line that the provider wants next to its data, where it asks for one. For `spamhaus-drop`, the build tool replaces it with the copyright and the date from the list itself. |

| `format` | Where the prefixes are | `select` |
| :--- | :--- | :--- |
| `github-meta` | The list under a top-level key | The keys |
| `aws-ip-ranges` | `ip_prefix` in `prefixes`, `ipv6_prefix` in `ipv6_prefixes` | Values of `service` |
| `google-ipranges` | `ipv4Prefix` or `ipv6Prefix` in `prefixes` | Not used |
| `azure-service-tags` | `properties.addressPrefixes` of the items in `values` | Values of `name` |
| `spamhaus-drop` | One JSON object per line, with the prefix in `cidr`. The last line describes the list, and its `records` is the number of lines before it. Its `copyright` and `timestamp` go into `credit`. | Not used |
| `text` | One prefix or address per line, over all documents | Not used |

The build tool adds these fields:

| Field | Meaning |
| :--- | :--- |
| `state` | `fresh`: the newest list is in use. `kept`: it was refused, and the ranges of an earlier run are in use. `missing`: it was refused, and there are no earlier ranges. |
| `fetched_at` | When the ranges in use were fetched, in UTC |
| `reason` | Why the newest list was refused |

The tool refuses a list that:

- cannot be downloaded within two minutes, is cut off, cannot be read, or is empty
- lacks a part that `select` names
- has another number of lines than its `records` says, or lacks its copyright or date, for `spamhaus-drop`
- has less than half as many prefixes as before
- contains a private range, or a prefix wider than /8 for IPv4 or /16 for IPv6
- contains a prefix that another application, or another network, already has

`--accept` overrides the last three. It cannot help with a list that is missing or unreadable.
The tool cannot notice when a provider adds a shared range to its own list.
