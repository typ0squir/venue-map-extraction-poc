"""Differential checks against the pre-optimization ordering and pixel rules."""
import unittest

import numpy as np

import support
from venue_map_extraction.document_regions import Character, _lines
from venue_map_extraction.extractor import _color_labels, _pitch, _neighbor_pairs, _adjacent, Region, ExtractionError
from venue_map_extraction.extractor import _color_bins, _without_enclosed_fragments
from venue_map_extraction.drawing_clutter import _ink_by_hue


def reference_lines(chars, words=False):
    """Scalar reference from e30a26b, including union and output order."""
    parent=list(range(len(chars)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,a in enumerate(chars):
        for j in range(i+1,len(chars)):
            b=chars[j]
            if b.x>a.x+a.w+a.h*1.8:break
            if b.x<a.x+a.w-1:continue
            height=max(a.h,b.h)
            if min(a.h,b.h)<height*.5:continue
            if abs(a.y+a.h/2-b.y-b.h/2)>height*.28:continue
            parent[find(j)]=find(i)
    groups={}
    for i,c in enumerate(chars):groups.setdefault(find(i),[]).append(c)
    lines=[]
    for group in groups.values():
        letters=sum(max(1,min(12,c.w/(c.h*.6))) for c in group) if words else len(group)
        if letters<3:continue
        x=min(c.x for c in group);y=min(c.y for c in group)
        right=max(c.x+c.w for c in group);bottom=max(c.y+c.h for c in group)
        lines.append(dict(x=x,y=y,w=right-x,h=bottom-y,chars=group,letters=letters,
                          font=float(np.median([c.h for c in group]))))
    return lines


def reference_labels(lab, eligible, seeds):
    labels=np.zeros(eligible.shape,np.int32)
    best=np.full(eligible.shape,np.inf,np.float32)
    for index,seed in enumerate(seeds,1):
        distance=np.linalg.norm(lab-seed,axis=2)
        selected=eligible&(distance<20)&(distance<best)
        labels[selected]=index;best[selected]=distance[selected]
    return labels


def reference_pitch(regions):
    sizes=np.asarray([min(r.w,r.h) for r in regions]);order=np.argsort(sizes)
    weights=np.asarray([np.count_nonzero(r.mask) for r in regions])[order]
    typical=float(sizes[order[np.searchsorted(np.cumsum(weights),np.sum(weights)/2)]])
    regions=[r for r in regions if min(r.w,r.h)>=typical*.4]
    candidates=[]
    for i,a in enumerate(regions):
        for b in regions[i+1:]:
            dx=abs(a.x+a.w/2-b.x-b.w/2);dy=abs(a.y+a.h/2-b.y-b.h/2)
            if dy<typical*.3 and typical*.85<dx<typical*1.4:candidates.append(dx)
            if dx<typical*.3 and typical*.85<dy<typical*1.4:candidates.append(dy)
    if not candidates:
        for a in regions:
            for b in regions:
                dx=abs(a.x+a.w/2-b.x-b.w/2);dy=abs(a.y+a.h/2-b.y-b.h/2)
                if typical*.85<dx<typical*1.4 and abs(dx-dy)<typical*.1:candidates.extend((dx,dy))
    if not candidates:raise ExtractionError('No reference pitch')
    values=np.asarray(candidates)
    support=[np.sum(np.abs(values-v)<=typical*.04) for v in values]
    peak=values[int(np.argmax(support))]
    return float(np.median(values[np.abs(values-peak)<=typical*.04])),'region_pitch'


def region(x,y,w,h,color=1):
    return Region(color,x,y,w,h,np.ones((h,w),np.uint8))


class RuntimeEquivalenceTests(unittest.TestCase):
    def test_hue_masks_include_wraparound_and_preserve_thresholds(self):
        hsv = np.stack(np.meshgrid(np.arange(180),[0,40,41,255],[0,112,113,127,128,255]),
                       axis=-1).astype(np.uint8).reshape(-1,180,3)
        for white in (224.,225.5,255.):
            masks = list(_ink_by_hue(hsv,white))
            self.assertEqual([h for h,_ in masks],list(range(0,180,15)))
            for hue,mask in masks:
                delta = np.abs(hsv[:,:,0].astype(float)-hue)
                expected = (np.minimum(delta,180-delta)<=10)&(hsv[:,:,1]>40)&(hsv[:,:,2]>white*.5)
                np.testing.assert_array_equal(mask,expected.astype(np.uint8))

    def test_color_bins_preserve_all_coordinates_and_ties(self):
        rng = np.random.default_rng(324)
        all_bins = np.indices((32,32,32)).reshape(3,-1).T*8
        rng.shuffle(all_bins)
        for sample in (all_bins, all_bins[:230], np.array([[255,255,255],[0,0,0]])):
            colors = np.concatenate([sample, np.minimum(sample[:135]+7,255), sample[::4]]).astype(np.float32)
            _, inverse, counts = np.unique((colors/8).astype(np.int16),axis=0,
                                            return_inverse=True,return_counts=True)
            actual, totals = _color_bins(colors)
            np.testing.assert_array_equal(actual,inverse.reshape(-1))
            np.testing.assert_array_equal(totals,counts)
            np.testing.assert_array_equal(np.argsort(totals),np.argsort(counts))

    def test_enclosure_preserves_holes_equal_sizes_order_and_color(self):
        outer = region(2,2,20,20)
        outer.mask[5:12,6:14] = 0
        cutout = region(7,6,9,8)
        cutout.mask[1:,1:] = 0
        cases = [region(9,8,3,3),region(2,2,2,2),outer,region(2,2,2,2,color=3),
                 cutout,region(22,22,1,1),region(22,22,1,1)]
        self.assertEqual(_without_enclosed_fragments([]),[])
        self.assertEqual([id(r) for r in _without_enclosed_fragments(cases)],
                         [id(cases[i]) for i in (0,2,3,5,6)])

    def test_vector_enclosure_matches_pairwise_masks(self):
        rng = np.random.default_rng(122)
        regions = [region(*map(int,row)) for row in rng.integers(1,[80,80,20,20,5],size=(400,5))]
        for r in regions[::4]:
            r.mask[::2,::2] = 0
        expected = [a for a in regions if not any(
            b.color == a.color and b.w*b.h > a.w*a.h and
            b.x <= a.x and b.y <= a.y and b.x+b.w >= a.x+a.w and b.y+b.h >= a.y+a.h and
            np.all(b.mask[a.y-b.y:a.y-b.y+a.h,a.x-b.x:a.x-b.x+a.w][a.mask>0])
            for b in regions)]
        self.assertEqual(list(map(id,_without_enclosed_fragments(regions))),list(map(id,expected)))

    def assert_lines_equal(self,chars):
        chars=sorted(chars,key=lambda c:c.x)
        for words in (False,True):
            self.assertEqual(_lines(chars,words=words),reference_lines(chars,words))

    def test_empty_and_single_word(self):
        self.assert_lines_equal([])
        self.assert_lines_equal([Character(0,0,80,10,True)])

    def test_line_thresholds_equal_x_and_transitive_groups(self):
        # Include equality and adjacent values for gap, vertical offset and
        # height ratio, plus overlapping components and transitive chains.
        chars=[Character(0,20,10,25,True)]
        for x in (0,8,9,10,54,55,56,70,100):
            for y in (12,13,14,20,26,27,28):
                for h in (12,13,25,49,50,51):
                    chars.append(Character(x,y,7,h,True))
        self.assert_lines_equal(chars)

    def test_dense_and_sparse_mixed_character_sizes(self):
        rng=np.random.default_rng(20261214)
        for span in (120,3000):
            chars=[Character(int(x),int(y),int(w),int(h),bool(flag))
                   for x,y,w,h,flag in zip(rng.integers(0,span,700),rng.integers(0,800,700),
                       rng.integers(1,90,700),rng.integers(3,100,700),rng.integers(0,2,700))]
            self.assert_lines_equal(chars)

    def test_color_labels_exact_on_random_eligibility_and_palette(self):
        rng=np.random.default_rng(20261214)
        lab=rng.integers(0,256,(45,61,3)).astype(np.float32)
        seeds=lab.reshape(-1,3)[::137]+np.float32(.5)
        for proportion in (0,.1,.9,1):
            eligible=rng.random(lab.shape[:2])<proportion
            np.testing.assert_array_equal(_color_labels(eligible,lab[eligible],seeds),
                                          reference_labels(lab,eligible,seeds))

    def test_color_distance_boundary_ties_and_seed_order(self):
        lab=np.array([[[100,100,100],[119,100,100],[120,100,100],
                       [121,100,100],[110,110,100],[90,100,100]]],np.float32)
        eligible=np.ones(lab.shape[:2],bool)
        seeds=np.array([[100,100,100],[120,120,100],[100,100,100]],np.float32)
        for palette in ([],seeds,seeds[::-1]):
            np.testing.assert_array_equal(_color_labels(eligible,lab[eligible],palette),
                                          reference_labels(lab,eligible,palette))

    def test_pitch_diagonal_fallback_ties_and_order(self):
        groups=[
            [region(0,0,20,20),region(22,22,20,20)],
            [region(x,y,20,20) for x,y in [(0,0),(20,0),(100,100),(124,100)]],
            [region(x,y,25,25) for x,y in [(0,0),(22,0),(50,0),(50,25),(1,100)]],
        ]
        for group in groups:
            for ordered in (group,group[::-1]):
                self.assertEqual(_pitch(ordered,None),reference_pitch(ordered))

    def test_pitch_random_regions_and_failure(self):
        rng=np.random.default_rng(27)
        for _ in range(15):
            regions=[region(int(x),int(y),int(w),int(h)) for x,y,w,h in zip(
                rng.integers(0,400,60),rng.integers(0,400,60),rng.integers(7,50,60),rng.integers(7,50,60))]
            try:expected=reference_pitch(regions)
            except ExtractionError:
                with self.assertRaises(ExtractionError):_pitch(regions,None)
            else:self.assertEqual(_pitch(regions,None),expected)
        with self.assertRaises(ExtractionError):_pitch([region(0,0,20,20)],None)

    def test_neighbor_prefilter_preserves_all_matching_pairs_and_order(self):
        rng=np.random.default_rng(42)
        regions=[region(int(x),int(y),int(w),int(h),int(c)) for x,y,w,h,c in zip(
            rng.integers(0,500,200),rng.integers(0,500,200),rng.integers(2,75,200),
            rng.integers(2,75,200),rng.integers(1,4,200))]
        regions.extend(region(x,y,20,20) for x,y in [(0,0),(20,0),(22,0),(23,0),(19,19),(0,22),(0,23)])
        for r in regions[::3]:r.mask[1:-1,1:-1]=0
        hsv=np.full((600,600,3),255,np.uint8);hsv[::17,:,2]=0
        for unit in (10.,20.,31.5):
            expected=[(i,j) for i,a in enumerate(regions) for j in range(i+1,len(regions))
                      if _adjacent(a,regions[j],hsv,255,unit)]
            actual=[(i,j) for i,j in _neighbor_pairs(regions,unit)
                    if _adjacent(regions[i],regions[j],hsv,255,unit)]
            self.assertEqual(actual,expected)
        self.assertEqual(list(_neighbor_pairs([],20)),[])


if __name__=='__main__':unittest.main()
