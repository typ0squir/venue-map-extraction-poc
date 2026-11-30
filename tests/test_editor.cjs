const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const geometry = require('../web/geometry.js');

const fixture = () => ({hall:{cols:10,rows:8,unitSizePixels:30,unitSizeMeters:2},booths:[
    {id:'L',x:1,y:1,width:2,height:2,cells:[[0,0],[1,0],[0,1]],areaUnits:3,color:'#dd88bb',name:'',description:''}
]});

test('L-shaped geometry and physical area survive resizing and JSON roundtrip', () => {
    const booth = fixture().booths[0];
    assert.equal(geometry.area(booth),3);
    assert.equal(geometry.rings(booth).length,3);
    geometry.resize(booth,4,4);
    assert.equal(geometry.area(booth),12);
    assert.equal(geometry.rings(booth).length,3);
    assert.ok(!geometry.rings(booth).some(ring => ring.every(([x,y]) => x >= 2 && y >= 2)));
    assert.deepEqual(geometry.clone(booth),booth);
});

test('cache keys change when the extracted source changes', () => {
    const data = fixture();
    const before = geometry.datasetKey(data);
    data.booths[0].color = '#aabbcc';
    assert.notEqual(before,geometry.datasetKey(data));
});

class Element {
    constructor() {
        this.style = {setProperty(){}};
        this.children = []; this.handlers = {}; this.value = ''; this.attributes = {};
        this.classList = {add(){},remove(){}};
    }
    set innerHTML(value) { this.children = []; this.html = value; }
    get innerHTML() { return this.html; }
    appendChild(element) { this.children.push(element); }
    get offsetWidth() { return parseFloat(this.style.width) || 0; }
    get offsetHeight() { return parseFloat(this.style.height) || 0; }
    setAttribute(key,value) { this.attributes[key] = value; }
    addEventListener(type,handler) {
        const list = this.handlers[type] ||= [];
        if (!list.includes(handler)) list.push(handler);
    }
    removeEventListener(type,handler) { this.handlers[type] = (this.handlers[type] || []).filter(fn => fn !== handler); }
    querySelector(selector) { return this.children.find(child => child.className === selector.slice(1)) || new Element(); }
    dispatch(type,event={}) { for(const handler of [...(this.handlers[type] || [])]) handler(event); }
}

function editor() {
    const elements = new Map();
    const lookup = key => { if(!elements.has(key))elements.set(key,new Element()); return elements.get(key); };
    const storage = new Map();
    const context = vm.createContext({MapGeometry:geometry,
        document:Object.assign(new Element(),{getElementById:lookup,querySelector:lookup,createElement:()=>new Element(),createElementNS:()=>new Element(),body:new Element(),documentElement:new Element()}),
        window:new Element(),localStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
        fetch:async()=>({ok:true,json:async()=>fixture()}),confirm:()=>true,setTimeout:()=>0,console});
    vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/script.js'),'utf8'),context);
    return {context,lookup,storage,run:code=>vm.runInContext(code,context)};
}

test('reset restores the immutable initial data and does not duplicate handlers', async () => {
    const {run,lookup} = editor();
    await run('init()');
    run('openModal(booths[0])');
    lookup('boothName').value = '<b>Changed</b>';
    lookup('saveBoothInfoBtn').dispatch('click');
    assert.equal(run('initialData.booths[0].name'),'');
    assert.equal(run('booths[0].name'),'<b>Changed</b>');
    assert.equal(lookup('mapContainer').children[0].children[1].textContent,'<b>Changed</b>');
    for(let i=0;i<3;i++) lookup('resetBtn').dispatch('click');
    assert.equal(run('booths[0].name'),'');
    assert.equal(lookup('addBoothBtn').handlers.click.length,1);
    lookup('addBoothBtn').dispatch('click');
    assert.equal(run('booths.length'),2);
    lookup('resetBtn').dispatch('click');
    assert.equal(run('booths.length'),1);
    assert.equal(run('UNIT_M'),2);
    assert.equal(run('UNIT_PX'),30);
});

test('save and reload preserves edits; malformed local storage uses source data', async () => {
    const {run,lookup,storage} = editor();
    await run('init()');
    run('booths[0].name="Saved"; saveToLocalStorage()');
    await run('init()');
    assert.equal(run('booths[0].name'),'Saved');
    assert.equal(lookup('resetBtn').handlers.click.length,1);
    storage.set(geometry.datasetKey(fixture()),'{broken');
    await run('init()');
    assert.equal(run('booths[0].name'),'');
});

test('invalid dimensions and geometry are rejected', () => {
    const data=fixture(); data.booths[0].polygons=[[[0,0],[1,1]]];
    assert.throws(()=>geometry.validate(data));
    assert.throws(()=>geometry.validate({hall:{},booths:[]}));
});

test('drag snaps to cells and resize preserves shape within fractional hall bounds', async () => {
    const {run,lookup,context} = editor();
    await run('init()');
    run('currentMode="edit"');
    let booth = lookup('mapContainer').children[0];
    booth.dispatch('mousedown',{clientX:100,clientY:100});
    context.document.dispatch('mousemove',{clientX:150,clientY:160});
    context.document.dispatch('mouseup',{});
    assert.equal(run('booths[0].x'),3);
    assert.equal(run('booths[0].y'),3);
    run('booths[0].x=7.2; booths[0].y=1; renderMap()');
    booth=lookup('mapContainer').children[0];
    booth.querySelector('.resize-handle').dispatch('mousedown',{clientX:100,clientY:100,stopPropagation(){}});
    context.document.dispatch('mousemove',{clientX:600,clientY:100});
    context.document.dispatch('mouseup',{});
    assert.ok(run('booths[0].x+booths[0].width <= hallStats.cols'));
    assert.equal(run('booths[0].polygons.length'),3);
    assert.ok(Math.abs(run('booths[0].areaUnits')-4.2)<1e-8);
});
