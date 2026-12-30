# Copyright 2026 Ronny Trommer <ronny@no42.org>
# SPDX-License-Identifier: Apache-2.0
#
# ci-standard root Makefile. Identical across repos except the ECOSYSTEMS and NAME lines.
# Public targets are declared here with a ## description and implemented in mk/<ecosystem>.mk.
# Every target is a double-colon rule so several ecosystems can stack recipes on one name.

# One or more of: go rust maven gradle python node container
ECOSYSTEMS := python

.DEFAULT_GOAL := help
SHELL := /bin/sh
# The artifact name. Set it when it differs from the directory name.
NAME ?= flowsignia
ifeq ($(origin VERSION),undefined)
VERSION := $(or $(shell git describe --tags --match 'v*' --always --dirty 2>/dev/null | sed 's/^v//'),dev)
endif
COMMIT_RANGE ?= origin/main..HEAD
export NAME VERSION

.PHONY: help setup fmt fmt-check lint test build check commitlint audit sast release-build image image-push image-scan sbom clean checksums cache-info

help: ## List public targets
	@sed -nE 's/^([a-z-]+):+[^#]*## (.*)$$/\1|\2/p' $(firstword $(MAKEFILE_LIST)) | awk -F'|' '{printf "%-14s %s\n", $$1, $$2}'

setup:: ## Install pinned toolchain and dependencies
	@command -v mise >/dev/null 2>&1 || { echo "error: mise not found; install it first (https://mise.run)" >&2; exit 1; }
	@# A Forgejo runner exports GITHUB_TOKEN, valid for that instance only. mise and cargo-binstall would send it to
	@# api.github.com, get 401, and fall back to rate-limited anonymous calls or to building tools from source.
	@# MISE_GITHUB_TOKEN, when the repository defines it, still reaches mise.
	@if [ -n "$$GITHUB_TOKEN" ] && [ "$${GITHUB_SERVER_URL:-https://github.com}" != "https://github.com" ]; then env -u GITHUB_TOKEN mise install; else mise install; fi
fmt:: ## Format code in place
fmt-check:: ## Fail if fmt would change anything
lint:: ## Static analysis, workflow lint, secret scan
test:: ## Run tests, JUnit XML in build/reports/
build:: ## Build for the host platform into build/
check:: fmt-check lint test build ## PR gate: fmt-check lint test build
commitlint:: ## Validate commits in COMMIT_RANGE
audit:: ## Dependency vulnerability check
sast:: ## Static security analysis
release-build:: ## Cross-platform artifacts and checksums into dist/
	@rm -rf dist
image:: ## Build the container image
image-push:: ## Build PLATFORMS and push the image
image-scan:: ## Scan the container image
sbom:: ## CycloneDX SBOM of the tree into dist/
clean:: ## Remove build/ and dist/

include $(foreach e,$(ECOSYSTEMS),mk/$(e).mk) mk/common.mk

lint::
	$(UV) run --locked python tools/compile.py
	$(UV) run --locked python tools/check_ids.py

release-build::
	$(UV) run --locked python tools/compile.py --release "$(VERSION)" --out dist
	cp schema/catalogue.schema.json LICENSE THIRD_PARTY_NOTICES dist/
	cp src/flowsignia/build.py dist/flowsignia-build.py
	@$(MAKE) -s checksums

# Fetches the real lists. The last complete catalogue in build/ is what the size of each list is compared with.
# ACCEPT=<source> takes a list that looks wrong but is right.
.PHONY: check-sources
check-sources: ## Run the build tool and all test cases against the live provider lists
	@mkdir -p build
	$(UV) run --locked python tools/compile.py --out build/catalogue
	@$(UV) run --locked flowsignia-build build/catalogue/catalogue.json -o build/complete.json $${ACCEPT:+--accept "$$ACCEPT"}; status=$$?; \
	[ $$status -lt 2 ] || exit $$status; \
	rm -f build/reports/sources.xml; \
	CATALOGUE=build/complete.json $(UV) run --locked pytest -q --junitxml=build/reports/sources.xml tests/test_matcher.py || status=1; \
	$(UV) run --locked python tools/report_sources.py build/complete.json build/reports/sources.xml > build/sources.md && exit $$status
