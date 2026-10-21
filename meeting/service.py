import logging
import threading
import time
import httpx
from config.settings import APIKeyConfigurationError
from events import SpeakerAssignment
from .repository import MeetingRepository
from .summary import MinutesFormatError

log = logging.getLogger(__name__)


def summary_failure_message(exc):
    if isinstance(exc,(APIKeyConfigurationError,MinutesFormatError)):
        reason = str(exc)
    elif isinstance(exc,httpx.HTTPStatusError):
        code = exc.response.status_code
        reason = {401:"API 密钥验证失败，请检查密钥。",403:"API 访问被拒绝，请检查权限或账户状态。",
                  402:"API 账户余额不足。",429:"API 请求过于频繁，请稍后重试。"}.get(code,f"API 服务返回 HTTP {code}，请稍后重试。")
    elif isinstance(exc,(httpx.TimeoutException,TimeoutError)):
        reason = "API 请求超时，请检查网络或调高超时时间后重试。"
    elif isinstance(exc,httpx.TransportError):
        reason = "无法连接 API 服务，请检查网络和 API 地址。"
    else:
        reason = f"处理异常（{type(exc).__name__}），请查看日志后重试。"
    return "纪要生成失败："+reason+" 转写已保存，可重新生成。"


class MeetingService:
    def __init__(self, database, generator, settings, notify=lambda:None, speakers=None):
        self.repository = MeetingRepository(database)
        self.repository.recover()
        self.generator,self.settings,self.notify,self.speakers = generator,settings,notify,speakers
        self.current_id = None
        self._accepting = False
        self._started_at = 0
        self._closed = threading.Event()
        self._condition = threading.Condition(threading.RLock())
        self._live_requested = False
        self._final_requested = None
        self._last_live_seq = 0
        self._live_inflight_end = 0
        self._last_revision = -1
        self._rebuild = False
        self._next_live = time.monotonic()+settings.get("live_interval_seconds",30)
        self.status = "开始会议后，自动保存转写并生成实时纪要。"
        self._worker = threading.Thread(target=self._run,daemon=True,name="meeting-minutes")
        self._worker.start()

    def start(self, title=""):
        with self._condition:
            current = self.repository.get(self.current_id) if self.current_id else None
            if current and current["state"] in ("recording","paused","pausing","finishing"):
                raise ValueError("请先结束当前会议")
            self.current_id = self.repository.create(title.strip()[:100] or time.strftime("会议 %Y-%m-%d %H:%M"))
            self._accepting = True
            self._started_at = time.time()
            self._live_requested = False
            self._last_live_seq,self._last_revision = 0,-1
            self._live_inflight_end = 0
            self._rebuild = False
            self._next_live = time.monotonic()+self.settings.get("live_interval_seconds",30)
            if self.speakers:
                self.speakers.start(self.current_id)
            self.status = "会议进行中 · 转写自动保存，实时纪要定期更新"
            self.notify()
            return self.current_id

    def handle(self, event):
        with self._condition:
            if self._closed.is_set() or not self.current_id:
                return
            if isinstance(event,SpeakerAssignment):
                if self.repository.assign(self.current_id,event):
                    row = next(iter(self.repository.rows_for_event(self.current_id,event.event_id)),None)
                    if row and row["seq"]<=max(self._last_live_seq,self._live_inflight_end):
                        self._rebuild = True
                    self.notify()
                return
            if (self._accepting and event.final and event.created_at>=self._started_at and
                    (event.meeting_id is None or event.meeting_id==self.current_id)):
                if self.repository.append(self.current_id,event):
                    self.notify()
                    self._condition.notify_all()

    def begin_capture_stop(self, final=True):
        with self._condition:
            if not self.current_id:
                return None
            current = self.repository.get(self.current_id)
            if current["state"] not in ("recording","paused"):
                raise ValueError("当前会议无法执行此操作")
            self.repository.state(self.current_id,"finishing" if final else "pausing")
            self.status = "正在收尾：等待最后一段识别完成…"
            self.notify()
            return self.current_id

    def capture_stopped(self, meeting_id, final=True):
        with self._condition:
            if meeting_id!=self.current_id or self._closed.is_set():
                return
            self._accepting = False
            if final:
                self.repository.end_capture(meeting_id)
                self._final_requested = meeting_id
                self.status = "正在生成结束总结，完整转写已保存…"
            else:
                self.repository.state(meeting_id,"paused")
                self.status = "会议已暂停 · 可继续或结束并总结"
            self.notify()
            self._condition.notify_all()

    def resume(self):
        with self._condition:
            current = self.repository.get(self.current_id) if self.current_id else None
            if not current or current["state"]!="paused":
                raise ValueError("没有可继续的暂停会议")
            self.repository.state(self.current_id,"recording")
            self._started_at = time.time()
            self._accepting = True
            self.status = "会议已继续"
            self.notify()

    def abort_capture(self, meeting_id, reason):
        with self._condition:
            self.repository.state(meeting_id,"interrupted")
            if meeting_id==self.current_id:
                self._accepting = False
                if self.speakers:
                    self.speakers.stop()
            self.status = "采集收尾失败，已保存现有转写："+reason
            self.notify()

    def request_live(self):
        with self._condition:
            if self.current_id:
                self._live_requested = True
                self._rebuild = True
                self._condition.notify_all()

    def retry_final(self, meeting_id):
        with self._condition:
            current = self.repository.get(meeting_id)
            if not current or current["state"] not in ("completed","interrupted"):
                raise ValueError("会议结束后可重新生成总结")
            self._final_requested = meeting_id
            self._condition.notify_all()

    def rename(self, meeting_id, speaker, name):
        with self._condition:
            self.repository.rename(meeting_id,speaker,name)
            if meeting_id==self.current_id:
                self._rebuild = True
            self.notify()

    def snapshot(self, meeting_id=None):
        meeting_id = meeting_id or self.current_id
        meeting = self.repository.get(meeting_id) if meeting_id else None
        status = self.status
        if meeting and meeting_id!=self.current_id:
            status = "历史会议 · 已保存转写，可导出或重新生成总结"
        return {"meetings":self.repository.list(),"meeting":meeting,
                "rows":self.repository.recent(meeting_id) if meeting else [],
                "count":self.repository.counts(meeting_id)[0] if meeting else 0,
                "speakers":self.repository.speakers(meeting_id) if meeting else {},
                "current_id":self.current_id,"status":status,
                "speaker_warning":self.speakers.disabled_reason if self.speakers else ""}

    def _run(self):
        while not self._closed.is_set():
            with self._condition:
                self._condition.wait(timeout=.5)
                if self._closed.is_set():
                    break
                final_id = self._final_requested
                if final_id:
                    self._final_requested = None
                    meeting_id,final,after,previous = final_id,True,0,""
                else:
                    if not self.current_id:
                        continue
                    current = self.repository.get(self.current_id)
                    count,_ = self.repository.counts(self.current_id)
                    manual = self._live_requested
                    due = time.monotonic()>=self._next_live
                    if (current["state"] not in ("recording","paused") or not count or
                            (not manual and (not due or current["revision"]==self._last_revision))):
                        continue
                    meeting_id,final = self.current_id,False
                    after = 0 if self._rebuild else self._last_live_seq
                    previous = "" if self._rebuild else current["live_summary"]
                    self._live_requested = False
                    self._rebuild = False
                current = self.repository.get(meeting_id)
                revision = current["revision"]
                upper = self.repository.counts(meeting_id)[1]
                if not final:
                    self._live_inflight_end = upper
            try:
                if final and self.speakers:
                    self.speakers.wait_idle(timeout=self.settings.get("speaker_wait_seconds",20))
                    subscription = getattr(self,"subscription",None)
                    deadline = time.monotonic()+5
                    while subscription and subscription.queue.unfinished_tasks and time.monotonic()<deadline:
                        if self._closed.wait(.02):
                            break
                summary,last_seq = self.generator.generate(self.repository,meeting_id,after=after,
                    previous=previous,upto=upper,cancelled=self._closed.is_set)
                with self._condition:
                    if self._closed.is_set():
                        break
                    self.repository.save_summary(meeting_id,summary,final)
                    if final:
                        self.repository.state(meeting_id,"completed")
                        if meeting_id==self.current_id and self.speakers:
                            self.speakers.stop()
                        if meeting_id==self.current_id:
                            self.status = "结束总结已保存 · 可复制、导出或开始下一场会议"
                    elif meeting_id==self.current_id:
                        self._last_live_seq,self._last_revision = last_seq,revision
                        self._live_inflight_end = 0
                        if self.repository.get(meeting_id)["state"] in ("recording","paused"):
                            self.status = "实时纪要已更新 · "+time.strftime("%H:%M:%S")
                    self._next_live = time.monotonic()+self.settings.get("live_interval_seconds",30)
                    self.notify()
            except Exception as exc:
                if self._closed.is_set():
                    break
                log.exception("meeting_summary_failed")
                with self._condition:
                    message = summary_failure_message(exc)
                    self.repository.error(meeting_id,message)
                    if final:
                        self.repository.state(meeting_id,"completed")
                        if meeting_id==self.current_id and self.speakers:
                            self.speakers.stop()
                    if meeting_id==self.current_id:
                        self.status = message
                    self._live_inflight_end = 0
                    self._rebuild = True
                    self._next_live = time.monotonic()+self.settings.get("live_interval_seconds",30)
                    self.notify()

    def close(self):
        self._closed.set()
        with self._condition:
            self._condition.notify_all()
            if self.current_id:
                current = self.repository.get(self.current_id)
                if current and current["state"] in ("recording","paused","pausing","finishing"):
                    self.repository.state(self.current_id,"interrupted")
        self._worker.join(timeout=.2)
