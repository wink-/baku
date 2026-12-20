# iroh-blobs 0.105.0, vendored with a storage fix and a dependency adjustment

The crate as published on crates.io (iroh-blobs 0.105.0, `.crate` sha256
`b9ef502f80b48a0d87bc6b4212a9140ecc2915e2683cb3f2606b9241fec4349a`), licences
(LICENSE-APACHE, LICENSE-MIT) kept, used through `[patch.crates-io]` in the workspace
`Cargo.toml` and in `tear/Cargo.toml`.

The Radeon fork also disables the optional postcard default features in
`Cargo.toml`, keeping `use-std` and `experimental-derive`. See
[`iroh-tickets`](../iroh-tickets-1.0.0/README.baku.md) for the matching change.

## The storage fix

`src/store/fs/bao_file.rs`, `BaoFileStorage::complete()`:

```diff
-                BaoFileStorage::Complete(_) => false,
+                BaoFileStorage::Complete(_) => true,
```

Nothing else differs from the published crate.

## Why

When an import finishes for a hash whose entry is still loaded in memory as complete,
`complete()` kept the old storage, which holds the old data file open. ba-farm's chunk store
drops a chunk it finds corrupt and imports it again; if iroh had not yet unloaded the entry, the
re-import wrote the good bytes to a new file but the entry kept serving the corrupt ones, so the
repair silently failed. A finished import does not depend on the old content, so it now always
replaces it. `ba-farm`'s `store::tests::a_repair_replaces_a_corrupt_entry_still_loaded` holds the
entry loaded across the repair and fails without this change.

## Removal

Drop this directory and the two `[patch.crates-io]` entries once an upstream iroh-blobs release
replaces a complete entry's storage when an import finishes.
