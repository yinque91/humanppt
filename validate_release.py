"""Exercise generation, rendering, page review and native export using the release code."""
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from pptx import Presentation
from models import ASSETS,HOME,config,save
from studio import output,review,compose,new_project,read
from polish_example import polish
def audit_example():
    cfg=config();polish()
    folder=HOME/"competition";folder.mkdir(exist_ok=True,parents=True)
    p=read(ASSETS/"example.json");output(p,folder,cfg,print)
    findings=review(p,folder,cfg,print)
    save(ASSETS/"example.json",p)
    images=sorted((folder/"preview").glob("*.png"))
    save(ASSETS/"example_review.json",dict(hashes=[hashlib.sha256(v.read_bytes()).hexdigest() for v in images],review=findings))
    deck=Presentation(folder/"presentation.pptx")
    save(folder/"native.json",dict(slides=len(deck.slides),charts=sum(s.has_chart for page in deck.slides for s in page.shapes),tables=sum(s.has_table for page in deck.slides for s in page.shapes),text_shapes=sum(s.has_text_frame for page in deck.slides for s in page.shapes),notes=sum(p.has_notes_slide for p in deck.slides),size=(folder/"presentation.pptx").stat().st_size))
def normal_test():
    cfg=config();folder=HOME/"normal-entry";folder.mkdir(parents=True,exist_ok=True)
    ref=folder/"brief.txt";ref.write_text("图书馆将预约流程分为身份验证、选择时段与确认三个环节。设计练习关注键盘用户能否逐步完成这些操作。","utf-8")
    topic="图书馆预约的键盘操作：文字培训讲义，全篇仅用文字，不用插画"
    p=new_project(topic,2,"学术科研 + 极简主义",[ref],False,folder,print)
    compose(p,folder,cfg,print);output(p,folder,cfg,print);review(p,folder,cfg,print)
    print("普通主题端到端通过",flush=True)
if __name__=="__main__":
    import sys
    if "normal" in sys.argv:normal_test()
    else:audit_example()

