from models import ASSETS,save
from studio import read
def text(x,y,w,h,s,size=17,bold=False):return dict(kind="text",box=[x,y,w,h],text=s,size=size,bold=bold)
def rect(x,y,w,h,color):return dict(kind="rect",box=[x,y,w,h],fill=color)
def polish():
    p=read(ASSETS/"example.json")
    slide=p["pages"][5]
    slide["objects"]=[
        rect(42,216,400,274,"E7EBDF"),text(62,235,350,30,"选课表单 · 交互示意",15,True),
        text(62,293,330,34,"课程编号",20,True),rect(62,342,334,49,"FFFFFF"),
        text(76,355,300,29,"CS–",17),rect(62,392,334,3,"9A5136"),
        text(62,407,338,65,"请输入完整的课程编号，例如 CS–101。",17),
        text(485,224,405,32,"01　发现障碍",20,True),text(485,262,425,56,"观察键盘用户能否定位出错字段。",18),
        text(485,320,405,32,"02　提出改动",20,True),text(485,356,425,58,"保留已填内容，把修复说明放到输入框旁。",18),
        text(485,421,405,32,"03　交付验收",20,True),text(485,457,425,60,"用键盘和读屏软件重新走完流程。",18)]
    s=p["pages"][8]
    s["objects"]=[text(42,228,200,36,"行动",18,True)]
    for j in range(4):s["objects"].append(text(290+j*148,228,130,36,f"第 {j+1} 周",18,True))
    for j,(task,detail,a,b) in enumerate([("观察预约","记录键盘中断点",0,1),("制作原型","修复一个阻塞点",1,2),("同伴复测","保留前后对照记录",2,4)]):
        y=280+j*78;s["objects"] += [rect(42,y,870,1,"CCD4C8"),text(42,y+7,210,32,task,19,True),text(42,y+39,212,33,detail,14),rect(285+a*148,y+18,(b-a)*148-10,26,["54796C","A56E49","35615F"][j])]
    notes=[
        None,"邀请一位同学操作时，只记录可观察到的行为。比如在同一字段往返多次，再追问原因。",
        "面试时可要求举一个最近的例子：团队在发现用户无法完成任务后，安排了哪一次复测？",
        "表中列的是待验证能力。换成个人材料时，展示原件或经同意的匿名截图，并注明本人贡献。",
        None,None,"每一阶段都要留下可向下一阶段导师说明的交付物；只有完成观察与复测，才将案例纳入作品集。",
        "如果学校采用不同年限，可根据课程开放时间把四个阶段重新映射到学期。","先选择一个阻碍任务完成的问题，在同一条操作路径上对照修改前后表现。",
        "如未获得可公开展示的项目授权，应隐去个人信息或选用经过许可的替代材料。",
        "出现岗位机会不足的信号时，记录查询日期、城市与职位样本，避免仅因一周的波动改变方向。",
        "将最常见的错误情形写入组件规范，邀请其他项目组用一次真实开发验证说明是否足够清楚。",None,None]
    for page,n in zip(p["pages"],notes):
        if n:page["notes"]=n
    save(ASSETS/"example.json",p)
if __name__=="__main__":polish()

