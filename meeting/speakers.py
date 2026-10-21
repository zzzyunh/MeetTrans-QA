"""Independent speaker embeddings + bounded online clustering, inspired by WLK's separate diarization path."""
import logging
import threading
import time
import numpy as np
from events import TranscriptAudio, SpeakerAssignment

log = logging.getLogger(__name__)


class CampPlusEmbeddings:
    def __init__(self, device="auto"):
        self.device = device
        self.model = None

    def embed(self, audio):
        if self.model is None:
            import torch
            from model_manager import apply_cache_env
            apply_cache_env()
            from funasr import AutoModel
            device = self.device
            if device == "auto":
                device = "cuda:0" if torch.cuda.is_available() else "cpu"
            self.model = AutoModel(model="cam++", device=device, disable_update=True,
                                   disable_pbar=True, disable_log=True)
            log.info("speaker_model_loaded device=%s", device)
        result = self.model.generate(input=np.asarray(audio,dtype=np.float32), fs=16000,
                                     disable_pbar=True, disable_log=True)
        vector = result[0]["spk_embedding"]
        return vector.detach().float().cpu().numpy().reshape(-1)


class OnlineSpeakerClusters:
    def __init__(self, threshold=.5, margin=.06, max_speakers=8):
        self.threshold, self.margin, self.maximum = threshold, margin, max_speakers
        self.centroids = []

    def predict(self, vector):
        vector = np.asarray(vector,dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if not self.centroids or norm<1e-8 or not np.isfinite(vector).all():
            return None
        scores = np.asarray([float(v @ (vector/norm)) for v in self.centroids])
        order = np.argsort(-scores)
        if scores[order[0]]<self.threshold+self.margin:
            return None
        if len(order)>1 and scores[order[0]]-scores[order[1]]<self.margin:
            return None
        return f"speaker_{int(order[0])+1}"

    def assign(self, vector):
        vector = np.asarray(vector,dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if not np.isfinite(vector).all() or norm < 1e-8:
            return None, 0.
        vector = vector / norm
        if not self.centroids:
            self.centroids.append(vector.copy())
            return "speaker_1", 1.
        scores = np.asarray([float(v @ vector) for v in self.centroids])
        order = np.argsort(-scores)
        index = int(order[0])
        best = float(scores[index])
        if best < self.threshold:
            if len(self.centroids) >= self.maximum:
                return None, max(0.,best)
            self.centroids.append(vector.copy())
            return f"speaker_{len(self.centroids)}", 1.
        if len(order)>1 and best-float(scores[order[1]]) < self.margin:
            return None, best
        center = .9*self.centroids[index] + .1*vector
        self.centroids[index] = center/max(float(np.linalg.norm(center)),1e-8)
        return f"speaker_{index+1}", best


class SpeakerAnnotator:
    def __init__(self, dispatcher, settings, backend=None):
        self.dispatcher, self.settings = dispatcher, settings
        self.backend = backend or CampPlusEmbeddings(settings.get("device","auto"))
        self.active = False
        self.epoch = 0
        self.disabled_reason = ""
        self._lock = threading.RLock()
        self._clusters = None
        self._meeting_id = None
        self._subscription = dispatcher.subscribe(TranscriptAudio,self._handle,capacity=16)

    def start(self, meeting_id=None):
        with self._lock:
            self.epoch += 1
            self._meeting_id = meeting_id
            self.active = bool(self.settings.get("enabled",True))
            self.disabled_reason = ""
            self._clusters = OnlineSpeakerClusters(self.settings.get("similarity_threshold",.5),
                self.settings.get("ambiguity_margin",.06),self.settings.get("max_speakers",8))

    def stop(self):
        with self._lock:
            self.active = False

    def _handle(self, event):
        with self._lock:
            if event.meeting_id is not None and event.meeting_id!=self._meeting_id:
                return
            if not self.active or self.disabled_reason:
                self.dispatcher.publish(SpeakerAssignment(event.event_id,None,status="disabled"))
                return
            epoch, clusters = self.epoch,self._clusters
        try:
            audio = np.asarray(event.audio,dtype=np.float32).reshape(-1)
            if event.sample_rate != 16000:
                raise ValueError("Speaker audio must use 16 kHz")
            step = int(1.5*16000)
            vectors = []
            for offset in range(0,len(audio),step):
                window = audio[offset:offset+step]
                if len(window)<16000 or float(np.sqrt(np.mean(window**2)))<.003:
                    continue
                vector = np.asarray(self.backend.embed(window),dtype=np.float32)
                vectors.append(vector/max(float(np.linalg.norm(vector)),1e-8))
            known = {label for vector in vectors if (label:=clusters.predict(vector))}
            # Short-window embeddings are used only as a change detector. New
            # identities are formed from the complete VAD segment, which is much
            # more stable than creating a centroid from every 1.5 s window.
            changed = len(vectors)>1 and float(np.min(np.asarray(vectors)@np.asarray(vectors).T))<self.settings.get("window_change_threshold",.25)
            if len(known)>1 or changed:
                result = SpeakerAssignment(event.event_id,None,status="mixed")
            elif vectors:
                label,score = clusters.assign(self.backend.embed(audio))
                result = SpeakerAssignment(event.event_id,label,score,"assigned" if label else "unknown")
            else:
                result = SpeakerAssignment(event.event_id,None,status="unknown")
        except Exception as exc:
            log.exception("speaker_analysis_failed")
            with self._lock:
                if epoch==self.epoch:
                    self.disabled_reason = f"说话人模型不可用：{type(exc).__name__}；本场暂不区分，开始新会议后重试。"
            result = SpeakerAssignment(event.event_id,None,status="unavailable")
        with self._lock:
            if epoch==self.epoch:
                self.dispatcher.publish(result)

    def wait_idle(self, timeout=20):
        deadline = time.monotonic()+timeout
        while self._subscription.queue.unfinished_tasks and time.monotonic()<deadline:
            time.sleep(.02)
        return not self._subscription.queue.unfinished_tasks
