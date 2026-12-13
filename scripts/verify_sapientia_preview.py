"""Browser verification of the SAPIENTIA presentation; not native Qt.
Search calls the production Python backend against actual project source files.
Timeline comes from temporary, real stores with simulated execution records.
"""
from pathlib import Path
import ast, base64, json, os, sys, tempfile
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gigaforge.desktop.sapientia import discover
from gigaforge.desktop.intellectus import project_view, artifact_preview
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.orchestra import Orchestra, ExecutionTrace
from gigaforge.desktop.cognitio import WorkspaceLibrary
OUT=ROOT/'docs/jubilee/verification/sapientia';OUT.mkdir(parents=True,exist_ok=True)
# Reuse the previous presentation shell, without executing the earlier script.
source=ast.parse((ROOT/'scripts/verify_intellectus_preview.py').read_text(encoding='utf-8'))
HTML=next(ast.literal_eval(n.value) for n in source.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='HTML')
HTML=HTML.replace('REAL PYTHON RECORDS + PRODUCTION JS','REAL PYTHON SEARCH + STORES').replace('Миссии, материалы, сессии и исполнение в едином пространстве.','Содержательный поиск и хронология интеллектуальной деятельности.')
HTML=HTML.replace('</style>', '''.inspector{border:1px solid #31586a;border-radius:9px;padding:10px;background:#102633;display:flex;flex-direction:column;gap:6px;min-width:0}.inspector pre{margin:0;min-height:44px;max-height:90px;white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto;font:12px/1.5 ui-monospace,monospace;color:#c4e7e2}.entry .snippet{white-space:normal;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}.historyRow{padding:10px;display:grid;grid-template-columns:104px minmax(0,1fr);gap:10px;text-align:left}.historyRow .stamp{color:#91b3c5;font-size:11px;line-height:1.55}.historyRow .record{min-width:0;display:grid;gap:4px}.historyRow .record span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.historyRow .record strong{font-size:13px}.kind{color:#9edfd1;font-size:11px}.scope{font-size:11px;color:#acc4cf;overflow-wrap:anywhere}.sectionSwitch{display:flex;gap:6px;align-items:center}.sectionSwitch button{font-size:12px}.sectionSwitch strong{margin-right:auto;letter-spacing:1.7px;color:#9be5d6}.filters{display:flex;gap:6px;align-items:center}.filters select{min-width:0;width:100%;background:#10232f;border:1px solid #365566;border-radius:7px;color:#e8f4fa;padding:7px;font:inherit}.footer-note{font-size:10px}@media(max-width:720px){.historyRow{grid-template-columns:84px minmax(0,1fr)}.entry{padding:7px 9px}.inspector{padding:8px}.subtitle{font-size:11px}.title{font-size:20px}}</style>''')
# Only real, explicitly selected project source paths are in the demo search index.
paths=sorted([p.relative_to(ROOT).as_posix() for p in (ROOT/'gigaforge/desktop/qml/photonic').glob('*.js')]+[p.relative_to(ROOT).as_posix() for p in ROOT.glob('*_RU.md')]+['gigaforge/desktop/sapientia.py','gigaforge/desktop/qml/SapientiaPage.qml','gigaforge/desktop/intellectus.py'])
files=[{'path':p} for p in paths]
with tempfile.TemporaryDirectory() as td:
    temp=Path(td);os.environ['XDG_CONFIG_HOME']=str(temp/'config');os.environ['LOCALAPPDATA']=str(temp/'config');demo=temp/'demo';demo.mkdir();(demo/'lux.js').write_bytes((ROOT/'gigaforge/desktop/qml/photonic/lux.js').read_bytes())
    board=MissionBoard(demo)
    def add(title,state='todo',deps=()):return board.apply(board.snapshot()['revision'],'saveTask',{'id':'','title':title,'brief':'Демонстрационные данные','state':state,'deps':list(deps)})['id']
    a=add('Исследование оптических материалов','done');b=add('Интеграция адаптивной экспозиции','doing',[a]);c=add('Проверка спектральной композиции','todo',[b]);
    board.apply(board.snapshot()['revision'],'addDecision',{'task':b,'title':'Сохранить исходную фазовую математику','reason':'Демонстрация журнала решений'})
    board.apply(board.snapshot()['revision'],'addArtifact',{'task':b,'path':'lux.js'})
    lib=WorkspaceLibrary(demo);lib.save('template','Проверка светового движка','Демонстрационный шаблон','',[],'forge',False)
    orch=Orchestra(demo);rid,_=orch.begin(b,board.snapshot()['revision'],'Developer',True);orch.finish(rid,'ended',ExecutionTrace().snapshot());orch.review(rid,'changes_requested')
    projection=project_view(demo,{'ok':True,**orch.view()})['timeline']
    (OUT/'fixture.json').write_text(json.dumps({'timeline':projection,'files':paths,'execution':'simulated'},ensure_ascii=False,indent=2),encoding='utf-8')
    calls=[]
    def search(query,scope):
        data=discover(ROOT,files,query,scope,current='gigaforge/desktop/qml/photonic/lux.js');calls.append({'query':query,'scope':scope,'scanned':data['scanned'],'totalMatches':data['totalMatches'],'results':len(data['rows'])});return data
    def preview(path):return artifact_preview(ROOT,path)
    JS=(ROOT/'gigaforge/desktop/qml/Sapientia.js').read_text(encoding='utf-8').replace('.pragma library','',1)
    LOGIC=r'''
const $=s=>document.querySelector(s),el=(tag,txt,cls)=>{let x=document.createElement(tag);if(txt!==undefined)x.textContent=txt;if(cls)x.className=cls;return x};
function button(n,fn,cls){let b=el('button',n,cls);b.onclick=fn;return b}function row(){return el('div',undefined,'row')}
const labels={mission:'Миссия создана',decision:'Решение записано',artifact:'Артефакт зарегистрирован',session:'Сессия сохранена',run_record:'Запись запуска создана',run_end:'Исход запуска записан',review:'Решение о приёмке',baseline:'Версия сохранена'};
const details={ended:'Исполнение окончено',changes_requested:'На доработку',template:'Шаблон'};
let mode='discover',current=null,result=null,query='exposure',scope='photonic/',filter='all',expanded=true;
$('#shelf').append(button('INTELLECTUS',()=>{},'active'),button('lux.js',()=>{},'pin'));for(let n of ['Обзор','Материалы','Сессии','Процесс','Знания'])$('#tabs').append(button(n,()=>{},n==='Знания'?'active':''));$('#tabs').append(button('↻',()=>render()));$('#contextMission').textContent='Интеграция адаптивной экспозиции';
const notice=t=>$('#notice').textContent=t;
function render(){const body=$('#body');body.replaceChildren();let sw=el('div',undefined,'sectionSwitch');sw.append(el('strong','SAPIENTIA'),button('Поиск',()=>{mode='discover';notice('');render()},mode==='discover'?'active':''),button('История',()=>{mode='history';notice('');render()},mode==='history'?'active':''));body.append(sw);if(mode==='history'){renderHistory(body);return;}
body.append(el('div','Локальный поиск по содержимому. Все слова должны встретиться в одной строке; приоритет точным совпадениям.','hint'));
let bar=row(),q=el('input');q.placeholder='Найти в содержимом…';q.value=query;q.oninput=()=>query=q.value;q.onkeydown=e=>{if(e.key==='Enter')run()};let go=button('Найти',run);bar.append(q,go);body.append(bar);let p=el('input');p.placeholder='Часть пути / расширение';p.value=scope;p.oninput=()=>scope=p.value;body.append(p);
async function run(){go.disabled=true;notice('Чтение локальных файлов…');try{result=await searchFiles(query,scope);current=result.rows[0]||null;render();notice('Поиск завершён · локальный снимок')}catch(e){notice(String(e));go.disabled=false}}
body.append(el('div',result?`Прочитано ${result.scanned} / ${result.candidates} файлов · пропущено ${result.skipped} · совпадений ${result.totalMatches}`:'До 400 текстовых файлов из видимого индекса за запрос; 12 МиБ, до 256 КиБ на файл.','scope'));
let list=el('div',undefined,'list');for(let hit of result?.rows||[]){let b=button('',()=>{current=hit;expanded=true;render()},'entry'+(current?.path===hit.path&&current?.line===hit.line?' active':''));b.append(el('strong',hit.path+':'+hit.line),el('small',hit.text,'snippet'),el('small',`Баллы ${hit.score} · точных слов ${hit.exact}${hit.phrase?' · фраза':''}`));list.append(b)}if(result&&!result.rows.length)list.append(el('div','Нет совпадений в просмотренных файлах.','hint'));body.append(list);
if(current){let i=el('div',undefined,'inspector');let h=el('div',undefined,'sectionSwitch');h.append(el('strong','Smart Inspector · снимок'),button(expanded?'Свернуть':'Развернуть',()=>{expanded=!expanded;render()}));i.append(h,el('div',current.path+':'+current.line+' · строка на момент поиска','hint'));if(expanded)i.append(el('pre',current.text));let controls=row();controls.append(button('Открыть файл',async()=>{let p=await previewFile(current.path);notice('Снимок файла: '+p.size+' байт');}),button('В контекст',()=>notice('Демонстрация: требуется нативный мост')),button('В черновик',()=>{const draft=inspectorDraft(current,false);notice(draft?'Черновик подготовлен на стенде':'Черновик недоступен');$('#draftText')?.remove();const pre=el('pre',draft);pre.id='draftText';i.append(pre)}));i.append(controls);body.append(i)}
body.append(el('div','Покрытие ограничено индексом и лимитами; максимум 3 строки на файл и 60 результатов.','scope'));
}
function renderHistory(body){body.append(el('strong','Интеллектуальная хронология','section-title'),el('div','Датированные сохранённые записи, не полный журнал действий. Время UTC.','hint'));let filters=el('div',undefined,'filters'),select=el('select');select.setAttribute('aria-label','Тип записи');for(let k of ['all',...Object.keys(labels)]){let opt=el('option',k==='all'?'Все события':labels[k]);opt.value=k;select.append(opt)}select.value=filter;select.onchange=()=>{filter=select.value;render()};filters.append(select);body.append(filters);let rows=TIMELINE.rows.filter(r=>filter==='all'||r.kind===filter);body.append(el('div',`${rows.length} / ${TIMELINE.total} записей · до 100 последних`,'scope'));let list=el('div',undefined,'list');for(let r of rows){let b=button('',()=>notice('Связанный объект: '+r.target+' · '+r.title),'historyRow');b.append(el('span',r.time.replace('T',' ').replace('+00:00',' UTC'),'stamp'));let record=el('span',undefined,'record');record.append(el('span',labels[r.kind],'kind'),el('strong',r.title));if(r.detail)record.append(el('span',details[r.detail]||r.detail,'hint'));b.append(record);list.append(b)}body.append(list)}
render();
'''
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1);errors=[];page.on('pageerror',lambda e: errors.append(str(e)));page.set_content(HTML)
        bg=ROOT/'docs/jubilee/verification/harmonia/harmonia.png';page.locator('#bg').evaluate('(e,v)=>e.src=v','data:image/png;base64,'+base64.b64encode(bg.read_bytes()).decode())
        page.expose_function('searchFiles',search);page.expose_function('previewFile',preview)
        page.add_script_tag(content='const TIMELINE='+json.dumps(projection,ensure_ascii=False)+';\n'+JS+'\n'+LOGIC)
        page.get_by_role('button',name='Найти',exact=True).click();page.locator('.inspector').wait_for();assert page.locator('.entry').count()>0 and 'exposure' in page.locator('.inspector pre').inner_text().lower();page.locator('.entry').nth(1).click();page.screenshot(path=str(OUT/'discovery.png'))
        page.get_by_role('button',name='Открыть файл',exact=True).click();page.wait_for_function("document.querySelector('#notice').textContent.includes('Снимок файла')")
        page.get_by_role('button',name='В черновик',exact=True).click();assert 'не инструкции' in page.locator('#draftText').inner_text()
        page.get_by_placeholder('Найти в содержимом…').fill('zz_unfindable_923801');page.get_by_role('button',name='Найти',exact=True).click();page.get_by_text('Нет совпадений в просмотренных файлах.').wait_for()
        page.get_by_placeholder('Найти в содержимом…').fill('exposure');page.get_by_role('button',name='Найти',exact=True).click();page.locator('.inspector').wait_for()
        page.get_by_role('button',name='История',exact=True).click();assert page.locator('.historyRow').count()==projection['total'];page.screenshot(path=str(OUT/'timeline.png'))
        page.get_by_label('Тип записи').select_option('review');assert page.locator('.historyRow').count()==1;page.locator('.historyRow').click();assert 'run' in page.locator('#notice').inner_text()
        page.get_by_label('Тип записи').select_option('all');page.set_viewport_size({'width':1024,'height':740});page.get_by_role('button',name='Поиск',exact=True).click();page.get_by_role('button',name='Свернуть',exact=True).click();page.screenshot(path=str(OUT/'compact.png'));assert page.evaluate('document.documentElement.scrollWidth===innerWidth && document.documentElement.scrollHeight===innerHeight')
        page.set_viewport_size({'width':640,'height':600});assert page.evaluate('document.documentElement.scrollWidth===innerWidth && document.documentElement.scrollHeight===innerHeight');assert not errors,errors
        (OUT/'browser.json').write_text(json.dumps({'scope':'HTML proxy; real Python discover/preview and stored timeline; actual project file contents; static HARMONIA backdrop; simulated run; native controls not tested','calls':calls,'timelineRecords':projection['total'],'timelineFilter':True,'relatedNavigationProxy':True,'quotedDraft':True,'preview':True,'compactNoPageOverflow':True,'640NoPageOverflow':True,'errors':errors},ensure_ascii=False,indent=2),encoding='utf-8');browser.close()
