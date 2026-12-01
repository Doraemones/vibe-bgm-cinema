# vibe-bgm-cinema (`v2.0`)

> **无旁白 Vibe 知识电影全自动制片 Agent Skill** — `1.5×` 思源宋体极简视觉推进 × `1.000×` 原曲同相无损缩剪 × **28 组**程序化物理与历史动词音效 × **Hybrid `MiniMax H3` 实景生成与透明 Canvas 叠加** × **剪映 5.9 多轨工程一键建库**。  
> **Voiceover-Free Knowledge Cinema Agent Skill (`v2.0`)** — Combines fast `1.5×` Noto Serif visual pacing synced to `1.000×` phase-locked BGM, dual-band sidechain Foley SFX (`TP <= -1.1 dBFS`), optional MiniMax H3 generative cinema hero shots via Colab `G4/A100` with transparent RGBA Canvas compositing, and automatic Jianying/CapCut multi-track draft assembly.

![方寸生死 · Cover Showcase](./assets/cover_16x9.jpg)

| 第 1 期（纯矢量）· 48s 量子冻结 | 第 1 期（纯矢量）· 80.0s 奇点爆炸 | 第 2 期（H3 混剪）· 81.8s 巨碑崩碎 | 第 2 期（H3 混剪）· 89.5s 孤灯青史 |
| :---: | :---: | :---: | :---: |
| ![Quantum Freeze](./assets/showcase_freeze.jpg) | ![Singularity Explosion](./assets/showcase_boom.jpg) | ![Stele Shatter](./assets/ep2_stele_shatter.jpg) | ![Historian Lantern](./assets/ep2_historian_lantern.jpg) |

---

## 核心亮点｜Why `vibe-bgm-cinema v2.0`

大多数 AI 科普短片存在两个顽疾：**TTS 旁白发飘破坏音乐沉浸感**、以及 **硬套高响度商业 BGM 时音效完全被鼓点和 Synth 淹没**。`v2.0` 在保留纯矢量流基础上，完整打通**AI 实景生成 + 透明动效合成 + 剪映后期可调多轨**：

1. **视觉 `1.5×` 提速 × 原曲 `1.000×` 同相无损缩剪（零 `atempo` 变调）**
   - [inspect_bgm_grid.py](./scripts/inspect_bgm_grid.py) 自动扫描每小节全频与 `<150 Hz` 超低音能量，标记 `DROP / BREAKDOWN / VACUUM / TAIL` 并用皮尔逊波形相关性锁定零相位拼点。
2. **28 组“物理与历史动词”合成器 + 抗爆音 2-Pass 线性母带**
   - [sfx_foley_bank.py](./scripts/sfx_foley_bank.py) 按主调音阶（`root_semi`）纯数学合成 28 种音效（新增竹简叩击、狼毫落纸、青铜长戟、铜鼎焚简、玉玺龟裂、编钟长鸣等历史主题音色）。
   - **音频工程闭环**：`-9.5 dB` BGM 铺底 + `+1.5 dB` 饱和 Foley 总线独立限幅 + `-6.5 dB / -3.0 dB` 双频侧链避让 + 因果零填充立体声延迟 + `16.5 kHz` 低通 + 两遍线性 `loudnorm`（实测 `TruePeak <= -1.1 dBFS`），自动导出 `audio_master.m4a` 及独立无损分轨 `stem_bgm_ducked.wav` / `stem_sfx_foley.wav`。
3. **Hybrid 双引擎：`MiniMax H3` 实景 × 透明 RGBA 思源宋体叠加**
   - 通过先生成并盲审统一暗金首帧，再在 Colab `G4/A100` 上由 `MiniMax H3` 生成实景镜头并锁定高潮爆破帧（`minterpolate` + `tpad` 严锁帧数），用 [render_stage_playwright.mjs](./scripts/render_stage_playwright.mjs) 的 `--transparent --base-video` 模式把思源宋体字幕与矢量分析图透明叠加在实景之上。
4. **即播成片 + 剪映 5.9 多轨草稿双交付**
   - [build_jianying_draft.py](./scripts/build_jianying_draft.py) 将拆幕后的视频片段与双路无损分轨一键写入剪映多轨草稿（自动按实际片段时长推进时间游标防重叠），方便随时微调每一幕音量或配乐。

---

## 全流程管线｜Pipeline Overview

```mermaid
flowchart LR
  A["1. inspect_bgm_grid.py<br/>小节能量与同相拼点"] --> B["2. sfx_foley_bank.py<br/>28组动词SFX + 双路无损分轨<br/>I=-15.5 LUFS · TP<=-1.1 dBFS"]
  B --> C["3. 双视觉管线选择<br/>纯矢量 Canvas 或<br/>G4/A100 MiniMax H3 实景"]
  C --> D["4. render_stage_playwright.mjs<br/>--transparent --base-video<br/>先过复合静帧盲审再全量"]
  D --> E["5. FFmpeg 1080p30 母版<br/>与 ebur128 + 抽帧终检"]
  E --> F["6. build_jianying_draft.py<br/>多轨剪映草稿 + 双封面"]
```

---

## 目录结构｜Repository Layout

```text
vibe-bgm-cinema/
├── SKILL.md                                        # Agent Skill 主指令与六步标准流程 (v2.0)
├── LICENSE                                         # MIT License
├── assets/                                         # Showcase 图集（第1期纯矢量 + 第2期 H3 混剪）
├── examples/
│   ├── spatial_ring_stage.html                     # 第1期完整示范：《方寸生死》矢量渲染引擎
│   └── spatial_ring_timeline.json                  # 示范时间轴（105.933s · 23 条思源宋体字卡）
├── references/
│   ├── audio-mixing-and-splice-spec.md             # 黄金响度标准、同相剪辑、28组音效词典与防爆音规范
│   ├── visual-grammar-and-stage-template.md        # 极简宋体视觉铁律与 HTML5 模板骨架
│   └── hybrid-minimax-h3-and-jianying.md           # v2.0 实景混剪、透明叠层与剪映多轨交付指南
└── scripts/
    ├── inspect_bgm_grid.py                         # BPM / Drop 扫描 & 同相无损缩剪定位器
    ├── sfx_foley_bank.py                           # 28组物理/历史动词合成器 + 2-Pass母带 + 分轨导出
    ├── render_stage_playwright.mjs                 # 并发光栅化、--transparent 透明叠层 & --base-video 合片
    ├── build_jianying_draft.py                     # 剪映多轨草稿建库与 JSON 校验 CLI
    └── colab_render_runner.py                      # Colab GPU 阶梯申请、断点续跑与算力清零器
```

---

## 快速安装｜Quick Install

### 1. 作为 Agent Skill 安装（Antigravity / Claude Code / Cursor / Codex）

```bash
# 安装到当前工作区 Skills 目录（推荐）
git clone https://github.com/Doraemones/vibe-bgm-cinema.git .agents/skills/vibe-bgm-cinema

# 或安装为全局用户 Skill（Antigravity / Claude Code 通用）
git clone https://github.com/Doraemones/vibe-bgm-cinema.git ~/.agents/skills/vibe-bgm-cinema
```

### 2. 环境依赖｜Requirements

- **Python `>= 3.10`**：`pip install numpy scipy`（如需建剪映草稿另装 `pyJianYingDraft`）
- **Node.js `>= 18` & Playwright**：`npm install playwright && npx playwright install chromium`（或本机安装 `playwright-core` 并配合 `--executable-path` 调用系统 Chrome）
- **FFmpeg**（`ffmpeg` / `ffprobe` 在系统 `PATH` 或 Windows WinGet 默认路径自动识别）
- **（可选）Google Colab GPU**：需配置 `google-colab-cli`

---

## CLI 快速体验｜CLI Quickstart

```bash
# 1. 扫描配乐 Drop 与 106 秒 1.000x 同相缩剪方案
python scripts/inspect_bgm_grid.py "/path/to/your_track.flac" --target-duration 106.0

# 2. 对 28 组物理/历史动词及防爆音 2-pass 混音器运行自检
python scripts/sfx_foley_bank.py --self-test

# 3. 预览内置示例《方寸生死》静帧
node scripts/render_stage_playwright.mjs \
  --workdir examples \
  --stage spatial_ring_stage.html \
  --timeline spatial_ring_timeline.json \
  --mode preview \
  --picks "title:13.8,freeze:48.3,implode:79.6,boom:80.3"
```

更多细节请参阅：
- Agent 完整操作手册：[SKILL.md](./SKILL.md)
- 实景混剪与剪映联动指南：[hybrid-minimax-h3-and-jianying.md](./references/hybrid-minimax-h3-and-jianying.md)
- 混音与 28 组音效全表：[audio-mixing-and-splice-spec.md](./references/audio-mixing-and-splice-spec.md)
- 视觉排版规范与模板：[visual-grammar-and-stage-template.md](./references/visual-grammar-and-stage-template.md)

---

## 致谢与版权声明｜Acknowledgments & Notice

- 本项目完全原创代码（合成器、混音引擎、光学合成模板、透明叠层渲染、Colab 与剪映脚本）基于 **MIT License** 开源（见 [LICENSE](./LICENSE)）。
- 仓库内**不包含**任何第三方商用受版权保护的音频或成片视频文件；使用者运行管线时请自行提供合法授权的本地 BGM 音轨。
