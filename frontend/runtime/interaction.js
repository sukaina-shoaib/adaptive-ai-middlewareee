// Live results appear as each backend stage completes. Final cards use the
// existing renderer; never transmit raw document or compressed packet data.
(() => {
  const previous = AsklyAPI.prototype.confirm;
  AsklyAPI.prototype.confirm = async function(...args) {
    const id=args[0], chat=document.getElementById("chat");
    if (!chat) return previous.apply(this,args);
    const container=document.createElement("div");
    container.className="askly-live-results";
    chat.appendChild(container);
    const add=(tag,cls,value)=>{
      const el=document.createElement(tag);
      if(cls) el.className=cls;
      if(value!==undefined) el.textContent=value;
      return el;
    };
    const card=(title,cls="")=>{
      const panel=add("section","askly-panel "+cls);
      panel.appendChild(add("h3","askly-panel-title",title));
      container.appendChild(panel);
      return panel;
    };
    const progress=card("Processing your request");
    const message=add("p","askly-caption","Preparing your request...");
    progress.appendChild(message);
    const seen={prompt:false,metrics:false,route:false};
    let running=true;
    const fmt=n=>Number(n||0).toLocaleString();
    function render(data) {
      if(Array.isArray(data.optimized)&&!seen.prompt) {
        seen.prompt=true;
        const p=card("Prompt Optimization");
        p.appendChild(add("div","askly-prompt-text",data.request_preview||"Prompt prepared."));
        p.appendChild(add("p","askly-caption","Original request preview; optimized prompt appears in the final result."));
        message.textContent="Compressing your request...";
      }
      if(data.totals&&!seen.metrics) {
        seen.metrics=true;
        const p=card("Token Compression (SDTC)","askly-compression");
        const grid=add("div","askly-metrics");
        const t=data.totals;
        for(const [title,before,after] of [
          ["Combined tokens",t.before,t.after],
          ["Prompt tokens",t.prompt_before,t.prompt_after],
          ["Document tokens",t.document_before,t.document_after],
          ["Combined bytes",t.before_bytes,t.after_bytes]
        ]) {
          const a=Number(before||0),b=Number(after||0);
          const c=add("div","askly-metric");
          c.appendChild(add("div","askly-metric-label",title));
          c.appendChild(add("div","askly-metric-value",fmt(a)+" → "+fmt(b)));
          c.appendChild(add("div","askly-metric-delta",
            "Reduction: "+(a?((a-b)*100/a).toFixed(2)+"%":"—")));
          grid.appendChild(c);
        }
        p.appendChild(grid);
        p.appendChild(add("p","askly-caption","Live token totals; detailed compressed prompt appears in the final result."));
        message.textContent="Selecting a model...";
      }
      if(Array.isArray(data.routes)&&!seen.route) {
        seen.route=true;
        const p=card("Model Routing");
        const names=(data.route_labels||[]).map(x=>x.provider+" / "+x.model);
        p.appendChild(add("div","askly-prompt-text",names.join("\n")||"Model selected."));
        const waiting=card("Response Generation");
        waiting.appendChild(add("p","askly-caption","Generating original and compressed responses..."));
        message.textContent="Generating your response...";
      }
    }
    async function poll() {
      while(running) {
        try {
          const response=await fetch("/api/runtime/progress/"+encodeURIComponent(id),
            {cache:"no-store"});
          if(running&&response.ok) {
            const data=await response.json();
            if(running&&data&&data.stage) render(data);
          }
        } catch(error) {
          console.debug("Progress update unavailable:",error.message);
        }
        if(!running)break;
        await new Promise(resolve=>setTimeout(resolve,500));
      }
    }
    poll();
    try {return await previous.apply(this,args);}
    finally {running=false;container.remove();}
  };
})();

// ASKLY_VISIBLE_SPELLING_V3

(() => {

    function improveSpellingControl() {

        document.querySelectorAll(
            '#chat label'
        ).forEach(label => {

            if (!label.textContent.includes(
                'Suggested spelling correction:'
            )) return;

            const check = label.querySelector(
                'input[type="checkbox"]'
            );

            if (!check) return;

            label.style.display = 'flex';
            label.style.alignItems = 'center';
            label.style.gap = '12px';
            label.style.padding = '14px';
            label.style.cursor = 'pointer';
            label.style.border = '1px solid #999';
            label.style.borderRadius = '8px';

            check.style.appearance = 'auto';
            check.style.width = '20px';
            check.style.height = '20px';
            check.style.opacity = '1';
            check.style.position = 'static';
            check.style.flexShrink = '0';

            if (label.dataset.spellingReady) return;

            label.dataset.spellingReady = '1';

            check.addEventListener('change', () => {

                console.log(
                    'ASKLY_SPELLING_ACCEPTED:',
                    check.checked
                );

                label.style.borderColor =
                    check.checked ? '#22863a' : '#999';

            });

        });
    }

    new MutationObserver(
        improveSpellingControl
    ).observe(document.getElementById('chat'), {
        childList: true,
        subtree: true
    });

    improveSpellingControl();

})();
