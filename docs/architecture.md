# 架构

```text
WASAPI / microphone -> existing VAD -> existing ASR process
    -> final TranscriptEvent (after overlap dedup and language/noise filtering)
        -> bounded legacy subtitle/translation subscriber
            -> existing SubtitleOverlay / SubtitleWindow
            -> original TranscriptWriter
            -> bounded translation executor (8 workers + 50 pending)
            -> separate extra-language executor (4 workers + 20 pending)
        -> bounded SQLite transcript subscriber
        -> IntelligencePipeline.submit
            -> ingest mailbox (20)
            -> UtteranceAssembler (punctuation/silence/length/duration/source boundary)
            -> question mailbox (20)
            -> deterministic EN/ZH rules + optional cached LLM classifier
            -> latest answer mailbox (2)
            -> hybrid retriever + preset/recent context + prompt budget
            -> separate OpenAI-compatible streaming client
            -> Qt signal bridge -> AnswerOverlay
```

## 隔离与兼容

EventDispatcher 使用每订阅者独立的有界队列，publish 不执行业务回调、不等待网络。
现有字幕和 TXT 记录/翻译保留一个兼容订阅者，保证原文先于译文登记，避免竞争和重复翻译。
问答与 SQLite 存储订阅者独立；问答异常不传播到原有 Audio/ASR/字幕服务。
main.py 保留现有运行控制；新增业务位于 events/transcript/intelligence/rag/llm/runtime/ui。
未大规模移动原始文件，audio_capture.py、vad_processor.py、ASR 后端和 worker 未改写。

## 时间与取消

TranscriptEvent 的 start/end 使用主进程 monotonic 时钟；完整音频段以段时长回推起点。
增量已提交语句没有上游词级时间戳，使用提交时刻作为 start=end，不能用于精确音频对齐。
Assembler 使用独立到达时间计时器，末尾没有下一段音频时也能静默 flush。
新问题取消旧任务，停止/清空使旧回答 ID 失效；分类任务通过 epoch 过滤过期结果。
网络阻塞期间不能强制中断同步 socket 读取，逻辑取消立即停止展示，底层连接在下一条数据或超时后释放。
重试只发生在流式输出开始前，避免重试后重复显示回答。

## RAG

默认 multilingual-e5-small，首次索引或检索时延迟加载。
embedding.device 默认 auto，有可用 CUDA 时使用 GPU，否则使用 CPU；也可显式指定 cuda/cpu。
文档与问题编码使用该设备，NumPy 向量搜索和 SQLite 关键词搜索仍在 CPU 执行。
仅切换计算设备不改变模型 fingerprint，不需要重建已有索引。
PDF 分页；DOCX 保留标题和表格；Markdown 保留标题；TXT 使用 UTF-8。
每段保留文档 ID、名称、页码和章节，700 字符分块、120 字符重叠。
SQLite 保存元数据和向量，FTS5 保存分词文本；中文通过 bigram 索引和查询。
NumPy 使用余弦相似度；0.5 以下向量相似度映射为零，以上映射到 [0,1]。
FTS5 BM25 对本次命中项归一化，两路 0.75/0.25 加权，低于 0.35 不提供证据。
阈值是初始值，需结合用户资料评估；未做真实语义评测时不能保证所有无关问题均被过滤。
重建索引先完成加载/嵌入，再事务替换原文档，失败时旧索引继续可用。
保存 embedding model fingerprint，阻止混用不同模型向量。

## 界面与当前记忆

主页面与原控制面板使用共享白色主题 ui/theme.py。
两种悬浮字幕支持悬停复制原文、译文、双语文本，以及将原文填入主页面的主动提问入口。
主动提问只准备输入，用户编辑并提交后才调用回答模型。
简洁字幕条悬停期间保持可见文本并暂停自动隐藏，移开后显示最新内容。

当前 TranscriptHistory 是最多 8 条的内存记录，包含发言、问题和回答，不是 8 组问答。
Persona/Session 由用户填写并持久化；历史数据库目前不用于自动恢复或检索会议记忆。
会议实时纪要与结束总结已独立实现；将结构化决策作为问答记忆、跨会话记忆、基于上下文的检索查询改写尚未实现。

## 会议纪要与说话人

新增 meeting/ 保存会议生命周期、纪要生成和说话人分析，与实时问答独立。
会议转写直接消费 TranscriptEvent，不依赖问题检测或短期 8 条历史。
临时音频通过 TranscriptAudio 的独立有界订阅队列进入 CAM++，SpeakerAssignment 异步更新会议记录和字幕历史。
新会议和结束会议通过 ASR 队列屏障划定边界，先完成已排队识别及末尾 VAD 收尾，再完成会议状态切换。
纪要使用固定记录快照，进行中增量更新、结束时从完整逐字稿分批合并；Qt 定时合并界面更新，列表最多显示 300 条。
会议纪要是独立的持久化输出，尚未自动注入实时问答上下文，也不等同于跨会话 Agent 记忆。
配置、来源、局限与验收范围见 meetings.md。

## 存储与配置

data/app.db 包含 documents/chunks/sessions/transcripts/qa_events 和 FTS5；WAL 模式。
TXT 会话记录保留上游格式。数据库/模型/日志/运行配置均为本地文件，Git 忽略。
新回答/分类 API 密钥仅从环境变量获取；翻译默认配置同样改为环境变量。
原模型编辑器仍支持在被忽略的 user_settings.json 中保存用户模型设置。
调用远程回答/分类 API 时会传送对应上下文/问题；本地嵌入模型不上传知识库全文。
