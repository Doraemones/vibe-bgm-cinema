---
name: vibe-bgm-cinema
description: >-
  Voiceover-free minimalist Songti knowledge cinema pipeline (v2.0) supporting both
  pure Canvas vector motion and Hybrid AI video compositing (MiniMax H3 on Colab G4/A100
  + transparent RGBA Songti/diagram overlays). Features 1.5x visual pacing, 1.000x
  phase-locked BGM splicing, 28 Physical Verb SFX (-9.5 dB BGM bed + +1.5 dB Foley bus
  + dual-band sidechain + 2-pass linear loudnorm TP <= -1.1 dBFS), and dual delivery
  of finished 1080p30 MP4 plus editable Jianying/CapCut multi-track drafts.
license: MIT
---

# Vibe BGM Cinema v2.0｜无旁白高质物理音画 & AI 实景混剪工作流

把知识/脑洞/历史思辨选题做成 **1.5× 视觉紧凑推进 × 1.000× 原曲无损卡点 × 28 组高清晰物理动词音效 × 思源宋体极简电影美学** 的高清 `1080p30` 成片。支持两条制片路径：
- **A · 纯程序化几何电影流**：全程 HTML5 Canvas 2D 双半径光学辉光 + Colab 8-Worker 并行渲染；
- **B · Hybrid 实景混剪流（v2.0 新增）**：先生成暗金水墨定妆首帧并盲审，再用 Colab `G4/A100` + `ComfyUI MiniMax H3` 批量产出实景人物/特效镜头，本地 8 核 Chrome 渲染透明 RGBA 思源宋体字幕与逻辑动效叠层，通过 `FFmpeg` 合片的同时自动切分导出**剪映 5.9 多轨可编辑工程**。

> **核心声学保障**：采用 `bgm_db = -9.5 dB` 退让铺底、`foley_db = +1.5 dB` 模拟瞬态饱和、Foley 总线独立限幅（防单点爆破压垮全片 BGM）、`-6.5 dB / -3.0 dB` 双频段侧链避让、`16.5 kHz` 超高频净空与 **2-pass 线性 `loudnorm`（实测 AAC 真峰值 `TP <= -1.1 dBFS`）**，并用 `FOLEY_AUDIBILITY_QA` 量化放行。

---

## 六步工业化执行清单

### 第 1 步：BGM 节拍结构审计与 `1.000×` 同相拼点定位
**【铁律】**：严禁使用 `atempo` 加速音乐本身来凑 `1.5×` 短视频时长！先运行结构分析脚本定位原曲 Drop、Breakdown 与同相无损拼点：
```powershell
python .agents/skills/vibe-bgm-cinema/scripts/inspect_bgm_grid.py "path/to/bgm.flac" --target-duration 106.0
```
- 记录输出中的 `BPM`、`DROP / BREAKDOWN / VACUUM` 小节秒数与拼点参数（要求 `corr > 0.45`）。

---

### 第 2 步：撰写 `1.5×` 极简文案、历史/物理动词音效与无损分轨（Audio-First 定轨）
先查阅 [音频配比与物理动词规范](./references/audio-mixing-and-splice-spec.md)，用项目脚本调用 [sfx_foley_bank.py](./scripts/sfx_foley_bank.py)：
- `decode_bgm()` → `splice_bgm_phase_locked(...)` 验证 `SPLICE_QA` 无阶跃爆音；
- 选用内置 **28 组物理与历史动词**（含竹简叩击 `bamboo_clatter`、狼毫落纸 `brush_ink_stroke`、青铜长戟 `bronze_halberd_clash`、铜鼎焚简 `brazier_fire_crackle`、玉玺化尘 `jade_seal_crumble`、编钟长鸣 `bronze_bell_toll` 及奇点爆炸等）填充 `FOLEY_EVENTS`；
- 调 `mix_bgm_and_foley(...)` 确认 **`FOLEY_AUDIBILITY_QA PASS`**（`median_margin >= +3.5 dB`）；
- **v2.0 推荐导出三件套**：调 `export_stems_and_master(mixed, bgm_ducked, foley_scaled, out_m4a, stems_dir)` 同步产出 `audio_master.m4a`、`stems/stem_bgm_ducked.wav`、`stems/stem_sfx_foley.wav`，并用 `ffmpeg -af ebur128=peak=true` 核验 `TruePeak <= -1.1 dBFS`；最后调 `export_timeline_and_srt(...)` 生成 `timeline.json`（保留 `20–29%` 无字幕视觉呼吸窗）与 `.srt`。

---

### 第 3 步：制作视觉画面引擎（纯矢量 Canvas 或 Hybrid MiniMax H3 实景）
- 若采用 **Hybrid 实景流（推荐人物/历史特效主题）**，详见 [Hybrid MiniMax H3 与剪映多轨规范](./references/hybrid-minimax-h3-and-jianying.md)：
  1. 用生图模型按统一暗金水墨美学（`#050403 / #E8B85A / #DF563E`、下留暗底、**画面严禁生成汉字**）产出首帧图，**逐张 `read_file` 盲审通过**后缩放至 `1280×736`（32 倍数）；
  2. 申请独立 Colab `G4 / A100` 实例部署 MiniMax H3，先单镜跑通 Shot #1 验证后连续批量产出剩余镜头并**立即 `stop` 核验 `Active assignments: 0`**；
  3. 逐镜 `ffprobe` + 抽帧盲审确定高潮爆点帧秒数，使用 `setpts` + `minterpolate=fps=30:mi_mode=blend` + `tpad=stop_mode=clone` 精确拼出与音频严丝合缝的 `30fps` 实景母轨 `h3_base_track.mp4`。
- 按 [视觉语法与模板规范](./references/visual-grammar-and-stage-template.md) 编写 `stage.html`：
  - 将本地 `Noto Serif SC` `.ttf` 字体挂载至 `./fonts/` via `@font-face` 确保渲染字重稳定；
  - 实景片段设为**透明背景**（仅绘上下可读性暗衬、粒子辉光、高潮冲击波与宋体字幕），解析片段平滑切回不透明 `#050403` 绘制图表；
  - 检查语法：`node --check .agents/skills/vibe-bgm-cinema/scripts/render_stage_playwright.mjs`。

---

### 第 4 步：关键帧复合盲审（先看合成图，再跑全量）
**【铁律】**：严禁跳过盲审直接渲染几千帧！先运行预览命令导出关键节点（Hybrid 模式可传 `--transparent --base-video work/h3_base_track.mp4` 自动生成叠层合成图）：
```bash
node .agents/skills/vibe-bgm-cinema/scripts/render_stage_playwright.mjs \
  --workdir "/path/to/project_dir" --stage stage.html --timeline timeline.json \
  --transparent --base-video work/h3_base_track.mp4 \
  --mode preview --picks "shot1:4.5,title:14.5,net:52.0,boom:80.3,stele:81.8,end:101.0"
```
- 对 `_preview_stills/*.png` 用 `read_file` **逐张目视审查至少 6 张关键帧**，检查宋体加载、字框边界、人物脸部避让与高潮卡点对位，发现瑕疵立即修稿重检。

---

### 第 5 步：全量合片（本地 8 核混合合成 / Colab 云端全量渲染）
- **Hybrid 透明叠层 + 实景母轨本地 8 核合片**（支持 `--executable-path` 指定本机 Chrome 与 `--playwright-path` 指定本地 `playwright-core`）：
  ```bash
  node .agents/skills/vibe-bgm-cinema/scripts/render_stage_playwright.mjs \
    --workdir "/path/to/project_dir" --stage stage.html --timeline timeline.json \
    --audio audio_master.m4a --base-video work/h3_base_track.mp4 \
    --out final_master.mp4 --transparent --mode full --workers 8
  ```
- 若为 **纯程序化 Canvas 云端全量渲染**，照常使用 [colab_render_runner.py](./scripts/colab_render_runner.py)（完成后核验 `Active assignments: 0`）。

---

### 第 6 步：终检、封面与剪映 5.9 多轨工程自动建库
1. **成片音画终检**：`ffprobe` 核验 `1920×1080 / 30fps / duration`，`ffmpeg -af ebur128=peak=true` 核验 `I ∈ [-14.0, -16.5] LUFS` 且 **`TruePeak <= -1.1 dBFS`**，并抽取至少 6 帧成片图以 `read_file` 复核；
2. **构建剪映 5.9 三轨可编辑草稿**：将成片按分幕切为静音片段（`cursor_s += real_dur` 防重叠），与 `stem_bgm_ducked.wav`、`stem_sfx_foley.wav` 一起写入计划 JSON，执行：
   ```powershell
   python .agents/skills/vibe-bgm-cinema/scripts/build_jianying_draft.py --plan work/plan_draft.json --draft-root "PATH_TO_JIANYING_DRAFTS"
   ```
3. **导出封面并清理临时缓存**：用 `--mode covers` 生成 `cover_16x9.jpg` 与居中 `cover_3x4.jpg`，删除 `_preview_stills`、`_frames_overlay`、`_verify_frames` 等大体积临时目录。
