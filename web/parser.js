// Browser-only extraction when the analysis server cannot be reached.
// It intentionally makes no historical ranking or execution claim.
const selectorPattern = /^(?:[A-Za-z0-9_.-]+\/)*[A-Za-z0-9_.-]+\.py(?:::[A-Za-z0-9_]+)*(?:\[[^\r\n]+\])?$/;
export const validSelector = text => typeof text === 'string' && text.length <= 1000 && /^[\x20-\x7e]+$/.test(text) && selectorPattern.test(text) && !text.split('::')[0].includes('..') && !text.startsWith('/');

export function parsePytest(text) {
  const results = new Map(), errors = new Map();
  let collecting = null;
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.trim().replace(/\x1b\[[0-9;]*m/g, '').replace(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s+/, '');
    const header = line.match(/^_+ ERROR collecting (.+\.py) _+$/);
    if (header && validSelector(header[1])) collecting = header[1];
    else if (/^[_=]{3,}.*[_=]{3,}$/.test(line)) collecting = null;
    if (collecting) {
      const error = line.match(/^E\s+([A-Za-z_][A-Za-z_0-9.]*(?:Error|Exception):.*)$/);
      if (error) errors.set(collecting, error[1]);
    }
    if (/^=+ short test summary info =+$/.test(line)) { results.clear(); return; }
    const found = line.match(/^(?:FAILED|ERROR)\s+(.+?)(?:\s+-\s+(.*))?$/);
    if (found && validSelector(found[1].trim())) {
      const selector = found[1].trim();
      results.set(selector, {selector, message:(found[2] || errors.get(selector) || 'test failed').slice(0,500), log_line:index + 1});
    }
  });
  return [...results.values()];
}

export function parseJUnit(text) {
  if (/<!DOCTYPE|<!ENTITY/i.test(text)) throw new Error('JUnit DTD/entity declarations are not permitted.');
  const doc = new DOMParser().parseFromString(text, 'application/xml');
  if (doc.querySelector('parsererror') || !['testsuite','testsuites'].includes(doc.documentElement.tagName)) throw new Error('Invalid JUnit XML. Use a testsuite or testsuites root.');
  return junitFailures(doc.querySelectorAll('testcase'));
}

export function junitFailures(testcases) {
  const results = new Map();
  for (const node of testcases) {
    // Match the Python engine: only direct failure/error children qualify.
    // Failure-looking markup inside captured output is not a test outcome.
    const children = Array.from(node.children);
    const failure = children.find(child=>child.tagName==='failure') || children.find(child=>child.tagName==='error');
    if (!failure) continue;
    const classname = node.getAttribute('classname') || '';
    const modules = classname.split('.'), className = modules.at(-1).startsWith('Test') ? modules.at(-1) : '';
    const file = node.getAttribute('file') || (classname ? `${(className ? modules.slice(0,-1).join('.') : classname).replaceAll('.', '/')}.py` : '');
    const test = node.getAttribute('name') || '';
    const selector = `${file}${className ? `::${className}` : ''}::${test}`;
    const firstChild = failure.firstChild;
    const directText = firstChild && [3,4].includes(firstChild.nodeType) ? firstChild.nodeValue.trim() : '';
    let message = (failure.getAttribute('message') || directText || 'test failed').slice(0,500);
    const exception = failure.getAttribute('type');
    if(exception && !message.includes(exception)) message=`${exception}: ${message}`.slice(0,500);
    if (validSelector(selector)) results.set(selector, {selector, message, log_line:0});
  }
  return [...results.values()];
}

export async function browserExtraction(log, format) {
  const failures = format === 'junit-xml' ? parseJUnit(log) : parsePytest(log);
  if (failures.length > 100) throw new Error('Use a log containing at most 100 failed selectors.');
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(log));
  return {
    schema_version:'browser-extraction-1', status:failures.length ? 'candidates' : 'insufficient_evidence',
    source_format:format, source_sha256:[...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join(''),
    ci_failures:failures, candidate_tests:failures.map(f=>f.selector),
    recommendations:failures.slice(0,3).map(f=>({test:f.selector,evidence_tier:4,reasons:[`Explicit ${format === 'junit-xml' ? 'JUnit failure' : `failure at log line ${f.log_line}`}.`],records:[]})),
    evidence:{current_ci_failing_selectors:failures.length,historically_supported_tests:0},
    execution:{status:'not_requested'}, sie:{used:false,calls:0,reason:'browser_extraction_only'},
    website:{analysis:'browser_extraction',note:'The server is unavailable. This is fresh browser-only extraction, without historical ranking or code execution.'},
    reason:'No explicit failing test selector found. No test or cause has been invented.'
  };
}
