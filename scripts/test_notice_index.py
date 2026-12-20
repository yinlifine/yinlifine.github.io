from notice_index import extract,classify,attachment_text
from io import BytesIO
from zipfile import ZipFile
assert classify('2027年教育学院学术学位博士申请—考核细则')=='academic'
assert classify('2027年教育博士专业学位招生办法')=='professional'
assert classify('2027年硕博连读招生通知')=='internal'
assert classify('2027年教育学博士复试名单')=='other'
assert extract('2027年教育学院学术学位博士申请—考核细则','报名时间：2026年12月1日09:00至2026年12月31日17:00。')['dateEvidence']
b=BytesIO()
with ZipFile(b,'w') as z:z.writestr('word/document.xml','<doc>'+('教育学博士申请考核报名时间2026年12月31日。'*5)+'</doc>')
assert '报名时间' in attachment_text(b.getvalue(),'a.docx','')
print('PASS classification, date evidence, DOCX extraction')
