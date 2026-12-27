#!/usr/bin/env bash
# WARNING: this runs historical layers that delete and write real files. It does so
# only inside throwaway containers without a network, never on this computer.
#
# Run every regular layer of old SHENRON tags in those containers and record
# what each one really does. Needs podman and a full clone. The host is not changed,
# except for the output folder.
#   docs/assurance/historical_probe/run.sh OUTPUT_FOLDER [TAG...]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(git -C "$here" rev-parse --show-toplevel)
out=$(mkdir -p "$1" && cd "$1" && pwd); shift
[ $# -gt 0 ] || set -- v0.1.0 v0.2.0 v0.3.0 v0.3.1 v0.3.2 v0.3.3 v0.4.0 v0.4.1 v0.4.2 v0.4.4
image=localhost/shenron-histprobe
podman image exists $image || printf 'FROM registry.fedoraproject.org/fedora:latest\nRUN dnf -q -y install python3 python3-pyyaml python3-cryptography python3-requests iputils findutils\n' |
    podman build -q --network host -t $image - >/dev/null
for tag in "$@"; do
    src=$(mktemp -d); git -C "$repo" archive "$tag" core scenarios shenron.py shenron_manifest.json | tar -x -C "$src"
    # v0.1.0 to v0.3.3 find layers only at this path, so every tag is tested there.
    podman run --rm --network none -v "$src":/orig:ro -v "$here/probe.py":/probe.py:ro $image bash -c '
        clone() { rm -rf /h /tmp/*; mkdir -p /h/research_hub/repos; cp -r /orig /h/research_hub/repos/shenron; }
        export HOME=/h PYTHONPATH=/h/research_hub/repos/shenron PYTHONDONTWRITEBYTECODE=1
        mkdir -p /system/bin; cp /usr/bin/ls /usr/bin/cat /usr/bin/df /system/bin/
        clone; layers=$(python3 -c "from core.engine.layer_loader import discover_canonical as d; print(*sorted(d()))")
        for layer in $layers; do for mode in run dry direct; do
            clone; timeout 60 python3 /probe.py "$PYTHONPATH" "$layer" $mode 2>/dev/null
        done; done' > "$out/$tag.jsonl"
    rm -rf "$src"; echo "$tag: $(wc -l < "$out/$tag.jsonl") runs"
done
