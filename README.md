# vibe-bgm-cinema

> **无旁白 Vibe 知识电影全自动制片 Agent Skill** — `1.5×` 思源宋体极简视觉推进 × `1.000×` 原曲同相无损缩剪 × 22 组程序化物理动词音效与双频段侧链混音 × Colab GPU 并发光栅渲染。  
> **Voiceover-Free Knowledge Cinema Agent Skill** — Fast `1.5×` minimalist Noto Serif visual storytelling synced frame-for-frame to `1.000×` phase-locked BGM, dual-band sidechain procedural Foley SFX, dual-radius optical bloom Canvas rendering, and resilient Colab GPU batch production.

![方寸生死 · Cover Showcase](./assets/cover_16x9.jpg)

| 48s Breakdown · 量子瞬间冻结 | 79.6s 引力向心内爆真空抽吸 | 80.0s Drop 2 · 四层奇点爆炸冲击波 |
| :---: | :---: | :---: |
| ![Quantum Freeze](./assets/showcase_freeze.jpg) | ![Singularity Implosion](./assets/showcase_implode.jpg) | ![Singularity Explosion](./assets/showcase_boom.jpg) |

---

## 核心亮点｜Why `vibe-bgm-cinema`

大多数 AI 科普短片存在两个顽疾：**TTS 旁白发飘破坏音乐沉浸感**、以及 **硬套高响度商业 BGM 时音效完全被鼓点和 Synth 淹没**。`vibe-bgm-cinema` 通过四项全代码声画工程给出工业化解法：

1. **视觉 `1.5×` 提速 × 原曲 `1.000×` 同相无损缩剪（零 `atempo` 变调变形）**
   - [inspect_bgm_grid.py](./scripts/inspect_bgm_grid.py) 自动按小节计算全频与 `<150 Hz` 超低音能量包络，标记 `DROP / BREAKDOWN / VACUUM / TAIL`。
   - 需要 `1.5×` 短平快叙事节奏时，不强行用 `atempo` 加速音乐，而是通过皮尔逊波形相关性 + 亚毫秒级采样偏移扫描，在音乐相同小节相位平滑跨越重复段落，完好保留 `Drop 1`、`Breakdown`、`Drop 2` 与原曲真实混响尾音。
2. **22 组程序化“物理动词”合成器 + 抗掩蔽双频段侧链混音**
   - [sfx_foley_bank.py](./scripts/sfx_foley_bank.py) 无需外部音效包，纯数学按主调半音阶（`root_semi`）合成万剑悬停、屏障斥力、刀锋斩切、潮汐撕碎、减速停钟、心电冻结、晶格压缩、裂纹蔓延、向心内爆、四层奇点爆炸等 22 种物理动作音色。
   - **针对性解决 `-5 dBFS` 商用原曲压死音效痛点**：默认 `bgm_db = -9.5 dB` 退让铺底 + `foley_db = +1.5 dB` 温暖模拟饱和（`tanh`）增厚体量 + `6ms/260ms` **全频 `-6.5 dB` & `500–4500 Hz` 中频 `-3.0 dB` 双向侧链避让** + 爆破前 **`-20 dB` 真空抽吸**，并由 `FOLEY_AUDIBILITY_QA` 量化放行（默认要求中位有效信噪余量 `>= +3.5 dB`）。
3. **极简思源宋体 + 双半径光学辉光 Canvas 电影引擎**
   - 去除杂乱 HUD 卡片框，采用 `Noto Serif CJK SC` + `Cormorant Garamond`、双层光学辉光（`blur(3px)` + `blur(11px)`）、`0.04` 胶片颗粒、以及**字幕压在辉光与颗粒层之上渲染**防止糊字；附带完整示例 [spatial_ring_stage.html](./examples/spatial_ring_stage.html)（《方寸生死：空间戒指为何装不下活物》）。
4. **抗断连 Colab GPU 并发渲染与强制清零释放**
   - [colab_render_runner.py](./scripts/colab_render_runner.py) 采用 `A100 → L4 → T4 High-RAM → T4` 阶梯抢卡、后台独立进程（`start_new_session=True` + `pgrep` 防重）与 `safe_restart_kernel` 容错轮询，先导出 8 帧预览静帧盲审再并行跑满 30fps 全片，任务结束强制执行 `stop-all` 并校验 `Active assignments: 0`。

---

## 全流程管线｜Pipeline Overview

```mermaid
flowchart LR
  A["1. inspect_bgm_grid.py<br/>小节能量与同相拼点"] --> B["2. sfx_foley_bank.py<br/>1.0x拼接 + 物理动词SFX<br/>FOLEY_AUDIBILITY_QA"]
  B --> C["3. stage.html<br/>1.5x节奏 + 双层光学辉光<br/>保留 20-28% 留白"]
  C --> D["4. colab_render_runner preview<br/>先审 8 帧预览静帧"]
  D --> E["5. colab_render_runner full<br/>8-Worker 1080p30 + 释放GPU"]
  E --> F["6. FFprobe + 6帧抽检<br/>导出 16:9 & 3:4 封面"]
```

---

## 目录结构｜Repository Layout

```text
vibe-bgm-cinema/
├── SKILL.md                                        # Agent Skill 主指令与六步标准流程
├── LICENSE                                         # MIT License
├── assets/                                         # 程序化引擎渲染画集（cover_16x9 + 3 幕实拍）
├── examples/
│   ├── spatial_ring_stage.html                     # 完整示范：《方寸生死》1.5× 矢量渲染引擎
│   └── spatial_ring_timeline.json                  # 示范时间轴（105.933s · 23 条思源宋体字卡）
├── references/
│   ├── audio-mixing-and-splice-spec.md             # 黄金响度标准、同相剪辑法与 22 组音效词典
│   └── visual-grammar-and-stage-template.md        # 极简宋体视觉铁律与可复用 HTML5 模板骨架
└── scripts/
    ├── inspect_bgm_grid.py                         # BPM / Drop 扫描 & 同相无损缩剪定位器
    ├── sfx_foley_bank.py                           # 物理动词合成器 + 双频段侧链混音 + 听觉质检
    ├── render_stage_playwright.mjs                 # Playwright 并发光栅化 & 16:9/3:4 封面导出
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

安装后直接在对话中描述选题与 BGM 路径即可触发：
> **“用 `vibe-bgm-cinema` 按 `1.5×` 卡点流程制作 `<新选题>`，BGM 用 `<音频路径>`。”**

### 2. 环境依赖｜Requirements

- **Python `>= 3.10`**：`pip install numpy scipy`
- **Node.js `>= 18` & Playwright**：`npm install playwright && npx playwright install chromium`
- **FFmpeg**（`ffmpeg` / `ffprobe` 在系统 `PATH` 或 Windows WinGet 默认路径均可自动识别）
- **（可选）Google Colab GPU 云渲染**：需已配置 `google-colab-cli`

---

## CLI 快速体验｜CLI Quickstart

```bash
# 1. 扫描任意配乐的小节重拍 Drop 与 106 秒 1.000x 同相缩剪方案
python scripts/inspect_bgm_grid.py "/path/to/your_track.flac" --target-duration 106.0

# 2. 对内置双频段侧链混音标准运行听觉可闻性自检（对抗 -5 dBFS 砖墙合成底噪）
python scripts/sfx_foley_bank.py --self-test

# 3. 本地预渲染内置示例《方寸生死》预览静帧与双比例封面
node scripts/render_stage_playwright.mjs \
  --workdir examples \
  --stage spatial_ring_stage.html \
  --timeline spatial_ring_timeline.json \
  --mode preview \
  --picks "title:13.8,freeze:48.3,implode:79.6,boom:80.3"
```

更多细节请参阅：
- Agent 完整操作手册：[SKILL.md](./SKILL.md)
- 混音与物理动词全表：[audio-mixing-and-splice-spec.md](./references/audio-mixing-and-splice-spec.md)
- 视觉排版规范与模板：[visual-grammar-and-stage-template.md](./references/visual-grammar-and-stage-template.md)

---

## 致谢与版权声明｜Acknowledgments & Notice

- 本项目完全原创代码（合成器、混音引擎、光学合成模板、Colab 调度脚本与文档）基于 **MIT License** 开源（见 [LICENSE](./LICENSE)）。
- 仓库内**不包含**任何第三方商用受版权保护的音频或成片视频文件；使用者运行管线时请自行提供合法授权的本地 BGM 音轨。
- 极简思源宋体图文节奏与双半径辉光审美思路致敬小红书优质无旁白科普创作者及开源社区探索。
