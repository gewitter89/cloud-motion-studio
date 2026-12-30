#!/usr/bin/env python3
"""Isolated, offline-safe composition compiler for the NAUM Video Director pilot."""
import argparse
import html
import json
import math
import pathlib
import re
import shutil
import subprocess
import tempfile

FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
COLORS = ("#0c1727", "#1b273b", "#233c42", "#322b40")

def validate(spec):
    if not isinstance(spec, dict) or spec.get("format") not in FORMATS:
        raise ValueError("format must be 9:16, 16:9 or 1:1")
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 30:
        raise ValueError("1–30 scenes required")
    total = 0
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError("scene must be an object")
        d = scene.get("duration")
        if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(d) or not .5 <= d <= 30:
            raise ValueError("scene duration must be 0.5–30 seconds")
        for field, limit in (("title", 72), ("caption", 160)):
            value = scene.get(field, "")
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError(f"invalid {field}")
        if scene.get("media") is not None:
            if not isinstance(scene["media"], str) or not re.fullmatch(r"[\w .-]+\.(mp4|webm|mov|jpg|jpeg|png|webp)", scene["media"], re.I):
                raise ValueError("media must be a local filename")
        total += d
    if total > 180:
        raise ValueError("pilot limit: 180 seconds")
    return total

def compile_project(spec, assets, out):
    total = validate(spec)
    w, h = FORMATS[spec["format"]]
    assets, out = pathlib.Path(assets).resolve(), pathlib.Path(out).resolve()
    if out.exists():
        raise FileExistsError("choose a new project directory")
    media_dir = out / "media"
    out.mkdir(parents=True)
    media_dir.mkdir()
    clips = []
    start = 0
    for i, scene in enumerate(spec["scenes"]):
        duration = scene["duration"]
        tag = ""
        if scene.get("media"):
            src = (assets / scene["media"]).resolve(strict=True)
            if src.parent != assets or not src.is_file():
                raise ValueError("media must remain inside assets")
            dst = media_dir / ("scene-%02d%s" % (i, src.suffix.lower()))
            shutil.copyfile(src, dst)
            url = html.escape("media/" + dst.name, quote=True)
            if src.suffix.lower() in (".mp4", ".webm", ".mov"):
                tag = f'<video id="scene-{i}-video" class="clip media" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="0" src="{url}" muted playsinline></video>'
            else:
                tag = f'<img id="scene-{i}-image" class="clip media" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="0" src="{url}">'
        title = html.escape(scene.get("title", ""))
        caption = html.escape(scene.get("caption", ""))
        bg = "transparent" if tag else COLORS[i % len(COLORS)]
        clips.append(tag + f'<section id="scene-{i}-panel" class="clip panel" data-start="{start:.3f}" data-duration="{duration:.3f}" data-track-index="1" style="background:{bg}"><div class="copy"><h1>{title}</h1><p>{caption}</p></div></section>')
        start += duration
    source = f'''<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{{box-sizing:border-box}}html,body{{margin:0;background:#000;color:white;font-family:Arial,sans-serif}}
#root{{position:relative;width:{w}px;height:{h}px;overflow:hidden;background:#0c1727}}
.clip{{position:absolute;inset:0;width:100%;height:100%}}
.media{{object-fit:cover}}
.panel{{display:flex;align-items:flex-end;padding:{round(w*.08)}px;padding-bottom:{round(h*.17)}px}}
.copy{{background:#101827d9;border-radius:24px;padding:36px;width:100%;overflow-wrap:anywhere}}
h1{{font-size:{round(w*.067)}px;line-height:1.07;margin:0 0 20px}}
p{{font-size:{round(w*.037)}px;line-height:1.2;margin:0;color:#e0e8f0}}
</style></head><body>
<div id="root" data-composition-id="main" data-no-timeline data-start="0" data-duration="{total:.3f}" data-width="{w}" data-height="{h}">
{"".join(clips)}
</div></body></html>'''
    (out / "index.html").write_text(source, encoding="utf-8")
    (out / "director.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return out

def render(project, version, output):
    # Explicit version; no shell, no arbitrary user flags, no paid endpoint.
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("an exact HyperFrames version is required")
    project = pathlib.Path(project).resolve(strict=True)
    output = pathlib.Path(output).resolve()
    if output.exists():
        raise FileExistsError("output already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    cli = ["npx", "--yes", "hyperframes@" + version]
    subprocess.run(cli + ["check"], cwd=project, check=True, timeout=600)
    subprocess.run(cli + ["render", "--output", str(output)], cwd=project, check=True, timeout=1800)
    subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(output)], check=True, timeout=30)

def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        spec = {"format":"9:16","scenes":[{"duration":2,"title":"<test>","caption":"QA"},{"duration":3,"title":"Two"}]}
        out = compile_project(spec, root, root / "project")
        source = (out / "index.html").read_text()
        assert "&lt;test&gt;" in source and 'data-duration="5.000"' in source
        assert 'data-start="2.000"' in source and 'data-width="1080"' in source
        for bad in (-1, float("nan"), 31):
            try:
                validate({"format":"9:16","scenes":[{"duration":bad}]})
            except ValueError:
                pass
            else:
                raise AssertionError("invalid duration accepted")
        try:
            validate({"format":"9:16","scenes":[{"duration":1,"media":"../escape.mp4"}]})
        except ValueError:
            pass
        else:
            raise AssertionError("path escape accepted")
    print("PASS: compiler, timing, HTML escaping and input validation")

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compile")
    c.add_argument("spec")
    c.add_argument("assets")
    c.add_argument("out")
    r = sub.add_parser("render")
    r.add_argument("project")
    r.add_argument("version")
    r.add_argument("output")
    sub.add_parser("self-test")
    a = p.parse_args()
    if a.cmd == "self-test":
        self_test()
    elif a.cmd == "compile":
        print(compile_project(json.loads(pathlib.Path(a.spec).read_text(encoding="utf-8")), a.assets, a.out))
    else:
        render(a.project, a.version, a.output)

if __name__ == "__main__":
    main()
