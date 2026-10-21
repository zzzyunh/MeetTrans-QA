# Realtime Context Copilot

基于 LiveTranslate 的 Windows 实时双语字幕与上下文问答助手。
保留 WASAPI、Silero VAD、独立 ASR 进程和字幕；新增中英文问题识别、预设/会话上下文、四格式知识库、独立流式回答窗口。

## 启动

请先安装 Python 3.10–3.12 并运行 install.bat，再运行 **start_copilot.bat**。
首次使用会进入原项目的模型下载向导。没有 NVIDIA GPU 时，在 ASR 设置选择 CPU。
迁移到新电脑请先运行 install.bat。

双击启动后，可在主页面“设置”中的“API 密钥”栏输入密钥并保存。密钥保存在当前用户的 Windows 凭据管理器，后续双击启动可继续使用；留空保留现有密钥。

也可在 PowerShell 配置临时环境变量并启动：

```powershell
cd MeetTrans-QA
$env:DEEPSEEK_API_KEY="你的回答API密钥"
.\.venv\Scripts\python.exe main.py
```

默认翻译、问答与纪要都使用 `https://api.deepseek.com/v1` 的 `deepseek-flash`，通过 `DEEPSEEK_API_KEY` 共用密钥；优先读取环境变量，其次读取本机凭据管理器。
翻译 API 仍可在原字幕窗口设置中独立配置，回答 API 可在 Copilot 设置中配置。
可在回答窗口“设置”改为其他 OpenAI-compatible 服务，包括本地 `http://127.0.0.1:端口/v1`。
本地服务无需远程密钥；翻译与回答模型可独立配置。修改外部环境变量后重新启动应用；在主页面保存密钥后立即生效。
当前默认配置显式关闭 DeepSeek 思考模式以降低首字延迟；旧 deepseek-chat 名称在实测中仍被接受并映射到 deepseek-flash。

## 使用

1. 系统音频作为默认输入；原设置仍支持麦克风混入。
2. 在“上下文”填写身份、当前会议背景、回答语言和长度并保存。
3. 在“知识库”添加 PDF、DOCX、TXT 或 Markdown；首次索引会下载 multilingual-e5-small。
4. 对方提出明显中文或英文问题后，自动显示建议回答与参考资料；也可手动输入问题。
5. 可以复制、重新生成、停止、清空；关闭回答窗口只隐藏，托盘菜单可再次打开。
6. 模糊提问的 LLM 分类默认关闭，可在“设置”开启；仅对规则不确定的语句调用模型。

主页面与设置页采用白色简约主题。悬浮字幕同时显示识别原文与译文；旧的仅译文配置会自动补上原文。
鼠标悬停在字幕上可点击“复制原文”“复制译文”或“复制双语”，点击后显示“已复制”。
也可点击“主动提问”，将原文填入会议助手，编辑后点击“提问”；此操作不会自动提交。
简洁字幕条在悬停时保持当前内容并暂停自动隐藏，移开后恢复更新；鼠标穿透开启时，悬停会临时恢复交互。

在“会议纪要”页可开始、暂停、继续、结束会议；进行中约每 30 秒更新纪要，结束时基于完整记录生成总结。
支持本地 GPU 说话人区分、手动命名、历史回看及 Markdown/JSON 导出。见 [会议纪要使用说明](docs/meetings.md)。
离线演示可运行 `.\.venv\Scripts\python.exe demo.py --meeting`。


扫描PDF无文本时提示错误；OCR不在MVP范围。单个资料上限20 MB、提取文本上限200万字符。
Sources显示提供给模型的参考资料；答案是否实际使用资料由文本中的编号引用体现。
知识库向量模型默认自动选择 CUDA GPU，无可用 CUDA 时使用 CPU。
文档索引和问题向量编码共用该设备；GPU 切换不需要重建已有索引。
可在 config/defaults.yaml 或 copilot_settings.yaml 的 embedding.device 中指定 auto、cuda 或 cpu，修改后重启生效。

## 无音频/API的演示

运行 **start_demo.bat** 可体验实际 Qt 窗口的流式交互，识别和回答均为模拟数据。
演示数据库与真实数据分开。演示用于检查交互，不验证语音识别或真实模型质量。

![窗口预览](docs/demo.png)

## 本地数据

- config.yaml：原音频/ASR/翻译/字幕默认值。
- config/defaults.yaml：新增问答与RAG默认值。
- copilot_settings.yaml：用户问答设置；不含API密钥。
- user_settings.json：原项目设置。
- data/app.db：知识库、会话、识别文本和问答记录。
- models/：模型缓存；logs/：运行日志；transcripts/：原始TXT记录。

本地状态均加入 Git 忽略。没有自动联网搜索和云端协作。

## 验证状态

翻译、问题分类、中英文RAG回答、并发字幕和停止流式回答已进行本地与接口验证。历史运行报告不包含在发布版本中。
真实ASR端到端、30分钟/2小时音频和更广泛语义检索质量仍需验收。
参阅 [开发说明](docs/development.md)、[架构](docs/architecture.md)及[会议说明](docs/meetings.md)。
基线来自 [LiveTranslate](https://github.com/TheDeathDragon/LiveTranslate)，遵循其 MIT LICENSE。
