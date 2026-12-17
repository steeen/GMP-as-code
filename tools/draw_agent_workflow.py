"""Draws docs/agent-workflow.svg (the agent workflow per branch). Run: python tools/draw_agent_workflow.py"""
import html
F="DejaVu Sans, Helvetica, Arial, sans-serif"
B=[]
def t(x,y,s,size=13,w=400,fill="#111",a="middle",it=False):
    B.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{a}"{" font-style=\"italic\"" if it else ""}>{html.escape(s)}</text>')
def box(cx,cy,w,h,title,lines=(),kind="agent"):
    st={"agent":("#ffffff","#2563eb",1.6),"code":("#e7f6ec","#15803d",1.6),"human":("#fff4e5","#b45309",2),"state":("#f8fafc","#64748b",1.2),"pm":("#e8f0fe","#1d4ed8",2.2)}[kind]
    B.append(f'<rect x="{cx-w/2}" y="{cy-h/2}" width="{w}" height="{h}" rx="9" fill="{st[0]}" stroke="{st[1]}" stroke-width="{st[2]}"/>')
    n=1+len(lines); y0=cy-(n-1)*8+4
    t(cx,y0,title,13.5,700)
    for i,l in enumerate(lines): t(cx,y0+16*(i+1),l,11.5,400,"#444")
def diamond(cx,cy,title,sub):
    B.append(f'<polygon points="{cx-96},{cy} {cx},{cy-36} {cx+96},{cy} {cx},{cy+36}" fill="#fff4e5" stroke="#b45309" stroke-width="2"/>')
    t(cx,cy-2,title,12.5,700); t(cx,cy+14,sub,10.5,400,"#7c2d12")
def arrow(d,color="#555",dash=False,label=None,lx=0,ly=0,la="start"):
    B.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5" {"stroke-dasharray=\"5 4\"" if dash else ""} marker-end="url(#a)"/>')
    if label: t(lx,ly,label,11,400,color,la)
W=1040
t(24,36,"GMP as code — agent workflow per branch",20,700,"#111","start")
t(24,58,"Agents write and propose; deterministic code verifies; a human (QA) approves at three gates.",12.5,400,"#555","start")
# row 1
box(160,120,250,62,"Roadmap + regulatory watch",["docs/roadmap.yaml · weekly scan"],"state")
box(470,120,250,62,"Project manager agent",["plans the branch graph, assigns nodes"],"pm")
diamond(800,120,"Gate 1 · plan","Steven approves")
arrow("M285 120H340"); arrow("M595 120H700")
# row 2
box(330,250,270,62,"Regulatory analyst agent",["source extract + register (N1, N2)"])
box(680,250,250,62,"QA reviewer agent",["challenges each interpretation"])
diamond(900,370,"Gate 2 · register","Steven approves")
arrow("M800 154V190H330V216",label="approved",lx=560,ly=184,la="middle")
arrow("M465 238H550",label="draft",lx=507,ly=230,la="middle")
arrow("M555 262H470",color="#b91c1c",label="findings (≤ 3 rounds)",lx=507,ly=302,la="middle")
arrow("M805 250H900V331",label="no open findings",lx=910,ly=292)
# row 3 parallel
box(170,480,240,62,"Test designer agent",["cases from register only (N3)"])
box(470,480,240,62,"Rule author agent",["DMN decision tables (N4)"])
box(770,480,250,62,"Independent implementer",["Python reference, isolated (N5)"])
arrow("M900 406V428H170V446"); arrow("M470 428V446"); arrow("M770 428V446")
t(470,420,"run in parallel, without seeing each other's work",11,400,"#555")
# row 4 verifier
box(470,610,420,62,"Verifier (code, no model)",["checks · comparison · mutation test · coverage (N6, N7)"],"code")
arrow("M170 514V560H330V576"); arrow("M470 514V576"); arrow("M770 514V560H610V576")
arrow("M680 610H880V514",color="#b91c1c",label="fail: back to that node only",lx=870,ly=575,la="end")
t(870,591,"(at most 3 tries)",11,400,"#b91c1c","end")
# row 5
box(250,730,260,62,"Documentation agent",["overviews, explanation (generated)"])
box(560,730,220,62,"CI on GitHub",["all checks rerun"],"code")
diamond(860,730,"Gate 3 · release","Steven merges")
arrow("M470 644V680H250V696",label="pass",lx=360,ly=674,la="middle")
arrow("M380 730H446"); arrow("M670 730H762")
# state store
box(115,610,190,74,"Shared state (git)",["graph.md · progress.md","checks.md · register"],"state")
B.append('<path d="M470 154V170H40V573" fill="none" stroke="#1d4ed8" stroke-width="1.2" stroke-dasharray="3 4"/>')
t(48,560,"PM tracks every node",11,400,"#1d4ed8","start")
# legend
ly=800; lx=24
for kind,lab in [("pm","project manager"),("agent","AI agent (proposes)"),("code","deterministic code (decides pass/fail)"),("human","human gate (QA approval)"),("state","shared state")]:
    st={"agent":("#ffffff","#2563eb"),"code":("#e7f6ec","#15803d"),"human":("#fff4e5","#b45309"),"state":("#f8fafc","#64748b"),"pm":("#e8f0fe","#1d4ed8")}[kind]
    B.append(f'<rect x="{lx}" y="{ly}" width="16" height="16" rx="4" fill="{st[0]}" stroke="{st[1]}" stroke-width="1.5"/>'); t(lx+22,ly+13,lab,11.5,400,"#444","start"); lx+=22+len(lab)*7+28
svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} 836" width="{W}" height="836" font-family="{F}" role="img" aria-label="Agent workflow per branch"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="context-stroke"/></marker></defs><rect width="{W}" height="836" fill="#fff"/>'+"\n".join(B)+"</svg>\n"
open(__import__("pathlib").Path(__file__).resolve().parent.parent/"docs/agent-workflow.svg","w").write(svg)
