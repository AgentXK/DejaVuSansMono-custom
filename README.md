# DejaVuSansMono-custom

基于 DejaVu Sans Mono 2.37 的定制等宽字体。当前版本为 **v0.6**，包含 Regular、Oblique、Bold 和 Bold Oblique 四种样式。

![四种字体样式和 Powerline 实际渲染](DejaVuSansMono-Comparison.png)

## 安装

在 [`fonts/`](fonts/) 下载 [TTC 字体集合](fonts/DejaVuSansMono.ttc)，或按需安装单独的 TTF：[Regular](fonts/DejaVuSansMono.ttf)、[Oblique](fonts/DejaVuSansMono-Oblique.ttf)、[Bold](fonts/DejaVuSansMono-Bold.ttf)、[Bold Oblique](fonts/DejaVuSansMono-BoldOblique.ttf)。

TTC 包含全部四种样式，任选一种安装方式即可。字体家族名仍为 `DejaVu Sans Mono`，版本字段为 `Version 2.37; Modified revision 0.6`。如果已安装同名字体，建议先停用旧版，安装后重新打开终端或编辑器。

## 字形调整

- 加粗下划线 `_` 字符；不改动文本装饰下划线的度量。
- 加长连字符 `-`，并与 `+` 的横画中心对齐。
- 将星号 `*` 等比放大 15%，方括号 `[`、`]` 的横臂各延长 160 个设计单位。
- 默认 `hhea` 行高由 2384 增至 2576 个设计单位（约 8%）；应用自己的行高设置可以覆盖该值。
- 增加 20 个单格 Powerline 字符（`U+E0A0–U+E0A3`、`U+E0B0–U+E0BF`），四种样式均使用直立图形。
- `~`（U+007E）使用 Monotional 3.0 对应样式的轮廓。来源字体的 Regular 与 Italic 相同、Bold 与 Bold Italic 相同，因此四款共用两套轮廓。ASCII 字宽仍为 `1233 / 2048 em`。
- v0.6 延长 `╭╮╰╯│├┤` 的竖线端点，补足加大行高后 Powerlevel10k 多行提示符的间隙。macOS Terminal 建议将字体行距设为 1.0，用 `printf '╭─ ~\n╰─\n'` 检查连接效果。

可查看[波浪线对照](DejaVuSansMono-Preview.png)，或用 [Powerline 测试文本](powerline-test.txt)检查终端里的实际显示。

## 从源码构建

使用 Python 3.12。`upstream/` 已包含四款原版 TTF、选取的 Powerline 源轮廓及提取的 [`~` 轮廓](upstream/Tilde-Source.json)，不需要另外下载 Monotional 或安装系统字体。

```sh
python3.12 -m venv .fontenv
.fontenv/bin/python -m pip install -r requirements-build.txt
python3.12 -m venv .afdko
.afdko/bin/python -m pip install -r requirements-afdko.txt

.fontenv/bin/python src/build.py
.fontenv/bin/python src/build_afdko.py --afdko-bin .afdko/bin
.fontenv/bin/python src/validate_fonts.py
.fontenv/bin/python src/validate_conversion.py
```

[`src/build.py`](src/build.py) 中的 `PARAMETERS` 定义设计参数。构建先生成设计母版与 CFF 中间文件，再用 AFDKO 5.0.1 的 `otf2ttf -e 0.25` 生成 TTF，最后用 `otf2otc` 打包 TTC。中间文件和验证报告分别写入 `build/`、`qa/`，不提交到 Git。重新构建会覆盖 `fonts/`，字体时间戳可能导致文件哈希不同；[`manifest.json`](manifest.json) 记录仓库所附文件的校验和。

CFF 转换不会保留原版逐点 TrueType hint 指令。最终字体只在 `+` 和 `-` 上各添加一条不移动轮廓点的 `SVTCA[0]` 指令，以保持 FreeType 默认渲染路径下的横画对齐。CoreText、DirectWrite 及应用自带的渲染策略可能有不同的小字号表现。

如需重新生成预览图，构建后运行 `.fontenv/bin/python src/make_preview.py`。默认使用随仓库提供的等宽字体绘制图注；如需使用 DejaVu Sans，可传入 `--ui-font-dir`，指定包含 `DejaVuSans.ttf` 和 `DejaVuSans-Bold.ttf` 的目录。

## 来源与许可

`fonts/` 中的字体以 [SIL Open Font License 1.1](OFL.txt) 分发。保留以下来源组件的版权和许可声明：

- [DejaVu Fonts](https://dejavu-fonts.github.io/)：原版字体许可见 [`LICENSE.txt`](LICENSE.txt)。这是独立修改版，与上游项目无隶属关系。
- [Monotional 3.0](https://github.com/regularhunter/monotional-font)：仅提取 ASCII `~` 轮廓，原始版权与许可见 [`OFL.txt`](OFL.txt)，来源版本与 SHA-256 见 [`upstream/Tilde-Source.json`](upstream/Tilde-Source.json)。
- [Powerline](https://github.com/powerline/powerline) 与 [Powerline Extra Symbols](https://github.com/ryanoasis/powerline-extra-symbols)：图形许可见 [`LICENSE-Powerline.txt`](LICENSE-Powerline.txt) 和 [`LICENSE-Powerline-Extra.txt`](LICENSE-Powerline-Extra.txt)，来源和校验和见 [`upstream/Powerline-Selected-Glyphs.json`](upstream/Powerline-Selected-Glyphs.json)。
