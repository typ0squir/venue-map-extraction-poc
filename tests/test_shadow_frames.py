"""Source curves, compact codes and independent neighbors guard shadow recovery."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from support import evaluate
from test_outlined_booths import empty_data
from venue_map_extraction.shadow_frames import find_shadow_frames,append_shadow_frames


def scene(rows=3,cols=4,blank=(),labels=True,rounded=True,color=(128,128,128)):
    width=cols*72+140;height=rows*72+140
    shadow=Image.new('L',(width,height),0);draw=ImageDraw.Draw(shadow)
    boxes=[(60+c*72,60+r*72,72,72) for r in range(rows) for c in range(cols)]
    for x,y,w,h in boxes:draw.rounded_rectangle((x+3,y+4,x+w+3,y+h+4),radius=7,fill=80)
    shade=np.asarray(shadow.filter(ImageFilter.GaussianBlur(3)))
    image=Image.fromarray(np.repeat((255-shade)[:,:,None],3,axis=2));draw=ImageDraw.Draw(image)
    for x,y,w,h in boxes:
        if rounded:draw.rounded_rectangle((x,y,x+w,y+h),radius=7,fill='white',outline=color,width=2)
        else:draw.rectangle((x,y,x+w,y+h),fill='white',outline=color,width=2)
    image=np.array(image)[:,:,::-1].copy();truth=[]
    for i,(x,y,w,h) in enumerate(boxes):
        if labels and i not in blank:
            text=str(1200+i);(tw,th),_=cv2.getTextSize(text,0,.5,1)
            cv2.putText(image,text,(x+(w-tw)//2,y+(h+th)//2),0,.5,(0,0,0),1,cv2.LINE_AA)
        mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+h,x:x+w]=255;truth.append(mask)
    return image,boxes,truth


def dense_codes(size=(35,20),background=255):
    image,boxes,_=scene(labels=False)
    image=cv2.resize(image,None,fx=.7,fy=.7,interpolation=cv2.INTER_AREA)
    boxes=[tuple(round(v*.7) for v in b) for b in boxes]
    text=np.full((32,95,3),255,np.uint8)
    cv2.putText(text,'2032',(1,26),0,1.1,(0,0,0),3,cv2.LINE_AA)
    text=cv2.resize(text,size,interpolation=cv2.INTER_AREA)
    for x,y,w,h in boxes:
        if background!=255:image[y+6:y+h-6,x+6:x+w-6]=background
        left=x+(w-size[0])//2;top=y+(h-size[1])//2
        image[top:top+size[1],left:left+size[0]]=text
    return image,boxes


class ShadowFramesTests(unittest.TestCase):
    def test_small_antialiased_codes_preserve_twelve_real_faces(self):
        image,_=dense_codes();notes=[];found=find_shadow_frames(image,observations=notes)
        self.assertEqual(len(found),12)
        self.assertTrue(any(n.get('light_surface',1)<.65 for n in found))

    def test_dense_code_cannot_hide_gray_background(self):
        image,_=dense_codes(background=200)
        self.assertEqual(find_shadow_frames(image),[])

    def test_dense_code_still_needs_enough_visible_background(self):
        image,_=dense_codes(size=(38,23))
        self.assertEqual(find_shadow_frames(image),[])

    def test_dense_code_with_extra_caption_is_not_complete_print(self):
        image,boxes=dense_codes();x,y,w,h=boxes[0]
        cv2.putText(image,'A',(x+5,y+13),0,.35,(0,0,0),1,cv2.LINE_AA)
        self.assertEqual(len(find_shadow_frames(image)),11)

    def test_thin_colored_guide_does_not_erase_white_background_evidence(self):
        image,boxes=dense_codes();x,y,w,h=boxes[0]
        cv2.line(image,(x+8,y+h-10),(x+w-8,y+h-10),(40,40,240),1)
        self.assertEqual(len(find_shadow_frames(image)),12)

    def test_closed_curved_shadow_faces_recover_with_no_occupied_pixels_added(self):
        image,boxes,truth=scene();result=append_shadow_frames(empty_data(image),image)
        score=evaluate(result,truth)
        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))

    def test_blank_face_needs_three_printed_quadrant_neighbors(self):
        image,_,_=scene(blank=(0,));found=find_shadow_frames(image)
        self.assertEqual(len(found),12);self.assertEqual(sum('blank_quad' in v for v in found),1)
        image,_,_=scene(blank=(0,1));found=find_shadow_frames(image)
        self.assertEqual(len(found),11);self.assertEqual(sum('blank_quad' in v for v in found),1)

    def test_blank_panels_cannot_establish_the_layout(self):
        image,_,_=scene(labels=False);self.assertEqual(find_shadow_frames(image),[])

    def test_small_numbered_cluster_cannot_establish_convention(self):
        image,_,_=scene(rows=1,cols=5);self.assertEqual(find_shadow_frames(image),[])

    def test_square_black_or_colored_frames_do_not_bootstrap_gray_round_convention(self):
        for kwargs in [dict(rounded=False),dict(color=(0,0,0)),dict(color=(30,80,220))]:
            image,_,_=scene(**kwargs);self.assertEqual(find_shadow_frames(image),[],kwargs)

    def test_open_frame_cannot_be_closed_by_recovery(self):
        image,boxes,_=scene();x,y,w,h=boxes[0];image[y-12:y+12,x+w//2-12:x+w//2+12]=255
        self.assertEqual(len(find_shadow_frames(image)),11)

    def test_long_facility_label_and_multiline_text_are_not_short_codes(self):
        for multiline in [False,True]:
            image,boxes,_=scene();x,y,w,h=boxes[0];image[y+12:y+h-12,x+5:x+w-5]=255
            cv2.putText(image,'ROOM' if multiline else 'MEETING',(x+7,y+32),0,.4,(0,0,0),1,cv2.LINE_AA)
            if multiline:cv2.putText(image,'AREA',(x+10,y+48),0,.4,(0,0,0),1,cv2.LINE_AA)
            self.assertEqual(len(find_shadow_frames(image)),11)

    def test_solid_bar_rows_are_not_number_evidence(self):
        image,boxes,_=scene(labels=False)
        for x,y,w,h in boxes:
            for dx in [24,31,38,45]:cv2.rectangle(image,(x+dx,y+27),(x+dx+2,y+44),(0,0,0),-1)
        self.assertEqual(find_shadow_frames(image),[])

    def test_thin_stems_need_an_irregular_glyph_on_the_same_row(self):
        image,boxes,_=scene(labels=False)
        for x,y,w,h in boxes:
            for dx in [18,43,50]:cv2.rectangle(image,(x+dx,y+27),(x+dx+2,y+44),(0,0,0),-1)
            cv2.putText(image,'5',(x+25,y+44),0,.75,(0,0,0),1)
        self.assertEqual(len(find_shadow_frames(image)),12)

    def test_caption_attached_to_frame_does_not_become_complete(self):
        image,boxes,_=scene();x,y,w,h=boxes[0]
        cv2.line(image,(x+36,y+35),(x+36,y-5),(0,0,0),2)
        self.assertEqual(len(find_shadow_frames(image)),11)

    def test_complete_five_character_code_can_extend_near_side_edges(self):
        image,boxes,_=scene();x,y,w,h=boxes[0];image[y+12:y+h-12,x+5:x+w-5]=255
        cv2.putText(image,'2003A',(x+5,y+42),0,.6,(0,0,0),1,cv2.LINE_AA)
        self.assertEqual(len(find_shadow_frames(image)),12)

    def test_colored_solid_interior_is_not_white_booth(self):
        image,boxes,_=scene();x,y,w,h=boxes[0]
        image[y+12:y+h-12,x+12:x+w-12]=(80,150,200)
        self.assertEqual(len(find_shadow_frames(image)),11)

    def test_existing_geometry_ids_hall_and_input_are_preserved(self):
        image,boxes,_=scene();data=empty_data(image,unit=1);data['diagnostics']['keep']={'value':1}
        data['booths']=[dict(id='shadow_booth_0',name='old',x=5,y=5,width=20,height=20,areaUnits=400,
            polygons=[[[0,0],[20,0],[20,20],[0,20]]],color='#aabbcc')]
        before=deepcopy(data);result=append_shadow_frames(data,image)
        self.assertEqual(data,before);self.assertEqual(result['hall'],data['hall']);self.assertEqual(result['booths'][0],data['booths'][0])
        self.assertEqual(len({b['id'] for b in result['booths']}),len(result['booths']))
        for v in result['diagnostics']['shadowFrameAdditions']:self.assertEqual(result['booths'][v['finalPredictionIndex']]['id'],v['boothId'])

    def test_occupied_interior_and_reapplication_cannot_duplicate_geometry(self):
        image,boxes,_=scene();data=empty_data(image,unit=1);x,y,w,h=boxes[0]
        data['booths']=[dict(id='old',x=x+15,y=y+15,width=20,height=20,areaUnits=400,
            polygons=[[[0,0],[20,0],[20,20],[0,20]]],color='#aabbcc')]
        result=append_shadow_frames(data,image);self.assertEqual(len(result['booths']),12)
        self.assertEqual(append_shadow_frames(result,image),result)

    def test_scale_brightness_rotation_and_jpeg_preserve_supported_count(self):
        image,_,_=scene()
        _,jpeg=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])
        variants=[cv2.resize(image,None,fx=1.5,fy=1.5),np.round(image*.8).astype(np.uint8),
            cv2.rotate(image,cv2.ROTATE_180),cv2.imdecode(jpeg,1)]
        for i,variant in enumerate(variants):self.assertEqual(len(find_shadow_frames(variant)),12,i)


if __name__=='__main__':unittest.main()
