#!/usr/bin/env python3
"""
call_image_api.py  (v7 - 多角色三视图 + 场景图双参考注入)

依赖：pip install 'volcengine-python-sdk[ark]' requests

用法：
  # 生成角色人设参考图（从脚本内 CHARACTER_PROMPTS 读取）
  python call_image_api.py characters --output ../characters/images/

  # 生成分镜图（从 storyboard.json 读取 art_style_prefix + image_prompt）
  python call_image_api.py storyboard \
      --input ./storyboard.json \
      --output ../storyboard/frames/

  # 重新生成单个镜头图（用于检查点后修正某帧）
  python call_image_api.py single \
      --shot-id S01_03 \
      --input ./storyboard.json \
      --output ../storyboard/frames/
"""

import argparse, base64, json, os, sys, time, requests
from pathlib import Path

# ══════════════════════════════════════════════════════
#  ★ 配置区：在这里填写你的方舟 API Key
# ══════════════════════════════════════════════════════
ARK_API_KEY     = os.getenv("ARK_API_KEY", "c49a982f-c27d-477a-8cf2-42ae9bf1bd09")
ARK_IMAGE_MODEL = "doubao-seedream-5-0-260128"

RETRY_TIMES  = 3
RETRY_SLEEP  = 5
IMAGE_SIZE   = "2K"   # 支持 WIDTHxHEIGHT / 2k / 3k

# ══════════════════════════════════════════════════════
#  ★ 角色人设 Prompt 配置区
#    在阶段3（人设设定）完成后，将每个角色的图像生成 Prompt 填入此处
#    key = 角色ID（与 storyboard.json 中 characters 字段一致）
#    value = 完整英文 Prompt
# ══════════════════════════════════════════════════════
CHARACTER_PROMPTS = {
    "CHAR_001": (
        "young handsome male anime character, 18 years old, tall slim build, "
        "black short messy hair with clean bangs showing forehead, "
        "double eyelid deep brown eyes with warm undertone, clean neat eyebrows, "
        "fair skin, refined facial features, sharp jawline, "
        "wearing white school shirt uniform first button undone sleeves rolled up, "
        "black school pants, black canvas shoes, "
        "school jacket draped casually over shoulders not wearing, "
        "standing straight but slightly tense posture, full body front view, white background, "
        "game CG style, 恋与制作人风格, anime illustration, "
        "photorealistic rendering, cel shading, smooth gradients, "
        "golden hour lighting, romantic atmosphere, high quality, sharp focus"
    ),
    "CHAR_002": (
        "beautiful female anime character, 18 years old, slim graceful figure 165cm tall, "
        "long flowing black hair down to waist with slight natural waves airy bangs, "
        "large bright amber-brown almond-shaped eyes with gentle sparkle, "
        "fair translucent skin rosy cheeks when blushing, delicate ear contours, "
        "wearing white school uniform blouse with neat collar and ribbon bow, "
        "gray knee-length pleated skirt, black mary jane shoes, "
        "standing with proper posture hands naturally at sides, full body front view, white background, "
        "game CG style, 恋与制作人风格, anime illustration, "
        "photorealistic rendering, cel shading, smooth gradients, "
        "golden hour lighting, romantic atmosphere, high quality, sharp focus"
    ),
}


# ──────────────────────────────────────────────────────
# 启动检查
# ──────────────────────────────────────────────────────
def startup_check():
    print("=" * 55)
    print("  漫剧图像生成脚本  (v6)")
    print("=" * 55)
    key_ok = ARK_API_KEY and ARK_API_KEY != "在这里填你的方舟APIKey"
    print(f"  🔑 ARK API Key  : {'✅ 已配置' if key_ok else '❌ 未配置'}")
    print(f"  🖼  图像模型    : {ARK_IMAGE_MODEL}")
    print(f"  📐 图像尺寸    : {IMAGE_SIZE}")
    print()
    if not key_ok:
        print("❌ 请在脚本顶部填写 ARK_API_KEY，或设置环境变量：")
        print("   export ARK_API_KEY=your_key_here")
        sys.exit(1)
    try:
        from volcenginesdkarkruntime import Ark
        print("  📦 volcengine SDK : ✅ 已安装\n")
    except ImportError:
        print("  📦 volcengine SDK : ❌ 未安装，请运行：")
        print("     pip install 'volcengine-python-sdk[ark]'")
        sys.exit(1)


# ──────────────────────────────────────────────────────
# 核心：文生图（支持参考图）
# ──────────────────────────────────────────────────────
def image_to_data_uri(image_path: str) -> str:
    """本地图片 → base64 data URI"""
    suffix = Path(image_path).suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg",
            "jpeg": "image/jpeg", "webp": "image/webp"}.get(suffix, "image/png")
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return f"data:{mime};base64,{b64}"


def ark_text2img(prompt: str, size: str = IMAGE_SIZE,
                 reference_image: str | list[str] | None = None) -> str | None:
    """调用方舟图像生成，返回图片 URL（失败返回 None）

    Args:
        prompt:            图像描述 prompt
        size:              图像尺寸，如 "2K"
        reference_image:   参考图本地路径（可选），支持：
                           - str：单张参考图路径
                           - list[str]：多张参考图路径（角色三视图 + 场景图）
                           会自动转换为 base64 data URI 列表传入方舟 API
    """
    from volcenginesdkarkruntime import Ark
    client = Ark(
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key=ARK_API_KEY,
    )
    # 统一转为列表
    ref_list: list[str] | None = None
    if reference_image:
        ref_list = [reference_image] if isinstance(reference_image, str) else reference_image

    for attempt in range(1, RETRY_TIMES + 1):
        ref_tag = f" [参考×{len(ref_list)}]" if ref_list else ""
        print(f"    → 请求中... (第 {attempt}/{RETRY_TIMES} 次){ref_tag}")
        try:
            kwargs = dict(
                model=ARK_IMAGE_MODEL,
                prompt=prompt,
                response_format="url",
                size=size,
                watermark=False,
            )
            if ref_list:
                # 多图：全部转 base64 data URI
                kwargs["image"] = [image_to_data_uri(p) for p in ref_list]

            resp = client.images.generate(**kwargs)
            url = resp.data[0].url
            print(f"    ✅ 成功: {str(url)[:70]}...")
            return str(url)
        except Exception as e:
            print(f"    ❌ 第 {attempt} 次失败: {type(e).__name__}: {e}")
            if attempt < RETRY_TIMES:
                print(f"    ↩️  {RETRY_SLEEP}s 后重试...")
                time.sleep(RETRY_SLEEP)
    return None


# ──────────────────────────────────────────────────────
# 下载图片到本地
# ──────────────────────────────────────────────────────
def download_image(url: str, out_path: str) -> bool:
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(r.content)
        size_kb = len(r.content) // 1024
        print(f"    💾 已保存 → {out_path}  ({size_kb} KB)")
        return True
    except Exception as e:
        print(f"    ❌ 下载失败: {e}")
        return False


# ──────────────────────────────────────────────────────
# 角色人设图批量生成
# ──────────────────────────────────────────────────────
def generate_characters(output_dir: str):
    if not CHARACTER_PROMPTS:
        print("⚠️  CHARACTER_PROMPTS 为空！")
        print("   请在脚本顶部的 CHARACTER_PROMPTS 字典中填入角色 Prompt。")
        print("   参考人设卡 characters/CHAR_XXX.md 中的「图像生成 Prompt」字段。")
        sys.exit(1)

    print(f"\n📂 输出目录: {output_dir}")
    print(f"🎨 将生成 {len(CHARACTER_PROMPTS)} 个角色立绘\n")

    results = {}
    for char_id, prompt in CHARACTER_PROMPTS.items():
        print(f"━━━ [{char_id}] ━━━")
        print(f"  Prompt 预览: {prompt[:80]}...")
        url = ark_text2img(prompt)
        if url:
            out_path = str(Path(output_dir) / f"{char_id}_front.png")
            if download_image(url, out_path):
                results[char_id] = {"status": "ok", "path": out_path}
                continue
        results[char_id] = {"status": "failed"}
        print(f"  ❌ {char_id} 生成失败，跳过")

    # 汇总
    ok_count = sum(1 for v in results.values() if v["status"] == "ok")
    print(f"\n{'='*55}")
    print(f"✅ 角色图生成完毕：{ok_count}/{len(CHARACTER_PROMPTS)} 成功")
    print(f"   输出目录: {output_dir}")
    if ok_count < len(CHARACTER_PROMPTS):
        failed = [k for k, v in results.items() if v["status"] != "ok"]
        print(f"   ❌ 失败角色: {failed}，可修改 Prompt 后重新运行")
    print(f"\n👀 请打开输出目录查看人设图，确认外貌是否符合预期")
    print(f"   如需调整，修改 CHARACTER_PROMPTS 后重新运行此命令")


# ──────────────────────────────────────────────────────
# 分镜图批量生成（支持多角色三视图 + 场景图参考注入）
# ──────────────────────────────────────────────────────
def _build_ref_tables(sb_path: Path):
    """建立参考图查找表：
    - 角色名(中文) → CHAR_ID → 三视图路径
    - 场景编号(int) → 场景图路径
    """
    sb_parent = sb_path.parent
    views_dir  = sb_parent / "characters" / "views"
    scenes_dir = sb_parent / "scenes"

    # ── 角色三视图：CHAR_ID → 三视图路径 ────────────────
    char_ref_map: dict[str, str] = {}
    if views_dir.exists():
        for vf in views_dir.glob("*_threeview.png"):
            char_id = vf.stem.replace("_threeview", "")
            char_ref_map[char_id] = str(vf)

    # ── 场景图：scene编号 → 场景图路径 ──────────────────
    scene_ref_map: dict[int, str] = {}
    if scenes_dir.exists():
        for sf in scenes_dir.glob("SCENE_*.png"):
            # SCENE_01_playground.png → scene_num = 1
            # parts = ['SCENE', '01', 'playground']，取含数字的部分
            try:
                parts = sf.stem.split("_")
                num_part = next(p for p in parts if p.lstrip("0").isdigit())
                scene_num = int(num_part.lstrip("0")) or int(num_part)
                scene_ref_map[scene_num] = str(sf)
            except (ValueError, IndexError, StopIteration):
                pass

    # ── 角色名(中文) → CHAR_ID 映射 ────────────────────
    # 从 storyboard.json 的 characters 字段按声明顺序建立
    name_to_char_id: dict[str, str] = {}
    try:
        with open(sb_path, encoding="utf-8") as f:
            sb_data = json.load(f)
        char_keys = list(sb_data.get("characters", {}).keys())
        for idx, name in enumerate(char_keys, start=1):
            name_to_char_id[name] = f"CHAR_{idx:03d}"
    except Exception:
        pass

    return char_ref_map, scene_ref_map, name_to_char_id


def generate_storyboard(storyboard_json: str, output_dir: str, only_shot_id: str | None = None):
    sb_path = Path(storyboard_json).resolve()
    if not sb_path.exists():
        print(f"❌ 找不到: {storyboard_json}")
        sys.exit(1)

    with open(sb_path, encoding="utf-8") as f:
        sb = json.load(f)

    style_prefix = sb.get("art_style_prefix", "")
    shots = sb.get("shots", [])

    # 过滤单个 shot（重新生成模式）
    if only_shot_id:
        shots = [s for s in shots if s["shot_id"] == only_shot_id]
        if not shots:
            print(f"❌ 未找到 shot_id={only_shot_id}")
            sys.exit(1)
        print(f"\n🔄 重新生成单帧: {only_shot_id}")
    else:
        print(f"\n📋 {sb.get('title','未命名')}  共 {len(shots)} 镜头")

    if not style_prefix:
        print("⚠️  storyboard.json 中 art_style_prefix 为空！")
        print("   建议在阶段3画风设定完成后填写此字段，否则各帧风格可能不统一")
        print()

    print(f"🎨 画风前缀: {style_prefix[:60]}..." if len(style_prefix) > 60 else f"🎨 画风前缀: {style_prefix or '（未设置）'}")
    print(f"📂 输出目录: {output_dir}\n")

    # ── 建立参考图查找表 ────────────────────────────────
    char_ref_map, scene_ref_map, name_to_char_id = _build_ref_tables(sb_path)

    if char_ref_map:
        print(f"🔗 角色三视图（{len(char_ref_map)} 个）：")
        for cid, p in sorted(char_ref_map.items()):
            print(f"   {cid} → {Path(p).name}")
    else:
        print("⚠️  未找到角色三视图，角色一致性参考未启用")

    if scene_ref_map:
        print(f"🏞️  场景参考图（{len(scene_ref_map)} 个）：")
        for sn, p in sorted(scene_ref_map.items()):
            print(f"   场景{sn} → {Path(p).name}")
    else:
        print("⚠️  未找到场景参考图，场景一致性参考未启用")
    print()

    modified = False
    stats = {"chars_ref_used": 0, "scene_ref_used": 0, "both_ref_used": 0}

    for shot in shots:
        shot_id = shot["shot_id"]
        raw_prompt = shot.get("image_prompt", "")
        if not raw_prompt:
            print(f"⚠️  [{shot_id}] 无 image_prompt，跳过")
            continue

        full_prompt = f"{style_prefix}, {raw_prompt}" if style_prefix else raw_prompt

        # ── 收集参考图列表 ─────────────────────────────
        ref_images: list[str] = []   # base64 data URI 列表
        ref_labels: list[str] = []   # 日志标签

        # ① 场景图（优先，作为背景/构图基准）
        scene_num = shot.get("scene")
        if scene_num and scene_num in scene_ref_map:
            ref_images.append(scene_ref_map[scene_num])
            ref_labels.append(f"场景{scene_num}")

        # ② 角色三视图（所有出现的角色）
        shot_char_names = shot.get("characters", [])
        for char_name in shot_char_names:
            char_id = name_to_char_id.get(char_name)
            if char_id and char_id in char_ref_map:
                ref_images.append(char_ref_map[char_id])
                ref_labels.append(f"{char_name}({char_id})")

        # 构造日志后缀
        if ref_labels:
            ref_note = " [参考: " + ", ".join(ref_labels) + "]"
        else:
            ref_note = " [无参考，纯文字生成]"

        print(f"━━━ [{shot_id}] {shot.get('description_cn', '')[:28]}{ref_note} ━━━")
        print(f"  Prompt: {full_prompt[:90]}...")

        # ── 调用图像生成 ────────────────────────────────
        reference_images: str | list[str] | None = ref_images if ref_images else None
        url = ark_text2img(full_prompt, reference_image=reference_images)

        if url:
            out_path = str(Path(output_dir) / f"{shot_id}.png")
            if download_image(url, out_path):
                shot["reference_image"] = out_path
                modified = True
                # 统计
                has_scene = any("场景" in l for l in ref_labels)
                has_chars = any("CHAR_" in l for l in ref_labels)
                if has_scene and has_chars:
                    stats["both_ref_used"] += 1
                elif has_scene:
                    stats["scene_ref_used"] += 1
                elif has_chars:
                    stats["chars_ref_used"] += 1
                continue
        shot["reference_image"] = None
        print(f"  ❌ [{shot_id}] 生成失败")

    # 将 reference_image 路径写回 storyboard.json
    if modified:
        with open(sb_path, "w", encoding="utf-8") as f:
            json.dump(sb, f, ensure_ascii=False, indent=2)
        print(f"\n📝 storyboard.json 已更新（reference_image 路径已写入）")

    ready = sum(1 for s in sb.get("shots", []) if s.get("reference_image"))
    total = len(sb.get("shots", []))
    print(f"\n{'='*55}")
    print(f"✅ 分镜图生成完毕：{ready}/{total} 帧已就绪")
    if stats["both_ref_used"]:
        print(f"   🔗 场景+角色双参考：{stats['both_ref_used']} 帧")
    if stats["scene_ref_used"]:
        print(f"   🏞️  仅场景参考：{stats['scene_ref_used']} 帧")
    if stats["chars_ref_used"]:
        print(f"   👤 仅角色参考：{stats['chars_ref_used']} 帧")
    print(f"   📁 输出目录: {output_dir}")
    print(f"\n👀 请打开输出目录查看分镜图，确认每帧画面符合预期")
    print(f"   如有问题，用以下命令重新生成指定帧：")
    print(f"   python call_image_api.py single --shot-id <shot_id> --input {storyboard_json} --output {output_dir}")


# ──────────────────────────────────────────────────────
# CLI 入口
# ──────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="漫剧图像生成脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
命令说明：
  characters  生成角色人设参考图（从脚本内 CHARACTER_PROMPTS 读取）
  storyboard  批量生成分镜图（从 storyboard.json 读取）
  single      重新生成某一个指定镜头（检查点后修正用）
        """
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    # characters
    pc = sub.add_parser("characters", help="生成角色人设图")
    pc.add_argument("--output", required=True, help="图片输出目录")

    # storyboard
    ps = sub.add_parser("storyboard", help="批量生成分镜图")
    ps.add_argument("--input",  required=True, help="storyboard.json 路径")
    ps.add_argument("--output", required=True, help="分镜图输出目录")

    # single（重新生成单帧）
    pn = sub.add_parser("single", help="重新生成单个镜头图")
    pn.add_argument("--shot-id", required=True, help="要重新生成的 shot_id，如 S01_03")
    pn.add_argument("--input",   required=True, help="storyboard.json 路径")
    pn.add_argument("--output",  required=True, help="分镜图输出目录")

    args = parser.parse_args()
    startup_check()

    if args.mode == "characters":
        generate_characters(args.output)
    elif args.mode == "storyboard":
        generate_storyboard(args.input, args.output)
    elif args.mode == "single":
        generate_storyboard(args.input, args.output, only_shot_id=args.shot_id)
