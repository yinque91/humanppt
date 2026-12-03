import json
import os
import shutil
import sys
import threading
import tkinter as tk
import webbrowser
from subjects import image_candidates,import_selected
from tkinter import filedialog as fd, messagebox, simpledialog, ttk
from pathlib import Path
from PIL import Image, ImageTk, ImageGrab
from models import ASSETS,HOME,config,qwen,save
import studio

class Studio:
    def __init__(self,root):
        self.root=root;root.title("HumanPPT · 本地演示设计工作室");root.geometry("1230x790");root.minsize(980,680)
        self.folder=None;self.project=None;self.index=0;self.files=[];self.busy=False;self.has_preview=False
        self.theme=tk.StringVar(value="自动");self.topic=tk.StringVar();self.count=tk.IntVar(value=8);self.online=tk.BooleanVar(value=True)
        self.status=tk.StringVar(value="就绪");self.page_info=tk.StringVar(value="尚未打开项目")
        style=ttk.Style();style.theme_use("clam");style.configure(".",font=("Microsoft YaHei UI",10),background="#f5f4ee",foreground="#193d3b")
        style.configure("TButton",padding=(12,7),background="#e1e9df",borderwidth=0)
        style.configure("Accent.TButton",background="#24554f",foreground="white");style.map("Accent.TButton",background=[("active","#316c65")])
        style.configure("TEntry",fieldbackground="white",padding=6)
        root.configure(bg="#f5f4ee")
        top=tk.Frame(root,bg="#193d3b",height=66);top.pack(fill="x")
        tk.Label(top,text="HumanPPT",font=("Georgia",24,"bold"),bg="#193d3b",fg="#fff7e7").pack(side="left",padx=(24,14),pady=12)
        tk.Label(top,text="本地演示设计工作室",font=("Microsoft YaHei UI",11),bg="#193d3b",fg="#b8d3c9").pack(side="left")
        tk.Button(top,text="本地模型设置",command=self.settings,bg="#31534f",fg="white",border=0,padx=14,pady=5).pack(side="right",padx=24)
        side=ttk.Frame(root,padding=(18,18),width=279);side.pack(side="left",fill="y");side.pack_propagate(False)
        ttk.Label(side,text="创作简报",font=("Microsoft YaHei UI",17,"bold")).pack(anchor="w")
        ttk.Label(side,text="学生三步：填主题 → 选页数 → 点生成",foreground="#6b7f77").pack(anchor="w",pady=(4,0))
        for label,var in [("演示主题",self.topic),("视觉风格 · 可自由组合",self.theme)]:
            ttk.Label(side,text=label).pack(anchor="w",pady=(12,4))
            if var is self.theme:
                ttk.Combobox(side,textvariable=var,values=["自动","艺术版画画册","专业研究报告",*studio.read(ASSETS/"styles.json")]).pack(fill="x")
            else:
                self.prompt_box=tk.Text(side,height=4,wrap="word",font=("Microsoft YaHei UI",10))
                self.prompt_box.pack(fill="x")
                def sync_prompt(*_):
                    value=self.topic.get()
                    if self.prompt_box.get("1.0","end-1c")!=value:
                        self.prompt_box.delete("1.0","end");self.prompt_box.insert("1.0",value)
                self.topic.trace_add("write",sync_prompt)
                def changed(_):
                    if self.prompt_box.edit_modified():
                        self.prompt_box.edit_modified(False)
                        self.topic.set(self.prompt_box.get("1.0","end-1c"))
                self.prompt_box.bind("<<Modified>>",changed)
        row=ttk.Frame(side);row.pack(fill="x",pady=(12,0))
        ttk.Label(row,text="页数").pack(side="left")
        ttk.Spinbox(row,from_=1,to=40,textvariable=self.count,width=4).pack(side="left",padx=8)
        ttk.Checkbutton(row,text="联网研究",variable=self.online).pack(side="right")
        self.file_label=ttk.Button(side,text="参考资料 / 授权图片",command=self.add_files);self.file_label.pack(fill="x",pady=(12,6))
        ttk.Button(side,text="搜索并选用网上作品",command=self.gallery).pack(fill="x",pady=(0,5))
        ttk.Button(side,text="新建并生成",style="Accent.TButton",command=self.generate).pack(fill="x")
        ttk.Button(side,text="一键制作职业规划示范",command=self.example).pack(fill="x",pady=(5,0))
        ttk.Separator(side).pack(fill="x",pady=16)
        ttk.Label(side,text="项目页面",font=("Microsoft YaHei UI",12,"bold")).pack(anchor="w")
        self.list=tk.Listbox(side,bg="#faf9f4",fg="#274742",selectbackground="#d1e3d6",selectforeground="#193d3b",borderwidth=0,highlightthickness=0,font=("Microsoft YaHei UI",10),activestyle="none")
        self.list.pack(fill="both",expand=True,pady=6);self.list.bind("<<ListboxSelect>>",self.pick)
        ttk.Button(side,text="打开 / 恢复项目",command=self.open_project).pack(fill="x",pady=3)
        main=ttk.Frame(root,padding=(13,20,22,14));main.pack(side="left",expand=True,fill="both")
        ttk.Label(main,textvariable=self.page_info,font=("Microsoft YaHei UI",15,"bold")).pack(anchor="w",pady=(0,12))
        self.canvas=tk.Canvas(main,bg="#e4e9e2",highlightthickness=0);self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda _:self.show())
        buttons=ttk.Frame(main);buttons.pack(fill="x",pady=12)
        for txt,callback in [("修改此页",self.edit),("重新设计此页",self.redesign),("检查视觉效果",self.inspect),("打开 HTML 预览",self.open_html),("导出到桌面",self.export_desktop),("导出 PPTX",self.export)]:
            ttk.Button(buttons,text=txt,command=callback).pack(side="left",padx=(0,7))
        self.bar=ttk.Progressbar(main,mode="indeterminate");self.bar.pack(fill="x")
        ttk.Label(main,textvariable=self.status,wraplength=810).pack(anchor="w",pady=(7,0))
        self.show()
    def log(self,msg):
        self.root.after(0,self.status.set,str(msg))
        if self.folder:
            with (self.folder/"activity.log").open("a",encoding="utf-8") as f:f.write(str(msg)+"\n")
    def run(self,fn):
        if self.busy:return
        self.busy=True;self.bar.start(14)
        def task():
            try:fn();self.root.after(0,self.refresh)
            except Exception as exc:
                import traceback
                self.log(str(exc))
                (HOME/"last-error.log").write_text(traceback.format_exc(),"utf-8")
                self.root.after(0,lambda msg=str(exc):messagebox.showerror("任务未完成",msg))
            finally:self.root.after(0,self.finished)
        threading.Thread(target=task,daemon=True).start()
    def finished(self):
        self.busy=False;self.bar.stop()
    def refresh(self):
        if not self.project:return
        self.topic.set(self.project["topic"]);self.theme.set(self.project["style"]);self.count.set(self.project.get("count",len(self.project["pages"])))
        self.list.delete(0,"end")
        for i,p in enumerate(self.project["pages"]):self.list.insert("end",f" {i+1:02}   {p['title'].replace(chr(10),' ')}")
        self.list.select_set(self.index);self.list.see(self.index);self.show()
    def show(self):
        if not hasattr(self,"canvas"):return
        can=self.canvas;can.delete("all");w=can.winfo_width();h=can.winfo_height()
        path=self.folder/"preview"/f"{self.index+1:03}.png" if self.folder else None
        if path and path.exists() and self.project and self.index<len(self.project["pages"]):
            with Image.open(path) as im:
                im.thumbnail((max(1,w-26),max(1,h-26)),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(im)
            can.create_image(w/2,h/2,image=self.photo);self.page_info.set(f"第 {self.index+1} 页　{self.project['pages'][self.index]['title'].replace(chr(10),'')}")
        else:
            can.create_text(w/2,h/2,text="输入主题开始创作，或打开职业规划示范",font=("Microsoft YaHei UI",14),fill="#537067")
    def pick(self,_):
        if not self.list.curselection():return
        selected=self.list.curselection()[0]
        if selected==self.index:return
        old=self.folder/"preview"/f"{self.index+1:03}.png"
        self.index=selected;self.show()
        current=self.folder/"preview"/f"{selected+1:03}.png"
        if not old.is_file() or not current.is_file():return
        size=(max(1,self.canvas.winfo_width()-26),max(1,self.canvas.winfo_height()-26))
        with Image.open(old) as im:a=im.convert("RGB");a.thumbnail(size,Image.Resampling.LANCZOS)
        with Image.open(current) as im:b=im.convert("RGB").resize(a.size,Image.Resampling.LANCZOS)
        token=object();self.fade_token=token
        item=self.canvas.find_all()[-1]
        def frame(step):
            if self.fade_token is not token or selected!=self.index or not self.canvas.type(item):return
            t=step/10;self.photo=ImageTk.PhotoImage(Image.blend(a,b,t*t*(3-2*t)))
            self.canvas.itemconfigure(item,image=self.photo)
            if step<10:self.root.after(16,lambda:frame(step+1))
        frame(0)
    def add_files(self):
        if self.busy:return
        added=fd.askopenfilenames(filetypes=[("参考资料与已授权图片","*.pdf *.txt *.docx *.png *.jpg *.jpeg *.webp")])
        self.files.extend(f for f in added if f not in self.files)
        self.file_label.config(text=f"参考资料 · {len(self.files)} 份")
    def gallery(self):
        if self.busy:return
        topic=self.topic.get().strip()
        if not topic:return messagebox.showinfo("搜索作品","请先输入演示主题。")
        def choose(items):
            if not items:return messagebox.showinfo("搜索作品","没有找到可定位的作品图。可使用本地授权图片。")
            dlg=tk.Toplevel(self.root);dlg.title("选择作品 · "+topic[:20])
            lb=tk.Listbox(dlg,width=68,height=min(10,len(items)),exportselection=False)
            lb.pack(fill="both",expand=True,padx=12,pady=12)
            for i,item in enumerate(items):lb.insert("end",f"{item['title']}　图 {i+1}")
            lb.selection_set(0)
            def current():return items[lb.curselection()[0]] if lb.curselection() else items[0]
            row=ttk.Frame(dlg);row.pack(pady=8)
            ttk.Button(row,text="查看图片",command=lambda:webbrowser.open(current()["remote"])).pack(side="left",padx=3)
            ttk.Button(row,text="作品出处",command=lambda:webbrowser.open(current()["url"])).pack(side="left",padx=3)
            def use():
                candidate=current();dlg.destroy()
                def fetch():
                    asset=import_selected(candidate,HOME/"images");self.files.append(asset)
                    self.root.after(0,lambda:self.file_label.configure(text=f"参考资料 · {len(self.files)} 份"))
                    self.log("已选用作品，生成时将嵌入图片并在备注中署名")
                self.run(fetch)
            ttk.Button(row,text="我有使用权，加入演示",command=use).pack(side="left",padx=3)
        def find():
            items=image_candidates(topic,config()["search"],self.log);self.root.after(0,lambda:choose(items))
        self.run(find)
    def generate(self):
        if self.busy:return
        topic=self.topic.get().strip();style=self.theme.get();online=self.online.get();n=self.count.get();files=self.files.copy()
        if not topic:return messagebox.showinfo("主题","请输入演示主题。")
        folder=studio.project_dir()
        def job():
            project=studio.new_project(topic,n,style,files,online,folder,self.log,self.choose_for_generation)
            self.folder=folder;self.index=0;self.project=project
            self.resume()
        self.run(job)
    def choose_for_generation(self,items,folder):
        """Present candidates on the UI thread; continue the same worker after selection."""
        event=threading.Event();selected=[]
        def display():
            dialog=tk.Toplevel(self.root);dialog.title("为本次演示选用原图");dialog.transient(self.root)
            def close():
                dialog.destroy();event.set()
            dialog.protocol("WM_DELETE_WINDOW",close)
            ttk.Label(dialog,text="选中已有使用权的图片后，将自动继续当前任务。" if items else "未找到可用的在线原图。可选用本地授权图片继续。").pack(padx=14,pady=8)
            choices=tk.Listbox(dialog,width=65,height=min(10,max(1,len(items))),selectmode="extended",exportselection=False)
            choices.pack(fill="x",padx=12)
            for k,item in enumerate(items):choices.insert("end",f"{item['title']}　图 {k+1}")
            if items:choices.selection_set(0)
            def use():
                selected.extend(items[i] for i in choices.curselection())
                if selected:close()
            def local():
                selected.extend(fd.askopenfilenames(parent=dialog,filetypes=[("授权图片","*.png *.jpg *.jpeg *.webp")]))
                if selected:close()
            controls=ttk.Frame(dialog);controls.pack(padx=10,pady=10)
            if items:
                def view():
                    if choices.curselection():webbrowser.open(items[choices.curselection()[0]]["remote"])
                ttk.Button(controls,text="查看选中原图",command=view).pack(side="left")
                ttk.Button(controls,text="我有使用权，继续生成",command=use).pack(side="left")
            ttk.Button(controls,text="用本地图片继续",command=local).pack(side="left")
            ttk.Button(controls,text="取消",command=close).pack(side="left")
            dialog.grab_set()
        self.root.after(0,display);event.wait()
        from subjects import store_image
        assets=[]
        for item in selected:
            if isinstance(item,dict):assets.append(import_selected(item,folder))
            else:
                path=Path(item)
                assets.append(dict(image=store_image(path.read_bytes(),folder),title=path.name,credit="用户提供",license="用户选用的授权素材",url=path.as_uri()))
        return assets
    def resume(self):
        cfg=config();studio.compose(self.project,self.folder,cfg,self.log);studio.output(self.project,self.folder,cfg,self.log);studio.review(self.project,self.folder,cfg,self.log)
    def open_project(self):
        if self.busy:return
        name=fd.askopenfilename(initialdir=HOME/"projects",filetypes=[("HumanPPT 项目","project.json")])
        if not name:return
        self.folder=Path(name).parent;self.project=studio.read(name);self.index=0
        if not (self.folder/"presentation.pptx").exists():self.run(self.resume)
        else:self.refresh()
    def example(self):
        if self.busy:return
        self.folder=studio.project_dir();self.index=0
        def job():
            self.project=studio.read(ASSETS/"example.json")
            cfg=config();studio.output(self.project,self.folder,cfg,self.log)
            import hashlib
            hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((self.folder/"preview").glob("*.png"))]
            cache=ASSETS/"example_review.json"
            record=studio.read(cache) if cache.exists() else {}
            if record.get("hashes")==hashes:
                save(self.folder/"review.json",record["review"])
                self.log("各页渲染与已审查版本逐页一致")
            else:studio.review(self.project,self.folder,cfg,self.log)
            self.log("已根据内置示范工程生成，可选择任意页面修改或重新设计")
        self.run(job)
    def edit(self):
        if self.busy or not self.project:return
        p=self.project["pages"][self.index];dlg=tk.Toplevel(self.root);dlg.title("修改页面");dlg.geometry("650x560")
        ttk.Label(dlg,text="标题").pack(anchor="w",padx=14,pady=5)
        title=tk.Text(dlg,height=2,font=("Microsoft YaHei UI",13));title.pack(fill="x",padx=14);title.insert("1.0",p["title"])
        ttk.Label(dlg,text="导语").pack(anchor="w",padx=14);lead=tk.Text(dlg,height=3);lead.pack(fill="x",padx=14);lead.insert("1.0",p.get("lead",""))
        ttk.Label(dlg,text="正文 · 每行一项，以制表符分隔字段").pack(anchor="w",padx=14)
        body=tk.Text(dlg);body.pack(expand=True,fill="both",padx=14)
        key="table" if p.get("table") else "sections"
        body.insert("1.0","\n".join("\t".join(map(str,r)) for r in p.get(key,[])))
        def commit():
            rows=[s.split("\t") for s in body.get("1.0","end").strip().splitlines()]
            if rows and (len({len(r) for r in rows})!=1 or (key=="sections" and len(rows[0])!=2)):return messagebox.showerror("格式","请用 Tab 分隔各列，并保持各行列数一致。")
            p.update(title=title.get("1.0","end").strip(),lead=lead.get("1.0","end").strip());p[key]=rows;dlg.destroy()
            self.run(lambda:self.rebuild([self.index]))
        ttk.Button(dlg,text="保存并重新渲染",command=commit).pack(pady=8)
    def rebuild(self,indices):
        cfg=config();studio.output(self.project,self.folder,cfg,self.log);studio.review(self.project,self.folder,cfg,self.log,indices)
    def redesign(self):
        if self.busy or not self.project:return
        req=simpledialog.askstring("重新设计","希望如何修改这一页？")
        if not req:return
        def job():
            i=self.index;cfg=config();self.project.setdefault("outline",[p["title"] for p in self.project["pages"]])
            with qwen(cfg,self.log) as url:p=studio.design_page(self.project,i,url,req)
            self.project["pages"][i]=p;studio.produce_art(self.project,self.folder,cfg,self.log);self.rebuild([i])
        self.run(job)
    def inspect(self):
        if not self.busy and self.project:self.run(lambda:studio.review(self.project,self.folder,config(),self.log))
    def export(self):
        if self.busy or not self.project:return
        desk=self.desktop_path()
        path=fd.asksaveasfilename(defaultextension=".pptx",initialdir=str(desk),initialfile=self.project["topic"]+".pptx",filetypes=[("PowerPoint","*.pptx")])
        if path:shutil.copyfile(self.folder/"presentation.pptx",path);self.status.set("已导出 "+path)
    def desktop_path(self):
        for p in (Path.home()/"Desktop",Path.home()/"OneDrive"/"Desktop",Path.home()):
            if p.is_dir():return p
        return Path.home()
    def export_desktop(self):
        if self.busy or not self.project:
            return messagebox.showinfo("导出到桌面","请先生成一份演示文稿。")
        desk=self.desktop_path()
        name="".join(c for c in str(self.project.get("topic") or "HumanPPT") if c not in '\\/:*?"<>|').strip() or "HumanPPT"
        path=desk/(name+".pptx")
        shutil.copyfile(self.folder/"presentation.pptx",path)
        self.status.set("已导出到桌面："+str(path))
        messagebox.showinfo("导出成功","PPTX 已保存到桌面：\n"+str(path))
    def open_html(self):
        if not self.folder:
            return messagebox.showinfo("HTML 预览","请先生成一份演示文稿。")
        path=self.folder/"html"/"index.html"
        if not path.exists():
            return messagebox.showinfo("HTML 预览","还没有 HTML 版本，请重新生成或导出一次。")
        os.startfile(str(path))
    def settings(self):
        if self.busy:return
        dlg=tk.Toplevel(self.root);dlg.title("本地模型与渲染设置");cfg=config();entries={}
        for i,(k,name) in enumerate([("model","Qwen GGUF"),("projection","视觉投影 GGUF"),("server","llama-server.exe"),("vendor","CUDA DLL 目录"),("moss","MOSS 根目录"),("moss_backend","MOSS 后端 · cpu / vulkan / api"),("moss_steps","MOSS 步数 · 8 快 / 15 质量"),("gpu_layers","Qwen GPU 层数"),("office","LibreOffice soffice.exe"),("search","搜索 · bing / SearXNG 地址")]):
            ttk.Label(dlg,text=name).grid(row=i,column=0,sticky="w",padx=9,pady=5)
            v=tk.StringVar(value=cfg[k]);entries[k]=v
            if k=="moss_backend":
                ttk.Combobox(dlg,textvariable=v,values=("vulkan","cpu","api"),state="readonly",width=30).grid(row=i,column=1,padx=5,sticky="w")
            elif k=="moss_steps":
                ttk.Spinbox(dlg,from_=1,to=30,textvariable=v,width=8).grid(row=i,column=1,padx=5,sticky="w")
            else:
                ttk.Entry(dlg,textvariable=v,width=58).grid(row=i,column=1,padx=5)
            if k in ("model","projection","server","vendor","moss","office"):
                def browse(var=v,key=k):
                    path=fd.askdirectory() if key in ("vendor","moss") else fd.askopenfilename()
                    if path:var.set(path)
                ttk.Button(dlg,text="选择",command=browse).grid(row=i,column=2,padx=4)
        def commit():
            values={k:v.get() for k,v in entries.items()}
            if values["moss_backend"] not in ("cpu","vulkan","api") or not values["gpu_layers"].isdigit():return messagebox.showerror("设置","请检查后端名和层数。")
            save(HOME/"config.json",values);dlg.destroy()
        ttk.Button(dlg,text="保存设置",command=commit).grid(row=10,column=1,pady=12)

def main():
    root=tk.Tk();app=Studio(root)
    root.protocol("WM_DELETE_WINDOW",lambda:messagebox.showinfo("正在生成","当前任务结束后可以关闭窗口。") if app.busy else root.destroy())
    if "--example" in sys.argv:root.after(200,app.example)
    if "--verify-ui" in sys.argv:
        def verify():
            if app.busy or not app.project or not (app.folder/"presentation.pptx").exists():root.after(500,verify);return
            root.lift();root.update()
            # Capture this application window only.
            import ctypes
            hwnd=ctypes.windll.user32.GetParent(root.winfo_id())
            ImageGrab.grab(window=hwnd).save(HOME/"interface.png")
            save(HOME/"ui-test.json",{"project":str(app.folder),"pages":len(app.project["pages"]),"title":root.title()});root.destroy()
        root.after(1500,verify)
    root.mainloop()
if __name__=="__main__":main()

