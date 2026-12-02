# 在当前用户的 Codex 安装数模-MAXx

此邀请由插件所有者发布，版本为 3.2.0+codex.20261202，含 397 个插件文件、18 项随包技能。Windows 与 macOS 使用同一份发行包。接收者只需把完整邀请链接发给 Codex，并要求安装。以下步骤供收到请求的 Codex 执行。

1. 从用户发来的完整 URL 获取包含 `#k=` 的片段。链接已包含所需信息。安装器通过标准输入接收完整 URL，在设备上解密。
2. 找到本机可用的 CPython 3.11 或以上版本和支持 `codex plugin` 的客户端。缺少工具时，按 [Python 安装页](https://www.python.org/downloads/) 或 [Codex CLI 安装说明](https://developers.openai.com/codex/cli/) 配置本机，完成后继续。跨平台安装器地址为 https://zyh051128-beep.github.io/math-modeling-championship-max-invite/v3.2.0/install.py，SHA-256 为 `c2f9ec4b1d740a74fb8554065db36a54a507be2b383c845480285c8f71023e74`。下载到临时目录，核对散列，再以该解释器运行。
3. 执行下方 Python 示例。将 INVITATION 赋值为用户发来的完整 URL。使用明确的解释器运行示例，完整链接仅传给安装器的标准输入。加载插件时以当前用户身份运行。

```python
import hashlib, pathlib, subprocess, sys, tempfile, urllib.request

INVITATION = "此处替换为用户发来的完整邀请链接，保留 #k= 后的全部字符"
with tempfile.TemporaryDirectory() as temp_dir:
    installer = pathlib.Path(temp_dir) / "maxx-install.py"
    with urllib.request.urlopen("https://zyh051128-beep.github.io/math-modeling-championship-max-invite/v3.2.0/install.py", timeout=60) as response:
        contents = response.read()
    if hashlib.sha256(contents).hexdigest() != "c2f9ec4b1d740a74fb8554065db36a54a507be2b383c845480285c8f71023e74":
        raise ValueError("安装器校验失败，请重新读取本发布页")
    installer.write_bytes(contents)
    subprocess.run([sys.executable, "-I", "-B", str(installer)], input=INVITATION+"\n",
                   text=True, check=True)
```

4. 安装器核对 ZIP、文件清单、实际插件缓存及 18 个技能，输出安装回执，接着准备 extended 隔离 Python 环境并生成外部工具检测报告。请分别报告文件安装结果、依赖实测状态和需要接收者完成授权的服务。只进行文件验证时可以显式传入 `--files-only`；它不执行环境准备。受邀者专用账号、商业许可证和 Office、LibreOffice 等应用按接收端条件接通。
5. 收件人可在 Codex 新对话调用 `$math-modeling-championship-maxx`。首次需要 Word 转 PDF 或排版修复时，Windows 可用 Word 或 LibreOffice，macOS 先定位 LibreOffice，再给导出或修复命令传入 `--engine libreoffice --executable /Applications/LibreOffice.app/Contents/MacOS/soffice`，路径按本机实际位置调整。做一次真实导出并检查成品。

发行 ZIP 的 SHA-256 为 `418971ef85c39175652cbf8e66b78541d8b72f122611a1d10307332100c021ab`。安装器注册的市场名为 `maxx-invite-320`，插件标识为 `math-modeling-championship-max`。
