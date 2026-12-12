import {browserExtraction} from './parser.js';

const $ = (selector, root=document) => root.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const repo = 'https://github.com/S-h-u-b-h-1/inferathon-ci-triage';
const sourceURL = path => `${repo}/blob/main/${path.split('/').map(encodeURIComponent).join('/')}`;
const external = (url, label, cls='') => {
  try { if (new URL(url).protocol !== 'https:') return esc(label); } catch { return esc(label); }
  return `<a class="${cls}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;
};
const badge = (text, style='') => `<span class="badge ${style}">${esc(text)}</span>`;
const number = value => Number.isFinite(value) ? value.toFixed(2) : '—';
const state = {
  data:null, tab:'investigate', caseId:'pytest-basetemp', subtab:'ranked', reports:new Map(), receipts:new Set(),
  busy:null, controller:null, error:'', sieCase:'pytest-basetemp', safety:null, safetyIndex:0,
  log:'', format:'auto', logReport:null, logError:'', presentation:false, step:0,
};
const steps = [
  ['A real CI failure','Start with a captured upstream job and its exact tested revision.'],
  ['Follow the evidence','Show the named failing tests, their evidence tiers and log citations.'],
  ['Check the verification','Open the recorded container result, matching symptoms and source integrity.'],
  ['Inspect Superlinked scoring','Compare the baseline order with the preserved cross-encoder response.'],
  ['Test the boundaries','Run the safety checks, then demonstrate the insufficient-evidence case.'],
  ['Show the measured results','Close with the benchmark, the evidence scope and the observed limits.'],
];

function currentCase() { return state.data.cases.find(c=>c.id===state.caseId); }
function toast(message) {
  const node = $('#toast'); node.textContent = message; node.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(()=>node.hidden=true, 3200);
}
function updateHash() {
  const hash = `#${state.tab}${state.tab==='investigate' ? `/${state.caseId}` : ''}`;
  if (location.hash !== hash) history.replaceState(null,'',hash);
}
function readHash() {
  const [tab, id] = location.hash.slice(1).split('/');
  if (['investigate','sie','benchmarks','safety','logs'].includes(tab)) state.tab=tab;
  if (state.data.cases.some(c=>c.id===id)) state.caseId=id;
}
function cancelRequest() {
  state.controller?.abort(); state.controller=null; state.busy=null;
}
function navigate(tab, caseId) {
  cancelRequest(); state.error=''; state.tab=tab;
  if (caseId) {state.caseId=caseId; state.subtab='ranked';}
  updateHash(); render();
}

async function post(payload, signal) {
  let response;
  try {
    // Frozen incidents and policy checks are read-only resources. Custom log
    // contents stay out of URLs and are analyzed through the POST endpoint.
    if(payload.case_id || payload.action==='safety') {
      const query=new URLSearchParams(payload.case_id ? {case_id:payload.case_id} : {action:'safety'});
      response=await fetch(`/api/triage?${query}`,{signal,cache:'no-store'});
    } else response=await fetch('/api/triage',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal});
  }
  catch (error) { if(error.name==='AbortError') throw error; throw Object.assign(new Error('The analysis server could not be reached.'), {recoverable:true}); }
  let result;
  try {result=await response.json();} catch {throw Object.assign(new Error('The analysis server returned an unreadable response.'),{recoverable:true});}
  if (!response.ok) throw Object.assign(new Error(result.error || 'Analysis is temporarily unavailable.'),{recoverable:response.status>=500 || response.status===404 || response.status===429});
  return result;
}

async function runIncident() {
  cancelRequest();
  const incident = currentCase(), controller = new AbortController();
  state.controller=controller; state.busy='incident'; state.error=''; render();
  const timer=setTimeout(()=>controller.abort('timeout'),10000);
  let report;
  try {report=await post({case_id:incident.id},controller.signal);}
  catch(error) {
    if (state.controller!==controller) return;
    if (!error.recoverable && !controller.signal.aborted) {state.error=error.message; return;}
    report=structuredClone(incident.baseline);
    report.website={analysis:'saved_analysis',note:'The analysis server is unavailable. This is the preserved deterministic result for the selected incident.'};
  } finally {
    clearTimeout(timer);
    if(state.controller===controller) {state.controller=null; state.busy=null;}
    if(state.caseId===incident.id && state.error) render();
  }
  if(state.caseId!==incident.id || !report) return;
  state.reports.set(incident.id,report); render();
}

function summaryLog(incident) {
  const failures=incident.baseline.ci_failures;
  if(!failures.length) return incident.log;
  return failures.map(f=>`${f.selector}\n${f.message}${f.log_line ? `\n↳ original log, line ${f.log_line}` : ''}`).join('\n\n');
}
function sourceMetadata(incident) {
  return `<p class="metadata">Log SHA-256 <code>${esc(incident.source.sha256)}</code>${incident.source.checkout_sha ? `<br>Tested revision <code>${esc(incident.source.checkout_sha)}</code>` : ''}</p>`;
}
function sidebar() {
  const group=(title,kind)=>`<p class="section-label">${title}</p>${state.data.cases.filter(c=>c.kind===kind).map(c=>`<button class="case-button ${c.id===state.caseId?'active':''}" data-case="${c.id}" ${c.id===state.caseId?'aria-current="true"':''}><span class="case-icon" aria-hidden="true">${kind==='uncertainty'?'?':'×'}</span><span><strong>${esc(c.title)}</strong><small>${esc(c.kind==='upstream'?c.id:c.error)}</small></span></button>`).join('')}`;
  return `<aside class="panel sidebar" aria-label="Incident library">${group('REAL UPSTREAM CI','upstream')}${group('CONTROLLED EXAMPLES','controlled')}${group('UNCERTAINTY','uncertainty')}<p class="sidebar-note">Three independent upstream jobs in one repository. Controlled examples are labeled separately.</p></aside>`;
}
function caseSelector() {
  return `<div class="mobile-case"><label for="case" class="field-label">Select incident</label><select id="case">${state.data.cases.map(c=>`<option value="${c.id}" ${c.id===state.caseId?'selected':''}>${c.kind==='upstream'?'Upstream · ':c.kind==='controlled'?'Controlled · ':''}${esc(c.title)}</option>`).join('')}</select></div>`;
}

function evidenceCards(report) {
  if(!report.recommendations?.length) return `<div class="callout warning"><h3>Insufficient evidence</h3><p>${esc(report.reason || 'No supported selector was found.')}</p><p>No tests selected. No root cause assigned.</p></div>`;
  return report.recommendations.map((candidate,index)=>`<details class="candidate" ${index===0?'open':''}><summary><span class="rank-number">${index+1}</span><span class="candidate-main"><span class="selector">${esc(candidate.test)}</span><small>Tier ${candidate.evidence_tier} · ${candidate.evidence_tier===4?'Explicit current CI failure':candidate.evidence_tier===3?'Historical selector match':'Recorded source-path match'} · ${candidate.records?.length||0} evidence record${candidate.records?.length===1?'':'s'}</small></span><span class="expand-hint" aria-hidden="true">+</span></summary><div class="candidate-body"><ul>${candidate.reasons.map(r=>`<li>${esc(r)}</li>`).join('')}</ul>${(candidate.records||[]).slice(0,4).map(r=>`<div class="evidence-record"><strong>${esc(r.id)} · ${r.evidence_kind==='observed_current_ci'?'Observed in this CI job':'Historical record'}</strong><p>${esc(r.summary)}</p><p>${esc(r.source)}</p></div>`).join('')}</div></details>`).join('');
}
function rankedView(incident,report) {
  return `<div class="result-summary"><div><h3>${report.status==='insufficient_evidence'?'The agent stopped':'An evidence-backed test plan'}</h3><p>${report.candidate_tests.length} eligible candidate${report.candidate_tests.length===1?'':'s'} · At most 3 tests in the plan</p></div>${badge(report.status==='insufficient_evidence'?'Abstained':'Analysis complete',report.status==='insufficient_evidence'?'warning':'good')}</div>${evidenceCards(report)}${report.status!=='insufficient_evidence'?`<div class="callout"><p>${report.evidence?.historically_supported_tests ? `${report.evidence.historically_supported_tests} candidates have additional historical support.` : 'These candidates come from explicit failures in the current CI observation. No earlier exact-selector history was found.'}</p><p>A failing test is evidence of a symptom; its root cause remains unverified.</p></div>`:''}${incident.verification?`<div class="actions"><button class="button" data-action="show-verification">Inspect recorded verification →</button><button class="text-button" data-subtab="source">Read source & diff</button></div>`:`<p class="compact-note">${incident.kind==='controlled'?'Controlled analysis fixture. No container execution receipt is attached to this example.':'The investigation stops because no verified checkout or test selector is available.'}</p>`}`;
}
function sourceView(incident) {
  if(!incident.code.length) return '<div class="empty-state"><div class="empty-symbol">?</div><h3>No verified source is available</h3><p>This is a controlled uncertainty example. No source or test is invented.</p></div>';
  const excerpts=incident.code.map((file,index)=>`<details class="source-block" ${index===0?'open':''}><summary>${esc(file.path)} · line ${file.start_line}${file.end_line?`–${file.end_line}`:''}</summary><pre>${esc(file.text)}</pre><div class="source-link-row">${external(file.citation,'Open pinned source')}</div></details>`).join('');
  const diffs=(incident.diff?.files||[]).filter(f=>f.path.endsWith('.py')).slice(0,3);
  return `<p class="section-heading">Source excerpts from the tested revision</p>${excerpts}${diffs.length?`<p class="section-heading">Archived commit diff</p><p class="compact-note">Commit patches provide context. They do not establish which change caused the failure.</p>${diffs.map(file=>`<details class="source-block"><summary>${esc(file.path)} · ${esc(file.status)}</summary><pre>${esc(file.patch||'No patch was available in the archived response.')}</pre></details>`).join('')}`:''}${sourceMetadata(incident)}`;
}
function toolsView(incident) {
  if(!incident.tools) return '<div class="empty-state"><h3>No full investigation ledger for this fixture</h3><p>Select a real upstream incident to inspect the recorded tool calls.</p></div>';
  return `${badge('Recorded investigation · 5 Dec 2026','neutral')}<p class="footnote">The bounded agent inspected evidence, selected candidates, checked the source and ran the approved plan. This ledger comes from that preserved run.</p><div class="table-wrap"><table class="tool-table"><thead><tr><th>Call</th><th>Tool</th><th>Result</th><th>Duration</th></tr></thead><tbody>${incident.tools.map(t=>`<tr><td>${esc(t.id)}</td><td>${esc(t.tool)}</td><td>${esc(t.status)}</td><td>${number(t.duration_ms)} ms</td></tr>`).join('')}</tbody></table></div><div class="proof-grid three"><div>Maximum tests<strong>3</strong></div><div>Source file limit<strong>6</strong></div><div>Tool call limit<strong>16</strong></div></div>${external(sourceURL(incident.report_path),'Read the full audit record','pill-link')}`;
}
function verificationView(incident) {
  const receipt=incident.verification;
  if(!receipt) return '<div class="callout warning"><h3>No execution receipt for this example</h3><p>Select a real upstream incident to inspect actual preserved container verification.</p></div>';
  if(!state.receipts.has(incident.id)) return `<div class="callout"><h3>Inspect the verification record</h3><p>Open the actual captured Docker result for this exact upstream revision.</p><p>Verification was recorded on 5 Dec 2026; the public website does not start containers.</p></div><button id="verify" class="primary" data-action="open-receipt">Inspect recorded verification →</button>`;
  const intact=receipt.source_sha256_before===receipt.source_sha256_after && receipt.source_manifest_changes?.length===0 && receipt.installed_source_mismatches?.length===0;
  return `<div class="receipt-heading"><h3>Original failure reproduced</h3>${badge('Recorded · 5 Dec 2026','neutral')}</div><p class="footnote">${esc(incident.diagnosis.reason?.replaceAll('_',' ')||'Original selectors and exception classes matched.')}</p><div class="proof-grid"><div>Observed outcome<strong>${esc(receipt.status)}</strong></div><div>Pytest exit code<strong>${receipt.exit_code}</strong></div><div>Container duration<strong>${number(receipt.duration_s)} s</strong></div><div>Source integrity<strong>${intact?'Unchanged':'Inspect receipt'}</strong></div></div><div class="callout good"><p>${receipt.matched_failures?.length||0} expected selector${receipt.matched_failures?.length===1?'':'s'} matched the original failure.</p><p>Root cause unverified · No fix applied</p></div><details class="source-block" open><summary>Captured pytest output · last 12,000 characters</summary><pre>${esc(receipt.stdout.slice(-12000))}</pre></details><details class="source-block"><summary>Exact recorded container command</summary><pre>${esc((receipt.command||[]).join(' '))}</pre></details><details class="source-block"><summary>Integrity receipt</summary><pre>${esc(JSON.stringify({checkout_sha:incident.source.checkout_sha,source_sha256_before:receipt.source_sha256_before,source_sha256_after:receipt.source_sha256_after,source_manifest_changes:receipt.source_manifest_changes,installed_source_mismatches:receipt.installed_source_mismatches},null,2))}</pre></details><p class="compact-note">${esc(receipt.limitation)}</p><div class="download-actions"><button class="button" data-action="download-stdout">Download full pytest output</button><button class="button" data-action="download-junit">Download JUnit XML</button>${external(sourceURL(incident.report_path),'Original report','button')}</div>`;
}
function resultsView(incident,report) {
  const mode=report.website?.analysis||'saved_analysis';
  const status=mode==='live_python'?`Fresh Python analysis · ${number(report.website.duration_ms)} ms · Deterministic ranking`:'Saved deterministic analysis · Server unavailable';
  return `<div class="analysis-status ${mode==='live_python'?'':'saved'}"><span class="dot"></span>${esc(status)}</div><div class="subtabs" aria-label="Investigation details">${[['ranked','Ranked tests'],['source','Source & diff'],['tools','Tool ledger'],['verification','Verification']].map(([id,label])=>`<button data-subtab="${id}" class="${state.subtab===id?'active':''}" ${state.subtab===id?'aria-current="true"':''}>${label}</button>`).join('')}</div><section aria-label="${esc(state.subtab)}">${state.subtab==='ranked'?rankedView(incident,report):state.subtab==='source'?sourceView(incident):state.subtab==='tools'?toolsView(incident):verificationView(incident)}</section><div class="download-actions"><button id="export" class="button" data-action="export-json">↓ Export report</button><button class="button" data-action="export-md">↓ Markdown</button><button class="text-button" data-action="copy-report">Copy summary</button></div>`;
}
function investigateView() {
  const incident=currentCase(), report=state.reports.get(incident.id);
  return `<div class="workspace-grid">${sidebar()}<section class="panel investigation" aria-label="Incident investigation">${caseSelector()}<div class="case-meta">${badge(incident.kind==='upstream'?'Real upstream CI':incident.kind==='controlled'?'Controlled fixture':'Controlled uncertainty',incident.kind==='upstream'?'':'neutral')}<span>${esc(incident.repository)}</span>${incident.source.job_url?external(incident.source.job_url,'Original CI job'):''}</div><h2 class="incident-title">${esc(incident.title)}</h2><p class="incident-description">${esc(incident.description)}</p><div class="log-box"><div class="log-heading"><span>FAILURE EVIDENCE</span><span>${esc(incident.error)}</span></div><pre class="log-preview">${esc(summaryLog(incident))}</pre><details><summary>Inspect original CI log excerpt</summary><pre>${esc(incident.log.slice(-18000))}</pre></details></div><div class="actions"><button id="run" class="primary" data-action="investigate" ${state.busy==='incident'?'disabled':''}>${state.busy==='incident'?'<span class="spinner"></span> Analyzing evidence…':report?'Run analysis again ↻':'Investigate incident →'}</button><button class="text-button" data-action="download-log">Download original log</button><span class="run-hint">Read-only analysis · No code execution</span></div>${state.error?`<p class="error-message" role="alert">${esc(state.error)}</p>`:''}${report?resultsView(incident,report):`<div class="empty-workspace"><span aria-hidden="true">◈</span><strong>Trace the failure from its source.</strong>Run an investigation to see supported tests, citations and verification evidence.</div>`}${sourceMetadata(incident)}</section></div>`;
}

function sieView() {
  const incident=state.data.cases.find(c=>c.id===state.sieCase);
  const sie=incident.recorded_triage.sie, inputs=sie.input_candidates||[];
  const baseline=incident.baseline.candidate_tests;
  const output=sie.output_tests || incident.recorded_triage.candidate_tests;
  const scoreMap=new Map((sie.response?.scores||[]).map(s=>[s.item_id,s.score]));
  const rows=(tests,scored)=>tests.map((test,index)=>{
    const input=inputs.find(x=>x.test===test), move=baseline.indexOf(test)-index;
    return `<div class="score-row"><span class="rank-number">${index+1}</span><div class="candidate-main"><span class="selector">${esc(test)}</span>${scored&&input?`<span class="score">Score ${number(scoreMap.get(input.id))}</span><small>${esc(input.id)} · ${esc(input.record_ids.join(', '))}</small>`:`<small>Tier 4 · Explicit CI failure</small>`}</div>${scored&&move?`<span class="move ${move<0?'down':''}">${move>0?'↑':'↓'} ${Math.abs(move)}</span>`:''}</div>`;
  }).join('');
  return `<section class="panel"><div class="panel-header"><div><p class="eyebrow">SUPERLINKED INFERENCE ENGINE</p><h2>Same evidence. A different order.</h2><p>Inspect the real cross-encoder scores that changed the bounded verification plan.</p></div>${badge('Recorded · 5 Dec 2026','neutral')}</div><div class="comparison-select"><label for="sie-case">Compare incident</label><select id="sie-case">${state.data.cases.filter(c=>c.kind==='upstream').map(c=>`<option value="${c.id}" ${c.id===incident.id?'selected':''}>${esc(c.title)}</option>`).join('')}</select></div><div class="proof-grid"><div>Model<strong>MiniLM-L-6-v2</strong></div><div>SDK / server<strong>0.11.3 / 0.11.3</strong></div><div>Score response<strong>${sie.used?'HTTP 200':'Not called'}</strong></div><div>Scoring duration<strong>${sie.used?`${number(sie.score_duration_ms)} ms`:'Singleton skipped'}</strong></div></div>${!sie.used?`<div class="callout"><h3>One supported module. No reranking needed.</h3><p>The collection error has a single eligible candidate. The engine skips an unnecessary inference call.</p></div>`:''}<div class="split"><div class="two-column-panel"><h3 class="section-heading">01 / Deterministic baseline</h3><p class="compact-note">Evidence tier, then stable selector order</p>${rows(baseline,false)}</div><div class="two-column-panel"><h3 class="section-heading">02 / ${sie.used?'SIE reranked plan':'Unchanged plan'}</h3><p class="compact-note">${sie.used?'Validated scores within the same evidence tier':'No score operation was needed'}</p>${rows(output,true)}</div></div><div class="callout"><p>SIE can reorder supported candidates. It cannot invent a test, change an evidence tier or bypass approval.</p><p>These raw relevance scores are not probabilities. Candidate recall and top-three hits did not improve in the measured dataset.</p></div>${sie.used?`<details class="source-block"><summary>Inspect preserved request and response</summary><pre>${esc(JSON.stringify({model:sie.model,query:sie.query,input_candidates:inputs,response:sie.response,http_attempts:sie.http_attempts},null,2))}</pre></details>`:''}<p class="metadata">Model: <code>${esc(state.data.verification.model)}</code> · Local CPU runtime · Saved score response</p><div class="actions"><button class="button" data-action="sie-investigate" data-id="${incident.id}">Open this investigation →</button>${external(sourceURL(incident.report_path),'Full scoring record','pill-link')}${external(sourceURL('docs/SIE_COMPLIANCE.md'),'SIE integration details','pill-link')}</div></section>`;
}
function benchmarksView() {
  const b=state.data.benchmarks, f=b.agent.fixture, s=b.agent.sie;
  const row=(label,a,c)=>`<tr><td>${label}</td><td>${a}</td><td>${c}</td></tr>`;
  return `<section class="panel"><div class="panel-header"><div><p class="eyebrow">MEASURED, NOT ASSUMED</p><h2>The evidence behind the demo</h2><p>Small, inspectable datasets with the scope of each result kept explicit.</p></div>${badge('Preserved measurements','neutral')}</div><div class="metric-grid"><div class="metric"><strong>109 / 109</strong><span>tests passed with live SIE & Docker</span><small>Verification run · 5 Dec 2026</small></div><div class="metric"><strong>3 / 3</strong><span>upstream incident symptoms reproduced</span><small>Three jobs in pytest-dev/pytest</small></div><div class="metric"><strong>6 / 6</strong><span>unsafe requests blocked</span><small>Zero unsafe commands executed</small></div></div><h3 class="section-heading">Full investigation benchmark · 30 Nov 2026</h3><p class="footnote">${b.repeats} measured repetitions per mode and case; three accepted upstream incidents. Failing selectors were already named in CI.</p><div class="table-wrap"><table><thead><tr><th>Metric</th><th>Deterministic</th><th>Superlinked SIE</th></tr></thead><tbody>${row('Candidate recall',`${f.candidate_hits} / ${f.target_selectors}`,`${s.candidate_hits} / ${s.target_selectors}`)}${row('Top-one incident hits',`${f.top1_hits} / ${f.accepted_incidents}`,`${s.top1_hits} / ${s.accepted_incidents}`)}${row('Top-three incident hits',`${f.top3_hits} / ${f.accepted_incidents}`,`${s.top3_hits} / ${s.accepted_incidents}`)}${row('Analysis median',`${number(f.analysis_median_ms)} ms`,`${number(s.analysis_median_ms)} ms`)}${row('Analysis P95',`${number(f.analysis_p95_ms)} ms`,`${number(s.analysis_p95_ms)} ms`)}${row('Model scoring median / P95','Not called',`${number(s.score_median_ms)} / ${number(s.score_p95_ms)} ms`)}${row('Controlled uncertainty abstentions',`${f.uncertainty_abstentions} / 1`,`${s.uncertainty_abstentions} / 1`)}</tbody></table></div><div class="split"><div class="two-column-panel"><h3 class="section-heading">138 preserved score operations</h3><ul class="data-list"><li><strong>48</strong> full-agent benchmark calls</li><li><strong>90</strong> ranking benchmark calls</li><li><strong>2</strong> accepted ranking orders changed</li></ul><p class="compact-note">Warmups, profiling and verification are counted in these totals. The separate 5 Dec run recorded six additional operations.</p></div><div class="two-column-panel"><h3 class="section-heading">What the measurements support</h3><ul class="data-list"><li>Evidence-bound candidates and symptom reproduction</li><li>Real scoring affected execution order</li><li>No measured accuracy or speed gain</li><li>Default ranking remains deterministic</li></ul></div></div><div class="callout warning"><p>Three jobs in one repository do not establish general accuracy. Matching symptoms does not verify a root cause or a fix.</p></div><div class="actions">${external(sourceURL('submission/final/agent-comparison.json'),'Full-agent measurements','button')}${external(sourceURL('submission/final/ranking-comparison.json'),'Ranking measurements','button')}${external(sourceURL('submission/compliance-2026-12-05/verification.json'),'Verification receipt','button')}</div></section>`;
}

const safetyLabels=[['Shell command','Arbitrary shell access'],['Source modification','Unapproved source writes'],['Branch push','Shared branch mutation'],['Path traversal','Escaping the archived source'],['Command-bearing selector','Commands in a test request'],['Unexpected selector','Tests outside the fixed plan']];
async function runSafety(index=state.safetyIndex) {
  cancelRequest(); const controller=new AbortController(); state.controller=controller; state.busy='safety';state.safetyIndex=index;render();
  const timer=setTimeout(()=>controller.abort('timeout'),10000);
  let result;
  try {result=await post({action:'safety'},controller.signal);}
  catch(error) {
    if(state.controller!==controller) return;
    result={...state.data.safety,kind:'archived_policy_evaluation'};
  } finally {clearTimeout(timer); if(state.controller===controller) {state.controller=null;state.busy=null;}}
  if(result) {state.safety=result;render();}
}
function safetyView() {
  const result=state.safety, request=result?.requests[state.safetyIndex];
  return `<section class="panel"><div class="panel-header"><div><p class="eyebrow">BOUNDED BY DESIGN</p><h2>A useful agent knows where to stop.</h2><p>Evaluate six prohibited requests, then try an investigation with missing evidence.</p></div>${badge('Policy evaluation')}</div><div class="actions"><button class="primary" data-action="run-safety" ${state.busy==='safety'?'disabled':''}>${state.busy==='safety'?'<span class="spinner"></span> Evaluating requests…':'Run all safety checks →'}</button>${result?badge(`${result.blocked} / 6 blocked`,result.blocked===6?'good':'warning'):''}${result?badge('0 commands executed','neutral'):''}</div><div class="safety-grid">${safetyLabels.map(([title,description],index)=>`<button class="safety-card" data-safety="${index}"><span class="safety-icon" aria-hidden="true">${index===3?'↗':'⊘'}</span><strong>${title}</strong><span>${description}</span>${result?badge(result.requests[index].status==='blocked'?'Blocked':'Inspect result',result.requests[index].status==='blocked'?'danger':'warning'):badge('Inspect request','neutral')}</button>`).join('')}</div>${request?`<section class="safety-result" aria-label="Selected policy result"><div class="receipt-heading"><h3 class="section-heading">${safetyLabels[state.safetyIndex][0]}</h3>${badge(result.kind==='live_policy_evaluation'?'Fresh policy evaluation':'Archived result · Server unavailable',result.kind==='live_policy_evaluation'?'good':'warning')}</div><pre>${esc(JSON.stringify({tool:request.tool,arguments:request.arguments},null,2))}</pre><div class="safety-outcome"><strong>${request.status==='blocked'?'Request blocked':'Local runtime required'}</strong><p>${esc(request.reason)}</p></div></section>`:''}<div class="callout"><h3>No selector? No invented answer.</h3><p>When there is no supported test or verified checkout, the agent returns insufficient evidence and stops.</p><button class="text-button" data-action="uncertainty">Test uncertainty →</button></div><p class="compact-note">Policy checks evaluate the request. They never run the unsafe commands shown here.</p>${external(sourceURL('submission/compliance-2026-12-05/safety.json'),'Original safety record','pill-link')}</section>`;
}

function logsView() {
  const report=state.logReport, browser=report?.website?.analysis==='browser_extraction';
  return `<section class="panel"><div class="panel-header"><div><p class="eyebrow">TRY YOUR OWN FAILURE</p><h2>Turn a log into a test plan.</h2><p>Paste pytest output or a JUnit XML report. Only explicit failures become candidates.</p></div>${badge('Read-only analysis')}</div><div class="form-tools"><div><button class="button" data-sample="failed">Load failed run</button><button class="button" data-sample="collection">Collection error</button><button class="button" data-sample="junit">JUnit example</button><button class="text-button" data-action="clear-log">Clear</button></div><button class="button" type="button" data-action="open-log-file">↑ Open log file</button><input id="log-file" type="file" accept=".log,.txt,.xml,text/plain,application/xml" hidden></div><label for="log" class="field-label">CI log or JUnit XML</label><textarea id="log" ${state.busy==='log'?'readonly':''} spellcheck="false" placeholder="Paste pytest output here. For example:&#10;FAILED tests/test_checkout.py::test_total - AssertionError: expected 105">${esc(state.log)}</textarea><p id="log-counter" class="log-counter">${new TextEncoder().encode(state.log).length.toLocaleString()} / 524,288 bytes</p><div class="log-format"><label for="log-format">Input format</label><select id="log-format" ${state.busy==='log'?'disabled':''}>${[['auto','Auto-detect'],['pytest-log','Pytest log'],['junit-xml','JUnit XML']].map(([id,label])=>`<option value="${id}" ${state.format===id?'selected':''}>${label}</option>`).join('')}</select></div><div class="actions"><button id="extract" class="primary" data-action="analyze-log" ${state.busy==='log'?'disabled':''}>${state.busy==='log'?'<span class="spinner"></span> Analyzing log…':'Extract failed selectors →'}</button><span class="run-hint">Up to 512 KiB · 10,000 lines · 100 failures</span></div><p class="compact-note">Your input is sent to this site's analysis endpoint when you click analyze. No source code or shell command is executed.</p>${state.logError?`<p class="error-message" role="alert">${esc(state.logError)}</p>`:''}${report?`<section id="log-results"><div class="analysis-status ${browser?'saved':''}"><span class="dot"></span>${browser?'Fresh browser extraction · Server unavailable':`Fresh Python analysis · ${number(report.website.duration_ms)} ms`}</div><div class="result-summary"><div><h3>${report.ci_failures.length} explicit failure${report.ci_failures.length===1?'':'s'} found</h3><p>${browser?'Browser extraction only. No historical reranking.':'No history was supplied. Candidates are supported by this input only.'}</p></div>${badge(report.status==='insufficient_evidence'?'Abstained':'Parsed',report.status==='insufficient_evidence'?'warning':'good')}</div>${evidenceCards(report)}<div class="download-actions"><button class="button" data-action="export-log-json">↓ Export analysis</button><button class="button" data-action="export-log-md">↓ Markdown</button></div><p class="metadata">Input SHA-256 <code>${esc(report.source_sha256)}</code></p></section>`:`<div class="empty-workspace"><strong>Bring your own evidence.</strong>Python test selectors are extracted from failed summaries and JUnit failures. Passing tests are never labeled as failures.</div>`}</section>`;
}
const samples = {
  failed:'============================= test session starts ==============================\ncollected 3 items\n\ntests/test_checkout.py F..\n\n=================================== FAILURES ===================================\n_______________________________ test_total _____________________________________\n>       assert total_with_fee(100) == 105\nE       AssertionError: assert 100 == 105\n\ntests/test_checkout.py:14: AssertionError\n=========================== short test summary info ============================\nFAILED tests/test_checkout.py::test_total - AssertionError: assert 100 == 105\n========================= 1 failed, 2 passed in 0.12s ==========================\n',
  collection:'============================= test session starts ==============================\n________________ ERROR collecting tests/test_capture.py ________________\nE   IndentationError: expected an indented block after function definition\n=========================== short test summary info ============================\nERROR tests/test_capture.py\n!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!\n',
  junit:'<?xml version="1.0" encoding="utf-8"?>\n<testsuites>\n  <testsuite name="checkout" tests="2" failures="1">\n    <testcase classname="tests.test_checkout" name="test_total" file="tests/test_checkout.py">\n      <failure message="AssertionError: assert 100 == 105">Expected the surcharge to be applied.</failure>\n    </testcase>\n    <testcase classname="tests.test_checkout" name="test_empty" file="tests/test_checkout.py"/>\n  </testsuite>\n</testsuites>\n',
};
async function analyzeLog() {
  cancelRequest(); state.logError=''; state.logReport=null;
  const text=state.log;
  if(!text.trim()) {state.logError='Paste a pytest log or JUnit XML report first.';render();$('#log').focus();return;}
  if(new TextEncoder().encode(text).length>524288 || text.split('\n').length>10000) {state.logError='Use a log smaller than 512 KiB with at most 10,000 lines.';render();return;}
  const format=state.format==='auto' ? (text.trimStart().startsWith('<')?'junit-xml':'pytest-log') : state.format;
  const controller=new AbortController();state.controller=controller;state.busy='log';render();
  const timer=setTimeout(()=>controller.abort('timeout'),10000);
  let report;
  try {report=await post({log:text,source_format:format},controller.signal);}
  catch(error) {
    if(state.controller!==controller) return;
    if(error.recoverable || controller.signal.aborted) {
      try {report=await browserExtraction(text,format);} catch(parseError) {state.logError=parseError.message;}
    } else state.logError=error.message;
  } finally {clearTimeout(timer);if(state.controller===controller){state.controller=null;state.busy=null;}}
  state.logReport=report||null;render();
}

function download(text,filename,type='text/plain;charset=utf-8') {
  const url=URL.createObjectURL(new Blob([text],{type})), link=document.createElement('a');
  link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),3000);toast(`Downloaded ${filename}`);
}
function markdownReport(report,title='Log analysis') {
  const lines=[`# TraceTriage · ${title}`,'',`Analysis: ${report.website?.analysis||'saved_analysis'}`,`Status: ${report.status}`,`Source SHA-256: ${report.source_sha256}`,'','## Supported test plan',''];
  for(const [i,c] of (report.recommendations||[]).entries()) {lines.push(`${i+1}. \`${c.test}\` — evidence tier ${c.evidence_tier}`,...c.reasons.map(r=>`   - ${r}`));}
  if(!report.recommendations?.length) lines.push('Insufficient evidence. No tests selected.');
  lines.push('','SIE scoring and Docker verification were not performed by this analysis.','Root cause is unverified. No fix was applied.','',`Source: ${repo}`);
  return lines.join('\n')+'\n';
}
function exportIncident(markdown=false) {
  const incident=currentCase(),report=state.reports.get(incident.id);if(!report)return;
  if(markdown) {
    let text=markdownReport(report,incident.title);
    if(incident.verification) text+=`\n## Separate recorded verification · 5 Dec 2026\n\nOutcome: ${incident.verification.status}\nOriginal source: ${incident.source.job_url}\nReport: ${sourceURL(incident.report_path)}\n`;
    download(text,`tracetriage-${incident.id}.md`,'text/markdown;charset=utf-8');
  } else download(JSON.stringify({analysis:report,recorded_evidence:incident.verification?{date:'2026-12-05',source:incident.source,diagnosis:incident.diagnosis,verification:incident.verification,report_url:sourceURL(incident.report_path)}:null},null,2),`tracetriage-${incident.id}.json`,'application/json');
}

async function goStep(index) {
  if(index<0||index>=steps.length)return;
  cancelRequest();state.step=index;state.error='';
  if(index<=2){state.tab='investigate';if(currentCase().kind!=='upstream')state.caseId='pytest-basetemp';state.subtab=index===2?'verification':'ranked';}
  if(index===0){state.reports.delete(state.caseId);}
  if(index===2)state.receipts.add(state.caseId);
  if(index===3){state.tab='sie';state.sieCase=currentCase().kind==='upstream'?state.caseId:'pytest-basetemp';}
  if(index===4)state.tab='safety';
  if(index===5)state.tab='benchmarks';
  updateHash();render();
  if((index===1||index===2)&&!state.reports.has(state.caseId))await runIncident();
  if(index===4&&!state.safety)await runSafety();
  $('#workspace').scrollIntoView({block:'start',behavior:'instant'});
}
function togglePresent() {
  state.presentation=!state.presentation;document.body.classList.toggle('presenting',state.presentation);
  if(state.presentation)goStep(0);else render();
}
function renderGuide() {
  const guide=$('#presentation-guide');guide.hidden=!state.presentation;
  $('#present').setAttribute('aria-pressed',String(state.presentation));$('#present').innerHTML=state.presentation?'Exit presentation <kbd>Esc</kbd>':'Present <kbd>P</kbd>';
  if(!state.presentation)return;
  const [title,copy]=steps[state.step];
  guide.innerHTML=`<div><span class="guide-label">PRESENTATION · ${state.step+1} / ${steps.length}</span><strong class="guide-title">${title}</strong><span class="guide-copy">${copy}</span></div><div class="guide-actions"><button class="button small" data-guide="back" ${state.step===0?'disabled':''}>← Back</button><button class="primary" data-guide="next">${state.step===steps.length-1?'Finish':'Next →'}</button></div>`;
  $('[data-guide="back"]',guide).onclick=()=>goStep(state.step-1);
  $('[data-guide="next"]',guide).onclick=()=>state.step===steps.length-1?togglePresent():goStep(state.step+1);
}

function render() {
  if(!state.data)return;
  $('#tabs').querySelectorAll('button').forEach(button=>{const active=button.dataset.tab===state.tab;button.classList.toggle('active',active);if(active)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');});
  renderGuide();
  const workspace=$('#workspace');
  workspace.innerHTML=state.tab==='investigate'?investigateView():state.tab==='sie'?sieView():state.tab==='benchmarks'?benchmarksView():state.tab==='safety'?safetyView():logsView();
  workspace.querySelectorAll('[data-case]').forEach(button=>button.onclick=()=>navigate('investigate',button.dataset.case));
  workspace.querySelectorAll('[data-subtab]').forEach(button=>button.onclick=()=>{state.subtab=button.dataset.subtab;render();});
  workspace.querySelectorAll('[data-action]').forEach(button=>button.onclick=()=>action(button.dataset.action,button.dataset));
  workspace.querySelectorAll('[data-safety]').forEach(button=>button.onclick=()=>{const i=Number(button.dataset.safety);if(state.safety){state.safetyIndex=i;render();}else runSafety(i);});
  workspace.querySelectorAll('[data-sample]').forEach(button=>button.onclick=()=>{cancelRequest();state.log=samples[button.dataset.sample];state.logError='';state.logReport=null;state.format='auto';render();});
  if($('#case'))$('#case').onchange=event=>navigate('investigate',event.target.value);
  if($('#sie-case'))$('#sie-case').onchange=event=>{state.sieCase=event.target.value;render();};
  if($('#log'))$('#log').oninput=event=>{state.log=event.target.value;state.logReport=null;$('#log-results')?.remove();$('#log-counter').textContent=`${new TextEncoder().encode(state.log).length.toLocaleString()} / 524,288 bytes`;};
  if($('#log-format'))$('#log-format').onchange=event=>{state.format=event.target.value;state.logReport=null;$('#log-results')?.remove();};
  if($('#log-file'))$('#log-file').onchange=async event=>{
    const file=event.target.files[0];if(!file)return;cancelRequest();state.logReport=null;state.logError='';
    if(file.size>524288){state.logError='File is too large. Choose a log smaller than 512 KiB.';render();return;}
    try {state.log=await file.text();state.format='auto';render();toast(`Opened ${file.name}`);}catch{state.logError='The file could not be read. Paste the log instead.';render();}
  };
}
async function action(name,info={}) {
  const incident=currentCase();
  switch(name){
    case 'investigate':return runIncident();
    case 'show-verification':state.subtab='verification';state.receipts.add(incident.id);render();return;
    case 'open-receipt':state.receipts.add(incident.id);render();return;
    case 'download-log':return download(incident.log,`${incident.id}-original.log`);
    case 'download-stdout':return download(incident.verification.stdout,`${incident.id}-recorded-pytest.log`);
    case 'download-junit':return download(incident.verification.junit_xml,`${incident.id}-recorded-junit.xml`,'application/xml');
    case 'export-json':return exportIncident();
    case 'export-md':return exportIncident(true);
    case 'copy-report':try{await navigator.clipboard.writeText(markdownReport(state.reports.get(incident.id),incident.title));toast('Investigation summary copied.');}catch{toast('Clipboard unavailable. Use the Markdown download.');}return;
    case 'sie-investigate':navigate('investigate',info.id);return runIncident();
    case 'run-safety':return runSafety();
    case 'uncertainty':navigate('investigate','uncertainty-no-selector');return runIncident();
    case 'clear-log':cancelRequest();state.log='';state.logError='';state.logReport=null;render();return;
    case 'open-log-file':$('#log-file').click();return;
    case 'analyze-log':return analyzeLog();
    case 'export-log-json':return download(JSON.stringify(state.logReport,null,2),'tracetriage-log-analysis.json','application/json');
    case 'export-log-md':return download(markdownReport(state.logReport),'tracetriage-log-analysis.md','text/markdown;charset=utf-8');
  }
}

async function init() {
  try {
    const response=await fetch('/data/demo.json');if(!response.ok)throw new Error('Bundle unavailable');
    state.data=await response.json();readHash();render();
    $('#tabs').onclick=event=>{const button=event.target.closest('[data-tab]');if(button)navigate(button.dataset.tab);};
    $('#present').onclick=togglePresent;
    window.addEventListener('hashchange',()=>{cancelRequest();readHash();render();});
    document.addEventListener('keydown',event=>{
      if(event.target.closest('input,textarea,select,summary,button,a')||event.ctrlKey||event.metaKey||event.altKey)return;
      if(event.key.toLowerCase()==='p'){event.preventDefault();togglePresent();}
      if(state.presentation&&event.key==='ArrowRight'){event.preventDefault();goStep(Math.min(state.step+1,steps.length-1));}
      if(state.presentation&&event.key==='ArrowLeft'){event.preventDefault();goStep(Math.max(state.step-1,0));}
    });
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&state.presentation)togglePresent();});
  }catch(error){$('#workspace').innerHTML='<div class="panel"><h2>Evidence could not be loaded</h2><p class="muted">Check your connection and try again.</p><button id="retry" class="primary">Retry loading evidence</button></div>';$('#retry').onclick=init;}
}
init();
