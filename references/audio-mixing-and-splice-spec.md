# 音频配比、1.0× BGM 同相剪辑与物理动词音效规范

> 核心痛点根治：**商业成品 BGM（如流行电音/摇滚 `-5 dBFS` 砖墙母带）平均响度极高，而程序合成物理音效峰值高但有效值（RMS）薄；若直接按 `0 dB` 混音，音效会被鼓点和 Synth 完全淹没。**

---

## 1. 黄金响度平衡标准（实测通过 `FOLEY_AUDIBILITY_QA`）

所有参数已内置于 [sfx_foley_bank.py](../scripts/sfx_foley_bank.py) 的 `mix_bgm_and_foley(...)` 默认值：

| 轨道 / 处理层 | 默认参数 | 作用与物理依据 |
| --- | --- | --- |
| **商业 BGM 铺底增益 (`bgm_db`)** | **`-9.5 dB`**（`0.335×`） | 把 `-5 dBFS` 砖墙原曲压至约 `-19 ~ -21 LUFS` 支撑位，彻底让出动态空间（不再覆盖瞬态音效） |
| **物理动词 Foley 总线 (`foley_db`)** | **`+1.5 dB`**（`1.189×`） | 让清脆脉冲与中高频碎裂拥有前台主导感 |
| **模拟瞬态饱和 (`tanh`, `drive=1.35`)** | 自动启用 | 在不削波的前提下拉厚窄脉冲的 RMS 体量，耳机与手机外放均清晰可辨 |
| **高通大厅混响 (`t60=1.65s`, `wet=0.22`)** | `lo=240 Hz` | 消除低频浑浊泥浆感，同时给予金属/晶体/寒冰以空间尾韵 |
| **双频段侧链避让 (`duck_db` + `mid_carve_db`)** | **`-6.5 dB` 全频 + `-3.0 dB` 中频** | `6ms` 快启 / `260ms` 释放在每次物理动作打击瞬间压低 BGM，同时专门挖空 `500–4500 Hz` 吉他/合成器拥挤区 |
| **爆破前真空抽吸 (`vacuum_windows`)** | **`0.10×` (`-20 dB`)** | 如 `[79.05s → 80.00s]`：爆前 `0.95s` 将 BGM 抽吸至近乎真空，只在撞击瞬态释放 `0.38× → 1.00×`，制造超过 `+13 dB` 的炸裂反差 |
| **终混响度与防过冲保护 (`export_m4a` / `export_stems_and_master`)** | `soft_knee_limit` + 两遍 `linear=true` `loudnorm=I=-15.5:TP=-2.8:LRA=11` | `256k AAC / 48 kHz` 实测真峰值严格 **`<= -1.1 dBFS`**（避免损失性 MDCT +192k 重采样过冲至 `0 dBFS`）；同时另存无损 `48 kHz PCM16` 双分轨（`stem_bgm_ducked.wav` / `stem_sfx_foley.wav`） |
| **Foley 频响与因果延迟 (`_delay_shift` + `16.5 kHz lowpass`)** | `16.5 kHz` 温和低通 + 零填充因果立体声延迟 | 杜绝传统 `np.roll` 导致的尾部非零信号回卷台阶毛刺，并消除高能爆裂噪点在 Nyquist 频段的混叠爆音 |

> **关键经验教训**：曾遇到未限幅的单点奇点/编钟叠加峰值触发总线全片衰减，反而把 BGM 压薄 `10 dB`；因此在 `mix_bgm_and_foley(...)` 中优先在 Foley 湿声总线加 `soft_knee_limit(knee=0.48, ceiling=0.68)`，既保全 `-9.5 dB` BGM 正常支撑体量，又确保全部动词持续突出。

---

## 2. 1.5× 视觉倍速 + 1.000× 原曲无损拼接法

**铁律**：**绝对禁止对原曲 BGM 使用 `ffmpeg -af atempo=1.5` 加速！** `120 BPM` 的音乐变成 `180 BPM` 会失去呼吸感与情绪重力。

### 正确做法：压缩结构而非拉伸速度
1. 使用 [inspect_bgm_grid.py](../scripts/inspect_bgm_grid.py) 扫描原曲每小节能量分布与目标时长下的最佳 `4-BAR`（或 `2-BAR`）同相拼点：
   ```powershell
   python .agents/skills/vibe-bgm-cinema/scripts/inspect_bgm_grid.py "path/to/bgm.flac" --target-duration 106.0
   ```
2. 选择 **`corr > 0.45`** 且 `rms_a_db` 与 `rms_b_db` 差值极小的小节作为 `3.0s` 升余弦交叉过渡区（如原曲 `[96.50..99.50s]` 平滑并入 `[152.50..155.50s]`，仅跳过中段重复副歌 28 小节）：
   - 前段 Drop 1（如 `16.25s`）、Breakdown 抽空（如 `48.00s`）、二段高潮 Drop 2（如 `80.00s`）全部原封不动留在物理时间点；
   - 原曲最后 `2s` 工作室混响与自然尾音（Outro Tail）完整保留。
3. 通过 `splice_bgm_phase_locked(...)` 自动校准零相位微调偏移（如 `-8 samples @ 48 kHz = 0.16ms`），确保 `SPLICE_QA` 阶跃跳变 `< 0.08`、无任何咔哒声。

---

## 3. 画面“物理动词” → `EV_MAP` 音效词典映射

制作每段无旁白科普画面时，严禁孤立摆放背景音，必须对照视觉动词绑定调性匹配的物理音色（所有合成器默认按 `root_semi=6.0` 即 `F# minor / A major` 调音，可用 `root_semi` 参数改为任意主调）：

| 视觉物理动词 | 适用镜头场景 | `EV_MAP` 乐器键 | 关键参数与混音提示 |
| --- | --- | --- | --- |
| **群物骤停 / 锁定** | 万剑悬停、天幕凝滞 | `sword_rain_whoosh` + `sword_arrest_lock` | 先风声掠过，定格瞬间叠加 `46 Hz` 钝震与金属锁扣音 |
| **边界警告 / 斥力弹开** | 红波扩圈、手触结界回弹 | `crimson_shockwave` + `barrier_recoil` | 下扫警告音 + 静电火花爆裂 + 闷击反弹 |
| **逐字落款 / 标尺卡位** | 片名四字卡节拍重击 | `tick` + `thud` | 音高逐字递增（如五声音阶上行），底部微垫沉音 |
| **破空斩切 / 切开解剖** | 切开戒指、切镜进正文 | `blade_draw_slice` + `drop_slice_impact` | `0.2s` 拔刀扫频精确落入正拍 Sub-Bloom |
| **度量弯曲 / 微米卡尺** | 喉道收缩、`12.4 μm` 对比线 | `throat_bend` + `tick` | 下弯再上扬正弦包络模拟空间度量折叠 |
| **晶体平移 / 刚性过关** | 玄铁晶格安稳穿过喉道 | `soft` + `tock` | 温和泛音滑过，结尾落校验音 |
| **潮汐撕碎 / 结构崩解** | 血肉神经被曲率梯度扯断 | `shear` + `thud` | `460→150 Hz` 下行多普勒撕裂 + `0.04s` 迟滞重击 |
| **时间减速 → 瞬间冻零** | 蜡烛对比、心电脑波归零 | 连打 `tick`/`tock` 降调 → **`freeze`** | `48.00s` Breakdown 处叠加高频冰晶鸣响与短暂 EKG 长鸣归零 |
| **高维压缩 / 极限清鸣** | 原子晶格坍缩成 `0.8 KB` | `lattice_compress_zip` | 6 次加速脆响收敛成一枚清亮 `880 Hz` 单音 |
| **熵增累积 & 裂缝蔓延** | 64 铭文爆表、表面皲裂 | `rise` + 连环递增 `crack` | 连续长攀升扫频上叠强度递进的 `crack` 脆裂 |
| **极点坍缩 → 奇点爆炸** | 向心流光抽吸 → 四方碎裂 | **`singularity_implode`** → **`singularity_explosion`** | 前者配合 `vacuum_windows` 抽空 BGM；后者触发四层爆破音（炮弹扫频+双脆裂+28片立体声碎屑+等离子轰鸣） |
| **日光破晓 / 微观水熊虫** | 洞天排熵生态 / 尾声留白 | `bloom` + `shimmer` / `tick`+`tock` | 敞开大三和弦辉光结尾 |
| **竹简叩击 / 落案整理** | 史官抱简、竹简滚落石阶 | `bamboo_clatter` | 共振木竹多节撞击声 + 立体声散落分布 |
| **狼毫落纸 / 直书青史** | 孤灯落笔、墨迹蜿蜒生发 | `brush_ink_stroke` | `1200–4800 Hz` 宣纸摩擦带通扫描 + 隐约泛音 |
| **青铜长戟 / 朝堂威压** | 宫廷卫士出戟、金属震慑 | `bronze_halberd_clash` | 非谐泛音青铜鸣响 + 钝震重击（因果立体声延迟） |
| **铜鼎焚简 / 火光爆裂** | 焚毁史简、火星升空 | `brazier_fire_crackle` | 火焰低频轰鸣 + 带通限幅木竹爆裂声 |
| **玉玺龟裂 / 信用化尘** | 自写诏印开裂崩散 | `jade_seal_crumble` | 重印闷响 + 瓷玉碎裂四连击 + 细沙消散尾气 |
| **古刹编钟 / 王朝长鸣** | 开篇破题、高潮巨碑崩碎余韵 | `bronze_bell_toll` | 主调低八度双音共鸣编钟长音，适合配合作剧高潮 |

---

## 4. 必跑听觉可闻性审计（`FOLEY_AUDIBILITY_QA`）

混音后必须调用 `audit_foley_audibility(foley_scaled, bgm_ducked, events, min_median_margin_db=3.5)`：
- **合格标准**：中位有效信噪余量（Foley 峰值/RMS 组合相对侧链后 BGM RMS）**`>= +3.5 dB`** 且输出 `FOLEY_AUDIBILITY_QA PASS`；
- 若单条关键动词提示 `[WARN low SFX headroom]`，优先提高该条 `gain`（如从 `0.9` 升至 `1.35`）或适度下调 `bgm_db`（如 `-11.0 dB`），切忌一味拉大总母带导致限幅失真。
