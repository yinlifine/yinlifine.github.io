const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync(require('path').join(__dirname,'../docs/index.html'),'utf8');
const data=html.match(/<script id="initial-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const js=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const elements={};function el(id){return elements[id]||=({textContent:id==='#initial-data'?data:'',value:'',innerHTML:'',add(){},addEventListener(){},classList:{toggle(){}}});}
const c=vm.createContext({console,URL,URLSearchParams,Intl,Date,Option:function(){},location:{hash:''},history:{replaceState(){}},document:{querySelector:el,querySelectorAll:()=>[]},localStorage:{getItem(){return '{}'}},fetch:async()=>{throw Error('offline')},setInterval(){}});
vm.runInContext(js,c);const total=JSON.parse(data).schools.length;assert.equal(el('#m-total').textContent,total);
function run(code){return vm.runInContext(code,c)}
run("chosen='tju';renderDetail()");assert(el('#detail').innerHTML.includes('科研成果硬性要求')&&el('#detail').innerHTML.includes('2027-03-01'));
run("chosen='shnu';renderDetail()");assert(el('#detail').innerHTML.includes('时刻未公布')&&el('#detail').innerHTML.includes('material-section')&&el('#detail').innerHTML.includes('official-downloads'));
run("chosen='hebtu';renderDetail()");assert(el('#detail').innerHTML.includes('不适用于应届硕士'));
run("monitor={generatedAt:'2026-12-20T00:00:00Z',summary:{ok:1,failed:1},changes:[],discovered:[],noticeEvidence:[{schoolId:'tju',type:'academic',title:'测试公告',url:'https://soe.tju.edu.cn/demo',dateEvidence:['报名时间：2026年12月31日']}],pages:[{schoolId:'tju',ok:false,url:'https://soe.tju.edu.cn/demo2'}]};chosen='tju';renderDetail();renderList();");
assert(el('#detail').innerHTML.includes('测试公告')&&el('#school-list').innerHTML.includes('招生线索 1 条'));
run("filter='leads';renderList()");assert.equal(el('#visiblecount').textContent,'1 / '+total);
run("filter='failed';renderList()");assert.equal(el('#visiblecount').textContent,'1 / '+total);
console.log('PASS: generated HTML JavaScript integration with DOM stub, search data, links, date precision, materials, automatic evidence, failure filter');
