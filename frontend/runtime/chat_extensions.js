

// ASKLY_V104_DEFAULT_EXCLUSIVE
function exclusiveStyleV104(inputs, changed) {
  if (!changed.checked) return;
  if (changed.value === 'default') {
    for (const input of inputs) if (input !== changed) input.checked = false;
  } else {
    const def = inputs.find(input => input.value === 'default');
    if (def) def.checked = false;
  }
}
const originalSelectV104 = ChatApp.prototype.select;
ChatApp.prototype.select = function(predicted,data) {
  const result = originalSelectV104.call(this,predicted,data);
  const controls = [...document.querySelectorAll('#chat .choices input[value="default"]')];
  const def = controls[controls.length-1];
  if (def) {
    const grid = def.closest('.choices');
    const inputs = [...grid.querySelectorAll('input[type="checkbox"]')];
    grid.addEventListener('change', e => {
      if (inputs.includes(e.target)) exclusiveStyleV104(inputs,e.target);
    });
    const description=def.closest('label')?.querySelector('small');
    if(description) description.textContent='Preserve confirmed wording for one task group';
  }
  return result;
};

const asklyStyleV108=document.createElement('style');
asklyStyleV108.id='askly-style-v108';
asklyStyleV108.textContent="/* Askly V10.8: burgundy workspace, responsive, light/dark. */\n:root{\n  --bg:#faf7f8;--sidebar:#fff;--ink:#2d2228;--muted:#78656e;--line:#eadde2;\n  --accent:#85052c;--on:#fff;--selected:#f6e7ed;--shadow:0 4px 18px #54233810;\n  --surface:#fff;--soft:#faf5f7;--red-bg:#faeaf0;--red-line:#e7b9c9;\n  --red-ink:#79072c;--red-strong:#a31344;--code-bg:#f2e8ed;\n}\nbody.dark{\n  --bg:#20171c;--sidebar:#291d24;--ink:#f5eef1;--muted:#beaab4;--line:#4d3542;\n  --accent:#ed9ab4;--on:#321522;--selected:#422b36;--shadow:none;\n  --surface:#2c2028;--soft:#33252d;--red-bg:#43242f;--red-line:#774254;\n  --red-ink:#ffcadb;--red-strong:#f2a1bb;--code-bg:#432f39;\n}\nbody{font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,\"Segoe UI\",sans-serif;font-size:14px}\naside{padding:24px 16px;background:var(--sidebar);gap:14px}\n.brand{font:760 31px/1.1 system-ui,sans-serif;letter-spacing:-1.7px;padding:5px 8px 14px}\n.brand span{letter-spacing:.25px;font-size:11px;background:var(--selected);color:var(--accent);border:0}\n#new{border-radius:9px;font-weight:650;min-height:44px}\n.history-row{border-radius:8px}\nheader{background:var(--surface);height:65px;box-shadow:0 1px 0 var(--line);border:0}\nheader strong{font-size:16px;letter-spacing:-.2px}\nheader small{font-size:12px;color:var(--muted)}\n#chat{padding:24px max(24px,calc((100% - 1240px)/2));scroll-behavior: smooth}\n#composer{padding:12px max(24px,calc((100% - 1240px)/2)) max(14px,env(safe-area-inset-bottom));background:var(--bg)}\n.composer-inner{background:var(--surface);border-radius:14px;box-shadow:var(--shadow);padding:10px}\n#prompt{min-height:72px}\nbutton,.attach{border-radius:8px;background:var(--surface)}\n.primary{background:var(--accent)}\n.message.user{background:var(--selected);border:1px solid var(--line);font-size:14px;line-height:1.65}\n.choice{background:var(--surface);border-radius:9px;padding:13px}\n.choice:has(input:checked){border-color:var(--accent);background:var(--selected)}\n#chat .askly-panel{width:100%;max-width:none;border:1px solid var(--line);border-radius:14px;padding:20px;background:var(--surface);box-shadow:var(--shadow);margin:16px 0;white-space:normal;line-height:1.6}\n#chat .askly-panel::before{display:none}\n.askly-panel-title{font-size:15px;font-weight:720;letter-spacing:-.15px;margin:0;color:var(--ink)}\n.askly-panel-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:14px}\n.askly-copy{padding:5px 10px;border-radius:7px;font-size:12px;white-space:nowrap;color:var(--muted)}\n.askly-prompt-text{white-space:pre-wrap;overflow-wrap:anywhere;margin:0;font-size:13.5px;line-height:1.65;border:1px solid var(--line);border-radius:9px;padding:14px;background:var(--soft);max-height:340px;overflow:auto}\n#chat .askly-compression{background:var(--red-bg);border-color:var(--red-line);color:var(--red-ink)}\n.askly-compression .askly-panel-title{color:var(--red-ink)}\n.askly-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:17px}\n.askly-metric{min-width:0;border:1px solid var(--red-line);border-radius:10px;padding:13px 12px;background:var(--surface)}\n.askly-metric-label{font-size:12px;font-weight:600;color:var(--muted);margin-bottom:6px}\n.askly-metric-value{font-size:clamp(15px,1.45vw,20px);font-weight:750;font-variant-numeric:tabular-nums;letter-spacing:-.45px;color:var(--ink);overflow-wrap:anywhere}\n.askly-metric-delta{font-size:12px;font-weight:650;color:var(--red-strong);margin-top:3px}\n.askly-metric-delta.is-increase{color:#b45309}\nbody.dark .askly-metric-delta.is-increase{color:#f3b870}\n.askly-meter{height:4px;border-radius:5px;background:var(--line);overflow:hidden;margin-top:9px}\n.askly-meter-fill{height:100%;background:var(--red-strong);border-radius:5px}\n.askly-compression .askly-prompt-text{background:var(--surface);border-color:var(--red-line);color:var(--ink)}\n.askly-subtitle{font-size:13px;font-weight:700}\n.askly-caption{font-size:12px;color:var(--muted);margin:7px 0 0}\n.askly-compare{display:grid;grid-template-columns:repeat(2,minmax(310px,1fr));gap:16px;width:100%;align-items:start;overflow-x:auto;padding-bottom:8px}\n#chat .askly-compare .askly-panel{margin:0;min-width:0;box-shadow:var(--shadow)}\n#chat .askly-compare .askly-answer-compressed{border-color:var(--red-line)}\n.askly-answer-compressed .askly-panel-head{border-bottom:1px solid var(--red-line);padding-bottom:12px}\n.askly-answer-original .askly-panel-head{border-bottom:1px solid var(--line);padding-bottom:12px}\n.askly-answer-body{font-size:14px;line-height:1.7;overflow-wrap:anywhere;white-space:pre-wrap}\n.askly-answer-body h1,.askly-answer-body h2,.askly-answer-body h3,.askly-answer-body h4,.askly-answer-body h5,.askly-answer-body h6{font-family:inherit;font-size:16px;line-height:1.4;font-weight:720;letter-spacing:0;margin:16px 0 8px}\n.askly-answer-body pre{background:var(--code-bg);border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;white-space:pre-wrap}\n.askly-answer-body code{font-family:ui-monospace,monospace;font-size:12.5px;background:var(--code-bg);border-radius:3px;padding:1px 3px}\n.askly-answer-image{display:block;width:100%;height:auto;border-radius:8px;margin:12px 0}\n.askly-answer-link{color:var(--accent);font-size:13px;font-weight:650}\n@media(max-width:1120px){.askly-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}}\n@media(max-width:900px){#chat{padding:16px}#composer{padding:10px 14px max(10px,env(safe-area-inset-bottom))}}\n@media(max-width:480px){#chat .askly-panel{padding:13px;border-radius:11px}.askly-metrics{gap:7px}.askly-metric{padding:10px 8px}.askly-metric-value{font-size:16px}.askly-prompt-text{padding:10px}.askly-compare{gap:12px}}\n.askly-subtitle{margin:0;text-transform:none;letter-spacing:0;color:var(--red-ink)}\n\n.askly-answer-body{white-space:normal;line-height:1.65;color:var(--ink);min-width:0}\n.askly-answer-body p{margin:0 0 12px}\n.askly-answer-body h1{font-size:20px}.askly-answer-body h2{font-size:18px}\n.askly-answer-body h3{font-size:16px}.askly-answer-body h4,.askly-answer-body h5,.askly-answer-body h6{font-size:14px;text-transform:none;letter-spacing:0;color:var(--ink)}\n.askly-answer-body ul,.askly-answer-body ol{padding-left:22px;margin:8px 0 14px}\n.askly-answer-body li{padding-left:2px;margin:4px 0}\n.askly-answer-body li p{margin:3px 0}\n.askly-answer-body hr{border:0;border-top:1px solid var(--line);margin:17px 0}\n.askly-answer-body blockquote{margin:10px 0 15px;border-left:3px solid var(--red-line);padding:10px 13px;background:var(--soft);color:var(--muted)}\n.askly-answer-body a{color:var(--accent);text-decoration:underline;text-underline-offset:2px}\n.askly-table-wrap{width:100%;max-width:100%;overflow-x:auto;margin:12px 0 18px;border:1px solid var(--line);border-radius:9px;background:var(--surface)}\n.askly-answer-body table{width:100%;table-layout:fixed;border-collapse:collapse;text-align:left;font-size:12.5px;line-height:1.6}\n.askly-answer-body th,.askly-answer-body td{padding:10px 12px;vertical-align:top;border-bottom:1px solid var(--line);border-right:1px solid var(--line);overflow-wrap:anywhere;word-break:normal}\n.askly-answer-body th{background:var(--red-bg);color:var(--red-ink);font-weight:700}\n.askly-answer-body tr:nth-child(even) td{background:var(--soft)}\n.askly-answer-body tbody tr:last-child td{border-bottom:0}\n.askly-answer-body th:last-child,.askly-answer-body td:last-child{border-right:0}\n.askly-answer-body pre{white-space:pre;max-width:100%;overflow:auto}\n.askly-answer-body pre code{padding:0;background:transparent;white-space:pre}\n.askly-answer-body img{max-width:100%}\n.askly-compare>*{min-width:0}\n@media(max-width:760px){.askly-compare{grid-template-columns:repeat(2,minmax(310px,1fr));overscroll-behavior-x:contain;scroll-snap-type:x proximity}.askly-compare>section,.askly-compare>.askly-panel{scroll-snap-align:start}}\n\n/* V11.0 readable/actual prompt view. */\n.askly-view-controls{display:flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:flex-end}\n.askly-view-button{font-size:12px;font-weight:620;padding:6px 10px;border-radius:7px;color:var(--red-ink);background:var(--surface);border:1px solid var(--red-line)}\n.askly-view-button[aria-pressed=\"true\"]{color:var(--on);background:var(--accent);border-color:var(--accent)}\n.askly-compression .askly-panel-head{flex-wrap:wrap}\n@media(max-width:480px){.askly-view-controls{justify-content:flex-start}.askly-view-button{min-height:35px}}\n";
document.head.append(asklyStyleV108);
  // ASKLY_MARKDOWN_V109: GFM Markdown parser and strict DOM allowlist.
  
function asklyRenderMarkdownV110(answer, content) {

    const text = String(content || '');

    try {

        const html = window.marked.parse(text, {
            gfm: true,
            breaks: false,
            async: false
        });

        answer.innerHTML = window.DOMPurify.sanitize(
            html,
            {
                USE_PROFILES: {html: true},
                FORBID_TAGS: [
                    'script', 'style', 'iframe',
                    'form', 'img', 'object', 'embed'
                ]
            }
        );

        answer.style.whiteSpace = 'normal';

        console.log("ASKLY_RENDER_SUCCESS");

    } catch (error) {

        console.error("ASKLY_RENDER_ERROR:", error);
        answer.textContent = text;
        answer.style.whiteSpace = 'pre-wrap';

    }
}

const oldHandle = ChatApp.prototype.handle;
ChatApp.prototype.handle = function(data) {
  if (data.status !== 'completed' && data.status !== 'partial') {
    oldHandle.call(this,data);
    if (data.context_status==='clarify') this.notice('V8 requires clarification.');
    return;
  }
  this.lastData=data; this.stage='idle';
  $('status').textContent=data.status==='completed'?'Response complete':'Partial response';
  const display = data.askly_pipeline_display || {};
  const stats = data.compression_metrics || [];
  const b = stats.reduce((n,m)=>n+Number(m.before||0),0);
  const a = stats.reduce((n,m)=>n+Number(m.after||0),0);
  // ASKLY_UI_V108 — actual SDTC prompt and four metrics only.
  const sum = key => stats.reduce((n,m)=>n+Number(m[key]||0),0);
  const fmt = n => Number(n).toLocaleString();
  const pct = (x,y) => x ? ((x-y)*100/x).toFixed(2)+'%' : '—';
  











const metrics = [
    ['Combined tokens',b,a],
    ['Prompt tokens', sum('prompt_before'), sum('prompt_after')],
    ['Document tokens', sum('document_before'), sum('document_after')]
];

if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}


if (sum('context_before') > 0 || sum('context_after') > 0) {
    metrics.push([
        'Context tokens',
        sum('context_before'),
        sum('context_after')
    ]);
}

  const elem=(tag,cls,text)=>{
    const node=document.createElement(tag);
    if(cls) node.className=cls;
    if(text!==undefined) node.textContent=text;
    return node;
  };
  function copyButton(value,label='Copy') {
    const button=elem('button','askly-copy',label);
    button.type='button';
    button.onclick=async()=>{
      try {await navigator.clipboard.writeText(value);button.textContent='Copied';}
      catch {button.textContent='Select text to copy';}
      setTimeout(()=>button.textContent=label,1800);
    };
    return button;
  }
  const head=(title,copyValue,small=false)=>{
    const row=elem('div','askly-panel-head');
    row.append(elem(small?'h4':'h3',small?'askly-subtitle':'askly-panel-title',title));
    if(copyValue)row.append(copyButton(copyValue));
    return row;
  };
  const promptText = units => (units||[]).map(u=>u.available===false?
    '[Compressed instruction unavailable for this unit]':u.prompt||'').join('\n\n');
  const optimized=promptText(display.optimized);
  const compressedPrompt=promptText(display.compressed);
  const readablePrompt=promptText((display.compressed||[]).map(u=>({...u,prompt:u.readable_prompt ?? u.prompt})));
  if (optimized) {
    const panel=this.message('Prompt Optimization\n'+optimized);
    panel.replaceChildren();
    panel.classList.add('askly-panel');
    panel.append(head('Prompt Optimization',optimized));
    panel.append(elem('div','askly-prompt-text',optimized));
  }
  if(display.default_notice) this.message(display.default_notice);
  
    // ASKLY_FINAL_THREE_METRICS
    const allowedMetrics = new Map();

    for (const row of metrics) {
        if ([
            'Combined tokens',
            'Prompt tokens',
            'Document tokens'
        ].includes(row[0])) {
            allowedMetrics.set(row[0], row);
        }
    }

    metrics.splice(
        0,
        metrics.length,
        ...allowedMetrics.values()
    );

    
        // ASKLY_FINAL_FOUR_METRICS
        metrics.splice(0, metrics.length,
          ['Combined tokens', b, a],
          ['Prompt tokens',
            sum('prompt_before'),
            sum('prompt_after')],
          ['Document tokens',
            sum('document_before'),
            sum('document_after')],
          ['Combined bytes',
            sum('before_bytes'),
            sum('after_bytes')]
        );

        if (stats.length) {
    // Store the plain text too, for the existing chat-history format.
    const summary=metrics.map(([label,x,y])=>label+': '+fmt(x)+' → '+fmt(y)+' | Reduction: '+pct(x,y)).join('\n');
    const panel=this.message('Token Compression (SDTC)\n'+summary+'\n\nCompressed prompt (readable preview)\n'+(readablePrompt||'Compressed prompt unavailable.'));
    panel.replaceChildren();panel.classList.add('askly-panel','askly-compression');
    panel.append(head('Token Compression (SDTC)'));
    const grid=elem('div','askly-metrics');
    for(const [label,x,y] of metrics){
      const card=elem('div','askly-metric');
      card.append(elem('div','askly-metric-label',label));
      card.append(elem('div','askly-metric-value',fmt(x)+' → '+fmt(y)));
      card.append(elem('div','askly-metric-delta'+(y>x?' is-increase':''),x?('Reduction: '+pct(x,y)):'No input'));
      if(x>0){
        const track=elem('div','askly-meter');const bar=elem('div','askly-meter-fill');
        bar.style.width=Math.max(0,Math.min(100,(x-y)*100/x))+'%';
        track.append(bar);track.setAttribute('aria-hidden','true');card.append(track);
      }
      grid.append(card);
    }
    panel.append(grid);
    // ASKLY_VIEW_V110: one prompt viewer, with exact/display-only alternatives.
    const viewHeader=head('Compressed prompt',null,true);
    const controls=elem('div','askly-view-controls');
    const readableButton=elem('button','askly-view-button','Readable');
    const actualButton=elem('button','askly-view-button','Actual compressed');
    readableButton.type=actualButton.type='button';
    const preview=elem('div','askly-prompt-text');
    const description=elem('p','askly-caption');
    const bothViews=(display.compressed||[]).some(u=>u.has_adt);
    let copy=null;
    function showPrompt(actual){
      const visible=(actual?compressedPrompt:readablePrompt)||'Compressed prompt unavailable.';
      preview.textContent=visible;
      readableButton.setAttribute('aria-pressed',String(!actual));
      actualButton.setAttribute('aria-pressed',String(actual));
      if(copy)copy.remove();
      copy=copyButton(visible);controls.append(copy);
      description.textContent=bothViews?(actual?
        'Actual SDTC instruction sent to the model. ADT labels refer to the phrase definitions shown above.':
        'Readable preview — ADT references expanded for display only. Token counts still describe the actual compressed input.'):
        '';
    }
    if(bothViews){
      controls.append(readableButton,actualButton);
      readableButton.onclick=()=>showPrompt(false);
      actualButton.onclick=()=>showPrompt(true);
    }
    viewHeader.append(controls);
    panel.append(viewHeader,preview,description);
    showPrompt(false);
    if((display.compressed||[]).some(u=>u.readable_unavailable))
      panel.append(elem('p','askly-caption','A readable expansion could not be verified; actual compressed text is shown.'));

    if((display.compressed||[]).some(u=>u.source_hidden))
      panel.append(elem('p','askly-caption',''));
  }
  const comparison=elem('div','askly-compare');
  const formatAnswer=asklyRenderMarkdownV110;
  for (const [title,content,images,kind] of [
      ['Original response',data.original_response,data.original_images||[],'original'],
      ['Compressed response',data.final_response,data.images||[],'compressed']]){
    const answer=this.message(title+'\n'+(content||''));
    answer.replaceChildren();answer.classList.add('askly-panel','askly-answer-'+kind);
    answer.append(head(title,content));
    const body=elem('div','askly-answer-body');
    formatAnswer(body,content||'');
    answer.append(body);
    for(const item of images){
      const img=elem('img','askly-answer-image');img.src=item.url;img.alt=title+' image';img.loading='lazy';answer.append(img);
      const link=elem('a','askly-answer-link','Download image');link.href=item.url;link.download='askly-image';answer.append(link);
    }
    comparison.append(answer);
  }
  $('chat').append(comparison);

 $('chat').scrollTop=$('chat').scrollHeight;
};

// ASKLY_ATTACHMENT_UI_V2
// ASKLY_HISTORY_V110: render saved response pairs without altering saved data.
const openChatV110=ChatApp.prototype.openChat;
ChatApp.prototype.openChat=async function(id){
  if(this.busy)return;
  await openChatV110.call(this,id);
  if(this.chatId!==id)return;
  const nodes=Array.from($('chat').children),messages=this.messages||[];
  if(nodes.length!==messages.length)return;
  function upgrade(node,title,content,kind){
    node.classList.add('askly-panel','askly-answer-'+kind);
    node.replaceChildren();
    const row=document.createElement('div');row.className='askly-panel-head';
    const h=document.createElement('h3');h.className='askly-panel-title';h.textContent=title;row.append(h);
    node.append(row);
    const body=document.createElement('div');body.className='askly-answer-body';
    asklyRenderMarkdownV110(body,content);node.append(body);
  }
  for(let i=0;i<messages.length;i++){
    const m=messages[i],next=messages[i+1];
    if(m.user||typeof m.text!=='string')continue;
    if(m.text.startsWith('Original response\n') && next && !next.user && typeof next.text==='string' && next.text.startsWith('Compressed response\n')){
      const first=nodes[i],second=nodes[i+1];
      const comparison=document.createElement('div');comparison.className='askly-compare';
      first.before(comparison);
      upgrade(first,'Original response',m.text.slice('Original response\n'.length),'original');
      upgrade(second,'Compressed response',next.text.slice('Compressed response\n'.length),'compressed');
      comparison.append(first,second);
      i++;
    }else if(m.text.startsWith('Original response\n')||m.text.startsWith('Compressed response\n')){
      const title=m.text.split('\n',1)[0],kind=title==='Original response'?'original':'compressed';
      upgrade(nodes[i],title,m.text.slice(title.length+1),kind);
    }
  }
  $('chat').scrollTop=$('chat').scrollHeight;
};

const originalBind = ChatApp.prototype.bind;
ChatApp.prototype.bind = function(){
  originalBind.call(this);
  const upload=$('upload'), composer=$('composer');

  // ASKLY_ATTACH_TEXT_BUTTON

  if (!document.getElementById('attachTextButton')) {

    const button = document.createElement('button');

    button.id = 'attachTextButton';
    button.type = 'button';
    button.textContent = 'Attach text as file';
    button.title = 'Convert typed or pasted text into a TXT attachment';

    Object.assign(button.style, {
      padding: '7px 12px',
      margin: '5px',
      border: '1px solid var(--line)',
      borderRadius: '8px',
      background: 'var(--surface)',
      color: 'var(--accent)',
      fontSize: '12px',
      cursor: 'pointer'
    });

    
    button.innerHTML = `
      <svg width="19" height="19"
           viewBox="0 0 24 24"
           fill="none"
           stroke="currentColor"
           stroke-width="1.6"
           stroke-linecap="round"
           stroke-linejoin="round">
        <path d="M14 2H6a2 2 0 0 0-2 2v16
                 a2 2 0 0 0 2 2h12
                 a2 2 0 0 0 2-2V8z"/>
        <path d="M14 2v6h6"/>
        <path d="M8 13h8M8 17h8"/>
      </svg>`;

    button.setAttribute(
      'aria-label', 'Attach text as file'
    );

    const uploadLabel = upload.closest('label');

    const microphone = uploadLabel?.nextElementSibling;

    const anchor = microphone?.matches('button')
      ? microphone
      : uploadLabel;

    if (anchor) {
      anchor.insertAdjacentElement('afterend', button);

      const rect = anchor.getBoundingClientRect();

      Object.assign(button.style, {
        width: (rect.width || 44) + 'px',
        height: (rect.height || 44) + 'px',
        padding: '0',
        margin: '0',
        flexShrink: '0',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: '10px'
      });
    }
    

    button.onclick = () => {

      if (this.busy || this.stage === 'selection') {
        this.notice('Finish the current request first.');
        return;
      }

      const promptField = document.getElementById('prompt');
      const text = promptField.value;

      if (!text.trim()) {
        this.notice('Type or paste some text first.');
        promptField.focus();
        return;
      }

      const file = new File(
        [text],
        'pasted-text-' + Date.now() + '.txt',
        {type: 'text/plain'}
      );

      const before = this.files.length;

      this.addFiles([file]);

      if (this.files.length > before) {
        promptField.value = '';

        promptField.dispatchEvent(
          new Event('input', {bubbles: true})
        );

        promptField.focus();
      }
    };
  }


  const label=upload.closest('label');
  if(label){
    label.tabIndex=0; label.setAttribute('role','button');
    label.setAttribute('aria-label','Attach files');
    label.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();upload.click();}};
  }
  upload.onchange=e=>{const files=Array.from(e.target.files||[]);if(files.length)this.addFiles(files);upload.value='';};
  document.addEventListener('dragover',e=>{if(Array.from(e.dataTransfer?.types||[]).includes('Files'))e.preventDefault();});
  document.addEventListener('drop',e=>{const files=Array.from(e.dataTransfer?.files||[]);if(files.length){e.preventDefault();if(!this.busy)this.addFiles(files);}});
  composer.addEventListener('paste',e=>{
    if(this.busy || this.stage==='selection') return;
    const files=Array.from(e.clipboardData?.files||[]);
    if(files.length){e.preventDefault();this.addFiles(files);return;}
    const text=e.clipboardData?.getData('text/plain')||'';
    if(text.length>=2000){
      e.preventDefault();
      this.addFiles([new File([text],'pasted-text-'+Date.now()+'.txt',{type:'text/plain'})]);
    }
  });
};
const originalAddFiles=ChatApp.prototype.addFiles;
ChatApp.prototype.addFiles=function(files){
  if(this.busy||this.stage==='selection'){this.notice('Finish the current request before adding more files.');return;}
  const before=this.files.length;
  originalAddFiles.call(this,files);
  if(this.files.length>before)this.notice(`${this.files.length} file(s) attached. Add a prompt and press Send.`);
};
ChatApp.prototype.renderFiles=function(){
  $('files').replaceChildren();
  this.files.forEach((f,i)=>{
    const chip=document.createElement('span');chip.className='chip';
    const size=f.size>=1048576?` (${(f.size/1048576).toFixed(2)} MB)`:f.size>=1024?` (${(f.size/1024).toFixed(2)} KB)`:'';
    chip.textContent=`${f.name} · ${f.size.toLocaleString()} bytes${size}`;
    const b=document.createElement('button');b.type='button';b.textContent='×';b.setAttribute('aria-label','Remove '+f.name);
    b.onclick=()=>{this.files.splice(i,1);this.renderFiles();};chip.append(b);$('files').append(chip);
  });
};

new ChatApp();
