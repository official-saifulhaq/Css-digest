import sys, io, re, json, datetime as dt, threading, subprocess, os
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph
from reportlab.lib.styles import ParagraphStyle as P
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT=Path(__file__).resolve().parent
STORE=ROOT/'articles.json'; STATE=ROOT/'state.json'; OUT=ROOT/'PDFs'
MAX_PAGES=25
FEEDS=['opinion','home','latest-news','business']
TOPICS={ # CSS paper : keywords
 'Pakistan Affairs':'pakistan parliament constitution federal province provincial balochistan sindh punjab kashmir water judiciary supreme election government',
 'International Relations':'china india afghanistan iran us united russia gaza israel un foreign diplomacy trade summit war',
 'Economy':'economy imf inflation tax budget debt exports rupee bank poverty investment energy',
 'Governance & Society':'education health women rights police reform population law governance local',
 'Environment & Science':'climate flood environment pollution technology digital science ai'}

for f in ['Regular','Italic','SemiBold','Bold','BoldItalic']: pdfmetrics.registerFont(TTFont('C-'+f,str(ROOT/'fonts'/f'CrimsonText-{f}.ttf')))
for f in ['Regular','Bold','Italic','BoldItalic']: pdfmetrics.registerFont(TTFont('S-'+f,str(ROOT/'fonts'/f'Carlito-{f}.ttf')))
NAVY=colors.HexColor('#14213d'); RED=colors.HexColor('#9b2226')

def load(p,d):
    try: return json.loads(p.read_text(encoding='utf-8'))
    except FileNotFoundError: return d
def save(p,x): p.write_text(json.dumps(x,ensure_ascii=False),encoding='utf-8')

def fetch(log=print):
    import requests, feedparser
    from bs4 import BeautifulSoup
    store=load(STORE,{}); ok=0
    for name in FEEDS:
        try:
            r=requests.get(f'https://www.dawn.com/feeds/{name}',timeout=30,headers={'User-Agent':'Mozilla/5.0 (personal study reader)'})
            r.raise_for_status(); feed=feedparser.parse(r.content)
            for e in feed.entries:
                html=e.content[0].value if e.get('content') else e.get('summary','')
                s=BeautifulSoup(html,'html.parser')
                for x in s(['figure','script','style','iframe']): x.decompose()
                paras=[p.get_text(' ',strip=True) for p in s.find_all(['p','h2','h3','li'])]
                paras=[p for p in paras if p]
                if sum(len(p.split()) for p in paras)<150: continue
                t=e.get('published_parsed')
                day=dt.date(*t[:3]) if t else dt.date.today()
                old=store.get(e.link,{})
                store[e.link]={'title':e.title.strip(),'author':re.sub(r'.*\((.*)\)',r'\1',e.get('author','')),
                  'date':day.isoformat(),'paras':paras,'opinion':name=='opinion' or old.get('opinion',False)}
            ok+=1; log(f'{name}: {len(feed.entries)} items checked')
        except Exception as x: log(f'{name}: failed ({x})')
    cut=(dt.date.today()-dt.timedelta(days=15)).isoformat()
    save(STORE,{k:v for k,v in store.items() if v['date']>=cut})
    if not ok: log('No feed could be reached. Check your internet connection.')

def score(a):
    words=re.findall(r'[a-z]+',(a['title']+' ')*3+' '.join(a['paras']).lower())
    words=[w.lower() for w in words]
    hits={k:sum(words.count(w) for w in v.split()) for k,v in TOPICS.items()}
    topic=max(hits,key=hits.get)
    s=min(hits[topic]*200/max(len(words),1),10)
    if a['opinion']: s+=8
    if a['author'].lower().startswith('editorial'): s+=4
    return s,topic

def render(items,target,label):
    W,H=landscape(A4); M=42; G=44; cw=(W-2*M-G)/2
    def page(c,d):
        c.setFillColor(NAVY); c.setFont('C-Bold',17); c.drawString(M,H-32,'CSS WEEKLY DIGEST')
        c.setFont('C-Italic',9.5); c.drawRightString(W-M,H-32,label)
        c.setStrokeColor(NAVY); c.setLineWidth(1.6); c.line(M,H-40,W-M,H-40)
        c.setStrokeColor(colors.HexColor('#c9ccd3')); c.setLineWidth(.4); c.line(W/2,M,W/2,H-54)
        c.setFont('S-Regular',9); c.drawCentredString(W/2,20,str(d.page))
    d=BaseDocTemplate(target,pagesize=(W,H))
    d.addPageTemplates(PageTemplate(frames=[Frame(M+i*(cw+G),M,cw,H-M-54,0,0,0,0) for i in (0,1)],onPage=page))
    k=P('k',keepWithNext=1,fontName='S-Bold',fontSize=8.5,textColor=RED,spaceBefore=10,spaceAfter=4)
    h=P('h',keepWithNext=1,fontName='C-SemiBold',fontSize=21,leading=23,textColor=NAVY,spaceAfter=5)
    m=P('m',keepWithNext=1,fontName='S-Regular',fontSize=8.5,textColor=colors.HexColor('#6b7080'),spaceAfter=11)
    b=P('b',fontName='C-Regular',fontSize=11.8,leading=15,spaceAfter=10)
    n=P('n',fontName='S-Regular',fontSize=9.5,leading=18,textColor=NAVY,backColor=colors.HexColor('#f3f4f7'),borderPadding=8,leftIndent=8,rightIndent=8,spaceBefore=10,spaceAfter=18)
    story=[]
    for a,topic in items:
        story+=[Paragraph(('OPINION' if a['opinion'] else 'NEWS')+' · '+escape(topic.upper()),k),
          Paragraph(escape(a['title']),h),Paragraph(escape(f"{a['author']} · Dawn, {a['date']}"),m)]
        story+=[Paragraph(escape(p),b) for p in a['paras']]
        story.append(Paragraph('<b>Exam notes</b><br/>Key argument: ______________________<br/>Vocabulary: _________________________<br/>Possible question: ___________________',n))
    d.build(story); return d.page

def build(log=print):
    today=dt.date.today(); since=(today-dt.timedelta(days=7)).isoformat()
    groups={}
    seen=set()
    for a in load(STORE,{}).values():
        if a['date']<since or a['title'] in seen: continue
        seen.add(a['title']); s,t=score(a); groups.setdefault(t,[]).append((s,a['date'],a['title'],a))
    for g in groups.values(): g.sort(reverse=True,key=lambda x:x[:3])
    queue=[]
    while any(groups.values()):  # take turns so every paper is covered
        for t,g in groups.items():
            if g: queue.append((g.pop(0)[3],t))
    if not queue: log('No saved articles yet. Press "Fetch now" first.'); return
    chosen=[]; pages=0
    label=f'Week ending {today:%d %B %Y}'
    for item in queue:
        n=render(chosen+[item],io.BytesIO(),label)
        if n<=MAX_PAGES: chosen.append(item); pages=n
        if pages>=23: break
    OUT.mkdir(exist_ok=True); path=OUT/f'CSS_Digest_{today}.pdf'
    render(chosen,str(path),label)
    log(f'Made {path.name}: {len(chosen)} articles, {pages} pages')
    if pages<20: log('Fewer than 20 pages because not enough was saved this week.')
    return path

def last_sunday():
    t=dt.date.today(); return (t-dt.timedelta(days=(t.weekday()+1)%7)).isoformat()

def auto(log=print):
    fetch(log); st=load(STATE,{}); sun=last_sunday()
    if 'done' not in st and dt.date.today().isoformat()!=sun: save(STATE,{'done':sun}); return
    if st.get('done')!=sun and build(log): save(STATE,{'done':sun})

def open_folder():
    OUT.mkdir(exist_ok=True)
    if os.name=='nt': os.startfile(OUT)
    else: subprocess.run(['open' if sys.platform=='darwin' else 'xdg-open',str(OUT)])

def gui():
    import tkinter as tk
    w=tk.Tk(); w.title('CSS Digest')
    box=tk.Text(w,width=60,height=12)
    def log(m): w.after(0,lambda:(box.insert('end',m+'\n'),box.see('end')))
    def run(job):
        def work():
            try: job()
            except Exception as x: log(f'Error: {x}')
        threading.Thread(target=work,daemon=True).start()
    for text,cmd in [("Make this week's PDF",lambda:run(lambda:(fetch(log),build(log)))),('Fetch now',lambda:run(lambda:fetch(log))),('Open PDF folder',open_folder)]:
        tk.Button(w,text=text,command=cmd,width=28).pack(pady=4,padx=12)
    box.pack(padx=12,pady=8); w.mainloop()

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'gui'
    if mode=='auto':
        with open(ROOT/'log.txt','a',encoding='utf-8') as f:
            auto(lambda m:f.write(f'{dt.datetime.now():%F %R} {m}\n'))
    else: gui()
