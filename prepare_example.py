"""Build the shipped editorial example from attributed content, local Qwen and MOSS."""
from pathlib import Path
import shutil
from models import ASSETS,config,qwen,chat,illustrate,save
from studio import read
if __name__=="__main__":
    cfg=config()
    example=read(ASSETS/"example.json")
    with qwen(cfg,print) as url:
        art=chat(url,'你为大学生职业规划大赛设计师成长计划选择一张收尾插画。主角是一只穿深青色马甲的原创三花猫。围绕“用键盘完成图书馆预约”，构思一幅清楚、温暖、专业的日式编辑插画。只用英文描述，无画中文字，返回 {"image_prompt":"英文指令","reason":"选图理由"}。',tokens=260)
        layout=chat(url,'为示范页“我想弄清楚，用户究竟卡在哪一步”选择版式。内容为一个自我认知和两个待验证判断。返回 {"layout":"focus 或 columns 或 rows","reason":"解释选择"}',tokens=180)
    if layout.get("layout") in ("focus","rows","columns"):example["pages"][1]["layout"]=layout["layout"]
    path=illustrate(cfg,art["image_prompt"],print)
    shutil.copy2(path,ASSETS/"closing.png")
    example["pages"][-2]["image"]="@closing.png"
    save(ASSETS/"example.json",example)
    save(ASSETS/"example_provenance.json",dict(model=Path(cfg["model"]).name,moss="MOSS-Image-SFT-Q4_K_S",layout=layout,closing=art,cover="Direct editorial brief for MOSS; campus map, calico cat, teal vest.",image_backend=cfg["moss_backend"]))

