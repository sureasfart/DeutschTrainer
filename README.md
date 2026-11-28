# 词间 · 英德学习手册（Web 版）

本地离线练习名词、动词变位、介词和固定搭配。支持错题重练、每日统计、词库管理、CSV 导入和 PDF 速查表。

## Windows 使用

解压整个 DeutschTrainer-Web-windows-x64.zip，双击 DeutschTrainer-Web.exe 即可打开默认浏览器，无需安装 Python。侧栏的“退出应用”会停止本机服务。更新时先退出旧版，再解压并启动新版。

学习数据保存在 %LOCALAPPDATA%\DeutschTrainer-Web。首次启动会从同机桌面版复制已有词库、进度和 PDF，之后两版单独保存。退出后可复制整个数据目录作为备份。

## 开发与发布

源码版支持 Python 3.10+，双击“启动.pyw”或运行 `python web_app.py`。服务仅监听 127.0.0.1，默认端口 41763。

在 Windows x64 安装构建工具 `python -m pip install PyInstaller==6.19.0`，再运行 `./build.ps1`。构建脚本会启动打包后的程序并使用临时数据库测试。压缩包位于 dist 目录。

感谢 Gregor Weichbrodt、german-nouns 项目贡献者、德语维基词典编者和 German Prepositions Anki 作者 Yuhou Zhou。[上游链接、许可与改编说明](CREDITS.md)

## 多人账号模式

首次在服务端运行 `python web_app.py --init-admin admin` 创建管理员，保存控制台显示的一次性密码。启动 `python web_app.py --shared --port 41764` 后访问 http://127.0.0.1:41764/login 。管理员首次设置个人密码后，使用“创建学员”生成账号和一次性密码，私下发给朋友。学员能练习和查看自己的记录，也能查看公共速查资料。

同一 Wi-Fi 真机测试可指定 `--host 电脑的局域网IPv4地址`。HTTP 局域网预览只使用测试账号。正式上线使用 HTTPS 反向代理，将服务绑定至回环地址，传递原始 Host，并设置 `--origin https://你的域名`。多人版默认保存到 %LOCALAPPDATA%\DeutschTrainer-Shared，与桌面版及单人 Web 版分开。使用自定义数据库时，初始化和启动都传入相同的 `--database` 路径。
