// Build just the icons and Latin webfonts in use. No browser-side CDN or package loader.
const fs = require('node:fs')
const path = require('node:path')
const sharp = require('sharp')
const {icons} = require('lucide')
const out = 'app/web/static/vendor'
fs.mkdirSync(out,{recursive:true})
const copy = (source,dest) => fs.copyFileSync('node_modules/'+source, path.join(out,dest))
// Opt-in local print reader. Keep every file same-origin. Only downloaded
// after the user chooses an image. LSTM-only core also works without SIMD.
fs.mkdirSync(path.join(out,'print'),{recursive:true})
for(const [source,dest] of [
  ['tesseract.js/dist/tesseract.esm.min.js','reader.mjs'],
  ['tesseract.js/dist/worker.min.js','worker.min.js'],
  ['tesseract.js/dist/worker.min.js.LICENSE.txt','worker.min.js.LICENSE.txt'],
  ['tesseract.js/dist/tesseract.min.js.LICENSE.txt','tesseract.min.js.LICENSE.txt'],
  ['tesseract.js/LICENSE.md','tesseract-LICENSE.txt'],
  ['tesseract.js-core/LICENSE','core-LICENSE.txt'],
  ['tesseract.js-core/tesseract-core-lstm.wasm.js','core.wasm.js'],
  ['@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz','eng.traineddata.gz']
])copy(source,'print/'+dest)
const credits=[
  'RB printed text reader',
  'Tesseract.js and Tesseract.js Core are provided under Apache License 2.0.',
  'https://github.com/naptha/tesseract.js',
  'https://github.com/naptha/tesseract.js-core',
  'English recognition data, 4.0.0_best_int, @tesseract.js-data/eng 1.0.0',
  'https://github.com/naptha/tessdata (package license MIT)',
  'https://github.com/tesseract-ocr/tessdata_fast (upstream Apache License 2.0)',
  'Package contributors include Balearica and jeromewu.',
  '',
  ...['tesseract.js/dist/worker.min.js.LICENSE.txt','regenerator-runtime/LICENSE','zlibjs/LICENSE']
    .map(src=>fs.readFileSync('node_modules/'+src,'utf8').trim()),
  ''
]
fs.writeFileSync(path.join(out,'print/credits.txt'),credits.join('\n'))
// Lazy text import. These modules are only downloaded after a PDF is chosen.
copy('pdfjs-dist/LICENSE','pdfjs-LICENSE.txt')
copy('pdfjs-dist/legacy/build/pdf.min.mjs','pdf.mjs')
copy('pdfjs-dist/legacy/build/pdf.worker.min.mjs','pdf.worker.mjs')
for (const font of ['dm-sans','fraunces']) {
    const moduleName = '@fontsource-variable/'+font
    copy(moduleName+'/LICENSE', font+'-LICENSE.txt')
    for (const style of font === 'fraunces' ? ['normal','italic'] : ['normal']) {
        const file = font+'-latin-standard-'+style+'.woff2'
        copy(moduleName+'/files/'+file, file)
    }
}
copy('lucide/LICENSE','lucide-LICENSE.txt')
copy('tailwindcss/LICENSE','tailwindcss-LICENSE.txt')
const normalize = name => name.replaceAll('-', '').toLowerCase()
const dictionary = Object.fromEntries(Object.entries(icons).map(([name,symbol]) => [normalize(name),symbol]))
const names = new Set(('audio-lines volume-2 volume-x pause play-square crown gauge coffee book-open calendar-days chevron-right chevron-down chevron-up chevron-left x history bookmark bookmark-check list-filter book-marked sun moon carrot shopping-bag shopping-basket shopping-cart plus minus mic mic-off audio-lines square arrow-up arrow-down arrow-up-right arrow-left arrow-right arrow-left-right arrow-down-to-line arrow-up-down copy trash-2 trash pen-line pencil share-2 rotate-ccw rotate-cw refresh-cw shuffle circle circle-check circle-check-big check check-check check-circle-2 circle-alert alert-circle clock clock-3 timer utensils utensils-crossed cooking-pot soup salad cookie glass-water wine heart star sparkles wand-sparkles settings settings-2 sliders-horizontal panels-top-left list-checks layout-grid list rows-3 layout-list fridge refrigerator calendar-plus calendar-check calendar-range calendar-range-2 calendar-clock calendar archive users user-round library-big graduation-cap link link-2 link-2-off image image-plus camera file-text notebook-pen clipboard clipboard-paste clipboard-list clipboard-copy search scan-line scan-text menu ellipsis ellipsis-vertical more-horizontal more-vertical move-up move-down maximize-2 minimize-2 scan expand shrink fullscreen external-link upload download file-down file-up folder-sync folder-open lightbulb badge-check key-round key lock-keyhole fingerprint shield-check eye eye-off circle-help circle-user-round info triangle-alert mail send log-in log-out bell circle-plus circle-minus monitor smartphone laptop wifi-off gift undo-2 book-heart bookmark-plus tag tags filter check-square square-check-big bot message-circle message-circle-plus messages-square messages-square pencil-line hash sticky-note save save-all hard-drive cloud server layers layers-2 database credit-card chart-no-axes-column file-json flame leaf apple citrus cherry wheat fish beef egg milk ice-cream-cone vegan salad pizza sandwich cake-slice banana bean nut bottle-wine repeat repeat-2 pin pin-off play pause chevrons-up-down loader-circle circle-dot dot grip-vertical user-round-plus house cooking-pot package-open package map-pin store truck basket globe scale scroll-text icons monitor-smartphone calendar-plus-2').split(' '))
for (const dir of ['app/web/templates','app/web/static']) {
    for (const f of fs.readdirSync(dir).filter(f=>/\.(js|html)$/.test(f))) {
        const source = fs.readFileSync(path.join(dir,f),'utf8')
        for (const match of source.matchAll(/setting\([^\n]*?,\s*['"][^'"]+?['"],\s*["']([a-z0-9-]+)["']/g)) names.add(match[1])
        for (const match of source.matchAll(/(?:data-lucide=["']|icon\(["'])([a-z0-9-]+)["']/g)) names.add(match[1])
    }
}
const symbols = {}
for(const name of [...names].sort()) {
    const symbol = dictionary[normalize(name)]
    if(!symbol) continue
    symbols[name] = symbol.map(([tag,attrs]) => '<'+tag+' '+Object.entries(attrs).map(([a,v])=>a+'="'+v+'"').join(' ')+'/>').join('')
}
fs.writeFileSync(path.join(out,'icons.js'), '/* Lucide, ISC. See lucide-LICENSE.txt */\nwindow.RB_ICONS='+JSON.stringify(symbols)+';\n')
async function rasterize() {
    const source = 'app/web/static/logo.png'
    for(const dim of [180,192,512,1024]){
        await sharp(source).resize(dim,dim).flatten({background:'#ffffff'}).removeAlpha().png().toFile('app/web/static/rb-'+dim+'.png')
    }
    const nativeDir = 'ios/Kitchen/Assets.xcassets/AppIcon.appiconset'
    if(fs.existsSync(nativeDir)) fs.copyFileSync('app/web/static/rb-1024.png',path.join(nativeDir,'RB.png'))
}
rasterize().catch(err => {console.error(err); process.exitCode=1})
