---
name: manga-animation
description: >
  完整的漫剧（动画漫画）生成工作流 skill。当用户想要：创作漫画剧集、生成动画短片、制作分镜脚本、设计原创角色、生成动漫风格视频片段、将故事想法转化为可视化内容，或任何涉及"漫剧""动漫创作""分镜""人设""画风设定""AI生成动画""参考图生成"的请求时，必须使用此 skill。
  流程覆盖：剧本创作 → 分镜设计 → 人设+画风设定 → 分镜图生成（方舟图像）→ 视频生成（方舟图生视频）。每个阶段结束后必须等待用户确认再继续。即使用户只说"给我做个漫画动画"也应立即触发本 skill。
compatibility: "需要 bash_tool、create_file。Python 依赖：pip install 'volcengine-python-sdk[ark]' requests"
---

# 漫剧生成 Skill

## 核心原则

**每个阶段完成后必须暂停，展示产物，等用户确认或修改后再进入下一阶段。**
禁止一口气跑完所有阶段——用户需要在每个关卡看到结果并决定是否调整。

```
[阶段1] 剧本 ──→ ⏸ 用户确认
   ↓
[阶段2] 分镜表 ──→ ⏸ 用户确认
   ↓
[阶段3] 人设 + 画风 ──→ ⏸ 用户确认
   ↓
[阶段4] 分镜图生成（call_image_api.py）──→ ⏸ 用户确认图像质量
   ↓
[阶段5] 视频生成（call_video_api.py）
```

---

## 技术栈

| 用途 | 模型 | SDK 调用方式 |
|------|------|------------|
| 图像（人设图 + 分镜图） | `doubao-seedream-5-0-260128` | `client.images.generate` |
| 视频（图生视频） | `doubao-seedance-1-0-lite-i2v-250428`（调试）<br>`doubao-seedance-1-0-pro-250528`（正式） | `client.content_generation.tasks.create` |

**只需一个 Key**：`ARK_API_KEY`（方舟平台统一鉴权）

```bash
export ARK_API_KEY="your_key_here"
# 或在脚本顶部直接填写 ARK_API_KEY = "..."
```

---

## 阶段1：剧本创作

**参考：** `references/script-template.md`

- 若用户提供**完整剧本** → 跳过，直接进阶段2
- 若用户提供**创意/想法** → 输出：世界观、角色清单、三幕大纲、分场景剧本（含台词/动作/情绪）

保存：`output/[剧名]/script.md`

**⏸ 检查点**：展示剧本，询问是否调整，确认后进阶段2。

---

## 阶段2：分镜设计

**参考：** `references/storyboard-guide.md`

同时输出两个文件：

### storyboard.md（供人阅读）
完整分镜表格，见 storyboard-guide.md

### storyboard.json（供脚本调用）

```json
{
  "title": "剧名",
  "art_style_prefix": "",
  "shots": [
    {
      "shot_id": "S01_01",
      "duration": 4,
      "description_cn": "中文画面说明",
      "image_prompt": "静态画面的英文描述，不含运动",
      "video_prompt": "运动方式描述，如 character walking slowly forward",
      "characters": ["CHAR_001"],
      "dialogue": "台词/音效",
      "reference_image": null
    }
  ]
}
```

**image_prompt vs video_prompt 分工：**
- `image_prompt`：描述画面构成（景别、角色、场景、光线），用于生成静态分镜图
- `video_prompt`：只描述运动（镜头运动 + 角色动作），图生视频时用

**⏸ 检查点**：展示分镜表，提示用户此处调整最省钱，确认后进阶段3。

---

## 阶段3：人设 + 画风设定

**⚠️ 重要原则：必须先完成角色三视图和场景参考图生成，才能进入阶段4分镜图生成。禁止跳过此步骤直接生成分镜帧——否则会导致角色外观在整部片中不一致（部分帧风格漂移）。**

**参考：** `references/character-guide.md`

### 3A. 输出角色人设卡：`characters/CHAR_001.md`

人设卡必须包含可直接用于 Prompt 的精确外貌描述，以及完整的图像生成 Prompt。示例结构：

```markdown
## CHAR_001 — [角色名]
年龄/性别/身份/性格关键词

### 外貌
发型发色 / 眼睛 / 体型 / 标志性特征（疤痕/纹路/配件）

### 服装（日常 / 战斗）

### 图像生成 Prompt（英文，完整可直接使用）
17-year-old teenage boy, [detailed appearance], [clothing],
full body front view, white background,
anime style, cel shading, shonen manga, high quality, masterpiece, sharp focus

ref_image_path:
```

### 3B. 确定画风，填入 storyboard.json

```json
"art_style_prefix": "anime style, shonen manga, cel shading, vibrant colors, high quality, masterpiece"
```

### 3C. ⚡ 关键步骤：更新脚本的 CHARACTER_PROMPTS

将角色 Prompt 填入 `call_image_api.py` 顶部的字典，每次有新角色都要更新：

```python
CHARACTER_PROMPTS = {
    "CHAR_001": "17-year-old teenage boy, black short hair, ..., full body front view, white background, anime style, ...",
    "CHAR_002": "...",
}
```

### 3D. 生成角色三视图（必须完成，不可跳过）

**⚠️ 多角色一致性原则：必须按顺序生成，绝不能分开独立生成！**

**目的：** 建立角色外观基准图，确保整部片所有角色画风一致。

**标准流程（多角色）：**

**Step 1：** 先生成基准角色的三视图（通常选男生或第一个角色）
```bash
python scripts/generate_threeview.py \
    --char CHAR_001 \
    --prompt "男生外貌服装描述..." \
    --output output/[剧名]/characters/views/
```

**Step 2：** 以 Step 1 的三视图作为风格参考，生成第二个角色
```python
# 在 call_image_api.py 或单独脚本中：
resp = client.images.generate(
    model="doubao-seedream-5-0-260128",
    prompt="三视图模板 prompt + 第二个角色的外貌描述",
    image=base64_data_uri("output/[剧名]/characters/views/CHAR_001_threeview.png"),
    ...
)
```
> 注入参考图后，AI 会以第一个角色的画风为基准生成第二个角色，确保两者光影/质感完全一致

**Step 3：** 重复 Step 2，依次生成后续所有角色（三视图文件名：`CHAR_XXX_threeview.png`）

**三视图内容（每角色需生成）：**
- ✅ 正面全身像（front view）— 用于分镜帧角色描述的基准
- ✅ 侧面全身像（side view）— 补充角度参考
- ✅ 背面全身像（back view）— 服装背面、发型后视图

**三视图生成后：**
1. 将三视图作为 CHARACTER_PROMPTS 的基准图，验证各帧中角色外观是否与三视图一致
2. 分镜帧的 image_prompt 应引用三视图中的外貌描述关键词，确保风格统一

### 3E. 生成场景参考图（必须完成，不可跳过）

**目的：** 建立场景/环境外观基准，确保分镜帧中背景一致。

根据剧本场景数量，选取关键场景生成 1~2 张代表性参考图：
- 场景构图（全景）
- 光线氛围（时间/角度）

### 3F. ⚠️ 强制审查暂停（不可跳过）

**三视图和场景参考图生成完毕后，必须：**
1. 打包文件发送给用户（飞书/压缩包等形式）
2. **强制暂停，等待用户确认**
3. 用户确认角色外观一致性、场景氛围无误后，方可进入阶段4
4. 禁止在用户确认前直接生成分镜帧

**三视图标准提示词模板：**
```
[风格关键词] character turnaround sheet, front view, side view, back view.
Same character, same outfit, consistent proportions.
Three separate poses arranged neatly on a clean white background.
Standing pose with arms relaxed at sides.
Professional concept art, high resolution, symmetrical layout, uniform lighting.
Character description: [角色外貌服装细节]
Negative prompt: deformed limbs, extra limbs, distorted perspective, text, watermark, different hairstyles, different clothes, multiple characters merged, blurry, asymmetric layout
```

**推荐风格（恋与制作人CG风）：**
```
game CG style, 恋与制作人风格, anime illustration, photorealistic rendering, cel shading
```

**⏸ 检查点（阶段3最终检查点）：**
1. ✅ 角色三视图已完成（正面/侧面/背面）
2. ✅ 场景参考图已完成
3. ✅ CHARACTER_PROMPTS 已更新
4. ✅ 展示所有人设卡 + 三视图 + 画风设定
5. ✅ **文件已发送用户，等待确认中**

**确认后方可进入阶段4（开始消耗 API 额度）。**

---

## 阶段4：分镜图生成（🔗 角色+场景双参考注入）

**脚本：** `scripts/call_image_api.py`
**API：** 方舟 `doubao-seedream-5-0-260128`，size=`2K`

### 核心改进：多角色三视图 + 场景图同时注入

脚本在生成分镜图前自动建立两张查找表：

**角色名(中文) → CHAR_ID → 三视图路径**
- 扫描 `output/[剧名]/characters/views/CHAR_XXX_threeview.png`
- 从 `storyboard.json` 的 `characters` 字段按声明顺序建立 `CHAR_001/002/...` 映射

**场景编号 → 场景图路径**
- 扫描 `output/[剧名]/scenes/SCENE_XX_*.png`
- 根据 shot 的 `scene` 字段匹配（如 `scene: 1` → `SCENE_01_playground.png`）

**生成时自动注入：**
```python
# 每个 shot 的参考图列表：
[
    SCENE_01_playground.png,   # 场景图（背景/构图基准）
    CHAR_001_threeview.png,   # 角色1三视图（外观一致性）
    CHAR_002_threeview.png,   # 角色2三视图（如有多角色）
]
# → 传入方舟 API: image=[base64, base64, ...]
```

方舟 `image` 参数支持 `str | list[str]`，多张参考图同时传入，模型会综合参考。

### 运行命令

```bash
# Step 1：生成角色人设参考图
python call_image_api.py characters \
    --output output/[剧名]/characters/images/

# Step 2：生成分镜图（自动注入角色三视图 + 场景图）
python call_image_api.py storyboard \
    --input  output/[剧名]/storyboard.json \
    --output output/[剧名]/storyboard/frames/
```

**终端输出示例：**
```
🔗 角色三视图（2 个）：
   CHAR_001 → CHAR_001_threeview.png
   CHAR_002 → CHAR_002_threeview.png
🏞️ 场景参考图（3 个）：
   场景1 → SCENE_01_playground.png
   场景2 → SCENE_02_parallel_bars.png

━━━ [S01_04] 苏晴抱着书本从教学楼... [参考: 场景1, 苏晴(CHAR_002)] ━━━
   Prompt: game CG style, beautiful female anime...
   → 请求中... (第 1/3 次) [参考×2]
   ✅ 成功: https://...
```

脚本完成后自动将帧图路径写回 `storyboard.json` 的 `reference_image` 字段。

**⏸ 检查点**：引导用户打开 `storyboard/frames/` 查看图像，重点检查：
1. 角色外貌是否符合人设（三视图对照）
2. 场景氛围/构图是否正确
3. 记录需要重生成的 shot_id（可单独重跑）

确认后进阶段5。

---

## 阶段5：视频生成

**脚本：** `scripts/call_video_api.py`
**API：** 方舟 `doubao-seedance-1-0-lite-i2v-250428`（lite，调试）

前置条件：`storyboard.json` 中所有 shot 的 `reference_image` 已填写。

### 运行命令

```bash
python call_video_api.py batch \
    --input  output/[剧名]/storyboard.json \
    --output output/[剧名]/videos/

# 如图片目录非默认，加 --frames-dir
python call_video_api.py batch \
    --input  output/[剧名]/storyboard.json \
    --output output/[剧名]/videos/ \
    --frames-dir output/[剧名]/storyboard/frames/
```

脚本工作流：提交任务 → 每8s轮询 → 成功后下载 .mp4 → 更新 generation_log.json。

### lite vs pro 切换

```python
# call_video_api.py 顶部修改这一行
ARK_VIDEO_MODEL = "doubao-seedance-1-0-lite-i2v-250428"   # 调试
ARK_VIDEO_MODEL = "doubao-seedance-1-0-pro-250528"         # 正式出片
```

---

## 输出文件结构

```
output/[剧名]/
├── script.md
├── storyboard.md
├── storyboard.json              ← 核心，贯穿阶段2-5
├── art_style.md
├── characters/
│   ├── CHAR_001.md
│   └── images/
│       └── CHAR_001_front.png
├── storyboard/
│   └── frames/
│       ├── S01_01.png           ← 阶段4产物 = 阶段5首帧
│       └── ...
├── videos/
│   └── S01_01.mp4
└── generation_log.json
```

---

## 常见问题快查

| 问题 | 解决方式 |
|------|---------|
| `❌ 未配置 ARK_API_KEY` | 脚本顶部填写，或 `export ARK_API_KEY=xxx` |
| `❌ 找不到参考图` | 先完成阶段4生成分镜图；或用 `--frames-dir` 手动指定 |
| 视频人物外貌与分镜图不符 | `video_prompt` 只描述动作，不重复角色外貌 |
| 图像风格不统一 | 检查 `storyboard.json` 的 `art_style_prefix` 是否已填写 |
| `volcengine SDK` 未安装 | `pip install 'volcengine-python-sdk[ark]' requests` |
