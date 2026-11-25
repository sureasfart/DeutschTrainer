# 词间 · 英德学习手册（独立 Web 版）

本地离线练习名词、动词变位、介词和固定搭配。支持错题重练、每日统计、词库管理、CSV 导入和 PDF 速查表。

## Windows 使用

解压整个 DeutschTrainer-Web-windows-x64.zip，双击 DeutschTrainer-Web.exe 即可打开默认浏览器，无需安装 Python。侧栏的“退出应用”会停止本机服务。更新时先退出旧版，再解压并启动新版。

学习数据保存在 %LOCALAPPDATA%\DeutschTrainer-Web。首次启动会从同机桌面版复制已有词库、进度和 PDF，之后两版单独保存。退出后可复制整个数据目录作为备份。

## 开发与发布

源码版支持 Python 3.10+，双击“启动.pyw”或运行 `python web_app.py`。服务仅监听 127.0.0.1，默认端口 41763。

在 Windows x64 安装构建工具 `python -m pip install PyInstaller==6.19.0`，再运行 `./build.ps1`。构建脚本会启动打包后的程序并使用临时数据库测试。压缩包位于 dist 目录。

Actions 可手动构建测试包。推送版本标签（例如 v0.1.1）将触发构建并上传 ZIP 到 GitHub Release。私有仓库的 Release 需要仓库读取权限，也可直接把 ZIP 发给朋友。

感谢 Gregor Weichbrodt、german-nouns 项目贡献者、德语维基词典编者和 German Prepositions Anki 作者 Yuhou Zhou。[上游链接、许可与改编说明](CREDITS.md)
