# Local packaging note

Source and licenses copied unchanged from the crates.io iroh-tickets 1.0.0
archive, SHA-256 da53233419ca36bf521ed45683b7748366f9b233032891eefc2d70567a84ac54.
The manifest uses Cargo.toml.orig with postcard default features disabled.
The farm uses the standard allocation-backed API. Disabling the optional
heapless-cas backend throughout the graph avoids pulling in heapless 0.7.
Remove this patch once an upstream release disables those defaults.
