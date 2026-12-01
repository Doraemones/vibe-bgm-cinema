# 极简思源宋体视觉语法与 HTML5 Cinema Engine 模板

> 融合《菠萝猫罐头》克制留白美学、`1.5×` 紧凑节奏与 `vk.js` 双半径光学辉光，实现零 AI 塑料感、零多框仪表盘涂抹的高级科学短片渲染。

---

## 1. 六条视觉铁律

1. **全片字体统一克制**：中文一律 **Noto Serif CJK SC / 思源宋体**；公式与拉丁副标用 **Cormorant Garamond / Georgia**；拒绝无衬线圆体、塑料描边或综艺花字。
2. **字幕节奏与留白配比（`1.5×` 紧凑流）**：
   - 单条字幕停留 **`2.6s – 4.8s`**，总片须故意保留 **`20% – 28%` 无字幕纯视觉呼吸窗口**（如片名卡、奇点坍缩爆破瞬间、片尾文献卡）。
   - 开头 Hook（前 2–3 条）采用 **`topleft` 左上角双行错峰渐显**：`delay2 = 0.65s` 延迟出第二行，淡入 `0.28s` / 淡出 `0.24s` 带 `blur(6px → 0)` 焦距推近。
   - 正文全部居底中轴 **`y = 918`（画幅 85% 高度）**，单行不超过 32 字（超过 28 字自动从 `44px` 缩为 `40px`），每句最多 **1 个语义高亮词**（金色 `gold`、金下划线 `gold_underline`、警示绯红 `crimson` 或绝对零度冰蓝 `ice`）。
3. **文字永远压在光晕与颗粒之上**：在合成流水线 `seekTo(t)` 中，字幕函数 `drawSubtitles(out, t)` **必须在** 双半径 `lighter` 光学辉光与 `0.04` 胶片颗粒叠加之后绘制在主画布 `out` 上，否则发光会糊掉汉字笔画。
4. **物理主体连续标尺（Protagonist Gauge）**：选定一枚贯穿全片的核心拓扑装置（例如带有 `64` 枚可点亮刻度的青铜储物戒），从序幕、标题、满溢过载、爆破碎裂到片尾回环持续以不同景别和状态回归，替代杂乱的 PPT 图示。
5. **去 HUD 化极简角标**：只保留左上角章节微标题（如 `叁 · 满溢` + 极细底线）与右上角学术文献来源（如 `Bekenstein · 1981 · S_max = 2πkRE / (ħc)`），禁用圆角卡片框、霓虹渐变进度条与悬浮标签云。
6. **双比例独立封面规范**：通过 `opts.poster16x9`（横向主封面）与 `opts.portrait3x4`（小红书居中 `810×1080` 竖版首图）在同一套矢量引擎内渲染，保证海报级文字压暗衬底与统一质感。

---

## 2. `stage.html` 最小可复用骨架模板

新建选题时，复制并改造下方骨架，确保向 [render_stage_playwright.mjs](../scripts/render_stage_playwright.mjs) 暴露 `window.__STAGE_READY` 与 `window.seekTo(t, opts)`：

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>选题名称 · Vibe Cinema</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body { width: 1920px; height: 1080px; overflow: hidden; background: #050403; }
    canvas#stage { display: block; width: 1920px; height: 1080px; }
  </style>
</head>
<body>
<canvas id="stage" width="1920" height="1080"></canvas>
<script>
(() => {
  "use strict";
  const W = 1920, H = 1080;
  const stage = document.getElementById("stage");
  const out = stage.getContext("2d");
  const mk = (w = W, h = H) => Object.assign(document.createElement("canvas"), { width: w, height: h });
  const L = mk(W, H), lx = L.getContext("2d");          // 发光几何层
  const S = mk(W / 4, H / 4), sx = S.getContext("2d"); // 双半径 Bloom 缓冲

  const SERIF = '"Noto Serif CJK SC", "Noto Serif SC", "Source Han Serif SC", serif';
  const LATIN = '"Cormorant Garamond", "Noto Serif CJK SC", Georgia, serif';
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const smooth = (x) => x * x * (3 - 2 * x);
  const ss = (t, a, b) => smooth(clamp((t - a) / Math.max(1e-5, b - a)));
  const fade = (t, a, b, fin = 0.28, fout = 0.24) => Math.min(ss(t, a, a + fin), 1 - ss(t, b - fout, b));

  let TIMELINE = null;

  function beatPulse(t, beatPhase = 0.25, bpm = 120) {
    const ph = (((t - beatPhase) * (bpm / 60)) % 1 + 1) % 1;
    return Math.pow(Math.max(0, Math.cos(ph * Math.PI * 2)), 6);
  }

  function drawSceneContent(t, opts) {
    lx.setTransform(1, 0, 0, 1, 0, 0);
    lx.clearRect(0, 0, W, H);
    // 1. 按 t 分幕绘制物理可视化几何至 lx（序幕 -> 片名卡 -> 分幕对比 -> 物理爆破/冻结 -> 尾声引文）
  }

  function drawSubtitles(ctx, t) {
    for (const sub of TIMELINE.subtitles) {
      if (t < sub.start || t > sub.end) continue;
      // 复刻 blur-to-sharp 与语义单高亮渲染
    }
  }

  window.seekTo = function (t, opts = {}) {
    if (!TIMELINE) return;
    t = clamp(t, 0, TIMELINE.duration);
    // A. 背景径向光池 + 微尘
    // B. drawSceneContent(t, opts) -> out.drawImage(L, 0, 0)
    // C. 双半径 Bloom: sx.filter = "blur(3px)" (0.36 lighter) + "blur(11px)" (0.28 lighter)
    // D. 暗角 vignette + 0.04 overlay 胶片颗粒
    // E. if (!opts.hideSub && !opts.portrait3x4 && !opts.poster16x9) drawSubtitles(out, t);
  };

  async function init() {
    const resp = await fetch("./timeline.json");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    TIMELINE = await resp.json();
    try {
      await document.fonts.ready;
      await document.fonts.load(`700 48px ${SERIF}`, "空间天地");
    } catch (_) {}
    window.__STAGE_READY = true;
    window.seekTo(0);
  }
  init().catch((err) => { window.__STAGE_ERROR = String(err); });
})();
</script>
</body>
</html>
```

完整高精度实现可直接参照已内置示例：[spatial_ring_stage.html](../examples/spatial_ring_stage.html)。
