# DejaVu Sans Mono Custom

基于 DejaVu Sans Mono 2.37 的定制等宽字体，当前版本为 **v0.12**。字体家族名仍为 `DejaVu Sans Mono`。

## 安装

下载 [合集 DejaVuSansMono.ttc](fonts/DejaVuSansMono.ttc) 即可安装全部四种样式。升级时请先停用同名字体，安装后重新打开终端或编辑器。

如需单独安装某一种样式，可选择 [Regular](fonts/DejaVuSansMono.ttf)、[Oblique](fonts/DejaVuSansMono-Oblique.ttf)、[Bold](fonts/DejaVuSansMono-Bold.ttf) 或 [Bold Oblique](fonts/DejaVuSansMono-BoldOblique.ttf)。无需重复安装合集和单独的 TTF。

## 字形与排版

- 保持等宽字格，默认行高增加约 8%。文字装饰下划线下移并减细，下划线字符 `_` 单独加粗。
- 调整 `Ww`、斜体 `yjp`、斜杠和标点的留白。重绘 `%`、`≤ ≥ ± ∓`，使点乘符号与加号横画对齐。
- 调整星号、连字符和方括号，使用 Monotional 的 ASCII 波浪线。重绘 20 个方向箭头和 Mac 快捷键符号，保留 `⌃` 较高的位置。
- 包含 20 个 Powerline 字符，延长部分画框字符的竖线，改善多行提示符的衔接。

在终端中运行以下命令可检查常用符号和提示符的显示效果。

```sh
printf '%s\n' '╭─  main  ~/src' '╰─ www _y _j _p  k%2  x≤X  a⋅b  ±  ←↑→↓  ⌃⌥⇧⌘P'
```

## TrueType Hinting

构建先清空原版的字形指令与全局 Hinting 表，再由 [`src/hinting.py`](src/hinting.py) 根据四款字体各自的轮廓生成新的 `cvt `、`fpgm`、`prep`、`gasp` 和字形指令。

- 在 8～40 ppem 范围内调整纵向位置，保留横向轮廓与等宽间距。范围外使用原始轮廓。
- 大写高度、小写高度和下伸部各有对齐基准。圆弧略微越过平直笔画的顶线或底线。字母横画逐步调整粗细，降低相邻字号间的粗细跳变。
- 水平箭头与 `+ - − =` 共用中线。`≤ ≥ ± ∓` 的独立横画与其余部分至少相隔一个像素。
- 复合字形使用组件的新指令。画框、Powerline、盲文及组合标记等保留原有位置。

验证脚本使用 FreeType 原生 TrueType 解释器，检查全部 94 个可见 ASCII 字符的纵向调整和横向位置。不同平台、应用和缩放比例下的显示效果可能不同。

## 从源码构建

使用 Python 3.12，在仓库根目录执行以下命令。

```sh
python3.12 -m venv .fontenv
.fontenv/bin/python -m pip install -r src/requirements-build.txt
.fontenv/bin/python src/build.py
.fontenv/bin/python src/validate_fonts.py
```

[`upstream/`](upstream/) 提供原版字体与字形数据。构建会更新 [`fonts/`](fonts/) 中的四款 TTF、TTC 合集和根目录的 [`manifest.json`](manifest.json)。验证脚本检查 7～50 ppem 的全部字形、字宽、行高、指令和合集一致性，报告写入 `qa/`。

## 来源与许可

本定制字体按 [SIL Open Font License 1.1](OFL.txt) 分发。

- [DejaVu Fonts](https://dejavu-fonts.github.io/) 的原版许可与版权声明见 [LICENSE.txt](LICENSE.txt)。
- [Monotional 3.0](https://github.com/regularhunter/monotional-font) 提供 [ASCII 波浪线轮廓](upstream/Tilde-Source.json)，许可见 [OFL.txt](OFL.txt)。
- [Powerline 字形数据](upstream/Powerline-Selected-Glyphs.json) 的许可见 [Powerline](upstream/LICENSE-Powerline.txt) 和 [Powerline Extra Symbols](upstream/LICENSE-Powerline-Extra.txt)。
