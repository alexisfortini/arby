"""Build the private owner portal from the same source pages as the launch kit."""
import base64
import hashlib
import html
import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
import markdown

ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'docs'/'launch'
STUDIO=HERE/'studio'
STATIC=ROOT/'app'/'web'/'static'
BETA=sys.argv[1]
assert BETA=='https://rb2-preview---arby-7om57xrfla-uc.a.run.app/'
# Identifier, name, source path. Keep stable fragment links for owner bookmarks.
DOCS=[
    ('start','Start here',HERE/'README.md'),
    ('test','Test on your phone',HERE/'testing.md'),
    ('observations','Test results',HERE/'observations.md'),
    ('checklist','Apple checklist',HERE/'app-store'/'submission.md'),
    ('store','Store listing',HERE/'app-store'/'listing.md'),
    ('iphone','iPhone build',ROOT/'ios'/'README.md'),
    ('business','Business plan',HERE/'business.md'),
    ('connections','AI & grocery stores',HERE/'integrations.md'),
    ('data','Data & privacy',HERE/'privacy-data-map.md'),
    ('operations','Server & recovery',HERE/'operations.md'),
    ('art','Photography',HERE/'photography.md'),
    ('setup','Developer setup',ROOT/'README.md'),
]
PAGES={path.resolve():key for key,caption,path in DOCS}
PAGES[HERE/'index.html']='start'
META=[('name','Name'),('subtitle','Subtitle'),('promotional_text','Promotional text'),
      ('keywords','Keywords'), ('description','Description')]
SCREENS={'ask':'Ask Arby','plan':'Plan','recipes':'Recipes','dish':'Recipe','cook':'Cook','shop':'Shopping',
         'stores':'Stores','pantry':'Pantry','connections':'Connections','night':'Dark mode','draft':'Draft',
         'list':'Recipe list','welcome':'Sign in'}
TASKS=set()


def read(path):
    return path.read_text(encoding='utf-8').strip()


def uri(path,mime):
    # Text assets can be checked out with CRLF on Windows. Match Git archive
    # bytes before base64 encoding so rebuilding on a Mac yields the same kit.
    data=path.read_text(encoding='utf-8').encode() if mime.startswith('text/') or mime=='image/svg+xml' else path.read_bytes()
    return 'data:'+mime+';base64,'+base64.b64encode(data).decode()


def file_link(anchor, target):
    # Keep local project paths legible in the browser. Only explicit downloads
    # are embedded. A private workstation path should never enter the artifact.
    rel=target.relative_to(ROOT).as_posix()
    typ=target.suffix
    if typ in {'.csv','.txt','.png'} and target.is_file():
        mime={'.csv':'text/csv','.txt':'text/plain','.png':'image/png'}[typ]
        anchor['download']=target.name
        anchor['href']=uri(target,mime)
    else:
        anchor.name='button'
        del anchor['href']
        anchor['type']='button'
        anchor['class']='source-file'
        anchor['data-path']=rel
        anchor['title']='Show project path · '+rel


def resolve_link(anchor,path):
    url=anchor['href']
    parts=urlsplit(url)
    if parts.scheme in ('http','https'):
        anchor['target']='_blank'
        anchor['rel']='noopener noreferrer'
        if parts.hostname in ('127.0.0.1','localhost'):
            if parts.path=='/decisions':
                anchor['href']='decisions.html'+('#'+parts.fragment if parts.fragment else '')
                anchor['data-owner']='review'
            elif parts.path=='/launch':
                anchor['href']='#start'
                del anchor['target']
            else:
                anchor['data-local']='true'
        return
    if parts.scheme or parts.netloc:
        raise ValueError('Unexpected link scheme in '+str(path))
    target=(path.parent/unquote(parts.path)).resolve() if parts.path else path.resolve()
    assert target.is_relative_to(ROOT) and (target in PAGES or target.exists()),target
    tail=parts.fragment
    if target==HERE/'index.html':
        anchor['href']='#'+(tail or 'start')
    elif target in PAGES:
        anchor['href']='#'+PAGES[target]+('--'+tail if tail else '')
    elif target==HERE/'decisions.html':
        anchor['href']='decisions.html'+('#'+tail if tail else '')
        anchor['data-owner']='review'
        anchor['target']='_blank'
        anchor['rel']='noopener'
    elif target.parent.name=='web-previews':
        anchor['data-screen']=target.stem
        anchor['href']='#screen-'+target.stem
    elif target.parent.name=='en-US' and target.stem in dict(META):
        anchor['href']='#store--copy-'+target.stem
    else:
        file_link(anchor,target)


def render(key,caption,path):
    raw=markdown.markdown(read(path),extensions=['tables','fenced_code','toc','sane_lists'])
    doc=BeautifulSoup(raw,'html.parser')
    for i,heading in enumerate(doc.find_all(['h1','h2','h3','h4'])):
        heading['id']=key+'--'+heading['id']
        heading['tabindex']='-1'
    for table in doc.find_all('table'):
        table.wrap(doc.new_tag('div',attrs={'class':'table-wrap','tabindex':'0','role':'region',
            'aria-label':caption+' table · scroll horizontally'}))
    for anchor in doc.select('a[href]'):
        resolve_link(anchor,path)
    for li in doc.find_all('li'):
        if not li.contents or not str(li.contents[0]).startswith('[ ] '):
            continue
        label=li.get_text(' ',strip=True)[4:]
        task=key+'-'+hashlib.sha256(label.encode('utf-8')).hexdigest()[:12]
        assert task not in TASKS
        TASKS.add(task)
        li.contents[0].replace_with(str(li.contents[0])[4:])
        li['class']='task'
        box=doc.new_tag('input',attrs={'type':'checkbox','name':task,'id':task,'data-task':key,'aria-label':label[:160]})
        inner=doc.new_tag('div')
        for child in list(li.contents):
            inner.append(child.extract())
        li.append(box)
        li.append(inner)
    for pre in doc.find_all('pre'):
        pre.wrap(doc.new_tag('div',attrs={'class':'sample'}))
    if key=='store':
        editor=['<div class="field-copies">']
        for short,label in META:
            val=read(HERE/'app-store'/'metadata'/'en-US'/(short+'.txt'))
            size=str(len(val.encode()))+' bytes' if short=='keywords' else str(len(val))+' characters'
            editor.append(f'<section id="store--copy-{short}"><div><h3>{label}</h3><small>{size}</small>'
                    f'<button type="button" class="minor" data-copy="copy-{short}" aria-label="Copy {label.lower()}">Copy</button></div>'
                    f'<p id="copy-{short}">{html.escape(val)}</p></section>')
        editor.append('</div>')
        first=doc.select_one('.table-wrap')
        for row in first.select('tbody tr')[:5]:
            row.decompose()
        first.insert_before(BeautifulSoup(''.join(editor),'html.parser'))
        heading=doc.select('h2')[1]
        heading.insert_after(BeautifulSoup('<div class="gallery">'+''.join(
            f'<a href="#screen-{k}" data-screen="{k}"><img src="{IMAGES[k]}" width="440" height="956" loading="lazy" alt="">{v}</a>'
            for k,v in list(SCREENS.items())[:6])+'</div>','html.parser'))
    title=doc.h1
    if key=='observations':
        title.find_next_sibling('p').decompose()
        title.insert_after(BeautifulSoup(read(STUDIO/'observations.html'),'html.parser'))
    if key=='start':
        title.string='How to use this kit'
        title.name='h2'
    if key in ('checklist','business'):
        title.insert_after(BeautifulSoup('<div class="progress-tools"><span data-progress="'+key+'"></span>'
             '<button type="button" class="minor" data-pending aria-pressed="false">Hide finished tasks</button></div>','html.parser'))
    return f'<article id="{key}" data-page="{caption}" hidden>'+str(doc)+'</article>'



IMAGES={key:uri(STUDIO/'previews'/(key+'.webp'),'image/webp') for key in SCREENS}
navigation=[]
groups={'start':'Explore','checklist':'App Store','business':'Run Arby','art':'Reference'}
for key,caption,path in DOCS:
    if key in groups:
        navigation.append('<strong>'+groups[key]+'</strong>')
    navigation.append(f'<a href="#{key}">{html.escape(caption)}</a>')
options=''.join(f'<option value="{key}">{html.escape(name)}</option>' for key,name,path in DOCS)
articles='\n'.join(render(*row) for row in DOCS)
assert len(TASKS)==19, f'Check task count, found {len(TASKS)}'
css=read(STUDIO/'owner.css')+'\n'+read(STUDIO/'observations.css')
log=read(STUDIO/'observations.js').replace('__SESSION_FIELDS__',read(HERE/'beta-scorecard.csv')).replace('__MODEL_FIELDS__',read(HERE/'provider-benchmark.csv'))
for token,file in (('DM','dm-sans'),('FRAUNCES','fraunces')):
    css=css.replace('__'+token+'__',uri(STATIC/'vendor'/(file+'-latin-standard-normal.woff2'),'font/woff2'))
credits='\n'.join(read(STATIC/'vendor'/(font+'-LICENSE.txt')) for font in ('dm-sans','fraunces'))
images={key:[SCREENS[key],value] for key,value in IMAGES.items()}
qr=uri(HERE/'phone-test.png','image/png')
images['qr']=['Scan to test Arby',qr]
values={'STYLE':css,'SCRIPT':read(STUDIO/'owner.js')+'\n'+log,'ARTICLES':articles,'QR':qr,'NAV':''.join(navigation),
        'HOME':IMAGES['ask'],'OPTIONS':options,'CREDITS':credits.replace('--','—'),
        'PICTURES':json.dumps(images,ensure_ascii=False).replace('<','\\u003c'),
        'BETA':BETA,'ICON':uri(STATIC/'rb-mark.svg','image/svg+xml')}
out=read(STUDIO/'owner.html')
for key,value in values.items():
    out=out.replace('__'+key+'__',value)
parsed=BeautifulSoup(out,'html.parser')
ids=[t['id'] for t in parsed.select('[id]')]
assert len(set(ids))==len(ids),'Duplicate IDs'
for anchor in parsed.select('a[href^="#"]:not([data-screen])'):
    href=anchor['href']
    assert href[1:] in ids,'Missing destination '+href
if '--check' in sys.argv:
    if read(HERE/'index.html')!=out.strip():
        raise SystemExit('The launch kit is stale. Run npm run owner first.')
else:
    (HERE/'index.html').write_text(out+'\n',encoding='utf-8',newline='\n')
print(f'Owner kit · {len(DOCS)} chapters · {len(TASKS)} tasks · {len(META)} copy fields · {len(out.encode())//1024} KiB')
