import json,wave,numpy as np
from faster_whisper import WhisperModel
m=WhisperModel("large-v3",device="cpu",compute_type="int8",cpu_threads=4)
w=wave.open("audio.wav");a=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
P="مصاحبه ایران اینترنشنال با سعید قاسمی‌نژاد، مدیر پروژه شکوفایی ایران، درباره تحریم‌ها، تورم، ریال، اسکات بسنت، ترامپ، تغییر رژیم جمهوری اسلامی، اسرائیل و ونزوئلا."
segs,_=m.transcribe(a,language="fa",beam_size=5,vad_filter=False,word_timestamps=True,condition_on_previous_text=False)
out=[]
for s in segs:
    out.append({"start":s.start,"end":s.end,"text":s.text.strip(),"words":[[round(x.start,2),round(x.end,2),x.word] for x in s.words]})
    print(f"{s.start:6.1f}-{s.end:6.1f} {s.text.strip()}",flush=True)
json.dump(out,open("words.json","w"),ensure_ascii=False)
