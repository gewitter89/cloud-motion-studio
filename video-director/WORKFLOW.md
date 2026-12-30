---
name: video-director
description: "Use for NAUM Video Director, cloud editing, automatic highlights, beat-aware montage, word-timed karaoke, animated titles, 3D motion intros and multi-format export."
---

# NAUM Video Director v0.3
Work in the current chat or an authorized cloud executor. Never require the home PC or paid API. Use existing NAUM Media Studio for import, inspection, ASR, trim, audio processing and archive. Verify environment and actual tool availability first. For code-based edits with local cloud assets, use the packaged scripts in scripts/; do not pretend these scripts are newly exposed remote MCP tools. Use an isolated working directory, keep original inputs untouched, and give the user a verified MP4 link and editable project or plan JSON.

- Simple media edit: call actual Media Studio tools if available; use media_import_file, media_inspect, then appropriate edit; confirm task done and archive links. If link cannot be opened, provide a verified local export if available.
- AutoCut: run `python scripts/autocut.py SOURCE.mp4 OUTPUT.mp4 --seconds 15 --clip 3`; requires numpy and FFmpeg. Selection uses motion, sharpness, exposure, not semantic understanding. For talking videos use actual transcript phrase boundaries and inspect before delivery. Avoid uploading private footage to public GitHub CI.
- Music: add `--music TRACK.wav`; estimates onset candidates, chooses cuts near rhythm. Music replaces source audio; no music licensing assumptions. Confirm synchronization visually and audibly when possible.
- Editable scene project: use `scripts/director_pro.py` with format, scenes, duration, title/caption, optional local asset basenames, audio, word-timed karaoke and fades. `--preview` halves dimensions; `--batch` creates three formats. Use actual ASR word timings. No fabricated timing. Source clips are muted; preserve original speech separately where requested.
- 3D motion: `python scripts/motion3d.py NEW_OUTPUT.mp4` generates a short procedural cube intro on CPU. It is not a full 3D editor; for GLB or complex work route to three-d-studio.
- Project revisions: `project_store.py` supports isolated local creation/update/render. `mcp_server.py` is a trusted stdio adapter, not a deployed internet service. Do not expose it publicly or change Contabo/bots without an authorized terminal and resource tests.
- Use `references/editor.html` for a local browser preview/JSON editing. The editor is not a hosted MP4 renderer.
- Check full decode, duration, resolution, title safe areas, captions, audio clipping and synchronization; distinguish technical PASS from creative review. No auto publication. Never upload user assets to a public repo.

Verified reference runs: HyperFrames 0.8.143 synthetic render https://github.com/gewitter89/cloud-motion-studio/actions/runs/52855558586 ; v0.3 AutoCut/BeatCut/MCP acceptance https://github.com/gewitter89/cloud-motion-studio/actions/runs/52856308107 . Source: https://github.com/gewitter89/cloud-motion-studio/pull/2 . These results do not prove remote hosting or future tool availability. If the cloud executor or connector is unavailable, state the exact blocker, do not claim a run.
