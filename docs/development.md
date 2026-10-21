# 开发与验证

```powershell
cd MeetTrans-QA
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
New-Item -ItemType Directory -Force .tmp | Out-Null
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp/pytest
.\.venv\Scripts\python.exe -m ruff check --select F,E,W --ignore E501,E402 events transcript intelligence rag llm runtime ui config main.py demo.py
.\.venv\Scripts\python.exe tools\doctor.py
```

pytest 包含原上游测试与新增单元、集成、UI、压力测试。
tests/fixtures/questions.json 提供 25 EN 问句、25 EN 陈述、25 ZH 问句、25 ZH 陈述。
LLM 分类的 50 条隐含问题使用 FakeLLMClient 验证路由与缓存，**不代表真实模型召回率**。
RAG 集成使用确定性测试 embedding 验证融合与阈值、来源、持久化，**不代表真实 multilingual-e5 的语义精度**。
API 测试使用 httpx MockTransport，未发送收费请求。
worker 测试启动真实独立进程，识别后端是测试替身；验证崩溃、超时和退出清理，不运行真实 ASR 模型。
压力测试在数秒内推进逻辑时间，覆盖30/60/120分钟事件量、内存增长和队列边界，不能等同于两小时真实系统音频稳定性。

离线UI预览：

```powershell
$env:QT_QPA_PLATFORM="offscreen"
.\.venv\Scripts\python.exe demo.py --screenshot
Remove-Item Env:QT_QPA_PLATFORM
```

输出 docs/demo.png。正常交互运行不要设置 offscreen。
模型下载、用户 API 与真实设备测试需在目标 Windows 环境验证；会议操作见 meetings.md。

可选的真实多语言RAG冒烟验证：`.\.venv\Scripts\python.exe tools\verify_real_rag.py`。
该命令首次会下载真实模型，检查英文/中文阈值问题命中和法国首都问题不命中；不能替代完整评测。
问答组件的结构化会话日志位于 logs/copilot.jsonl，按2 MB滚动并保留两个备份。

可选音频/VAD硬件冒烟：`.\.venv\Scripts\python.exe tools\verify_audio.py`。
播放1秒无声PCM以激活默认输出，只输出采样计数，不保存音频或执行ASR。

真实官方API测试（需要在当前进程配置DEEPSEEK_API_KEY，会产生正常API用量）：

```powershell
.\.venv\Scripts\python.exe tools\verify_deepseek.py
.\.venv\Scripts\python.exe tools\verify_deepseek_ui.py
```

使用合成资料，生成docs/deepseek-test.md/json、deepseek-ui-test.json和deepseek-ui.png。
验证脚本不保存密钥。窗口测试使用offscreen，真实模型返回结果不会改变用户的正式会话数据库。
