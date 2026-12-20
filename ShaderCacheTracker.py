import os,json,time,threading,queue,tkinter as tk
from pathlib import Path
from tkinter import ttk,messagebox
from datetime import datetime

APP="Shader Cache Tracker"
POLL=3

def roots():
    l=Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData/Local"))
    a=Path(os.environ.get("APPDATA",Path.home()/"AppData/Roaming"))
    h=Path.home()
    candidates=[l/"D3DSCache",l/"NVIDIA/DXCache",l/"NVIDIA/GLCache",l/"NVIDIA Corporation/NV_Cache",
                h/"AppData/LocalLow/NVIDIA/DXCache",h/"AppData/LocalLow/NVIDIA/PerDriverVersion/DXCache",a/"NVIDIA/ComputeCache"]
    return list(dict.fromkeys(p.resolve() for p in candidates if p.is_dir()))

def scan(rs):
    out={}
    for r in rs:
        for base,ds,fs in os.walk(r):
            ds[:]=[d for d in ds if d!="System Volume Information"]
            for f in fs:
                p=Path(base)/f
                try:
                    s=p.stat()
                    if p.is_file(): out[str(p.resolve())]=[s.st_size,s.st_mtime_ns]
                except OSError: pass
    return out

def human(n):
    for u in ("B","KB","MB","GB"):
        if n<1024 or u=="GB": return f"{n:.1f} {u}"
        n/=1024

class App:
 def __init__(self,root):
    self.root=root; root.title(APP); root.geometry("1080x700"); root.minsize(850,550)
    self.rs=roots(); self.dbdir=Path(os.environ.get("LOCALAPPDATA",Path.home()))/"ShaderCacheTracker"
    self.dbdir.mkdir(parents=True,exist_ok=True); self.dbfile=self.dbdir/"games.json"
    try: self.games=json.loads(self.dbfile.read_text(encoding="utf-8"))
    except Exception: self.games={}
    self.q=queue.Queue(); self.stop=threading.Event(); self.worker=None; self.active=None
    self.name=tk.StringVar(); self.status=tk.StringVar(value="نام بازی را وارد کن و شروع را بزن.")
    self.ui(); self.refresh(); root.after(200,self.events); root.protocol("WM_DELETE_WINDOW",self.close)
 def save(self):
    t=self.dbfile.with_suffix(".tmp"); t.write_text(json.dumps(self.games,ensure_ascii=False,indent=2),encoding="utf-8"); t.replace(self.dbfile)
 def ui(self):
    top=ttk.Frame(self.root,padding=12); top.pack(fill="x")
    ttk.Label(top,text="نام بازی:").pack(side="left")
    ttk.Entry(top,textvariable=self.name,width=32).pack(side="left",padx=8)
    self.start=ttk.Button(top,text="▶ شروع ثبت کش",command=self.begin); self.start.pack(side="left",padx=4)
    self.end=ttk.Button(top,text="■ پایان و ذخیره",command=self.finish,state="disabled"); self.end.pack(side="left",padx=4)
    ttk.Label(self.root,text="نام بازی را وارد کن، شروع را بزن، بازی کن و بعد از خروج از بازی پایان را بزن. فایل‌های جدید و تغییرکرده در این بازه ثبت می‌شوند.",wraplength=1000).pack(anchor="w",padx=14,pady=(0,10))
    pan=ttk.Panedwindow(self.root,orient="horizontal"); pan.pack(fill="both",expand=True,padx=12,pady=6)
    left=ttk.Frame(pan,padding=6); right=ttk.Frame(pan,padding=6); pan.add(left,weight=1); pan.add(right,weight=2)
    ttk.Label(left,text="بازی‌های ذخیره‌شده",font=("Segoe UI",11,"bold")).pack(anchor="w")
    self.lst=tk.Listbox(left,font=("Segoe UI",10),exportselection=False); self.lst.pack(fill="both",expand=True,pady=6); self.lst.bind("<<ListboxSelect>>",self.select)
    ttk.Button(left,text="باز کردن پوشه کش",command=self.open_folder).pack(fill="x",pady=3)
    ttk.Button(left,text="حذف کش‌های این بازی",command=self.delete_game).pack(fill="x",pady=3)
    ttk.Label(right,text="فایل‌های کش بازی انتخاب‌شده",font=("Segoe UI",11,"bold")).pack(anchor="w")
    self.tree=ttk.Treeview(right,columns=("path","size","date"),show="headings")
    for c,t,w in (("path","مسیر فایل کش",620),("size","حجم",90),("date","آخرین تغییر",150)):
        self.tree.heading(c,text=t); self.tree.column(c,width=w)
    self.tree.pack(fill="both",expand=True,pady=6)
    ttk.Label(self.root,textvariable=self.status,relief="sunken",anchor="w",padding=7).pack(fill="x",side="bottom")
 def begin(self):
    n=self.name.get().strip()
    if not n: messagebox.showwarning("نام بازی","اسم بازی را وارد کن."); return
    if self.worker and self.worker.is_alive(): return
    self.rs=roots()
    if not self.rs: messagebox.showerror("خطا","مسیر کش شناخته‌شده‌ای پیدا نشد."); return
    self.active=n; self.stop.clear(); self.start.config(state="disabled"); self.end.config(state="normal")
    self.status.set(f"در حال ثبت کش برای «{n}»..."); self.worker=threading.Thread(target=self.monitor,daemon=True); self.worker.start()
 def monitor(self):
    before=scan(self.rs); started=time.time(); self.q.put(("started",None))
    self.stop.wait()
    after=scan(self.rs); changes=[{"path":p,"size":v[0],"mtime_ns":v[1]} for p,v in after.items() if before.get(p)!=v]
    self.q.put(("done",(changes,started,time.time())))
 def finish(self):
    if self.worker and self.worker.is_alive():
        self.end.config(state="disabled"); self.status.set("در حال اسکن نهایی کش‌ها..."); self.stop.set()
 def events(self):
    try:
     while True:
      kind,data=self.q.get_nowait()
      if kind=="started": self.status.set(f"ثبت تغییرات کش برای «{self.active}» فعال است.")
      else:
       changes,st,en=data; n=self.active
       if changes:
        e=self.games.setdefault(n,{"files":{},"sessions":[]})
        for x in changes: e.setdefault("files",{})[x["path"]]={"size":x["size"],"mtime_ns":x["mtime_ns"]}
        e.setdefault("sessions",[]).append({"started":st,"ended":en,"file_count":len(changes)})
        self.save(); self.status.set(f"{len(changes)} فایل کش برای «{n}» ذخیره شد.")
       else: self.status.set(f"در بازه «{n}» فایل کش جدید یا تغییرکرده‌ای پیدا نشد.")
       self.active=None; self.start.config(state="normal"); self.end.config(state="disabled"); self.refresh(n if changes else None)
    except queue.Empty: pass
    self.root.after(200,self.events)
 def names(self): return sorted(self.games,key=str.casefold)
 def refresh(self,select=None):
    ns=self.names(); self.lst.delete(0,"end")
    for n in ns: self.lst.insert("end",f"{n}  ({len(self.games[n].get('files',{}))} فایل)")
    if select in ns:
        i=ns.index(select); self.lst.selection_set(i); self.select()
 def selected(self):
    s=self.lst.curselection(); ns=self.names()
    return ns[s[0]] if s and s[0]<len(ns) else None
 def select(self,_=None):
    self.tree.delete(*self.tree.get_children()); n=self.selected()
    if not n:return
    for p,x in sorted(self.games[n].get("files",{}).items()):
        exists=Path(p).is_file(); size=human(x.get("size",0)) if exists else "حذف‌شده"
        ts=x.get("mtime_ns",0)/1e9; date=datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else "-"
        self.tree.insert("","end",values=(p,size,date))
    self.status.set(f"«{n}» — {len(self.games[n].get('files',{}))} فایل ثبت‌شده.")
 def open_folder(self):
    n=self.selected()
    if not n: messagebox.showinfo("انتخاب بازی","یک بازی را انتخاب کن."); return
    p=next((Path(x).parent for x in self.games[n].get("files",{}) if Path(x).exists()),None)
    if not p: messagebox.showinfo("پوشه موجود نیست","فایل کش موجودی برای این بازی پیدا نشد."); return
    os.startfile(str(p))
 def delete_game(self):
    n=self.selected()
    if not n: messagebox.showinfo("انتخاب بازی","یک بازی را انتخاب کن."); return
    fs=self.games[n].get("files",{})
    if not messagebox.askyesno("حذف کش بازی",f"فایل‌های کش ثبت‌شده برای «{n}» واقعاً از دیسک پاک شوند؟\nتعداد: {len(fs)}\nفایل مشترک با بازی دیگر حفظ می‌شود."): return
    shared=set()
    for other,e in self.games.items():
        if other!=n: shared.update(e.get("files",{}))
    allowed=[p for p in fs if p not in shared]; valid=[r.resolve() for r in roots()]
    deleted=missing=failed=0
    for p in allowed:
        try:
            q=Path(p).resolve()
            if not any(q==r or r in q.parents for r in valid): failed+=1
            elif q.is_file(): q.unlink(); deleted+=1
            else: missing+=1
        except OSError: failed+=1
    kept=len(fs)-len(allowed); del self.games[n]; self.save(); self.refresh()
    self.tree.delete(*self.tree.get_children())
    messagebox.showinfo("نتیجه حذف",f"حذف‌شده: {deleted}\nاز قبل موجود نبود: {missing}\nمشترک و حفظ‌شده: {kept}\nخطا: {failed}\nسابقه بازی نیز حذف شد.")
 def close(self):
    if self.worker and self.worker.is_alive():
        if not messagebox.askyesno("ثبت فعال است","ثبت این بازی لغو و برنامه بسته شود؟"): return
        self.stop.set()
    self.root.destroy()

if __name__=="__main__":
 root=tk.Tk()
 try: ttk.Style().theme_use("vista")
 except tk.TclError: pass
 App(root); root.mainloop()
