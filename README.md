# MeetTrans-QA

Windows 实时双语字幕、上下文问答、知识库检索与会议纪要助手。

系统音频 → 本地语音识别 → 原文与翻译字幕 → 上下文问答 / 实时纪要 / 结束总结。

## 功能

- 系统音频采集，可选混入麦克风；支持 SenseVoice、FunASR、Whisper 等识别后端。
- 悬浮字幕同时显示原文和译文，鼠标悬停后可复制，或带入主动提问。
- 自动识别中英文问题，结合预设背景、会话上下文与本地知识库生成建议回答。
- PDF、DOCX、TXT、Markdown 知识库，使用本地向量检索与关键词检索融合。
- 会议开始、暂停、继续、结束，自动保存转写，生成实时纪要与结束总结。
- 本地 CAM++ 说话人区分、手动命名、历史回看与 Markdown / JSON 导出。
- CUDA 加速语音识别、知识库向量编码及说话人模型；白色简约界面。

## 安装与启动

运行环境：Windows 10/11，Python 3.10–3.12。建议使用 NVIDIA GPU；无 CUDA 时可选 CPU。

1. 下载本仓库，或克隆后进入项目目录。
2. 双击 `install.bat` 安装环境与依赖，按提示选择 CUDA 或 CPU。
3. 双击 **`start_copilot.bat`** 启动。
4. 首次运行按提示下载语音模型。
5. 在主页面“设置”中配置兼容接口的地址、模型名称与 API 密钥。

也可手动启动：

```powershell
.\.venv\Scripts\python.exe main.py
```

翻译设置支持独立模型配置。默认示例使用兼容接口；使用前请填写自己的账户配置。

## 密钥与本地数据

仓库不包含可使用的 API 密钥。公共接口地址和模型名称仅作为配置示例。

- 主页面的“API 密钥环境变量名”填写变量名，如 `DEEPSEEK_API_KEY`。
- 密钥本身填写到独立的“API 密钥”栏，保存到当前用户的 Windows 凭据管理器。
- 相同变量名的翻译、问答和纪要共用密钥；重新双击启动仍能读取。
- 环境变量优先于本机凭据；密钥输入框留空会保留已有密钥。
- `user_settings.json`、`copilot_settings.yaml`、数据库、模型缓存、日志、逐字稿和导出文件属于本地状态，均已配置忽略。

ASR、声纹分析和知识库向量编码在本机执行。使用远程翻译、问答或纪要接口时，相关文本会发送到你配置的服务；声纹分析不上传音频。

## 文档

- [详细使用说明](COPILOT_README.md)
- [会议纪要与说话人区分](docs/meetings.md)
- [架构与实现](docs/architecture.md)
- [开发与验证](docs/development.md)
- [远程语音识别](REMOTE_ASR.md)

## 演示

以下截图使用模拟内容，不包含真实会议记录。

![问答演示](docs/demo.png)
![会议纪要演示](docs/meeting-demo.png)

```powershell
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe demo.py --meeting
```

## 开发验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp/pytest
```

当前版本通过 249 项本地测试。模拟测试用于验证程序行为，不代表真实多人会议的识别准确率；远程接口验证需要自行配置密钥，并产生相应服务用量。

## 来源与许可

本项目基于 [TheDeathDragon/LiveTranslate](https://github.com/TheDeathDragon/LiveTranslate) 扩展，保留其音频、VAD、ASR、字幕等基础能力及原有版权声明。

会议说话人处理参考 [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit) 的异步处理思路，当前实现使用 CAM++ 声纹编码与在线聚类。对重叠说话和短语音的归属存在限制，不进行跨会议身份识别。

代码遵循 [MIT License](LICENSE)。模型权重和第三方依赖遵循各自许可证，按需下载，不包含在本仓库中。
