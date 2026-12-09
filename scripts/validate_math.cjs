#!/usr/bin/env node
/* Validate Markdown math with an existing MathJax installation. No network access. */
const fs = require('fs');
const path = require('path');

function options(argv) {
  const result = {md: null, modules: [], out: null, png: false, sourceOnly: false};
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--node-modules') result.modules.push(path.resolve(argv[++i]));
    else if (arg === '--out') result.out = path.resolve(argv[++i]);
    else if (arg === '--png') result.png = true;
    else if (arg === '--source-only') result.sourceOnly = true;
    else if (arg.startsWith('--') || result.md) throw Error('Unexpected argument: ' + arg);
    else result.md = path.resolve(arg);
  }
  if (!result.md || !result.out || (result.sourceOnly && result.png)) {
    throw Error('Usage: node validate_math.cjs FILE.md --out WORK/math [--source-only | [--node-modules DIR] [--png]]');
  }
  return result;
}

function dependency(name, dirs) {
  try { return require(require.resolve(name, {paths: [__dirname, process.cwd(), ...dirs]})); }
  catch {
    for (const dir of dirs) {
      try { return require(path.join(dir, name)); } catch { /* Try next location. */ }
    }
    throw Error('Dependency unavailable: ' + name + '; supply --node-modules or use another renderer.');
  }
}

function mathRegions(source) {
  // Code and frontmatter do not contain mathematical content for this check.
  let fence = null, frontmatter = false;
  const lines = source.split(/\r?\n/).map((line, index) => {
    if (index === 0 && line.trim() === '---') {frontmatter = true; return '';}
    if (frontmatter) {
      if (line.trim() === '---') frontmatter = false;
      return '';
    }
    const m = line.match(/^\s*([`~]{3,})/);
    if (m) {
      if (!fence) fence = m[1];
      else if (m[1][0] === fence[0] && m[1].length >= fence.length) fence = null;
      return '';
    }
    return fence ? '' : line.replace(/`+[^`\n]*`+/g, '');
  });
  const text = lines.join('\n'), regions = [], problems = [];
  function escaped(index) {
    let slashes = 0;
    while (index > 0 && text[--index] === '\\') slashes++;
    return slashes % 2 === 1;
  }
  for (let i = 0; i < text.length; i++) {
    if (text[i] !== '$' || escaped(i)) continue;
    const display = text[i + 1] === '$';
    const size = display ? 2 : 1, begin = i;
    const contentStart = i + size;
    let close = -1;
    for (let j = contentStart; j < text.length; j++) {
      if (!display && text[j] === '\n') break;
      if (text[j] !== '$' || escaped(j)) continue;
      if (display && text[j + 1] !== '$') continue;
      if (!display && text[j + 1] === '$') continue;
      close = j;
      break;
    }
    const line = text.slice(0, begin).split('\n').length;
    if (close < 0) {
      problems.push({line, error: 'Unclosed math delimiter', display});
      if (display) break;
      continue;
    }
    const tex = text.slice(contentStart, close);
    if (tex.trim()) {
      const region = {tex, display, line};
      if (!display && (/^[ \t]|[ \t\\]$/.test(tex) || /[0-9]/.test(text[close + 1] ?? ''))) {
        problems.push({...region, error: 'Inline delimiters may display as text in Typora.'});
      } else {
        regions.push(region);
      }
    }
    i = close + size - 1;
  }
  return {regions, problems};
}

function sourceError(tex) {
  const control = tex.match(/[\x00-\x08\x0b-\x1f\x7f]/);
  if (control) {
    const point = control[0].charCodeAt(0).toString(16).toUpperCase().padStart(4, '0');
    return 'Unexpected control character U+' + point + ' in TeX.';
  }
  // An ordinary string literal can turn the backslash in \theta into a tab.
  // Permit layout tabs and flag fragments of common commands after a tab.
  const tab = tex.match(/\t(heta|imes|au|ext[a-z]*|ag|frac|ilde)(?![a-z])/i);
  if (tab) return 'Possible escaped TeX command: tab before "' + tab[1] + '".';
}

function writeReport(opt, report) {
  const reportPath = path.join(opt.out, 'math_validation.json');
  fs.writeFileSync(reportPath, JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify({
    mode: report.mode, displayCount: report.displayCount, inlineCount: report.inlineCount,
    errors: report.failures.length, report: reportPath
  }));
  if (report.failures.length) process.exitCode = 1;
}

async function main() {
  const opt = options(process.argv.slice(2));
  const {regions, problems} = mathRegions(fs.readFileSync(opt.md, 'utf8'));
  fs.mkdirSync(opt.out, {recursive: true});
  const displayCount = regions.filter(region => region.display).length;
  const report = {
    source: opt.md, mode: opt.sourceOnly ? 'source-only' : 'mathjax',
    displayCount, inlineCount: regions.length - displayCount, failures: problems, blocks: []
  };
  const renderable = regions.filter(region => {
    const error = sourceError(region.tex);
    if (error) report.failures.push({...region, error});
    return !error;
  });
  if (opt.sourceOnly) {
    writeReport(opt, report);
    return;
  }
  let prefix;
  for (const name of ['mathjax-full/js', '@mathjax/src/js']) {
    try { dependency(name + '/mathjax.js', opt.modules); prefix = name; break; }
    catch { /* Try alternate package. */ }
  }
  if (!prefix) throw Error('MathJax unavailable. Supply an existing mathjax-full or @mathjax/src module directory.');
  const get = name => dependency(prefix + '/' + name, opt.modules);
  const {mathjax} = get('mathjax.js');
  const {TeX} = get('input/tex.js');
  const {SVG} = get('output/svg.js');
  const {liteAdaptor} = get('adaptors/liteAdaptor.js');
  const {RegisterHTMLHandler} = get('handlers/html.js');
  const {AllPackages} = get('input/tex/AllPackages.js');
  const sharp = opt.png ? dependency('sharp', opt.modules) : null;
  const adaptor = liteAdaptor();
  RegisterHTMLHandler(adaptor);
  const doc = mathjax.document('', {
    InputJax: new TeX({packages: AllPackages}),
    OutputJax: new SVG({fontCache: 'none'})
  });
  let displayIndex = 0;
  for (const region of renderable) {
    if (region.display) displayIndex++;
    try {
      const node = doc.convert(region.tex, {display: region.display, em: 16, ex: 8, containerWidth: 900});
      const html = adaptor.outerHTML(node);
      if (/data-mjx-error|data-mml-node="merror"/.test(html)) {
        report.failures.push({...region, error: html});
        continue;
      }
      if (region.display) {
        const name = 'display_' + String(displayIndex).padStart(2, '0');
        const svg = html.match(/<svg[\s\S]*<\/svg>/)?.[0];
        if (!svg) throw Error('MathJax produced no SVG.');
        fs.writeFileSync(path.join(opt.out, name + '.svg'), svg);
        if (opt.png) {
          const preview = region.tex.replace(/\\tag\*?\{[^}]+\}/g, '');
          const image = adaptor.outerHTML(doc.convert(preview, {display: true})).match(/<svg[\s\S]*<\/svg>/)[0];
          await sharp(Buffer.from(image), {density: 180}).flatten({background: '#fff'}).png()
            .toFile(path.join(opt.out, name + '.png'));
        }
        report.blocks.push({line: region.line, svg: name + '.svg', tag: region.tex.match(/\\tag\*?\{([^}]+)\}/)?.[1] || null});
      }
    } catch (error) {
      report.failures.push({...region, error: error.message});
    }
  }
  writeReport(opt, report);
}

main().catch(error => {console.error(error.message); process.exitCode = 1;});
