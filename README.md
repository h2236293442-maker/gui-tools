# GUI 设计工具

用 Codex 做页面之前，先选控件、找参考。交付之前，检查重点、对齐、配色和一致性。

| 工具 | 用法 |
| --- | --- |
| [aipm-gui](aipm-gui/SKILL.md) | Codex Skill，包含控件速查、样式示例和界面自检清单。 |
| [eagle-refs](eagle-refs-mcp/server.py) | 本地 MCP 服务，用 Python 读取 Eagle 资源库，支持搜索、查看、复制参考图和列出目录。 |

## 课堂使用

从班级群文件下载 GUI课工具包.zip，完整解压到固定位置，打开「从这里开始.html」。包内有课程灵感库及两个工具的课堂版本。已有工具包的同学无需重复下载。这个公开仓库只提供工具和使用说明，参考图片请从班级群领取或使用自己的素材。

## 从 GitHub 安装

1. 在本页选择 **Code → Download ZIP**，解压后把 gui-tools-main 放在固定位置。在 Codex 中打开这个文件夹。
2. 将下面这段发给 Codex，确认同名文件的处理方式和写入位置。

   > 请检查当前目录里的 aipm-gui/SKILL.md，确认可用后将整个 aipm-gui 文件夹连同 references 一起安装到我的 Codex 用户 skills 目录。已有同名版本不要覆盖。完成后告诉我 SKILL.md 的实际路径。

3. 备好 [Python 3.8 或更高版本](https://www.python.org/downloads/) 和一份本地 Eagle 资源库。使用 [Eagle 桌面版](https://cn.eagle.cool/download) 时可直接打开已有的 .library 文件夹。下面的命令在解压目录运行，替换示例路径。Windows 可用 `py -3` 代替 `python3`。

   ```sh
   python3 eagle-refs-mcp/server.py --library "/完整路径/示例.library" --selftest
   ```

4. 确认输出包含目标库、非零图片数、get_ref 返回 image 及“自测完成”。在 Codex 用户配置 config.toml 中加入下面这段，使用绝对路径。先备份配置，已有同名服务时核对路径，不要重复添加。Windows 路径可用正斜杠。用 py 启动时 command 写 py，args 第一项加上 "-3"。

   ```toml
   [mcp_servers.eagle-refs]
   command = "python3"
   args = ["/完整路径/gui-tools-main/eagle-refs-mcp/server.py", "--library", "/完整路径/示例.library"]
   ```

5. 完全退出并重新打开 Codex，在新对话验收。没有工作台素材时换成库中已有的关键词。

   > 请实际读取 aipm-gui 的 SKILL.md，说出一条自检规则。再用 eagle-refs 的 search_refs 搜“工作台”，用 get_ref 打开一张图，告诉我图名、ID 和一处布局特点。

[frontend-design](https://github.com/anthropics/skills/tree/main/skills/frontend-design) 由 Anthropic 维护，需要单独获取。更多说明见 [Codex MCP 配置](https://developers.openai.com/codex/mcp)。

## 数据范围

服务会读取指定的 .library 和本机运行中的 Eagle 当前打开的库。只想使用课程库时可退出 Eagle，再用 --library 指定路径。搜索和看图会把文件路径、批注或图像返回给调用工具的客户端，请先确认素材适合分享给所用模型。copy_refs 会向指定目录写入图片。移动目录后要更新配置中的路径。
