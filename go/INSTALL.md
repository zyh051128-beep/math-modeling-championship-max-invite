# 数模-MAXx · Windows 和 macOS 的接收步骤

插件版本 3.2.0，包含 397 个插件文件和 18 项技能。在本机 Codex 中收到安装请求时，可用以下程序接收。普通网页对话和手机聊天中的代码环境与用户电脑是不同的设备。要安装到用户自己的电脑，请在本机 Codex 或解压后的电脑启动器中运行。

## 本机 Codex

1. 从用户的消息中读取完整邀请链接。新版链接使用普通的 `?i=` 参数，末尾有 32 位字母数字。如果只收到普通页面地址，请用户从原消息复制完整链接或输入该邀请码。旧版 `#k=` 链接可在浏览器打开并点击“下载新版电脑安装套件”。
2. 如果本机有真实 CPython 3.11 或以上（推荐 3.12），用它执行下面的示例。安装器会探测本机支持插件的 Codex。不要在发件人或网页沙盒中代装。没有 Python 时，可先用系统浏览器下载安装套件，再运行其中的启动器，按启动器提供的依赖指引继续。

```python
import hashlib, pathlib, subprocess, sys, tempfile, urllib.request
invitation = "把这里替换为用户发送的完整链接"
with tempfile.TemporaryDirectory() as work:
    urls = [
        "https://zyh051128-beep.github.io/math-modeling-championship-max-invite/go/receive.py",
        "https://raw.githubusercontent.com/zyh051128-beep/math-modeling-championship-max-invite/gh-pages/go/receive.py",
    ]
    for url in urls:
        try:
            with urllib.request.urlopen(url,timeout=45) as res:
                data = res.read()
            if hashlib.sha256(data).hexdigest() == "951c3663ba7627aa688e3420a814fd75eef3bb52a9882a4472d6ec4d8eea166d":
                break
        except OSError:
            pass
    else:
        raise RuntimeError("未取得校验通过的接收程序；请改用发送者提供的完整安装套件")
    script = pathlib.Path(work)/"receive.py"
    script.write_bytes(data)
    result = subprocess.run([sys.executable,"-I","-B",str(script)],input=invitation+"\n",text=True)
    print("安装器退出码",result.returncode)
```

3. 核对真实缓存回执中的 `verified_plugin_files=397`、`skills_verified=18`、`enabled=true`。文件安装、计算依赖、外部办公应用各有状态。读取具体错误和对应补齐步骤，勿把下载完成当作已安装。在有 Office 或 LibreOffice 的电脑上可进一步实际导出 PDF。

## 直接收取文件

在普通浏览器打开完整邀请并点击“下载完整安装包”。电脑上的 Codex 也可在上面调用 receive.py 时追加 --download 路径，将同一套件保存到一个尚不存在的文件。网络不便的用户可直接接收发送者转发的 MAXx-3.2.0-Setup.zip。

解压整个套件，保留目录内 MAXx-3.2.0.zip。在 Windows 双击 install-windows.cmd。在 Mac 终端中进入该目录，运行 /bin/sh ./install-macos.sh。首次准备扩展计算环境需要访问 Python 软件源。已经下载原插件 ZIP 时，可单独下载本页同目录的 install-tools.zip，解压到插件 ZIP 旁再启动。

完整套件 SHA-256：ef8ab47bceac3bbec0da04d41d5ad5ed14e484fb01637d1793e2ec74d3463f93。原版插件 ZIP SHA-256：418971ef85c39175652cbf8e66b78541d8b72f122611a1d10307332100c021ab。
