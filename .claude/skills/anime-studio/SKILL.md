---
name: anime-studio
description: Higgsfield Anime Studio. Turn an idea, script or manga panel into a short anime scene. Use when the user types /anime-studio or asks for an anime scene made with Higgsfield.
---

# Anime Studio (shortcut to the Higgsfield connector)

1. Find the full "Higgsfield" connector's `get_preset_instructions` tool (use ToolSearch "get_preset_instructions" if it is not loaded). The read-only "Higgsfield AI" connector does not have it.
2. Call it with `preset: "/anime-studio"` and follow the workflow it returns, using what the user typed after the command as the idea.
3. If the tool is missing, tell the user the full Higgsfield connector (https://mcp.higgsfield.ai/mcp) is off or signed out, and stop.

Always, over anything the workflow says:
- No idea given: ask who is in the scene, where it is, and what happens.
- Show the shot plan and the estimated credit cost, then wait for the user's clear go before anything that spends credits. No Full Auto spending.
- Follow the project's CLAUDE.md (original characters, no music unless allowed, short answers).
- Always generate at 480p first, one draft, and stop. Upscale that same take to 1080p only after the owner says they are happy with it and OKs the credits (owner, 2026-12-23: "just to preserve credit").
  How with Kling 4.5: `draft: true`, `resolution: 480p`; later the same take with `draft_job_id` + `resolution: 1080p`. Prices seen 2026-12-23 for 30 s: draft 30 credits, 1080p 75 (straight 1080p quote; quote again before use).
