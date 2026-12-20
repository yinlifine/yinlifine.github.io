"""Optional browser regression test (install playwright/chromium separately)."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os,shutil
with sync_playwright() as p:
    executable=os.getenv('CHROMIUM_PATH') or shutil.which('chromium')
    b=p.chromium.launch(headless=True,executable_path=executable,args=['--no-sandbox'])
    page=b.new_page(); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto((Path(__file__).resolve().parents[1]/'docs/index.html').as_uri())
    assert page.locator('#m-total').inner_text()=='85'
    page.locator('#search').fill('天津大学');assert page.locator('.school-item').count()==1
    page.locator('.school-item').click();assert '非定向须近五年' in page.locator('#detail').inner_text();assert '2027-03-01' in page.locator('#detail').inner_text()
    page.locator('#search').fill('上海师范大学');page.locator('.school-item').click();assert '时刻未公布' in page.locator('#detail').inner_text()
    assert page.locator('#material-section').count()==1 and page.locator('#official-downloads').count()==1
    page.locator('#search').fill('河北师范大学');page.locator('.school-item').click();assert '专博' in page.locator('#detail').inner_text()
    assert not errors,errors
    print('PASS browser UI: search, date precision, future batch, separate Ed.D., materials, downloads')
    b.close()
