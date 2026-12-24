#!/bin/sh
# Checks out the openfisca-france submodule (vendor/openfisca-france) at the
# commit this repository pins, with only what law-tools/sync/openfisca.py reads:
# openfisca_france/parameters, one commit deep, files fetched on checkout.
# A plain `git submodule update --init` works too, but downloads the whole
# tree of openfisca-france.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
path=vendor/openfisca-france
url=$(git config -f .gitmodules "submodule.$path.url")
sha=$(git ls-tree HEAD "$path" | awk '{print $3}')
git submodule init "$path"
if [ ! -e "$path/.git" ]; then
  mkdir -p "$path"
  git -C "$path" init -q
  git -C "$path" remote add origin "$url"
  git -C "$path" config remote.origin.promisor true
  git -C "$path" config remote.origin.partialclonefilter blob:none
  git -C "$path" sparse-checkout set openfisca_france/parameters
  git submodule absorbgitdirs "$path" >/dev/null
fi
git -C "$path" fetch -q --depth 1 --filter=blob:none origin "$sha"
git -C "$path" checkout -q --detach "$sha"
echo "$path at $(git -C "$path" rev-parse --short HEAD), sparse: $(git -C "$path" sparse-checkout list | tr '\n' ' ')"
