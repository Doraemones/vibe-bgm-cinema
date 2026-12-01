# Hybrid Cinema Architecture：`MiniMax H3` 实景生成 × 透明 `Canvas` 叠加 × 剪映多轨交付 (`v2.0`)

当主题需要**真实历史/人物戏剧张力与电影级物理特效**（如权臣血谏、玉玺化尘、焚简飞萤、巨碑崩裂），`v2.0` 将纯矢量 `Canvas` 升级为 **AI 实景生成与极简宋体数据动效双引擎混剪管线**，并实现“即播母版 `MP4` + 剪映 `5.9` 三轨工程草稿”双形态交付。

---

## 1. 六阶段工业化混剪规范

```mermaid
flowchart LR
  K["1. 统一定妆首帧盲审<br/>1280x736 · 零AI乱码文字"] --> H["2. Colab G4/A100<br/>ComfyUI MiniMax H3<br/>1次部署批跑全镜+auto-stop"]
  H --> B["3. 爆点帧测量与母轨拼合<br/>minterpolate + tpad<br/>严锁 3178 帧与 Drop 2"]
  B --> P["4. 透明 RGBA Canvas 叠加<br/>--transparent --base-video<br/>先过 13 帧复合盲审"]
  P --> M["5. 两遍线性混音封装<br/>I=-15.5 LUFS · TP<=-1.1 dBFS<br/>成片 1080p30 MP4"]
  M --> J["6. build_jianying_draft.py<br/>拆分分幕 + 独立BGM/SFX分轨<br/>生成剪映可编辑工程"]
```

---

## 2. 关键工程避坑与黄金参数

### A. 定妆首帧生成与尺寸铁律（`MiniMax H3`）
1. **统一暗黑美学锚点**：所有首帧统一遵循 `#050403` 黑曜石暗影 + `#E8B85A` 鎏金轮缘光 + `#DF563E` 朱砂火光，且下缘 `25%` 保持暗部留白以承托思源宋体字幕；
2. **禁止让生图/生视频模型绘制可读汉字**：要求全画面无文字、无篆印字、无水印；权威汉字与引文统一由 `Canvas` 思源宋体叠加层精确渲染；
3. **32 整数倍分辨率**：送入 `MiniMaxH3ImageToVideo` 前用 `Lanczos` 裁切至 `1280×736`（`24 fps`、`duration=5.0s` 对应合法帧公式 `base + (5 - (base % 17)) % 17`）。

### B. 算力队列与单一会话隔离
- 若使用 Colab，优先轮询 `G4`（`NVIDIA RTX PRO 6000 Blackwell` · `94.97 GB VRAM`，8-step Turbo 单条 5s 视频约 `70–80s`）或 `A100`；
- 权重（约 `42 GB`）仅在单次开机时下载部署一次，先单镜跑通 Shot #1 抽帧验证再连续批跑其余镜头，最后执行隔离会话停机并核验 `Active assignments: 0`。

### C. 高潮爆破帧毫秒级锁拍（`tpad` 防少帧）
- 实测生成的爆破类镜头（如第 5 镜“巨碑碎裂”）引爆瞬间未必正好在正中；必须对成片镜头以 `0.5s` 步长抽帧定位精确爆点秒数（例如 `t=3.30s`），将该前半段与后半段按 `setpts` 分段变速，精确把爆点钉死在音乐 `Drop 2`（如 `80.00s`）；
- `ffmpeg` 使用 `setpts` + `minterpolate=fps=30:mi_mode=blend` 慢放时，尾部常因末帧 PTS 提前结束而丢失若干帧导致总时长短于 BGM。**务必加 `tpad=stop_mode=clone:stop_duration=0.60` 后再接 `-frames:v <target>`**，确保每一幕分片与母轨总帧数精确合龙（如 `3,178 frames = 105.9333s`）。

### D. 透明 RGBA 叠加 × 本地 Chrome `@font-face` 渲染
- 实景镜头片段：`html, body { background: transparent; }`，Canvas 仅绘上下暗色渐隐护罩（`botG` 保字幕对比度）、微尘粒子、顶部章节进度条、高潮冲击波与宋体字幕；
- 逻辑解析片段（如片名卡、公信力仪表盘、分布式拓扑、尾声对比）：以 `0.40s` 平滑淡入切换至不透明 `#050403` 背景绘制信息图；
- 建议将字体 `.ttf` 放入工作目录 `./fonts/` 并通过 `@font-face` 挂载给本地静态 HTTP 服务，彻底避免无头 Chromium 字体回退失败；
- 渲染命令示例（复用已升级的 [render_stage_playwright.mjs](../scripts/render_stage_playwright.mjs)）：
```bash
# 先跑含实景背景合成的预览静帧盲审
node scripts/render_stage_playwright.mjs \
  --workdir /path/to/project --stage stage.html --timeline timeline.json \
  --transparent --base-video work/h3_base_track.mp4 \
  --mode preview --picks "shot1:4.5,title:14.5,boom:80.3,climax:81.8"

# 盲审全部通过后，8 核渲染 RGBA PNG 并与母轨/混音总轨一步压制
node scripts/render_stage_playwright.mjs \
  --workdir /path/to/project --stage stage.html --timeline timeline.json \
  --audio audio_master.m4a --base-video work/h3_base_track.mp4 \
  --out final_hybrid.mp4 --transparent --mode full --workers 8
```

### E. 无剪辑软件二次调参：分轨输出 + 剪映 5.9 工程自动建库
- 在音频阶段除 `audio_master.m4a` 外，调用 [sfx_foley_bank.py](../scripts/sfx_foley_bank.py) 中的 `export_stems_and_master(...)` 导出两路 `48 kHz` 无损 PCM16 分轨：`stems/stem_bgm_ducked.wav` 与 `stems/stem_sfx_foley.wav`；
- 将成片按幕次拆为独立静音片段后，构建计划 JSON 并运行 [build_jianying_draft.py](../scripts/build_jianying_draft.py)：
```powershell
python scripts/build_jianying_draft.py --plan work/plan_draft.json --draft-root "PATH_TO_JIANYING_DRAFTS"
```
- **避坑**：多段连续视频拼接时，每段视频按整数帧切分后，下一段在 JSON 里的 `start` 必须累加前一段的**实际 `ffprobe` 时长（`cursor_s += real_dur`）**，否则易因 1 帧取整误差触发 `pyJianYingDraft.exceptions.SegmentOverlap`。
