---
name: vibe-bgm-cinema
description: >-
  Voiceover-free minimalist Songti knowledge cinema pipeline with 1.5x visual pacing,
  1.000x phase-locked BGM splicing, high-clarity Physical Verb SFX (-9.5 dB BGM bed +
  +1.5 dB Foley bus + dual-band sidechain ducking + climax vacuum pull), dual-radius
  optical bloom Canvas rendering, and resilient Colab GPU batch production.
  Use when producing beat-synced BGM science/lore explainers without TTS narration.
license: MIT
---

# Vibe BGM Cinema｜无旁白高质物理音画卡点工作流

把知识/脑洞选题做成 **1.5× 视觉紧凑推进 × 1.000× 原曲无损卡点 × 高清晰物理动词音效 × 思源宋体极简电影美学** 的高清 `1080p30` 成片，并支持本地调试、Colab 云端并行渲染与自动释放算力。

> **核心升级（解决商用 BGM 喧宾夺主痛点）**：面对 `-5 dBFS` 砖墙压缩商业原曲，默认采用 **`bgm_db = -9.5 dB`** 退让铺底、**`foley_db = +1.5 dB`** 饱和提亮、**`-6.5 dB` 全频 + `-3.0 dB` 中频双向侧链避让**，并在爆破前设置 **`-20 dB` 真空抽吸窗**，由 `FOLEY_AUDIBILITY_QA` 量化放行。

---

## 六步工业化执行清单

### 第 1 步：BGM 节拍结构审计与 `1.000×` 同相拼点定位
**【铁律】**：严禁使用 `atempo` 加速音乐本身来凑 `1.5×` 短视频时长！先运行结构分析脚本定位原曲 Drop、Breakdown 与同相无损拼点（跳过中段重复副歌、保留真实结尾混响）：
```powershell
python .agents/skills/vibe-bgm-cinema/scripts/inspect_bgm_grid.py "path/to/bgm.flac" --target-duration 106.0
```
- 记录输出中的 `BPM`、`DROP / BREAKDOWN / VACUUM` 小节秒数，以及推荐拼点参数（`shift_sec`、`xf_start`、`sample_offset`，要求 `corr > 0.45`）。

---

### 第 2 步：撰写 `1.5×` 极简文案与物理动词 SFX 脚本（音频定轨）
先查阅 [音频配比与物理动词规范](./references/audio-mixing-and-splice-spec.md)，用项目脚本调用 [sfx_foley_bank.py](./scripts/sfx_foley_bank.py) 导出三件套：
- `decode_bgm()` → `splice_bgm_phase_locked(...)` 验证 `SPLICE_QA` 无咔哒阶跃；
- 对照分镜物理动词列表（悬停锁定、斥力弹开、拔刀斩切、潮汐撕裂、减速停钟、心电冻结、晶格压缩、裂纹爬升、向心内爆、四层奇点爆炸等）填充 `FOLEY_EVENTS` 并调 `render_foley_track(...)`；
- 调用 `mix_bgm_and_foley(bgm, foley_dry, bgm_db=-9.5, foley_db=1.5, duck_db=-6.5, mid_carve_db=-3.0, vacuum_windows=[...])`；
- **强制门禁**：必须调用 `audit_foley_audibility(foley_scaled, bgm_ducked, events)` 确认打印 **`FOLEY_AUDIBILITY_QA PASS`**（`median_margin >= +3.5 dB`），再用 `export_m4a(...)` 和 `export_timeline_and_srt(...)` 生成 `audio_master.m4a`、`timeline.json`（保留 `20–28%` 无字幕呼吸窗）与 `.srt`。

---

### 第 3 步：构建 HTML5 Cinema Engine (`stage.html`) 并通过 JS 语法检查
依照 [视觉语法与模板规范](./references/visual-grammar-and-stage-template.md) 编写 `stage.html`：
- 严格遵循 `Noto Serif CJK SC` + `Cormorant Garamond`、双层光学辉光（`blur(3px)` + `blur(11px)`）、`0.04` 颗粒、以及 **字幕压在光晕/颗粒之上绘制**；
- 物理爆发帧（如 `79.05s` 向心流光压缩与 `80.00s` 三环爆炸冲击波）必须与 `audio_master.m4a` 中的音频事件毫秒级对齐；
- 本地语法检验：
  ```powershell
  node --check .agents/skills/vibe-bgm-cinema/scripts/render_stage_playwright.mjs
  ```

---

### 第 4 步：Colab 云端预览帧盲审（先看图，再全量）
**【铁律】**：严禁跳过静帧预览直接跑几千帧全量渲染！通过 [colab_render_runner.py](./scripts/colab_render_runner.py) 申请 GPU 并导出 8 个核心时间点预览图：
```bash
$HOME/.local/share/uv/tools/google-colab-cli/bin/python -u .agents/skills/vibe-bgm-cinema/scripts/colab_render_runner.py preview \
  --workdir "/path/to/project_dir" --session vibe_proj \
  --stage stage.html --timeline timeline.json --audio audio_master.m4a --out final.mp4 \
  --picks "rain:1.8,recoil:8.6,title:13.8,shear:29.8,freeze:48.3,implode:79.6,boom:80.3,end:99.0"
```
- 下载回 `_preview_stills/*.png` 后，用 `read_file` **逐张目视审查至少 6 张关键帧**：确认思源宋体完整加载、无重叠裁切、爆破与静滞高潮态构图精准。如有偏差先改 `stage.html` 重跑预览，**不带病进全量**。

---

### 第 5 步：Colab 后台全量渲染封装与 GPU 强制释放
预览盲审全部 PASS 后，发起后台 8-Worker 并行渲染（脚本已内置 `safe_restart_kernel`、`pgrep` 防重与 `finally` 自动销毁实例）：
```bash
$HOME/.local/share/uv/tools/google-colab-cli/bin/python -u .agents/skills/vibe-bgm-cinema/scripts/colab_render_runner.py full \
  --workdir "/path/to/project_dir" --session vibe_proj \
  --stage stage.html --timeline timeline.json --audio audio_master.m4a --out final.mp4 --workers 8 --teardown
```
- **释放硬核验**：日志末尾必须实见 **`Active assignments: 0`** 与 **`Usage rate: 0.00/hr`**（若中途人工中止，务必补跑 `colab_render_runner.py stop-all` 防止算力空转）。

---

### 第 6 步：本地终检抽帧与发布封面生成
1. 对下载到本地的 `final.mp4` 运行 `ffprobe.exe` 核对分辨率、帧率、总帧数与时长，并用 `ffmpeg.exe` 抽取 6 个代表时间戳画面以 `read_file` 复核无编码花屏；
2. 如有独立封面需求，本地运行：
   ```powershell
   node .agents/skills/vibe-bgm-cinema/scripts/render_stage_playwright.mjs --workdir "project_dir" --stage stage.html --timeline timeline.json --mode covers
   ```
   产出 `cover_16x9.jpg` 与居中裁切的 `cover_3x4.jpg`；
3. 清理临时 `_preview_stills`、`_verify_frames`、`_tmp_*` 目录并随 `.srt` 及章节时间戳交付文案包一并归档。
