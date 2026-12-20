"""Bounded, evidence-first indexing. Machine extracts never overwrite reviewed facts."""
import re, datetime as dt, io, zipfile
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
YEAR=re.compile(r'2027\s*年?')
PHD=re.compile(r'博士|博招|博士生')
EDU=re.compile(r'教育学部|教育学院|教育科学学院|教育研究院|教育科学研究院|教育学|教育博士|0401\w*|0451\w*|高等教育|教师教育')
NOTICE=re.compile(r'招生|报名|报考|申请.{0,3}考核|申请.{0,3}审核|实施细则|专业目录|招生办法|选拔')
NAV=re.compile(r'博士招生|博士生招生|招生信息|招生公告|通知公告|招生工作|研究生招生|博士研究生')
EXCLUDE=re.compile(r'港澳台|留学生|国际学生|复试名单|拟录取|录取名单|成绩公示|综合考核名单')
DATE=re.compile(r'(?:(202[67])\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号](?:\s*(\d{1,2})\s*[:：]\s*(\d{2}))?')
def classify(title, body=''):
    t=title.replace(' ','')
    if EXCLUDE.search(t): return 'other'
    if re.search(r'直博|直接攻博|推免|硕博连读',t) and not re.search(r'普通招考|申请.{0,3}考核|申请.{0,3}审核',t):return 'internal'
    if re.search(r'教育博士|专业学位|0451',t) and not re.search(r'学术学位|学术型|0401',t):return 'professional'
    if EDU.search(t) and re.search(r'学术学位|学术型|0401',t) and re.search(r'申请.{0,3}考核|申请.{0,3}审核|普通招考',t):return 'academic'
    if EDU.search(t):return 'education'
    if EDU.search(body):return 'school'
    return 'school'
def extract(title,body):
    compact=re.sub(r'\s+','',body)
    typ=classify(title,compact)
    snippets=[]
    # Evidence only, never infer years or combine separate deadlines.
    for m in re.finditer(r'(?:网上报名时间|网报时间|报名截止时间|报名时间|报名系统开放时间)[：:]?[^。；;]{0,125}',compact):
        snippet=m.group(0)
        if DATE.search(snippet) and snippet not in snippets:snippets.append(snippet)
        if len(snippets)>=5:break
    return {'type':typ,'dateEvidence':snippets,'educationRelated':bool(EDU.search(title) or EDU.search(compact)),'currentYear':bool(YEAR.search(title))}
def attachment_text(data,url,content_type):
    if len(data)>8*1024*1024:raise ValueError('附件超过8MB')
    if data.startswith(b'%PDF'):
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data));text='\n'.join((p.extract_text() or '') for p in reader.pages[:25])
    elif data.startswith(b'PK') and ('.docx' in url.lower() or 'wordprocessingml' in content_type):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info=z.getinfo('word/document.xml')
            if info.file_size>8*1024*1024:raise ValueError('DOCX正文过大')
            text=' '.join(ET.fromstring(z.read(info)).itertext())
    else:raise ValueError('附件格式需人工读取（含旧DOC、图片与扫描件）')
    if len(text.strip())<40:raise ValueError('附件无足够文本，可能需要OCR')
    return text[:60000]
