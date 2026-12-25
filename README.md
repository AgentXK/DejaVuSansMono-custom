# DejaVu Code

DejaVu Code 是基于 DejaVu Sans Mono 2.37 独立修改的等宽字体，当前版本为 **v0.18**。

## 安装

下载并安装以下四个 TTF 文件，终端和编辑器就能自动匹配常规、粗体和斜体样式。

- [Regular](fonts/DejaVuCode-Regular.ttf)
- [Bold](fonts/DejaVuCode-Bold.ttf)
- [Oblique](fonts/DejaVuCode-Oblique.ttf)
- [Bold Oblique](fonts/DejaVuCode-BoldOblique.ttf)

从 v0.17 或更早的定制版升级时，请将应用中的字体名称改为 `DejaVu Code`。新版可以与原版 DejaVu Sans Mono 共存。Ghostty 的配置如下。

```ini
font-family = DejaVu Code
```

## 字形与排版

- 保持等宽字格，默认行高增加约 8%。文字装饰下划线下移并减细，下划线字符 `_` 单独加粗。
- `Ww`、斜体 `yjp` 等字母与各自的重音形式共用基础轮廓。调整斜体下伸笔画、花括号和粗斜体 `X` 的留白，补齐四款的上标字母 `ᴽ`（U+1D3D）。
- 统一连字符、长短横线、竖线、斜杠和方括号的相关字形。保留放大的星号和来自 Monotional 的 ASCII 波浪线。
- `% ‰ ‱` 保留 DejaVu Sans Mono 2.37 的原版轮廓和边距。调整 `≤ ≥ ± ∓` 及同类运算符的间距，修复粗斜体 `≯` 缺失的斜线。
- 统一方向箭头、带竖杠和虚线的箭头、长箭头及 Mac 快捷键符号。根据附加笔画调整箭头大小，保留 `⌃` 较高的位置。
- 逗号和分号共用相同的下半部。斜体直引号跟随字母倾角，调整双引号和省略号的左右留白。
- 斜体和粗斜体分别从同字重的正体补齐 263 和 264 个杂项符号与装饰符号，包括 `✓ ✗ ★ ⚠ ☑ ⚙`，图形保持直立。四款的 `☐ ☑ ☒` 共用相同的正方形边框，勾和叉保留原形。
- 四款均为 U+0300～U+036F 范围内已收录的 67 个组合符号设置字形类别和定位锚点。支持 OpenType 定位的排版引擎可以将 `x̄ x̂ θ̂ a̲` 等组合排在单个字格内。
- 包含 20 个 Powerline 字符。104 个实线画框字符的竖向接头和 32 个区块元素适配增加后的行高，保留画框横线、转角与虚线间隔。

在终端中运行以下命令可检查常用符号和提示符的显示效果。

```sh
printf '%s\n' '╭─  main  ~/src' '╰─ www _y _j _p  k%2  x≤X  a⋅b  ±  ←↑→↓  ⌃⌥⇧⌘P'
printf '%s\n' 'WW ẂẂ ww ŵŵ _y _ý _ÿ _β _μ _} RX kX KX' '→ ↦ ⇥ ⇢ ⟶  | ∣ ‖ ¦  ≤ ≰ > ≯ ∈ ∋  % ‰ ‱'
printf '%s\n' '█ ▌ ▐ │  x̄z x̂z θ̂z a̲z' '█ ▌ ▐ │  ✓✗★⚠ ☐☑☒✔✘' '█ ▌ ▐ │  .:…!? ≡ ≈ ≠ ⋯'
```

## TrueType Hinting

构建先清空原版的字形指令与全局 Hinting 表，再由 [`src/hinting.py`](src/hinting.py) 根据四款字体各自的轮廓生成新的 `cvt `、`fpgm`、`prep`、`gasp` 和字形指令。

- 在 8～40 ppem 范围内调整纵向位置，保留横向轮廓与等宽间距。范围外使用原始轮廓。
- 大写高度、小写高度和下伸部各有对齐基准。圆弧略微越过平直笔画的顶线或底线。字母横画逐步调整粗细，降低相邻字号间的粗细跳变。
- 水平箭头、`≡ ≈ ≠ ⋯` 与 `+ - − =` 共用中线。`≤ ≥ ± ∓` 的独立横画与其余部分至少相隔一个像素。`.:…!?` 的底点对齐基线。
- 复合字形使用组件的新指令。画框、Powerline、盲文及组合标记等保留原有位置。

验证脚本使用 FreeType 原生 TrueType 解释器，检查全部 94 个可见 ASCII 字符的纵向调整和横向位置。另以 2048 ppem 关闭 hinting，检查可见 ASCII 与调整过的文字和符号两两排列时的墨迹重叠，并将 `_` 与从左到右书写的字母逐个配对。原版斜体和粗斜体的 `% ‰ ‱` 与部分相邻字符会有重叠，脚本逐像素核对这些组合，确保重叠范围没有扩大。不同平台、应用和缩放比例下的显示效果可能不同。

## 从源码构建

使用 Python 3.12，在仓库根目录执行以下命令。

```sh
python3.12 -m venv .fontenv
.fontenv/bin/python -m pip install -r src/requirements-build.txt
.fontenv/bin/python src/build.py
.fontenv/bin/python src/validate_fonts.py
```

[`upstream/`](upstream/) 提供原版字体与字形数据。构建会更新 [`fonts/`](fonts/) 中的四个 TTF 文件和根目录的 [`manifest.json`](manifest.json)。验证脚本检查四款字体的名称、样式、字宽、行高和指令，并在 7～50 ppem 下测试全部字形。报告写入 `qa/`。

## 来源与许可

本定制字体按 [SIL Open Font License 1.1](OFL.txt) 分发。

- [DejaVu Fonts](https://dejavu-fonts.github.io/) 的原版许可与版权声明见 [LICENSE.txt](LICENSE.txt)。
- [Monotional 3.0](https://github.com/regularhunter/monotional-font) 提供 [ASCII 波浪线轮廓](upstream/Tilde-Source.json)，许可见 [OFL.txt](OFL.txt)。
- [Powerline 字形数据](upstream/Powerline-Selected-Glyphs.json) 的许可见 [Powerline](upstream/LICENSE-Powerline.txt) 和 [Powerline Extra Symbols](upstream/LICENSE-Powerline-Extra.txt)。
