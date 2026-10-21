# 会议纪要与说话人区分

## 使用

1. 双击 `start_copilot.bat`，在主页面“设置”的“API 密钥”栏填写并保存；也可提前配置 `DEEPSEEK_API_KEY` 环境变量。
2. 在主页面进入“会议纪要”，可填写名称，点击“开始会议”。
3. 转写自动保存；“实时转写”显示说话人标签和原始文本。
4. 默认约每 30 秒更新“实时纪要”，也可点击“更新实时纪要”。
5. “暂停”会等待已有识别和末尾音频收尾；“继续”恢复记录。
6. 点击“结束并总结”，收尾后基于本场完整记录生成概要、讨论要点、已确认决策、行动项和待确认问题。
7. 在说话人下拉框选择匿名编号，点击“命名说话人”可修改本场显示名称。
8. “会议记录”可回看旧会议；“复制”复制当前页，纪要以 Markdown 复制；“导出”支持 Markdown 和 JSON，并包含完整转写。

默认启用本地说话人模型。CAM++ 模型支持 CUDA 推理。
在其他电脑首次开启时会从 ModelScope 下载约 28 MB 的模型权重及示例文件。
关闭“区分不同说话人”仍可使用转写和纪要功能。

纪要复用主页面“设置”中的模型、API 地址和环境变量名；更改回答模型也会更新纪要模型。
“API 密钥环境变量名”应填 `DEEPSEEK_API_KEY`，密钥本身填到独立的“API 密钥”栏。
密钥保存到当前用户的 Windows 凭据管理器，重新双击启动仍可读取；配置文件中仅保存变量名。
环境变量优先于凭据管理器。相同变量名的翻译、问答和纪要共用密钥，保存后立即使用；留空保留已有密钥。
设置页会拦截把密钥误填为变量名的输入；纪要失败时区分配置、认证、余额、限流、网络、超时与格式异常，且错误只显示一次。
API 不可用或响应格式错误时，转写保留，界面显示错误，可在会议结束后点击“重新总结”。
退出程序不会等待远程模型完成；未正常结束的会议下次打开标为“未正常结束”，仍可回看、导出和重新总结。

## 参考方案与实际实现

参考 [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit) 将转写与说话人分析分离、异步更新说话人信息的设计。
该项目当前提供 Sortformer/NeMo 与 Diart 路径；本项目保留既有 Windows/FunASR 栈，使用
[CAM++](https://www.modelscope.cn/models/iic/speech_campplus_sv_zh-cn_16k-common) 本地声纹编码及在线聚类。
未复制 WhisperLiveKit 源码，也未安装其整个服务或 NeMo 依赖。

工作方式：

```text
既有 ASR -> TranscriptEvent -> 字幕 / 问答 / 会议记录
          -> 临时 TranscriptAudio -> 独立说话人线程 -> SpeakerAssignment
                                                       -> 更新字幕历史与会议记录

会议记录 -> 增量实时归纳 -> 实时纪要
结束收尾 -> 固定完整记录快照 -> 分批归纳合并 -> 结束总结
```

- 原始音频只用于当前异步声纹分析，不新增音频落盘。
- 新说话人中心使用完整语音段建立；1.5 秒短窗用于检测明显的声音变化。
- 编号在每次新会议时重置，不进行跨会议真实身份识别。名称来自用户手动设置。
- 默认最多 8 个编号；匹配有歧义、音频过短或同段有明显多说话人变化时标记待确认或“多人/不确定”。
- 当前属于逐段说话人归属，不是重叠声音分离。SenseVoice 增量文本没有词级时间戳，增量段按比例对应音频，归属是近似的。
- 区分效果受到短句、混音、音乐、麦克风和语言变化影响；三段公开样本验证不代表真实多人会议准确率。

## 纪要策略与数据

每场会议在 SQLite 中独立保存。`meetings` 存状态及两类纪要，`meeting_transcripts` 存完整发言、说话人及状态，
`meeting_speakers` 存手动名称。旧转写表增加可空 speaker 列，迁移保留已有记录。

实时纪要使用新增记录 + 上一版纪要增量更新，已归纳记录的说话人更改会触发重建。
生成开始时固定记录上界，生成期间的新发言留待下一次更新，避免长期追逐增长的转写。
最终总结从本场全部记录重新分批处理，不只总结最近 8 条对话或界面的最后 300 条。

每次最多提供约 14,000 UTF-8 字节的新转写，上一版压缩纪要最多保留 10,000 字节；每次调用默认最多输出 2,000 tokens。
长会议通过顺序归纳合并控制单次请求大小，压缩可能遗漏细节，完整转写始终独立保留并随导出附带。

模型返回结构化 JSON；明确决策和行动项必须带有效的 `[T编号]` 来源，无法匹配来源的项目不作为确认事项展示。
提示词要求区分建议、假设、否定和确认，不编造负责人及期限。结构校验不等于对总结内容的语义正确性保证。
纪要只使用会议记录，不将知识库资料或问答模型的建议自动当作会议决定。
本地声纹分析不上传音频；调用远程纪要 API 会发送本场相关转写及压缩纪要。

## 配置

`config/defaults.yaml`，或在 `copilot_settings.yaml` 中覆盖：

```yaml
meeting:
  live_interval_seconds: 30
  speaker_wait_seconds: 20
  summary_input_bytes: 14000
  summary_max_tokens: 2000
diarization:
  enabled: true
  backend: campplus
  device: auto
  max_speakers: 8
  similarity_threshold: 0.5
  ambiguity_margin: 0.06
  window_change_threshold: 0.25
```

`auto` 在有 CUDA 时使用 GPU，否则使用 CPU；相似度是声纹匹配分数，不是准确概率。
语音到字幕、问答和知识库仍走原链路；纪要使用独立后台任务，界面最多显示最近 300 条转写。

## 验证与演示

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.tmp/pytest
.\.venv\Scripts\python.exe demo.py --meeting
.\.venv\Scripts\python.exe tools/verify_speakers.py
.\.venv\Scripts\python.exe tools/verify_meeting_pipeline.py
# 配置 DEEPSEEK_API_KEY 后，可运行官方 API 合成会议测试：
.\.venv\Scripts\python.exe tools/verify_minutes_api.py
```

- 249 项项目测试通过，包括会议状态、暂停、收尾屏障、旧数据迁移、来源校验、长记录分批、快照、失败重试、界面、导出、环境密钥加载、持久凭据回退、配置误填校验及认证失败不重复请求。
- `demo.py --meeting` 的转写、说话人与纪要均为模拟数据。

![会议纪要演示（模拟数据）](meeting-demo.png)
