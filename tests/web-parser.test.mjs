import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parsePytest, validSelector, browserExtraction} from '../web/parser.js';

const bundle=JSON.parse(readFileSync(new URL('../web/data/demo.json',import.meta.url),'utf8'));
for(const incident of bundle.cases) {
  test(`browser extraction matches Python failures: ${incident.id}`,()=>{
    assert.deepEqual(parsePytest(incident.log).map(f=>f.selector),incident.baseline.ci_failures.map(f=>f.selector));
  });
}
test('final summary removes captured nested pytest failures',()=>{
  const log='FAILED inner/test_x.py::test_inner - wrong\n==== short test summary info ====\nFAILED tests/test_outer.py::test_real - assertion';
  assert.deepEqual(parsePytest(log).map(f=>f.selector),['tests/test_outer.py::test_real']);
});
test('passing run abstains and shell-bearing paths never become selectors',async()=>{
  assert.equal(validSelector('../../etc/passwd.py'),false);
  assert.equal(validSelector('tests/test_x.py; echo injected'),false);
  assert.deepEqual(parsePytest('2 passed in 0.1s'),[]);
  const report=await browserExtraction('2 passed in 0.1s','pytest-log');
  assert.equal(report.status,'insufficient_evidence');
  assert.equal(report.website.analysis,'browser_extraction');
  assert.equal(report.sie.used,false);
});
