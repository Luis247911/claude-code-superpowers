---
name: Webpack to Vite migration scheduled for 2026-Q3
description: motivation and constraints behind the build-tool migration; relevant for any new frontend code
type: project
---

The frontend is migrating from Webpack to Vite during 2026-Q3.

**Why:** Build time grew from 30 seconds to 4 minutes over the last 18 months and is now the slowest gate in the CI pipeline. The team chose Vite over Turbopack to avoid a Next.js lock-in.

**How to apply:** When generating new frontend code or refactors, avoid Webpack-specific plugins and loaders. Stick to ES modules and dynamic imports that work in both build systems. If a fix would require a Webpack-only plugin, surface that as a tradeoff and prefer the Vite-compatible approach.
