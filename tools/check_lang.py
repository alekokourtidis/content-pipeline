import json,os,re,shutil,subprocess
R=os.path.expanduser("~/trial-reel-engine"); words=set(w.strip().lower() for w in open("/usr/share/dict/words",errors="ignore"))
for cat in("anatomy","diagrams"):
    d=f"{R}/stickers/library/{cat}"
    for f in sorted(os.listdir(d)):
        if not f.endswith(".png"): continue
        p=f"{d}/{f}"
        try: out=json.loads(subprocess.run([f"{R}/tools/ocr",p],capture_output=True,text=True,timeout=60).stdout)
        except Exception: continue
        txt=" ".join(list(out.values())[0]); toks=[t.lower() for t in re.findall(r"[^\W\d_]{4,}",txt)]
        if len(toks)<3: continue
        r=sum(t in words or t.rstrip("s") in words for t in toks)/len(toks)
        if r<0.3:
            os.makedirs(f"{R}/stickers/rejected/{cat}",exist_ok=True); shutil.move(p,f"{R}/stickers/rejected/{cat}/{f}"); print("non-English ->rejected",cat,f,round(r,2),toks[:6])
