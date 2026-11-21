# v2.2.0 recovery snapshot

This directory records the immutable v2 baseline used before the v3 refactor.

- Git tag: `v2.2.0-pre-v3`
- Commit: `eed224b890737f4232520765875de87e18f2fa21`
- Exact archive: `.v2_private/v2.2.0-pre-v3-eed224b.tar.gz`
- Archive permissions: owner-only (`0600`); parent directory is `0700`
- Exact tracked files: 24 files (plus 4 directory entries in the tar archive)

The exact archive contains historical source code and historical credential
files. It is intentionally excluded from Git by the repository `.gitignore`.
Do not copy it into `legacy/`, commit it, or publish it.

## Readable source snapshot

`code/` is an owner-only, directly readable copy of the non-data project files
from `v2.2.0-pre-v3`. It contains the 13 original `main_*.py` files, the three
original `build.py` files, `requirements.txt`, `README.md`, and
`.vscode/settings.json`. The Python files are byte-for-byte copies and may
contain historical hard-coded credentials, so `code/` is intentionally ignored
by Git and must not be committed or published.

Historical `account.md`, the three real `用戶資訊.txt` files, and `.DS_Store`
remain only in the private exact archive and Git baseline. `code/` contains
non-secret `用戶資訊.example.txt` files instead. Verify the readable snapshot
from the repository root with:

```bash
shasum -a 256 -c legacy/v2_snapshot/CODE_MANIFEST.sha256
```

`SOURCE_MANIFEST.sha256` contains the SHA-256 digest for every file in the
tag/archive. `ARCHIVE_MANIFEST.sha256` validates the compressed archive.
The live credential files remain on the local machine, are ignored by Git,
and have non-secret `用戶資訊.example.txt` replacements for future clones.

## Verify

From the repository root:

```bash
git rev-list -n 1 v2.2.0-pre-v3
shasum -a 256 -c legacy/v2_snapshot/ARCHIVE_MANIFEST.sha256
```

The expected tag commit is the full commit shown above.
After extracting the archive, its individual files can be checked from the
extraction root with `shasum -a 256 -c SOURCE_MANIFEST.sha256` after copying
the manifest there.

## Recover without changing the active v3 worktree

Preferred source-only recovery:

```bash
git worktree add ../autpslotgame_account_manage_v2_recovery v2.2.0-pre-v3
```

Private exact-archive recovery, including the historical credential files:

```bash
mkdir ../autpslotgame_account_manage_v2_private_recovery
tar -xzf .v2_private/v2.2.0-pre-v3-eed224b.tar.gz \
  -C ../autpslotgame_account_manage_v2_private_recovery
```

Use the private recovery only on an access-controlled machine. Credentials
present in the historical Git commit should be treated as exposed and rotated;
no Git history rewrite is performed by this backup procedure.
