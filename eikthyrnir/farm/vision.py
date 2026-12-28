"""Local image/OCR helpers. Unknown inventory is never interpreted as zero."""
import re
from pathlib import Path
import numpy as np
from PIL import Image
from pybattle.core import compare
from pybattle.rewards import numeric_ocr, quantity_from_pixels


def read_quantity(scr, ocr=numeric_ocr):
    a=scr[740:800,604:730,:3].astype(int)
    r,g,b=a.transpose(2,0,1)
    mask=(r>120)&(g>65)&(r>g*1.3)&(b<100)
    ys,xs=np.nonzero(mask)
    if not len(xs): return None
    glyph=mask[ys.min():ys.max()+1,xs.min():xs.max()+1]
    zero=np.asarray(Image.open(Path(__file__).parent/'anchors/quantity_zero.png'))>0
    if glyph.shape==zero.shape:
        dice=2*int((glyph&zero).sum())/(int(glyph.sum()+zero.sum())+1e-6)
        if dice>.94:return 0
    rows=ocr([Image.fromarray(scr.astype(np.uint8)).crop((400,730,760,820))])[0]
    numbers=[]
    for row in rows:
        match=re.fullmatch(r'현재\s*보유량\s*(\d+)',row['text'].strip())
        if match and row['confidence']>=.8 and int(match[1])>0:numbers.append(int(match[1]))
    return numbers[0] if len(numbers)==1 else None


def party_floor(scr, ocr=numeric_ocr):
    rows = ocr([Image.fromarray(scr.astype(np.uint8)).crop((210,185,900,265))])[0]
    for row in rows:
        match = re.search(r'은신처\s*([123])\s*층', row['text'])
        if match: return int(match[1])
    return None


def auto_enabled(scr):
    # Observe the rotating yellow ring independently of its AUTO text.
    a = scr[:120, 774:894]
    yy, xx = np.mgrid[:120,:120]; radius=np.hypot(xx-60,yy-60)
    ring=(radius>36)&(radius<58)
    yellow=(a[...,0]>200)&(a[...,1]>150)&(a[...,2]<90)&ring
    return int(yellow.sum()) > 150


def river_drop(scr, reference):
    """Find the target tile in FIRST REWARD, then read the displayed quantity."""
    image=Image.fromarray(scr.astype(np.uint8))
    # First-clear tiles are 182px, variable column count; locate losslessly.
    tpl=np.asarray(reference.resize((44,44)),dtype=float).mean(2);tpl-=tpl.mean()
    area=np.asarray(image.crop((100,820,980,1120)).resize((220,75)),dtype=float).mean(2)
    patches=np.lib.stride_tricks.sliding_window_view(area,tpl.shape)
    centered=patches-patches.mean((-2,-1),keepdims=True)
    scores=(centered*tpl).sum((-2,-1))/(np.sqrt((centered**2).sum((-2,-1))*(tpl**2).sum())+1e-6)
    y,x=np.unravel_index(np.argmax(scores),scores.shape)
    if scores[y,x]<.85:return None
    # Search exact offsets around the coarse match to keep quantity alignment.
    best=None
    ref=np.asarray(reference,dtype=float)
    for dy in range(-4,5):
        for dx in range(-4,5):
            left,top=100+int(x)*4+dx,820+int(y)*4+dy
            tile=image.crop((left,top,left+182,top+182))
            ncc,mad=compare(np.asarray(tile,dtype=float),ref)
            if best is None or ncc>best[0]:best=(ncc,mad,tile,left,top)
    if best[0]<.92 or best[1]>25:return None
    count=quantity_from_pixels(best[2].resize((128,128)))
    if count is None:
        rows=numeric_ocr([best[2].crop((112,118,180,177))])[0]
        count=next((int(r['text']) for r in rows if r['confidence']>=.8 and r['text'].isdigit()),None)
    return {'quantity':count,'box':[best[3],best[4],182,182],'confidence':float(best[0])}


def floor_position(scr, floor, ocr=None):
    if ocr is None:
        import json, subprocess, tempfile
        root=Path(__file__).resolve().parents[2]
        binary=root/'.cache/scene-ocr';source=root/'tools/scene_ocr.swift'
        if not binary.exists() or binary.stat().st_mtime<source.stat().st_mtime:
            binary.parent.mkdir(exist_ok=True)
            subprocess.run(['swiftc',str(source),'-o',str(binary)],capture_output=True,check=True,timeout=90)
        with tempfile.TemporaryDirectory(prefix='eik-floor-') as folder:
            path=Path(folder)/'floor.png'
            Image.fromarray(scr.astype(np.uint8)).save(path)
            rows=json.loads(subprocess.check_output([str(binary),str(path)],text=True,timeout=15))['rows']
    else:rows=ocr(scr)
    candidates=[]
    for row in rows:
        match=re.search(r'은신처\s*([123])\s*층',row['text'])
        if match and int(match[1])==floor:
            x,y,w,h=row['box'];cy=y+h/2
            if cy+130<1580:candidates.append((int(x+w/2),int(cy+130)))
    return candidates[0] if len(candidates)==1 else None
