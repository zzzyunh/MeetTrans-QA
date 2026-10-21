import logging
import queue
import threading
import time
import uuid
from transcript import UtteranceAssembler, TranscriptHistory
from .context_builder import ContextBuilder
from .question_detector import QuestionDetector

log = logging.getLogger(__name__)


class IntelligencePipeline:
    def __init__(self, generator, settings, notify=lambda event: None, retriever=None, repository=None,
                 detector=None):
        self.generator, self.notify = generator, notify
        self.retriever, self.repository = retriever, repository
        self.settings = settings
        self.assembler = UtteranceAssembler(**settings["utterance"])
        self.history = TranscriptHistory(settings["conversation"]["max_turns"])
        q = settings["question_detection"]
        self.detector = detector or QuestionDetector(q["rule_accept_threshold"], q["rule_reject_threshold"])
        self.builder = ContextBuilder(settings["answer"].get("max_context_tokens", 6000))
        self._events = queue.Queue(maxsize=20)
        self._questions = queue.Queue(maxsize=20)
        self._jobs = queue.Queue(maxsize=2)
        self._closed = threading.Event()
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._active_id = None
        self._epoch = 0
        self._last_question = None
        self._threads = [threading.Thread(target=self._ingest, daemon=True, name="utterances"),
                         threading.Thread(target=self._detect, daemon=True, name="questions"),
                         threading.Thread(target=self._answer, daemon=True, name="answers")]
        for thread in self._threads:
            thread.start()

    @staticmethod
    def _latest_put(mailbox, item):
        while True:
            try:
                mailbox.put_nowait(item)
                return
            except queue.Full:
                try:
                    mailbox.get_nowait()
                    mailbox.task_done()
                except queue.Empty:
                    pass

    def submit(self, event):
        if event.final and not self._closed.is_set():
            self._latest_put(self._events, event)

    def _ingest(self):
        while not self._closed.is_set():
            try:
                event = self._events.get(timeout=.05)
            except queue.Empty:
                due = self.assembler.flush_due()
                if due:
                    self._utterance(due)
                continue
            try:
                for utterance in self.assembler.submit(event):
                    self._utterance(utterance)
            except Exception:
                log.exception("intelligence_ingest_failed")
            finally:
                self._events.task_done()

    def _utterance(self, utterance):
        conversation = self.history.snapshot()
        self.history.add(utterance.text)
        if self.settings["question_detection"]["enabled"]:
            self._latest_put(self._questions, (utterance.text, conversation, self._epoch))

    def _detect(self):
        while not self._closed.is_set():
            try:
                question, conversation, epoch = self._questions.get(timeout=.05)
            except queue.Empty:
                continue
            try:
                start = time.perf_counter()
                detection = self.detector.detect(question)
                log.info("question_detect_ms=%.1f detector=%s score=%.2f", (time.perf_counter()-start)*1000,
                         detection.detector, detection.confidence)
                if detection.is_question and self.settings["answer"]["enabled"]:
                    self._schedule(detection.normalized_question or question, conversation, epoch=epoch)
            except Exception:
                log.exception("question_detection_failed")
            finally:
                self._questions.task_done()

    def ask(self, question):
        if question.strip() and not self._closed.is_set():
            self._last_question = question.strip()
            self._schedule(question.strip(), self.history.snapshot())

    def _schedule(self, question, conversation, epoch=None):
        with self._lock:
            if self._closed.is_set() or (epoch is not None and epoch != self._epoch):
                return
            self._cancel.set()
            self._cancel = threading.Event()
            self._active_id = str(uuid.uuid4())
            self._last_question = question
            job = (question, conversation, self._active_id, self._cancel)
            self._latest_put(self._jobs, job)
            self.notify({"kind": "start", "id": self._active_id, "question": question})

    def stop(self):
        with self._lock:
            self._epoch += 1
            self._cancel.set()
            self._active_id = None
            while True:
                try:
                    self._jobs.get_nowait()
                    self._jobs.task_done()
                except queue.Empty:
                    break
            self.notify({"kind": "stopped"})

    def regenerate(self):
        if self._last_question:
            self.ask(self._last_question)

    def _emit(self, job_id, kind, **payload):
        with self._lock:
            if job_id == self._active_id and not self._cancel.is_set():
                self.notify({"kind": kind, "id": job_id, **payload})

    def _answer(self):
        while not self._closed.is_set():
            try:
                job = self._jobs.get(timeout=.05)
            except queue.Empty:
                continue
            try:
                question, conversation, job_id, cancel = job
                if cancel.is_set():
                    continue
                chunks = []
                if self.retriever and self.settings["rag"]["enabled"]:
                    try:
                        chunks = self.retriever.retrieve(question, top_k=self.settings["rag"]["top_k"])
                    except Exception:
                        log.exception("rag_failed_using_preset_context")
                        self._emit(job_id, "warning", text="Knowledge retrieval failed; using preset context.")
                if cancel.is_set():
                    continue
                request = self.builder.build(question, persona_context=self.settings["context"]["persona"],
                    session_context=self.settings["context"]["session"], conversation=conversation,
                    retrieved_chunks=chunks, response_language=self.settings["answer"]["language"],
                    target_length=self.settings["answer"]["target_length"])
                self._emit(job_id, "sources", sources=request.retrieved_chunks)
                result = self.generator.generate(request, lambda token, identity=job_id: self._emit(identity, "chunk", text=token), cancel)
                if result:
                    with self._lock:
                        if cancel.is_set() or job_id != self._active_id:
                            continue
                        self.history.add(question, "question")
                        self.history.add(result.answer, "answer")
                        if self.repository:
                            self.repository.save_answer(question, result)
                        self._emit(job_id, "done", result=result)
            except Exception as exc:
                log.error("answer_failed type=%s", type(exc).__name__)
                if len(job) == 4:
                    self._emit(job[2], "error", text=f"Answer failed: {type(exc).__name__}. Check API settings and connectivity.")
            finally:
                self._jobs.task_done()

    def metrics(self):
        return {"events": self._events.qsize(), "questions": self._questions.qsize(), "jobs": self._jobs.qsize()}

    def close(self):
        self._closed.set()
        self.stop()
        for thread in self._threads:
            thread.join(timeout=2)
