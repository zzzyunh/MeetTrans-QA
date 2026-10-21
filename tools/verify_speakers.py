"""Real CAM++ smoke test using the model publisher's bundled public examples."""
import json
import sys
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    import numpy as np
    import soundfile as sf
    from model_manager import apply_cache_env
    apply_cache_env()
    from meeting.speakers import CampPlusEmbeddings, OnlineSpeakerClusters
    backend = CampPlusEmbeddings()
    clusters = OnlineSpeakerClusters()
    # Loading also downloads the publisher's three demonstration recordings.
    backend.embed(np.random.default_rng(0).normal(0,.02,32000).astype("float32"))
    model_dir = Path(backend.model.kwargs["model_path"])
    results,vectors,audios = [],[],[]
    for name in ("speaker1_a_cn_16k.wav","speaker1_b_cn_16k.wav","speaker2_a_cn_16k.wav"):
        path = next(model_dir.rglob(name))
        audio,rate = sf.read(path,dtype="float32")
        assert rate==16000
        if audio.ndim>1:
            audio = audio.mean(axis=1)
        audios.append(audio)
        start = time.monotonic()
        vector = backend.embed(audio)
        vectors.append(vector / np.linalg.norm(vector))
        label,similarity = clusters.assign(vector)
        results.append({"sample":name,"speaker":label,"similarity":similarity,
                        "elapsed_ms":round((time.monotonic()-start)*1000,1)})
    from events import EventDispatcher,TranscriptAudio,SpeakerAssignment
    from meeting.speakers import SpeakerAnnotator
    from config.settings import load_settings
    dispatcher = EventDispatcher()
    annotator = SpeakerAnnotator(dispatcher,load_settings()["diarization"],backend)
    annotations = []
    dispatcher.subscribe(SpeakerAssignment,annotations.append)
    annotator.start()
    for i,audio in enumerate(audios):
        dispatcher.publish(TranscriptAudio(str(i),audio))
    dispatcher.wait_idle()
    dispatcher.close()
    report = {"device":backend.model.kwargs.get("device"),"results":results,
              "pairwise_cosine":(np.asarray(vectors)@np.asarray(vectors).T).tolist(),
              "windowed_pipeline":[{"sample":int(r.event_id),"speaker":r.speaker,"status":r.status} for r in annotations],
              "scope":"Three publisher examples only; not a real-meeting diarization benchmark."}
    output = ROOT / "docs/speaker-smoke.json"
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    assert results[0]["speaker"]==results[1]["speaker"]
    assert results[0]["speaker"]!=results[2]["speaker"]
    assert len(annotations)==3
    assert annotations[0].speaker==annotations[1].speaker and annotations[0].speaker
    assert annotations[0].speaker!=annotations[2].speaker and annotations[2].speaker


if __name__=="__main__":
    main()
