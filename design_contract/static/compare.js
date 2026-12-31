"use strict";
(()=>{
 const data=JSON.parse(document.getElementById('comparison-model').textContent),s=data.summary,$=id=>document.getElementById(id);
 const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n};
 const fmt=n=>String(n).replace(/\B(?=(\d{3})+(?!\d))/g,',');
 const pct=(n,total)=>n===0?'0%':n*100/total<.01?'<0.01%':(n*100/total).toFixed(2)+'%';
 const label={within_permitted_region:['Within permitted region','good','Changed pixels are entirely inside the declared fixture region.'],protected_change:['Protected changes found','bad','At least one altered RGB pixel lies outside the permitted region.'],unchanged:['No RGB changes','good','The exact selected image pair is pixel-identical.'],unknown:['Unknown','unknown','The expected visible change is not established.']};
 const by=(view,state)=>data.views.find(v=>v.viewport===view&&v.capture_state===state);
 let viewport='desktop',state='rest',zoom='fit',map='difference';
 const buttons=[...document.querySelectorAll('[data-view],[data-state],[data-zoom],[data-map]')];
 function pressed(){for(const b of buttons){const val=b.dataset.view||b.dataset.state||b.dataset.zoom||b.dataset.map;const key=b.dataset.view?viewport:b.dataset.state?state:b.dataset.zoom?zoom:map;b.setAttribute('aria-pressed',String(val===key))}}
 function metric(name,n,sub,cls=''){const d=el('div','metric '+cls);d.append(el('span','',name),el('strong','',fmt(n)),el('small','',sub));return d}
 function line(name,v){const d=el('div','data-line');d.append(el('span','',name),el('strong','',v));return d}
 function legend(cls,txt){const d=el('div','legend-line');d.append(el('span','swatch '+cls),el('span','',txt));return d}
 function image(id,scroll,v,kind,alt){const e=$(id),box=$(scroll);e.src=v.images[kind];e.alt=alt;box.className='image-scroll '+zoom;box.style.setProperty('--native-width',v.width_px+'px');box.scrollLeft=0;box.scrollTop=0}
 function draw(){const v=by(viewport,state);if(!v)return;pressed();
  $('comparison-alias').textContent=v.comparison_alias;$('selection-live').textContent=v.viewport_label+' · '+v.capture_label+' · '+(zoom==='fit'?'Fit to panel':zoom==='one'?'Native 1:1':'Pixelated 2×')+' · Exact archived fixture';
  $('baseline-size').textContent=v.width_px+' × '+v.height_px+' · Raw RGB';$('candidate-size').textContent=v.width_px+' × '+v.height_px+' · Raw RGB';$('map-size').textContent=v.width_px+' × '+v.height_px+' · Derived RGB map';
  $('metric-band').replaceChildren(metric('Changed pixels',v.changed_pixels,pct(v.changed_pixels,v.total_pixels)+' of frame'),metric('Within permitted area',v.changed_in_permitted_pixels,fmt(v.permitted_pixels)+' px permitted','permitted'),metric('Protected changes',v.changed_in_protected_pixels,fmt(v.protected_pixels)+' px protected','protected'),metric('Max RGB channel delta',v.max_channel_delta,'of 255'));
  image('baseline-image','baseline-scroll',v,'baseline','Actual synthetic baseline capture, '+v.viewport_label+' '+v.capture_label);image('candidate-image','candidate-scroll',v,'candidate','Actual synthetic candidate capture, '+v.viewport_label+' '+v.capture_label);
  const d=map==='difference';$('map-title').textContent=d?'Difference heatmap':'Protection overlay';image('map-image','map-scroll',v,map,d?'Exact pixel-difference map; teal permitted changed, pink protected changed, dark gray unchanged':'Candidate protection overlay; teal permitted region and muted protected area');
  $('map-legend').replaceChildren(...(d?[legend('teal','Changed inside permitted region'),legend('pink','Changed outside permitted region'),legend('gray','No RGB change')]:[legend('teal','Permitted region (if any)'),legend('slate','Every pixel outside teal is protected')]));
  const [title,tone,note]=label[v.result];const outcome=$('selected-outcome');outcome.className='selected-outcome '+tone;outcome.replaceChildren(el('strong','',title),el('p','',note));
  const roi=v.permitted_region;$('region-stats').replaceChildren(line('Total viewport pixels',fmt(v.total_pixels)),line('Protected region',fmt(v.protected_pixels)+' px'),line('Permitted region',fmt(v.permitted_pixels)+' px'),line('Changed in permitted region',fmt(v.changed_in_permitted_pixels)),line('Changed in protected region',fmt(v.changed_in_protected_pixels)),line('Unchanged',fmt(v.unchanged_pixels)),line('Permitted rectangle',roi?roi.width_px+' × '+roi.height_px+' px at ('+roi.x_px+', '+roi.y_px+')':'None — full frame protected'));
  $('region-note').textContent=d?'Map brightness tracks maximum absolute RGB channel difference; every nonzero pixel is visibly coded. Counts are computed at original resolution.':'The teal rectangle marks the exact half-open fixture allowance. All muted areas are protected, irrespective of observed changes.';
 }
 $('contract-outcome').className='contract-outcome '+s.contract_fixture_outcome;$('contract-word').textContent=s.contract_fixture_outcome;$('scenario-label').textContent=s.scenario_label+' · archived synthetic only';$('contract-counts').replaceChildren(...['pass','fail','unknown'].map(k=>el('span','',fmt(s.field_counts[k])+' '+k)));
 $('set-alias').textContent=s.comparison_set_alias;
 const head=el('div','summary-head');for(const h of ['Viewport / state','Changed px','Permitted change','Protected change','Recorded region result'])head.append(el('span','',h));$('summary-table').append(head);
 for(const v of s.comparisons){const row=el('div','summary-row'),title=el('span','row-title',v.viewport_label+' · '+v.capture_label);row.append(title);for(const [name,n] of [['Changed',v.changed_pixels],['Permitted change',v.changed_in_permitted_pixels],['Protected change',v.changed_in_protected_pixels]]){const col=el('span','count',fmt(n));col.setAttribute('data-label',name);row.append(col)}const val=label[v.result];row.append(el('span','row-state '+val[1],val[0]));$('summary-table').append(row)}
 // The export carries only the existing concise numeric/closed-schema summary;
 // no image payload, raw SHA, source path, secret or network endpoint.
 $('summary-export').href='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify(s,null,2)+'\n');
 for(const b of buttons)b.addEventListener('click',()=>{if(b.dataset.view)viewport=b.dataset.view;if(b.dataset.state)state=b.dataset.state;if(b.dataset.zoom)zoom=b.dataset.zoom;if(b.dataset.map)map=b.dataset.map;draw()});draw();
})();
