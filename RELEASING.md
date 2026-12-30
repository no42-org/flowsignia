# Releasing

A version is the release date, `YYYY.M.D` without leading zeros, for example `2027.1.5`.
That is also a valid semantic version, which the tools need.
There is at most one release a day.
The version of the file format is separate: it is the field `format_version` in `catalogue.json`.

## Cutting a release

1. Ensure CI on `main` is green.
2. Open a pull request that sets the version in `pyproject.toml` and `uv.lock` (`chore(release): vYYYY.M.D`) and merge it.
3. Tag the merged commit: `git tag -a vYYYY.M.D -m "vYYYY.M.D" && git push origin vYYYY.M.D`.
   Tag only when the preview run of that commit on `main` is green.
4. The `release` workflow runs the gates, builds the files and an SBOM, signs them and creates a **draft** GitHub release with:
   - `catalogue.json`, `test-cases.json` and `catalogue.schema.json`
   - `flowsignia-build.py`, `LICENSE` and `THIRD_PARTY_NOTICES`
   - the Python package `flowsignia-<version>`
   - `checksums.txt` and `checksums.txt.sigstore.json`
   - the SBOM, `flowsignia-<version>.cdx.json` and `flowsignia-<version>-sbom.html`
5. Add curated notes and publish: `gh release edit vYYYY.M.D --notes-file notes.md --draft=false`.

Every push to `main` refreshes the rolling `preview` prerelease.
It also builds the SBOM and signs the checksums like a release, so a broken tool shows up there first.
Tags never move. A broken release is followed by a new one.

## Signing and provenance

`checksums.txt` is signed with cosign keyless signing, using the GitHub OIDC identity of the `release` workflow.
Build provenance is attested with `actions/attest-build-provenance`.

## Verifying signatures

```sh
cosign verify-blob --bundle checksums.txt.sigstore.json \
  --certificate-identity-regexp 'https://github.com/no42-org/flowsignia/\.github/workflows/release\.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  checksums.txt
sha256sum --check checksums.txt
gh attestation verify <file> --repo no42-org/flowsignia
```
