'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const read = name => JSON.parse(fs.readFileSync(path.join(root, name), 'utf8'));

test('current index represents the vacancy without merging caretaker or former identities', async () => {
  const current = { innerHTML: '' }, archived = { innerHTML: '' };
  const doc = { getElementById: id => id === 'official-list' ? current : id === 'former-official-list' ? archived : null };
  const ctx = vm.createContext({document:doc, console, fetch: async name => ({ok:true,json: async () => read(name)})});
  vm.runInContext(fs.readFileSync(path.join(root,'js/app.js'),'utf8'),ctx);
  await vm.runInContext('loadOfficialsIndex()',ctx);
  assert.match(current.innerHTML,/mayor-raman/);
  assert.match(current.innerHTML,/cd3-girvan/);
  assert.match(current.innerHTML,/cd9-ugarte/);
  assert.match(current.innerHTML,/Vacant/);
  assert.match(current.innerHTML,/Temporary caretaker: Traci Park/);
  assert.doesNotMatch(current.innerHTML,/id=null|id=cd4-official|id=mayor-bass/);
  assert.match(archived.innerHTML,/id=mayor-bass/);
  assert.match(archived.innerHTML,/id=cd4-official/);
  assert.match(archived.innerHTML,/Former officeholder/);
});

test('first election is not labeled re-election and Bass certified loss has a source', () => {
  const banner = { hidden:true, innerHTML:'', classList:{toggle(){}} };
  const ctx = vm.createContext({document:{getElementById:id=>id==='reelection-banner'?banner:null},console});
  vm.runInContext(fs.readFileSync(path.join(root,'js/app.js'),'utf8'),ctx);
  for (const [id, expected] of [['mayor-raman','Won election'],['mayor-bass','Lost re-election']]) {
    ctx.election=read('data/officials/'+id+'/funding.json').official.reelection;
    vm.runInContext('renderReelectionBanner(election)',ctx);
    assert.match(banner.innerHTML,new RegExp(expected));
    assert.match(banner.innerHTML,/Certified election results/);
  }
});
