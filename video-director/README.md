# NAUM Video Director — isolated pilot

Status: compiler prototype; HyperFrames runtime and VPS deployment not yet verified. No changes to existing production services.

## Local verification

Requires Python 3.10+, Node.js >= 22.19, FFmpeg/ffprobe and a compatible Chrome installation for the actual renderer.

From repository root:
```sh
python3 video-director/director.py self-test
mkdir -p /tmp/naum-director-assets
python3 video-director/director.py compile video-director/demo.json /tmp/naum-director-assets /tmp/naum-director-demo
cd /tmp/naum-director-demo
# Use a verified exact HyperFrames version, not latest.
npx --yes hyperframes@VERSION doctor
npx --yes hyperframes@VERSION preview
```

Render from repository root:
```sh
python3 video-director/director.py render /tmp/naum-director-demo VERSION /tmp/naum-director-demo.mp4
```

Replace VERSION with a verified published version. See https://github.com/heygen-com/hyperframes/tree/main/packages/cli.

Input JSON supports format 9:16, 16:9 or 1:1; 1–30 scenes; duration, title, caption, optional local media basename. Source video is muted in this pilot. Audio mix, word-level karaoke, transitions, agent API and archive integration are not yet implemented. Use existing NAUM Studio for FFmpeg/audio/ASR operations.

## VPS acceptance gates

- Record a baseline of existing services, memory, CPU, free disk and latency before deployment.
- Use a separate unprivileged container or disposable isolated worker, no bot credentials, no host ports or privileged mounts. Set initial limits to 2 CPU / 2 GiB, one job; abort if measured host headroom is insufficient.
- Install pinned dependencies only after checking versions and licenses. No paid endpoints or automatic deployment.
- Run compiler self-test, doctor, check, 9-second smoke render and ffprobe; decode and visually inspect frames; test with owned assets and benchmark.
- Measure peak memory, render duration and impact on existing bots, then remove the disposable worker if thresholds are exceeded. Never stop or change existing services to make the test pass.
- Only after passing: add authenticated MCP adapter with allowlisted project IDs, restricted storage, queue, cancellation, timeouts, artifact TTL and no arbitrary shell. Keep current Studio as fallback. No public upload or publication without authorization.

This public repository contains generic code and synthetic demo text only; never commit private videos, audio, credentials or personal project data.


## Working FFmpeg fallback (offline, no paid API)

Linux dependencies: Python 3, Pillow, FFmpeg, DejaVu fonts. On a disposable Debian/Ubuntu test environment: `apt-get install python3-pil ffmpeg fonts-dejavu-core` (do not install into production without baseline checks).

```sh
mkdir -p /tmp/naum-director-assets
python3 video-director/render.py video-director/demo.json /tmp/naum-director-assets /tmp/naum-demo.mp4 --preview
```

Remove --preview for full HD. In the JSON set a scene's media field to a local photo or video filename, and optionally set top-level audio to a local audio filename. All assets must be within the supplied directory; existing outputs are never overwritten. The fallback uses scene cuts (not transitions), safe-area title overlays, muted source clips, optional independent audio track, and full-file decode QC. It does not implement word-level karaoke or the hosted MCP adapter. Source video/image crops to fill the canvas; review the output for important content. External dependencies and the actual HyperFrames render remain separate gates.


## v0.2: tested advanced offline pipeline

```sh
python3 video-director/test_store.py
python3 video-director/director_pro.py video-director/demo-pro.json /tmp/naum-director-assets /tmp/naum-v02 --preview --batch
```

The advanced renderer supports fade-through-black scene boundaries without shortening timeline, word-timed karaoke ASS, audio gain, 9:16/16:9/1:1 batch previews, and per-file JSON QC. It requires timed words supplied by ASR or a human (not automatic transcription). A title plus karaoke can obscure existing burned-in titles; inspect frames before publishing. Video source tracks are muted; audio is a separate asset. These are hard limitations, not hidden fallback features.

`project_store.py` stores local projects with revision conflict protection and previous revisions; one trusted worker only. Assets are provisioned by the owner in the project's assets directory. `mcp_server.py` exposes create/list/get/update/render through the official Python MCP SDK on stdio; the Store is tested, actual SDK handshake and remote connection are not yet verified. Use a dedicated directory, never a shared bot folder. Install an audited exact SDK version in a dedicated virtual environment and run `NAUM_DIRECTOR_ROOT=/path/to/dedicated/private/projects python3 video-director/mcp_server.py`. No public endpoint, OAuth, upload transport, cancellation, quota, or download gateway is implemented in this pilot. Do not expose it directly to the network.

## CI and deployment decision

Advanced CI passed on synthetic assets. HyperFrames 0.8.143 installed successfully in disposable CI, first lint failed on missing timeline registry and clip IDs; compiler corrected and rerun requested. The actual render is a separate gate; do not report it as passed without checking the run. Do not use managed cloud render or credit-bearing services. No production merge or deployment authorized by this branch. Contabo access and host headroom must be verified by an authorized terminal agent before any change. No private user assets in the public repo or Actions artifacts.
