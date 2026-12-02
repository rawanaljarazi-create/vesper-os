# VesperOS beta

This repository is the **beta channel** for VesperOS.

On an installed VesperOS system, `vesper-update` follows this repo when the
update channel is set to `beta`:

```bash
vesper-update --channel            # show the current channel
doas vesper-update --channel beta  # or: vesper-ctl channel beta
doas vesper-update                 # install the latest beta release
```

**Stable** releases are published only at
[rawanaljarazi-create/vesper-os](https://github.com/rawanaljarazi-create/vesper-os).
Builds here may be unfinished or buggy. Switching back to stable does not
downgrade; the installed version stays until a stable release catches up:

```bash
doas vesper-update --channel stable
```

Beta ISOs are GitHub releases on this repository. See
[Releases](https://github.com/rawanaljarazi-create/vesper-os-beta/releases).
