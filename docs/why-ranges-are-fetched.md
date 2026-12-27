# Why the address ranges are fetched and not included

A Flowsignia release does not contain the address lists of GitHub, Microsoft, AWS, Google and Cloudflare.
The build tool downloads them from the provider to your own machine.

## What the terms say

We read the general terms of the five providers on 2026-12-27.
None of them mentions the address lists, and none clearly allows republishing them.

| Provider | From the general terms |
| :--- | :--- |
| [Microsoft](https://www.microsoft.com/en-us/legal/terms-of-use) | "Unless otherwise specified, the Services are for your personal and non-commercial use. You may not modify, copy, distribute, transmit, display, perform, reproduce, publish, license, create derivative works from, transfer, or sell any information, software, [...]" |
| [AWS](https://aws.amazon.com/terms/) | "AWS grants you a limited license to access and make personal use of the AWS Site [...]" and "This license does not include any resale or commercial use of the AWS Site or its contents" |
| [GitHub](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) | "We reserve all rights that are not expressly granted to you under this Agreement or by law." |
| [Google](https://policies.google.com/terms) | "You may use Google's content as allowed by these terms and any service-specific additional terms, but we retain any intellectual property rights that we have in our content." The terms do not say whether an address list is such content. |
| [Cloudflare](https://www.cloudflare.com/website-terms/) | The terms neither allow nor forbid it. |

The providers do invite you to use the lists yourself:

- Microsoft: "[Please download the new json file every week](https://www.microsoft.com/en-us/download/details.aspx?id=56519) and perform the necessary changes at your site to correctly identify services running in Azure."
- AWS: "[With this information, you can identify traffic from AWS.](https://docs.aws.amazon.com/vpc/latest/userguide/aws-ip-ranges.html)"
- GitHub: "[if you use these IP ranges we strongly encourage regular monitoring of our API](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-githubs-ip-addresses)."
- Cloudflare: "[This page is intended to be the definitive source of Cloudflare's current IP ranges.](https://www.cloudflare.com/ips/)"

## The options

1. **You fetch the lists from the provider.** This is what Flowsignia does. It republishes nothing, and it uses the lists the way the providers describe. The cost is one more step: a release is complete only after the build tool has run, and a site without internet access has to bring in the finished file.
2. **Include only lists with permission.** Releases would be complete, but none of the five lists could be in the first one.
3. **Republish the lists anyway.** This would be the easiest for users, and a legal risk for everyone who passes the files on.

Fetching has another advantage: the ranges are as fresh as your last run, not as old as the last release.

## For providers

If you publish an address list and agree that Flowsignia includes it, please open an issue with a link to the licence or a statement on your own site.
We will then add the list to the releases.

This page is our reading of the terms. It is not legal advice.
