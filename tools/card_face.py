"""Build compact shared status-card labels and numerals."""
from PIL import Image,ImageDraw,ImageFont
from device.passport_card_v1 import CHARS,HEIGHT
from prepare import CREAM,INK,FONT,rgb565


def build():
    font=ImageFont.truetype(FONT,11)
    paper,ink=(Image.new('RGB',(1,1),color) for color in (CREAM,INK))
    out=bytearray()
    for i in range(4):out.extend(rgb565(Image.blend(paper,ink,i/3)))
    def tile(width,labels):
        image=Image.new('L',(width,HEIGHT))
        draw=ImageDraw.Draw(image)
        for x,label in labels:draw.text((x,10),label,font=font,fill=255,anchor='ls')
        raw=image.tobytes()
        out.extend(sum(((raw[n+j]+42)//85)<<(2*j) for j in range(4)) for n in range(0,len(raw),4))
    for char in CHARS:tile(8,[(0,char)])
    tile(240,[(12,'成长'),(93,'图集更新')])
    tile(240,[(12,'最近同步')])
    return bytes(out)
