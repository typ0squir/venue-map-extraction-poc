/* Geometry shared by the editor and Node regression tests. */
(function (root) {
    'use strict';
    const clone = value => JSON.parse(JSON.stringify(value));
    function rings(booth) {
        if (booth.polygons) return booth.polygons;
        if (booth.cells) return booth.cells.map(([x, y]) => [[x,y],[x+1,y],[x+1,y+1],[x,y+1]]);
        return [[[0,0],[booth.width,0],[booth.width,booth.height],[0,booth.height]]];
    }
    function area(booth) {
        return booth.areaUnits ?? booth.cells?.length ?? booth.width * booth.height;
    }
    function resize(booth, width, height) {
        const sx = width / booth.width, sy = height / booth.height;
        const previousArea = area(booth);
        booth.polygons = rings(booth).map(ring => ring.map(([x,y]) => [x*sx,y*sy]));
        delete booth.cells;
        booth.width = width;
        booth.height = height;
        booth.areaUnits = previousArea*sx*sy;
    }
    function validate(data) {
        const finitePositive = n => Number.isFinite(n) && n > 0;
        if (!data || !data.hall || !Array.isArray(data.booths) ||
            !['cols','rows','unitSizePixels','unitSizeMeters'].every(k => finitePositive(data.hall[k]))) {
            throw new Error('지도 데이터 형식이 올바르지 않습니다.');
        }
        const ids = new Set();
        for (const b of data.booths) {
            if (typeof b.id !== 'string' || ids.has(b.id) || !Number.isFinite(b.x) || !Number.isFinite(b.y) ||
                !finitePositive(b.width) || !finitePositive(b.height) || !/^#[0-9a-f]{6}$/i.test(b.color)) {
                throw new Error('부스 데이터 형식이 올바르지 않습니다.');
            }
            ids.add(b.id);
            if ((b.areaUnits != null && !finitePositive(b.areaUnits)) ||
                (b.cells && (!b.cells.length || b.cells.some(p => !Array.isArray(p) || p.length !== 2 || !p.every(Number.isFinite)))) ||
                (b.polygons && (!b.polygons.length || b.polygons.some(ring => ring.length < 3 || ring.some(p => !Array.isArray(p) || p.length !== 2 || !p.every(Number.isFinite)))))) {
                throw new Error('부스 모양 데이터가 올바르지 않습니다.');
            }
        }
        return data;
    }
    function datasetKey(data) {
        let hash = 2166136261;
        for (const character of JSON.stringify(data)) hash = Math.imul(hash ^ character.charCodeAt(0), 16777619);
        return `venueMap:v2:${hash >>> 0}`;
    }
    const api = { clone, rings, area, resize, validate, datasetKey };
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    else root.MapGeometry = api;
})(typeof window !== 'undefined' ? window : globalThis);
