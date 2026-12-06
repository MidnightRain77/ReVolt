# scripts/

One-off developer and demo helper scripts that do not belong to a service: data downloads
(NASA PCoE), demo seeding, certificate/QR smoke checks, load-test drivers.

Anything reusable by a service belongs in that service, not here. Scripts must be runnable from
the repository root and must not require secrets other than those in `.env`.
