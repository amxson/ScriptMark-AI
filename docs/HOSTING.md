# Hosting options (checked on official pages, 2026-12-30)

## What the app needs (measured on Windows, CPU)

| Models | Peak memory |
|---|---|
| TrOCR base + entailment base (current) | 2.65 GB |
| TrOCR small + entailment base | 1.62 GB |

Plus a background worker, a few GB of disk and HTTPS. No option below has been deployed or tested yet.

## Options

| Option | Cost | Card needed | Catches |
|---|---|---|---|
| Laptop with Cloudflare Tunnel | free | no | Works only while the laptop is on; random address |
| GitHub Codespaces | 120 core-hours a month free | no | A development environment, not hosting; stops when idle |
| Google Cloud Run | free allowance (360,000 GB-seconds, request-based) | yes | Disk is wiped; the background worker needs adapting or instance-based billing |
| Hugging Face PRO, Docker Space | $9 a month | yes | Disk is wiped on restart; sleeps after 48 idle hours |
| Hetzner 4 GB server | from EUR 5.99, but shown as unavailable; next EUR 16.99 | yes | Server administration and HTTPS setup |

## Is Hugging Face PRO alone enough?

For a demonstration, yes: PRO allows creating a Docker Space on CPU Basic (2 vCPU, 16 GB, no hourly charge). For keeping data, no: the disk is ephemeral, so uploads and the database are lost on restart unless a storage bucket is attached (billed by size). Seeding the teacher account at start-up would make a reset harmless for a demo.

Sources: huggingface.co/pricing, huggingface.co/docs/hub/spaces-gpus, huggingface.co/docs/hub/spaces-storage, cloud.google.com/run/pricing, docs.cloud.google.com/free/docs/free-cloud-features, hetzner.com/cloud, docs.github.com (Codespaces billing).
