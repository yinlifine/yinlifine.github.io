"""Conservative official-site change monitor.

Runs in GitHub Actions every six hours. Does NOT overwrite verified admissions
facts: only updates a separate, clearly labeled, unverified change feed.
"""
from __future__ import annotations
import concurrent.futures
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
import requests
from lxml import html as lhtml
from notice_index import classify, extract, NAV, attachment_text

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / 'data/schools.json'
STATE_FILE = ROOT / 'data/source_state.json'
OUT_FILE = ROOT / 'docs/data/monitor.json'
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
UA = 'Mozilla/5.0 (compatible; AdmissionsNoticeMonitor/1.0; +https://github.com/)'
KEYWORDS = re.compile(r'(2027\s*年?.{0,100}(?:博士|博招)|(?:博士|博招).{0,100}2027)')


def permitted(url):
    try:
        u=urlsplit(url)
        host=(u.hostname or '').lower()
        return u.scheme in ('http','https') and (host.endswith('.edu.cn') or host.endswith('.ac.cn'))
    except ValueError:
        return False


def canon(url):
    return urldefrag(url)[0]


def normalize(s):
    s=re.sub(r'(阅读量|访问量|浏览次数|点击数|点击率|阅读次数)[：:\s]*\d+', '', s)
    s=re.sub(r'\s+', ' ', s)
    return s.strip()


def check(page):
    school,url=page['school'],page['url']
    if not permitted(url):
        return {'url':url,'schoolId':school['id'],'schoolName':school['name'],'error':'站点不是学校官方教育域名'}
    try:
        resp=requests.get(url,headers={'User-Agent':UA,'Accept-Language':'zh-CN,zh;q=0.9,en;q=0.5'},timeout=18,allow_redirects=True)
        resp.raise_for_status()
        if not permitted(resp.url):
            raise ValueError('页面跳转到非教育机构域名')
        content_type=resp.headers.get('content-type','')
        if getattr(resp,'content',b'').startswith(b'%PDF') or '.docx' in resp.url.lower() or 'wordprocessingml' in content_type:
            txt=attachment_text(resp.content,resp.url,content_type)
            return {'url':url,'schoolId':school['id'],'schoolName':school['name'],'title':page.get('label',url),'hash':hashlib.sha256(txt.encode()).hexdigest(),'links':{},'nav':{},'attachments':{},'evidence':extract(page.get('label',''),txt),'checkedAt':NOW}
        if 'text/html' not in content_type and 'text/plain' not in content_type and not resp.text.lstrip().startswith('<'):
            raise ValueError('返回非HTML内容')
        resp.encoding=resp.apparent_encoding if resp.apparent_encoding else resp.encoding
        soup=lhtml.fromstring(resp.text)
        title=normalize(' '.join(soup.xpath('//title/text()')) or url)[:240]
        matches=soup.xpath("//article | //main | //*[@id='vsb_content' or contains(@class,'v_news_content') or contains(@class,'wp_articlecontent') or contains(@class,'article-content')]")
        main=matches[0] if matches else soup
        # Read links before cleanup, so navigation to admissions lists remains visible.
        links={};nav={};attachments={}
        for a in soup.xpath('//a[@href]'):
            label=normalize(a.get('title') or a.text_content())[:240]
            target=canon(urljoin(resp.url,a.get('href','')))
            if label and KEYWORDS.search(re.sub(r'\s+','',label)) and permitted(target):links[target]=label
            elif label and NAV.search(label) and permitted(target) and urlsplit(target).hostname==urlsplit(resp.url).hostname:nav[target]=label
            if (re.search(r'\.(pdf|docx|doc|xlsx)(?:[?#]|$)',target,re.I) or '附件' in label) and permitted(target):attachments[target]=label
        for child in main.xpath('.//script | .//style | .//nav | .//header | .//footer | .//form | .//iframe'):
            child.drop_tree()
        txt=normalize(main.text_content())
        if len(txt)<80 and not links and not nav:raise ValueError('提取到的文本过少，可能是动态页面或扫描件')
        if ('网站维护' in txt and len(txt)<600) or ('验证码' in txt and len(txt)<400):raise ValueError('页面疑似维护/验证码')
        digest=hashlib.sha256(txt[:35000].encode('utf-8')).hexdigest()
        return {'url':url,'schoolId':school['id'],'schoolName':school['name'],
                'title':title,'hash':digest,'links':links,'nav':nav,'attachments':attachments,'evidence':extract(page.get('label') or title,txt),'checkedAt':NOW}
    except Exception as ex:
        return {'url':url,'schoolId':school['id'],'schoolName':school['name'],
                'error':str(ex)[:220], 'checkedAt':NOW}


def load(path,default):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,json.JSONDecodeError): return default


def main():
    schools=json.loads(DATA_FILE.read_text(encoding='utf-8')).get('schools',[])
    if not schools:raise ValueError('院校数据库为空，停止部署')
    old=load(STATE_FILE,{'pages':{},'recentChanges':[],'recentDiscovered':[]})
    old_pages=old.get('pages',{})
    pages=[{'school':s,'url':url} for s in schools for url in list(dict.fromkeys(s.get('monitorUrls',[]))) if permitted(url)]
    print('Checking',len(pages),'official URLs for',len(schools),'universities')
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results=list(pool.map(check,pages))
    # Follow a bounded number of school-owned listing links then actual notices.
    lookup={s['id']:s for s in schools}
    visited={(p['school']['id'],p['url']) for p in pages}
    def follow(rows,key,limit):
        queue=[];counts={}
        for row in rows:
            sid=row['schoolId'];school=lookup[sid]
            for url,label in sorted(row.get(key,{}).items(),key=lambda pair: 0 if re.search(r'教育|0401|0451',pair[1]) else 1):
                if (sid,url) in visited or counts.get(sid,0)>=limit:continue
                # Restrict to the originating official university suffix.
                root=urlsplit(school['portal']).hostname.split('.')[-3:]
                if urlsplit(url).hostname.split('.')[-3:]!=root:continue
                visited.add((sid,url));counts[sid]=counts.get(sid,0)+1
                queue.append({'school':school,'url':url,'label': (row.get('title','')+' · '+label) if key=='attachments' else label})
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:return list(pool.map(check,queue))
    results+=follow(results,'nav',3)
    notices=follow(results,'links',8)
    results+=notices
    results+=follow(notices,'attachments',3)
    evidence=old.get('noticeEvidence',{})
    for row in results:
        ev=row.get('evidence',{})
        if ev.get('currentYear') and (ev.get('educationRelated') or ev.get('dateEvidence')):
            evidence[row['schoolId']+'|'+row['url']]={'schoolId':row['schoolId'],'url':row['url'],'title':row['title'],'checkedAt':NOW,**ev}
    changes=old.get('recentChanges',[])
    discovered=old.get('recentDiscovered',[])
    status=[]
    for result in results:
        url=result['url']; previous=old_pages.get(url)
        err=result.get('error')
        if err:
            status.append({'schoolId':result['schoolId'],'url':url,'ok':False,'error':err})
            # Preserve old baseline on temporary network failures.
            continue
        status.append({'schoolId':result['schoolId'],'url':url,'ok':True,'title':result['title']})
        if previous and previous.get('hash') != result['hash']:
            changes.insert(0,{'schoolId':result['schoolId'],'schoolName':result['schoolName'],
                              'url':url,'title':result['title'],'detectedAt':NOW,'status':'unverified'})
        seen=set(previous.get('links',[])) if previous else set()
        for link,label in result['links'].items():
            if link not in seen:
                discovered.insert(0,{'schoolId':result['schoolId'],'schoolName':result['schoolName'],
                                     'url':link,'title':label,'detectedAt':NOW,'status':'unverified'})
        old_pages[url]={'hash':result['hash'],'title':result['title'],'links':list(result['links']), 'checkedAt':NOW}
    def dedup_recent(items,field):
        picked=[];seen=set();cutoff=dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=45)
        for row in items:
            try:
                when=dt.datetime.fromisoformat(row['detectedAt'].replace('Z','+00:00'))
                if when<cutoff:continue
            except (KeyError,ValueError):continue
            key=(row.get('schoolId'),row.get(field))
            if key in seen:continue
            seen.add(key);picked.append(row)
            if len(picked)>=2000:break
        return picked
    changes=dedup_recent(changes,'url')
    discovered=dedup_recent(discovered,'url')
    state={'pages':old_pages,'recentChanges':changes,'recentDiscovered':discovered,'noticeEvidence':evidence}
    STATE_FILE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    summary={'ok':sum(row['ok'] for row in status),'failed':sum(not row['ok'] for row in status)}
    output={'generatedAt':NOW,'summary':summary,'changes':changes,'discovered':discovered,'pages':status,'noticeEvidence':list(evidence.values())}
    OUT_FILE.parent.mkdir(parents=True,exist_ok=True)
    OUT_FILE.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Completed:',summary,'changes:',len(changes),'new linked notices:',len(discovered))
    for row in status:
        if not row['ok']:print('NOT READABLE:',row['schoolId'],row['url'],row['error'])
    return 0

if __name__=='__main__': sys.exit(main())
