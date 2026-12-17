#!/bin/bash
# Ask the whiteale head to deploy this commit of specdenoise.
#
# Same trust model as airtable-mcp (ops/ci/woodpecker-deploy.sh there). CI holds no
# root and no production secret, only one SSH key (repo secret
# specdenoise_deploy_ssh_key, released to push events only). The head accepts
# that key only from the fabric and the CI agents' subnet, and only as the forced command
# `deploy <sha>`. It then re-checks the SHA against GitHub on its own:
#   * the tip of origin/work-session (the default branch) -> deploy
#   * an older commit of that branch                       -> "superseded"
#   * anything else                                        -> refused
# The build, health gate on fresh ports, symlink swap, restart and rollback all run there
# (fiehnlab-slurm-cluster role specdenoise_deploy), in a systemd unit of their own, so
# cancelling this pipeline never interrupts a deploy halfway.
set -euo pipefail

: "${SPECDENOISE_DEPLOY_SSH_KEY:?the deploy key secret was not released to this pipeline}"
: "${CI_COMMIT_SHA:?}"
# The SHA is passed to a forced command on the head: refuse anything but a full hex SHA.
if [[ ! $CI_COMMIT_SHA =~ ^[0-9a-f]{40}$ ]]; then
    echo "CI_COMMIT_SHA is not a 40-character lowercase hex SHA" >&2
    exit 1
fi

# The public name: agents run off-cluster (Hive Slurm jobs, other lab hosts) and
# can neither resolve nor route to the fabric name kvm-node-12.
HEAD_HOST=whiteale.fiehnlab.ucdavis.edu
HEAD_IP=128.120.143.172
# The head's (kvm-node-12, public name above) ed25519 host key, pinned: a changed key must fail, not be learned.
HEAD_HOSTKEY='ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHMt2xwn2FY7cK/wL365s/nKA8X41jyRJHRI3n9nRcwL'

dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
umask 077
printf '%s\n' "$SPECDENOISE_DEPLOY_SSH_KEY" > "$dir/key"
printf '%s,%s %s\n' "$HEAD_HOST" "$HEAD_IP" "$HEAD_HOSTKEY" > "$dir/known_hosts"

# No `exec`: the shell must stay alive so the EXIT trap removes the private key.
ssh -F /dev/null -i "$dir/key" -o IdentitiesOnly=yes -o BatchMode=yes \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$dir/known_hosts" \
    -o ServerAliveInterval=30 -o ConnectTimeout=20 \
    "specdenoise-deploy@$HEAD_HOST" deploy "$CI_COMMIT_SHA"
