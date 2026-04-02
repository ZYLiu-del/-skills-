#!/usr/bin/env python3
"""
生成场景参考图
用法：python3 generate_scene.py --scene SCENE_01 --prompt "..." --output ./output/
"""
import argparse, os, sys, time, requests
from pathlib import Path
from volcenginesdkarkruntime import Ark

ARK_API_KEY = os.getenv("ARK_API_KEY", "{{ARK_API_KEY}}")
MODEL = "doubao-seedream-5-0-260128"

STYLE_PREFIX = (
    "game CG style, 恋与制作人风格, anime illustration, "
    "photorealistic rendering, cel shading, smooth gradients, "
    "golden hour lighting, romantic atmosphere"
)

NEGATIVE_PROMPT = (
    "deformed, extra limbs, distorted perspective, text, watermark, "
    "blurry, low quality, dark lighting, inconsistent scene"
)

def ark_text2img(prompt, size="2K"):
    client = Ark(base_url="https://ark.cn-beijing.volces.com/api/v3", api_key=ARK_API_KEY)
    for attempt in range(1, 4):
        try:
            resp = client.images.generate(
                model=MODEL, prompt=prompt,
                response_format="url", size=size, watermark=False
            )
            return resp.data[0].url
        except Exception as e:
            print(f"  ❌ 第{attempt}次失败: {e}")
            if attempt < 3: time.sleep(5)
    return None

def download(url, path):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f: f.write(r.content)
    print(f"  💾 已保存 → {path} ({len(r.content)//1024}KB)")

def gen_scene(scene_id, scene_prompt, output_dir):
    print(f"\n{'='*50}")
    print(f"  🏞️  生成场景: {scene_id}")
    print(f"{'='*50}")

    full_prompt = f"{STYLE_PREFIX}, {scene_prompt}. {NEGATIVE_PROMPT}"
    print(f"  Prompt: {full_prompt[:100]}...")

    url = ark_text2img(full_prompt)
    if url:
        out = Path(output_dir) / f"{scene_id}.png"
        download(url, str(out))
        return str(out)
    return None

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True)
    p.add_argument("--prompt", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    result = gen_scene(args.scene, args.prompt, args.output)
    if result:
        print(f"\n✅ 场景生成完成: {result}")
    else:
        print("\n❌ 场景生成失败")
        sys.exit(1)
