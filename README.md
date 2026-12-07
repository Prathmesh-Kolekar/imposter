# Imposter game

The Flask game and its Vercel deployment files are in [`api/`](./api/).

## Deploy

Import this repository into Vercel and set the project's **Root Directory** to `api`. Add the runtime environment variables documented in [`api/README.md`](./api/README.md), then deploy.

This is a low-traffic, best-effort setup with in-memory rooms. Vercel may route players to different function instances, so room state is not guaranteed to be shared.
