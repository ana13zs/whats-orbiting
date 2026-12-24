Bundled CelesTrak OMM CSV snapshots
==================================

These public orbital element snapshots were copied from the app's local cache
on 2026-12-24 at approximately 15:37 UTC. They let a hosted deployment show
orbital data when it cannot connect to CelesTrak. The app still attempts live
updates after the cache interval; these files can be older than the current
orbital elements.

Earth Resources is not included because the previous cache contained an API
error rather than data. Its CelesTrak group query is now set to `RESOURCE`, so
the deployed app can fetch that group when the connection is available.
