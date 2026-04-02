#!/usr/bin/env python3
"""
生成角色三视图
用法：python3 generate_threeview.py --char CHAR_001 --name "李然" --output ./output/
"""
import argparse, os, sys, time, requests
from pathlib import Path
from volcenginesdkarkruntime import Ark

ARK_API_KEY = os.getenv("ARK_API_KEY", "{{ARK_API_KEY}}")
MODEL = "doubao-seedream-5-0-260128"

STYLE_PREFIX = (
    "game CG style, 恋与制作人风格, anime illustration, "
    "photorealistic rendering, cel shading, smooth gradients, "
    "golden hour lighting"
)

NEGATIVE_PROMPT = (
    "deformed limbs, extra limbs, distorted perspective, text, watermark, "
    "different hairstyles, different clothes, multiple characters merged, "
    "blurry, asymmetric layout"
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

def gen_threeview(char_id, char_prompt, output_dir):
    print(f"\n{'='*50}")
    print(f"  🎭 生成三视图: {char_id}")
    print(f"{'='*50}")

    full_prompt = (
        f"{STYLE_PREFIX} character turnaround sheet, "
        "front view, side view, back view. "
        "Same character, same outfit, consistent proportions. "
        "Three separate poses arranged neatly on a clean white background. "
        "Standing pose with arms relaxed at sides. "
        "Professional concept art, high resolution, symmetrical layout, uniform lighting. "
        f"Character description: {char_prompt}. "
        f"Negative: {NEGATIVE_PROMPT}"
    )

    print(f"  风格: {STYLE_PREFIX[:60]}...")
    print(f"  角色: {char_prompt[:80]}...")

    url = ark_text2img(full_prompt)
    if url:
        out = Path(output_dir) / f"{char_id}_threeview.png"
        download(url, str(out))
        return str(out)
    return None

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--char", required=True, help="角色ID")
    p.add_argument("--prompt", required=True, help="角色描述Prompt")
    p.add_argument("--output", required=True, help="输出目录")
    args = p.parse_args()

    result = gen_threeview(args.char, args.prompt, args.output)
    if result:
        print(f"\n✅ 三视图生成完成: {result}")
    else:
        print("\n❌ 三视图生成失败")
        sys.exit(1)
